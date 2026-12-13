# statable/role_function_code.py
"""
Role Function Workbench backend for StaTable (v3.7.0).

Provides pure-Python (Qt-free) services for browsing, inspecting, validating,
and editing StaTable Role Functions across:
  1. Project model metadata (per-layer StateMachine.role_functions +
     shared RoleFunctionLibrary + GlobalDefinitions.SystemVariables +
     cross-layer call sites).
  2. Generated C user-code blocks:
       /* [[STABLE_USER_CODE_START:<Layer>_<PascalName>]] */
       ...
       /* [[STABLE_USER_CODE_END:<Layer>_<PascalName>]] */
  3. Companion PowerSimBuilder Python controller user-code blocks (*_powersim.py):
       # STABLE_USER_CODE_START:<Layer>.<Func>
       ...
       # STABLE_USER_CODE_END:<Layer>.<Func>
  4. Portable PowerSimBuilder Role Packs (.psbrole.json, format "psbrole/v1").

All strings in this module are pure ASCII to satisfy CI Job 1
(tools/find_all_japanese.py).
"""
from __future__ import annotations

import ast
import json
import re
import shutil
import subprocess
import tempfile
import textwrap
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from .model import RoleFunction as ModelRoleFunction
from .shared.role_function_library import (
    RoleFunction as LibRoleFunction,
    RoleFunctionLibrary,
)

# ----------------------------------------------------------------------
# Marker regular expressions
# ----------------------------------------------------------------------
C_MARKER_START_RE = re.compile(
    r"^(?P<indent>[ \t]*)/\*\s*\[\[STABLE_USER_CODE_START:(?P<marker>[A-Za-z0-9_.-]+)\]\]\s*\*/[ \t]*$"
)
C_MARKER_END_RE = re.compile(
    r"^(?P<indent>[ \t]*)/\*\s*\[\[STABLE_USER_CODE_END:(?P<marker>[A-Za-z0-9_.-]+)\]\]\s*\*/[ \t]*$"
)

PY_MARKER_START_RE = re.compile(
    r"^(?P<indent>[ \t]*)#\s*STABLE_USER_CODE_START:(?P<layer>[A-Za-z0-9_]+)\.(?P<func>[A-Za-z0-9_]+)[ \t]*$"
)
PY_MARKER_END_RE = re.compile(
    r"^(?P<indent>[ \t]*)#\s*STABLE_USER_CODE_END:(?P<layer>[A-Za-z0-9_]+)\.(?P<func>[A-Za-z0-9_]+)[ \t]*$"
)

SKIP_SCAN_DIRS = {
    "bin", "obj", ".git", "node_modules", "__pycache__",
    ".venv", "venv", "tmp", ".vs", "build", "dist",
}


# ----------------------------------------------------------------------
# Naming helpers (aligned with codegen/naming_convention.py &
# codegen/role_function_generator.py + PowerSimBuilder F_xxx convention)
# ----------------------------------------------------------------------
def to_pascal_case(name: str) -> str:
    """Convert snake/kebab/camel identifier to PascalCase (mirrors CNamingConvention)."""
    parts = re.split(r"[_-]", name or "")
    out = []
    for part in parts:
        if part:
            out.append(part[0].upper() + part[1:])
    return "".join(out)


def to_upper_snake(name: str) -> str:
    """Convert identifier to UPPER_SNAKE_CASE (mirrors CNamingConvention.to_upper_snake)."""
    s = re.sub(r"(.)([A-Z][a-z]+)", r"\1_\2", name or "")
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", s)
    return s.upper()


def c_event_enum_name(layer: str, event_name: str) -> str:
    """StaTable generated C event enum constant: EVENT_<Layer>_<UPPER_SNAKE>."""
    ev = to_upper_snake(event_name) if event_name else "NONE"
    return f"EVENT_{layer}_{ev}" if layer else f"EVENT_{ev}"


def bare_role_name(name: str) -> str:
    """Return bare name without leading 'F_' if present."""
    if name.startswith("F_") and len(name) > 2:
        return name[2:]
    return name


def python_role_name(name: str) -> str:
    """PowerSimBuilder Python method name convention: F_<Name>."""
    clean = (name or "").strip()
    if not clean:
        return ""
    return clean if clean.startswith("F_") else f"F_{clean}"


def c_role_func_name(layer: str, name: str) -> str:
    """Fixed StaTable C function name: RoleFunc_<Layer>_<PascalName>."""
    pascal = to_pascal_case(name)
    if layer:
        return f"RoleFunc_{layer}_{pascal}"
    return f"RoleFunc_{pascal}"


def c_role_marker_name(layer: str, name: str) -> str:
    """Fixed StaTable C marker name: <Layer>_<PascalName>."""
    pascal = to_pascal_case(name)
    if layer:
        return f"{layer}_{pascal}"
    return pascal


def format_fixed_c_signature(layer: str, name: str) -> str:
    """Return the fixed StaTable generated C signature (read-only contract)."""
    func_name = c_role_func_name(layer, name)
    ctx_type = f"TransitionContext_{layer}_t" if layer else "TransitionContext_t"
    return (
        f"int {func_name}(\n"
        f"    const {ctx_type} *transition,\n"
        f"    SystemContext_t *ctx\n"
        f")"
    )


# ----------------------------------------------------------------------
# Data models
# ----------------------------------------------------------------------
@dataclass
class SystemVarMeta:
    """Summary of one GlobalDefinitions SystemVariable."""
    name: str
    var_type: str = ""
    unit: str = ""
    default_value: str = ""
    group: str = ""
    description: str = ""
    array_size: int = 0

    def summary_line(self) -> str:
        parts = [self.name]
        type_str = f"{self.var_type}[{self.array_size}]" if self.array_size > 0 else self.var_type
        if type_str:
            parts.append(f": {type_str}")
        if self.unit:
            parts.append(f"[{self.unit}]")
        if self.default_value:
            parts.append(f"= {self.default_value}")
        if self.description:
            parts.append(f"- {self.description}")
        return " ".join(parts)

    def c_type_name(self) -> str:
        """Map StaTable type token (e.g. 'uint8') to standard C type (e.g. 'uint8_t')."""
        t = (self.var_type or "").strip()
        mapping = {
            "uint8": "uint8_t",
            "uint16": "uint16_t",
            "uint32": "uint32_t",
            "uint64": "uint64_t",
            "int8": "int8_t",
            "int16": "int16_t",
            "int32": "int32_t",
            "int64": "int64_t",
            "bool": "bool",
            "float": "float",
            "double": "double",
        }
        return mapping.get(t, t or "uint32_t")

    def c_insert_expr(self) -> str:
        """Expression matching generated local pointer in statable_role_functions_*.c."""
        if self.array_size > 0:
            return f"{self.name}[0]"
        return f"*{self.name}"

    def c_local_ptr_decl(self) -> str:
        """Local pointer declaration matching StaTable generated C code."""
        ct = self.c_type_name()
        comment = self.description or self.unit
        suffix = f"  /* {comment} */" if comment else ""
        if self.array_size > 0:
            return f"{ct} *const {self.name} = ctx->data.{self.name};{suffix}"
        return f"{ct} *const {self.name} = &ctx->data.{self.name};{suffix}"

    def c_local_copy_decl(self) -> str:
        """Local value variable initialized from the generated local pointer."""
        ct = self.c_type_name()
        if self.array_size > 0:
            return f"{ct} {self.name}_val = {self.name}[0];"
        return f"{ct} {self.name}_val = *{self.name};"

    def py_insert_expr(self) -> str:
        """Expression matching PowerSimBuilder *_powersim.py self.globals contract."""
        return f'self.globals["{self.name}"]'


@dataclass
class RoleFunctionRecord:
    """Unified view of a Role Function across model, library, C code, and Python code."""
    name: str
    namespace: str = ""
    layer: str = ""
    title: str = ""
    description: str = ""
    used_global_vars: List[str] = field(default_factory=list)
    used_events: List[str] = field(default_factory=list)
    used_literals: List[str] = field(default_factory=list)
    # Reserved XML signature fields (preserved read-only for XML round-trip)
    return_type: str = "void"
    arg1_type: str = ""
    arg1_name: str = ""
    arg2_type: str = ""
    arg2_name: str = ""
    # Derived identifiers
    c_func_name: str = ""
    c_marker_name: str = ""
    c_signature: str = ""
    py_func_name: str = ""
    py_marker_name: str = ""
    # Call sites across project
    called_by: List[str] = field(default_factory=list)
    # C user code status
    c_status: str = "missing"   # c_implemented | c_stub | missing
    c_reason: str = ""
    c_file: str = ""
    c_line: int = 0
    c_body: str = ""
    c_prologue: str = ""
    c_epilogue: str = ""
    c_declared_locals: List[str] = field(default_factory=list)
    # Python user code status (*_powersim.py)
    py_status: str = "missing"  # py_implemented | py_stub | missing
    py_file: str = ""
    py_line: int = 0
    py_body: str = ""
    # Source origin flags
    in_state_machine: bool = False
    in_shared_library: bool = False

    @property
    def qualified_name(self) -> str:
        ns = self.namespace or self.layer
        return f"{ns}.{self.name}" if ns else self.name

    @property
    def effective_layer(self) -> str:
        return self.namespace or self.layer


# ----------------------------------------------------------------------
# Stub detection & boilerplate stripping
# ----------------------------------------------------------------------
def classify_c_user_body(raw_body: str) -> Tuple[str, str]:
    """Classify C code inside STABLE_USER_CODE_START..END as c_implemented or c_stub."""
    text = (raw_body or "").replace("\r\n", "\n")
    has_todo = bool(re.search(r"\b(?:TODO|FIXME|STUB|NOT_IMPLEMENTED)\b", text, re.IGNORECASE))
    cleaned = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    cleaned = re.sub(r"//[^\n]*", "", cleaned)
    cleaned = re.sub(r"\(void\)\s*[A-Za-z_][A-Za-z0-9_]*\s*;", "", cleaned)
    cleaned = re.sub(r"\bUNUSED\s*\([^)]+\)\s*;", "", cleaned, flags=re.IGNORECASE)

    stmts = [ln.strip() for ln in cleaned.splitlines() if ln.strip() and ln.strip() not in ("{", "}")]
    if not stmts:
        return "c_stub", "empty or (void) suppressions only" + (" (TODO)" if has_todo else "")

    joined = " ".join(stmts).strip()
    if re.match(r"^(?:ret\s*=\s*0\s*;\s*)?(?:return\s*(?:ret|0|0U|0L|true|false|NULL)?\s*;)?$", joined):
        return "c_stub", "trivial return stub only" + (" (TODO)" if has_todo else "")

    return "c_implemented", "C implementation detected"


def strip_c_void_suppressions(raw_body: str) -> str:
    """Remove auto-generated (void)var; suppression lines for compact display/prompts."""
    lines = (raw_body or "").replace("\r\n", "\n").splitlines()
    out: List[str] = []
    in_auto_comment = False
    for ln in lines:
        s = ln.strip()
        if "auto-generated: unused-variable suppression" in s:
            in_auto_comment = True
            continue
        if in_auto_comment:
            if "*/" in s:
                in_auto_comment = False
            continue
        if re.match(r"^\(void\)\s*[A-Za-z_][A-Za-z0-9_]*\s*;\s*(?:/\*.*\*/)?$", s):
            continue
        if s == "/* Write user implementation code here */":
            continue
        out.append(ln)
    return textwrap.dedent("\n".join(out)).strip("\n")


def remove_void_suppression(c_body: str, var_name: str) -> Tuple[str, bool]:
    """Remove a matching `(void)<var_name>;` suppression line from C user body."""
    if not var_name or not c_body:
        return c_body, False
    pat = re.compile(
        rf"^\s*\(void\)\s*{re.escape(var_name)}\s*;\s*(?:/\*.*\*/)?\s*$"
    )
    lines = c_body.replace("\r\n", "\n").split("\n")
    kept: List[str] = []
    removed = False
    for ln in lines:
        if pat.match(ln):
            removed = True
            continue
        kept.append(ln)
    return "\n".join(kept), removed


_LOCAL_PTR_DECL_RE = re.compile(
    r"\*const\s+([A-Za-z_][A-Za-z0-9_]*)\s*=\s*&?ctx->data\.([A-Za-z_][A-Za-z0-9_]*)\s*;"
)


def extract_c_function_context(
    c_file: str,
    marker_name: str,
) -> Tuple[str, str, List[str]]:
    """Extract (prologue, epilogue, declared_local_vars) surrounding a C STABLE_USER_CODE marker."""
    if not c_file or not marker_name:
        return "", "", []
    fp = Path(c_file)
    if not fp.is_file():
        return "", "", []
    try:
        lines = fp.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n").split("\n")
    except Exception:
        return "", "", []

    start_idx = -1
    end_idx = -1
    for i, ln in enumerate(lines):
        ms = C_MARKER_START_RE.match(ln)
        if ms and ms.group("marker") == marker_name:
            start_idx = i
            for j in range(i + 1, len(lines)):
                me = C_MARKER_END_RE.match(lines[j])
                if me and me.group("marker") == marker_name:
                    end_idx = j
                    break
            break
    if start_idx < 0 or end_idx < 0:
        return "", "", []

    # Walk upward from start_idx to find function signature start (`int RoleFunc_...`)
    func_start = max(0, start_idx - 120)
    for k in range(start_idx - 1, max(-1, start_idx - 250), -1):
        if re.match(r"^\s*(?:static\s+)?int\s+RoleFunc_[A-Za-z0-9_]+\s*\(", lines[k]):
            func_start = k
            break
    prologue = "\n".join(lines[func_start:start_idx]).rstrip("\n")

    # Walk downward from end_idx to closing brace `}`
    func_end = min(len(lines) - 1, end_idx + 10)
    for k in range(end_idx + 1, min(len(lines), end_idx + 20)):
        if lines[k].strip() == "}":
            func_end = k
            break
    epilogue = "\n".join(lines[end_idx + 1 : func_end + 1]).rstrip("\n")

    declared: List[str] = []
    for m in _LOCAL_PTR_DECL_RE.finditer(prologue):
        v = m.group(1)
        if v not in declared:
            declared.append(v)

    return prologue, epilogue, declared


def synthesize_c_function_prologue(
    rec: RoleFunctionRecord,
    sys_vars: Sequence[SystemVarMeta],
    only_vars: Optional[Iterable[str]] = None,
    selected_events: Optional[Sequence[str]] = None,
    selected_literals: Optional[Sequence[Tuple[str, str]]] = None,
) -> str:
    """Build realistic StaTable C function prologue showing fixed args & selected Metadata symbols."""
    layer = rec.effective_layer
    st_type = f"STATE_{layer}_t" if layer else "STATE_t"
    ev_type = f"EVENT_{layer}_t" if layer else "EVENT_t"
    st_max = f"STATE_{layer}_MAX" if layer else "STATE_MAX"
    ev_none = f"EVENT_{layer}_NONE" if layer else "EVENT_NONE"

    lines = [
        rec.c_signature or format_fixed_c_signature(layer, rec.name),
        "{",
        "    /* ===== transition NULL guard (supports ISR calls) ===== */",
        f"    {st_type} from_state = {st_max};",
        f"    {ev_type} event = {ev_none};",
        "    if (transition != NULL) {",
        "        from_state = transition->from_state;",
        "        event = transition->event;",
        "    }",
        "    const uint16_t transition_id = Transition_GetId(transition, ...);",
    ]

    only_set = set(only_vars) if only_vars is not None else None
    shown_vars = [
        v for v in sys_vars
        if only_set is None or v.name in only_set
    ]
    if shown_vars:
        lines.append("")
        lines.append("    /* ===== local pointers to ctx->data (auto-detected from code) ===== */")
        for v in shown_vars:
            lines.append(f"    {v.c_local_ptr_decl()}")
        if only_set is not None and len(sys_vars) > len(shown_vars):
            lines.append(
                f"    /* ... ({len(sys_vars) - len(shown_vars)} other SystemVariables also available in ctx->data) */"
            )
    elif sys_vars and only_set is not None:
        lines.append("")
        lines.append(
            f"    /* (Right-click in C editor to insert SystemVariables; {len(sys_vars)} available in ctx->data) */"
        )

    ev_list = list(selected_events or [])
    lit_list = list(selected_literals or [])
    if ev_list or lit_list:
        lines.append("")
        lines.append("    /* ===== referenced Events / Literals (auto-detected) ===== */")
        if ev_list:
            ev_enums = ", ".join(c_event_enum_name(layer, e) for e in ev_list)
            lines.append(f"    /* Events  : {ev_enums} */")
        if lit_list:
            lit_strs = ", ".join(f"{nm}={val}" if val else nm for nm, val in lit_list)
            lines.append(f"    /* Literals: {lit_strs} */")

    lines.extend([
        "",
        "    /* ===== return value ===== */",
        "    int ret = 0;   /* modify in user code: 0=OK, non-zero=error/false */",
    ])
    return "\n".join(lines)


def build_full_c_function_text(
    rec: RoleFunctionRecord,
    sys_vars: Sequence[SystemVarMeta],
    user_body: str,
    only_vars: Optional[Iterable[str]] = None,
    selected_events: Optional[Sequence[str]] = None,
    selected_literals: Optional[Sequence[Tuple[str, str]]] = None,
) -> str:
    """Assemble full readable C function combining prologue + editable marker + epilogue."""
    if rec.c_prologue and only_vars is None:
        prologue = rec.c_prologue
    else:
        prologue = synthesize_c_function_prologue(
            rec,
            sys_vars,
            only_vars=only_vars,
            selected_events=selected_events,
            selected_literals=selected_literals,
        )

    epilogue = rec.c_epilogue or "    return ret;\n}"
    clean_body = textwrap.dedent((user_body or "").replace("\r\n", "\n")).strip("\n")
    body_block = (
        textwrap.indent(clean_body, "    ")
        if clean_body
        else "    /* Write user implementation code here */"
    )
    return (
        f"{prologue}\n\n"
        f"    /* [[STABLE_USER_CODE_START:{rec.c_marker_name}]] */\n"
        f"{body_block}\n"
        f"    /* [[STABLE_USER_CODE_END:{rec.c_marker_name}]] */\n\n"
        f"{epilogue}\n"
    )


def is_python_stub_body(body: str) -> bool:
    """Return True if a Python role body is an unimplemented stub."""
    meaningful = []
    for ln in (body or "").replace("\r\n", "\n").splitlines():
        s = ln.strip()
        if not s or s.startswith("#"):
            continue
        meaningful.append(s)
    if not meaningful:
        return True
    return meaningful in (
        ["return 0"],
        ["pass"],
        ["return"],
        ["return 0", "pass"],
        ["pass", "return 0"],
    )


# ----------------------------------------------------------------------
# Syntax & safety validators
# ----------------------------------------------------------------------
def validate_c_snippet(code: str) -> Tuple[bool, str, List[str]]:
    """Validate C user-code snippet for balanced delimiters, string/comment termination, and safety."""
    src = (code or "").replace("\r\n", "\n")
    warnings: List[str] = []
    if not src.strip():
        return False, "C code body is empty.", warnings

    stack: List[Tuple[str, int]] = []
    pairs = {"{": "}", "(": ")", "[": "]"}
    closing = {"}": "{", ")": "(", "]": "["}
    in_sl = False
    in_ml = False
    in_str = ""
    line_no = 1
    i = 0
    n = len(src)
    while i < n:
        ch = src[i]
        nxt = src[i + 1] if i + 1 < n else ""
        if ch == "\n":
            line_no += 1
            in_sl = False
            i += 1
            continue
        if in_sl:
            i += 1
            continue
        if in_ml:
            if ch == "*" and nxt == "/":
                in_ml = False
                i += 2
                continue
            i += 1
            continue
        if in_str:
            if ch == "\\":
                i += 2
                continue
            if ch == in_str:
                in_str = ""
            i += 1
            continue
        if ch == "/" and nxt == "/":
            in_sl = True
            i += 2
            continue
        if ch == "/" and nxt == "*":
            in_ml = True
            i += 2
            continue
        if ch in ('"', "'"):
            in_str = ch
            i += 1
            continue
        if ch in pairs:
            stack.append((ch, line_no))
        elif ch in closing:
            if not stack or stack[-1][0] != closing[ch]:
                return False, f"Unmatched '{ch}' at line {line_no}.", warnings
            stack.pop()
        i += 1

    if in_ml:
        return False, "Unterminated /* ... */ block comment.", warnings
    if in_str:
        return False, f"Unterminated {in_str} literal.", warnings
    if stack:
        opener, open_line = stack[-1]
        return False, f"Unclosed '{opener}' opened at line {open_line}.", warnings

    c_status, _ = classify_c_user_body(src)
    if c_status == "c_stub":
        warnings.append("C body appears to be an unimplemented stub.")
    if re.search(r"\b(?:system|popen|gets)\s*\(", src):
        warnings.append("Contains unsafe C standard call (system/popen/gets); review carefully.")
    return True, "", warnings


def find_referenced_py_globals(body: str) -> List[str]:
    """Return distinct keys accessed via self.globals[...] or self.globals.get(...)."""
    keys: List[str] = []
    for pat in (
        r'self\.globals\s*\[\s*["\']([A-Za-z_][A-Za-z0-9_]*)["\']\s*\]',
        r'self\.globals\.get\s*\(\s*["\']([A-Za-z_][A-Za-z0-9_]*)["\']',
    ):
        for m in re.finditer(pat, body or ""):
            k = m.group(1)
            if k not in keys:
                keys.append(k)
    return keys


def validate_python_body(
    body: str,
    known_globals: Optional[Iterable[str]] = None,
) -> Tuple[bool, str, List[str]]:
    """Validate Python role function body via ast.parse plus safety & undefined-global checks."""
    clean = textwrap.dedent((body or "").replace("\r\n", "\n")).strip("\n")
    warnings: List[str] = []
    if not clean.strip():
        return False, "Python code body is empty.", warnings

    wrapped = "def _statable_role_check(self):\n" + textwrap.indent(clean, "    ") + "\n"
    try:
        ast.parse(wrapped)
    except SyntaxError as exc:
        adj_line = max(1, (exc.lineno or 2) - 1)
        return False, f"SyntaxError line {adj_line}: {exc.msg}", warnings

    if re.search(r"\b(?:eval|exec)\s*\(|os\.system\s*\(", clean):
        warnings.append("Contains dynamic execution call (eval/exec/os.system); review before running.")
    if is_python_stub_body(clean):
        warnings.append("Python body appears to be an unimplemented stub (pass / return 0).")
    if known_globals:
        known_set = set(known_globals)
        undef = [k for k in find_referenced_py_globals(clean) if k not in known_set]
        if undef:
            warnings.append("Unknown self.globals key(s): " + ", ".join(undef))
    return True, "", warnings


# ----------------------------------------------------------------------
# C & Python file scanning and safe in-place writing
# ----------------------------------------------------------------------
def scan_c_user_blocks(c_dir: str) -> Dict[str, Dict[str, Any]]:
    """Scan a C output directory for /* [[STABLE_USER_CODE_START:<marker>]] */ blocks."""
    result: Dict[str, Dict[str, Any]] = {}
    if not c_dir:
        return result
    root = Path(c_dir)
    if not root.exists():
        return result

    files: List[Path] = []
    if root.is_file():
        files = [root]
    else:
        for fp in sorted(root.rglob("*.c")):
            rel_parts = fp.relative_to(root).parts
            if any(part in SKIP_SCAN_DIRS for part in rel_parts[:-1]):
                continue
            if len(rel_parts) <= 4 and fp.is_file():
                files.append(fp)

    for fp in files:
        try:
            text = fp.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
        except Exception:
            continue
        lines = text.split("\n")
        i = 0
        while i < len(lines):
            ms = C_MARKER_START_RE.match(lines[i])
            if not ms:
                i += 1
                continue
            marker = ms.group("marker")
            start_line = i + 1
            j = i + 1
            body_lines: List[str] = []
            found_end = False
            while j < len(lines):
                me = C_MARKER_END_RE.match(lines[j])
                if me and me.group("marker") == marker:
                    found_end = True
                    break
                body_lines.append(lines[j])
                j += 1
            if found_end:
                raw_body = textwrap.dedent("\n".join(body_lines)).strip("\n")
                c_status, c_reason = classify_c_user_body(raw_body)
                prev = result.get(marker)
                # Prefer c_implemented over c_stub if duplicate markers exist
                if prev is None or (prev["c_status"] != "c_implemented" and c_status == "c_implemented"):
                    result[marker] = {
                        "marker": marker,
                        "c_status": c_status,
                        "c_reason": c_reason,
                        "c_file": str(fp),
                        "c_line": start_line,
                        "c_body": raw_body,
                    }
                i = j + 1
            else:
                i += 1
    return result


def scan_python_user_blocks(py_file: str) -> Dict[Tuple[str, str], Dict[str, Any]]:
    """Scan a PowerSimBuilder *_powersim.py OR .psbrole.json pack for Python role bodies."""
    result: Dict[Tuple[str, str], Dict[str, Any]] = {}
    if not py_file:
        return result
    fp = Path(py_file)
    if not fp.is_file():
        return result

    # Support PowerSimBuilder .psbrole.json (psbrole/v1) export packs directly
    if fp.suffix.lower() == ".json":
        ok, _msg, funcs = load_psbrole_pack(str(fp))
        if not ok:
            return result
        for idx, entry in enumerate(funcs, start=1):
            layer = str(entry.get("layer", "") or "").strip()
            func = str(entry.get("func", "") or entry.get("name", "") or "").strip()
            body = textwrap.dedent(str(entry.get("body", "") or "").replace("\r\n", "\n")).strip("\n")
            if not func:
                continue
            py_status = "py_stub" if is_python_stub_body(body) else "py_implemented"
            result[(layer, func)] = {
                "layer": layer,
                "func": func,
                "py_status": py_status,
                "py_file": str(fp),
                "py_line": idx,
                "py_body": body,
            }
        return result

    try:
        text = fp.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
    except Exception:
        return result

    lines = text.split("\n")
    i = 0
    while i < len(lines):
        ms = PY_MARKER_START_RE.match(lines[i])
        if not ms:
            i += 1
            continue
        layer = ms.group("layer")
        func = ms.group("func")
        start_line = i + 1
        j = i + 1
        body_lines: List[str] = []
        found_end = False
        while j < len(lines):
            me = PY_MARKER_END_RE.match(lines[j])
            if me and me.group("layer") == layer and me.group("func") == func:
                found_end = True
                break
            body_lines.append(lines[j])
            j += 1
        if found_end:
            body = textwrap.dedent("\n".join(body_lines)).strip("\n")
            py_status = "py_stub" if is_python_stub_body(body) else "py_implemented"
            result[(layer, func)] = {
                "layer": layer,
                "func": func,
                "py_status": py_status,
                "py_file": str(fp),
                "py_line": start_line,
                "py_body": body,
            }
            i = j + 1
        else:
            i += 1
    return result


def write_c_role_body(c_file: str, marker_name: str, new_body: str) -> Tuple[bool, str]:
    """Safely write C user code inside /* [[STABLE_USER_CODE_START:<marker>]] */..END."""
    ok, err, _ = validate_c_snippet(new_body)
    if not ok:
        return False, err

    fp = Path(c_file)
    if not fp.is_file():
        return False, f"C file not found: {c_file}"

    raw_text = fp.read_text(encoding="utf-8", errors="replace")
    newline = "\r\n" if "\r\n" in raw_text else "\n"
    lines = raw_text.replace("\r\n", "\n").split("\n")

    start_idx = -1
    end_idx = -1
    indent = "    "
    for i, ln in enumerate(lines):
        ms = C_MARKER_START_RE.match(ln)
        if ms and ms.group("marker") == marker_name:
            start_idx = i
            indent = ms.group("indent") or "    "
            for j in range(i + 1, len(lines)):
                me = C_MARKER_END_RE.match(lines[j])
                if me and me.group("marker") == marker_name:
                    end_idx = j
                    break
            break

    if start_idx < 0 or end_idx < 0:
        return False, f"C marker '{marker_name}' not found in {fp.name}."

    clean_body = textwrap.dedent(new_body.replace("\r\n", "\n")).strip("\n")
    indented = [
        f"{indent}{ln}" if ln.strip() else ""
        for ln in clean_body.split("\n")
    ]
    updated_lines = lines[: start_idx + 1] + indented + lines[end_idx:]
    fp.write_text(newline.join(updated_lines), encoding="utf-8")
    return True, f"Saved C marker '{marker_name}' in {fp.name}."


def write_python_role_body(
    py_file: str,
    layer: str,
    func_candidates: Sequence[str],
    new_body: str,
) -> Tuple[bool, str]:
    """Safely write Python user code inside # STABLE_USER_CODE_START:<Layer>.<Func>..END."""
    ok, err, _ = validate_python_body(new_body)
    if not ok:
        return False, err

    fp = Path(py_file)
    if not fp.is_file():
        return False, f"Python file not found: {py_file}"

    raw_text = fp.read_text(encoding="utf-8", errors="replace")
    newline = "\r\n" if "\r\n" in raw_text else "\n"
    lines = raw_text.replace("\r\n", "\n").split("\n")

    cand_set = {c for c in func_candidates if c}
    start_idx = -1
    end_idx = -1
    matched_func = ""
    indent = "        "
    for i, ln in enumerate(lines):
        ms = PY_MARKER_START_RE.match(ln)
        if ms and ms.group("layer") == layer and ms.group("func") in cand_set:
            start_idx = i
            matched_func = ms.group("func")
            indent = ms.group("indent") or "        "
            for j in range(i + 1, len(lines)):
                me = PY_MARKER_END_RE.match(lines[j])
                if me and me.group("layer") == layer and me.group("func") == matched_func:
                    end_idx = j
                    break
            break

    if start_idx < 0 or end_idx < 0:
        return False, f"Python marker '{layer}.{next(iter(cand_set), '')}' not found in {fp.name}."

    clean_body = textwrap.dedent(new_body.replace("\r\n", "\n")).strip("\n")
    indented = [
        f"{indent}{ln}" if ln.strip() else ""
        for ln in clean_body.split("\n")
    ]
    updated_lines = lines[: start_idx + 1] + indented + lines[end_idx:]
    updated_text = "\n".join(updated_lines)
    try:
        ast.parse(updated_text)
    except SyntaxError as exc:
        return False, f"Resulting Python file failed AST check (line {exc.lineno}): {exc.msg}"

    fp.write_text(newline.join(updated_lines), encoding="utf-8")
    return True, f"Saved Python marker '{layer}.{matched_func}' in {fp.name}."


# ----------------------------------------------------------------------
# Project-wide aggregation (layers + library + SystemVariables + call sites)
# ----------------------------------------------------------------------
def extract_system_variables(global_defs: Any) -> List[SystemVarMeta]:
    """Extract SystemVariables metadata from GlobalDefinitions."""
    out: List[SystemVarMeta] = []
    if global_defs is None:
        return out
    for v in getattr(global_defs, "variables", []) or []:
        name = (getattr(v, "name", "") or "").strip()
        if not name:
            continue
        out.append(SystemVarMeta(
            name=name,
            var_type=str(getattr(v, "type", "") or ""),
            unit=str(getattr(v, "unit", "") or ""),
            default_value=str(getattr(v, "default_value", "") or ""),
            group=str(getattr(v, "group", "") or ""),
            description=str(getattr(v, "description", "") or getattr(v, "title", "") or ""),
            array_size=int(getattr(v, "array_size", 0) or 0),
        ))
    return out


def _matches_role_ref(ref: str, layer: str, name: str) -> bool:
    """Return True if an action/condition reference points to (layer, name)."""
    r = (ref or "").strip()
    if not r:
        return False
    bare = bare_role_name(name)
    py_name = python_role_name(name)
    exact_forms = {name, bare, py_name}
    if layer:
        exact_forms.update({f"{layer}.{name}", f"{layer}.{bare}", f"{layer}.{py_name}"})
    if r in exact_forms:
        return True
    # Also check call expression inside condition/action text
    pat = re.compile(
        r"\b(?:" + "|".join(re.escape(x) for x in sorted(exact_forms, key=len, reverse=True)) + r")\b"
    )
    return bool(pat.search(r))


def _action_step_rf(action: Any) -> str:
    if action is None:
        return ""
    if isinstance(action, str):
        return action.strip()
    atype = getattr(action, "action_type", "role") or "role"
    if atype != "role":
        return ""
    return (getattr(action, "role_function", "") or "").strip()


def collect_call_sites(
    layers: Sequence[Tuple[str, Any]],
    global_defs: Any,
    layer: str,
    name: str,
) -> List[str]:
    """Collect human-readable call sites across all layers and ISRs for one Role Function."""
    sites: List[str] = []
    seen = set()

    def _add(text: str) -> None:
        if text not in seen:
            seen.add(text)
            sites.append(text)

    for tab_name, sm in layers:
        sm_layer = getattr(sm, "layer_name", "") or tab_name
        # Transitions
        for tr in getattr(sm, "transitions", []) or []:
            cond = getattr(tr, "condition", "") or ""
            act = getattr(tr, "action", "") or ""
            pre = list(getattr(tr, "pre_actions", []) or [])
            els = list(getattr(tr, "else_actions", []) or [])
            hit = (
                _matches_role_ref(cond, layer, name)
                or _matches_role_ref(act, layer, name)
                or any(_matches_role_ref(a, layer, name) for a in pre)
                or any(_matches_role_ref(a, layer, name) for a in els)
            )
            if hit:
                src = getattr(tr, "source", "")
                ev = getattr(tr, "event", "") or "(completion)"
                tgt = getattr(tr, "target", "") or "(internal)"
                _add(f"[{sm_layer}] {src} --[{ev}]--> {tgt}")

        # State entry / exit / do_actions
        for st in (getattr(sm, "states", None) or {}).values():
            for kind, attr in (("entry", "entry"), ("exit", "exit"), ("do", "do_actions")):
                for step in getattr(st, attr, []) or []:
                    rf_ref = _action_step_rf(step)
                    if rf_ref and _matches_role_ref(rf_ref, layer, name):
                        _add(f"[{sm_layer}] State.{st.name}.{kind}")

        # Cell action steps
        cell_actions = getattr(sm, "cell_actions", None) or {}
        for (src, ev), steps in cell_actions.items():
            for step in steps or []:
                rf_ref = _action_step_rf(step)
                if rf_ref and _matches_role_ref(rf_ref, layer, name):
                    _add(f"[{sm_layer}] Cell({src}, {ev or 'completion'}).{getattr(step, 'trigger', 'before')}")

    # Interrupt handlers
    if global_defs is not None:
        for intr in getattr(global_defs, "interrupts", []) or []:
            used_rfs = list(getattr(intr, "used_role_functions", []) or [])
            act_hit = any(
                _matches_role_ref(getattr(a, "action", ""), layer, name)
                for a in (getattr(intr, "actions", []) or [])
            )
            if act_hit or any(_matches_role_ref(u, layer, name) for u in used_rfs):
                _add(f"[ISR] {getattr(intr, 'name', 'ISR')}")

    return sites


def collect_role_function_records(
    layers: Sequence[Tuple[str, Any]],
    global_defs: Any = None,
    role_function_library: Optional[RoleFunctionLibrary] = None,
    c_dir: str = "",
    py_file: str = "",
) -> List[RoleFunctionRecord]:
    """Build unified RoleFunctionRecord list across tabs, library, C dir, and *_powersim.py."""
    c_blocks = scan_c_user_blocks(c_dir)
    py_blocks = scan_python_user_blocks(py_file)

    records_by_key: Dict[Tuple[str, str], RoleFunctionRecord] = {}

    def _upsert(rf: Any, fallback_layer: str, from_sm: bool, from_lib: bool) -> None:
        name = (getattr(rf, "name", "") or "").strip()
        if not name:
            return
        ns = (getattr(rf, "namespace", "") or "").strip()
        eff_layer = ns or fallback_layer
        key = (eff_layer, name)
        rec = records_by_key.get(key)
        if rec is None:
            c_marker = c_role_marker_name(eff_layer, name)
            py_fn = python_role_name(name)
            rec = RoleFunctionRecord(
                name=name,
                namespace=ns,
                layer=fallback_layer or ns,
                title=str(getattr(rf, "title", "") or ""),
                description=str(getattr(rf, "description", "") or ""),
                used_global_vars=list(getattr(rf, "used_global_vars", []) or []),
                used_events=list(getattr(rf, "used_events", []) or []),
                used_literals=list(getattr(rf, "used_literals", []) or []),
                return_type=str(getattr(rf, "return_type", "void") or "void"),
                arg1_type=str(getattr(rf, "arg1_type", "") or ""),
                arg1_name=str(getattr(rf, "arg1_name", "") or ""),
                arg2_type=str(getattr(rf, "arg2_type", "") or ""),
                arg2_name=str(getattr(rf, "arg2_name", "") or ""),
                c_func_name=c_role_func_name(eff_layer, name),
                c_marker_name=c_marker,
                c_signature=format_fixed_c_signature(eff_layer, name),
                py_func_name=py_fn,
                py_marker_name=f"{eff_layer}.{py_fn}" if eff_layer else py_fn,
                in_state_machine=from_sm,
                in_shared_library=from_lib,
            )
            records_by_key[key] = rec
        else:
            rec.in_state_machine = rec.in_state_machine or from_sm
            rec.in_shared_library = rec.in_shared_library or from_lib
            desc_val = str(getattr(rf, "description", "") or "")
            if not rec.description and desc_val:
                rec.description = desc_val
            title_val = str(getattr(rf, "title", "") or "")
            if not rec.title and title_val:
                rec.title = title_val
            if not rec.used_global_vars and getattr(rf, "used_global_vars", None):
                rec.used_global_vars = list(getattr(rf, "used_global_vars", []) or [])
            if not rec.used_events and getattr(rf, "used_events", None):
                rec.used_events = list(getattr(rf, "used_events", []) or [])
            if not rec.used_literals and getattr(rf, "used_literals", None):
                rec.used_literals = list(getattr(rf, "used_literals", []) or [])

    # 1. Per-layer StateMachines
    for tab_name, sm in layers:
        sm_layer = getattr(sm, "layer_name", "") or tab_name
        for rf in (getattr(sm, "role_functions", None) or {}).values():
            _upsert(rf, sm_layer, from_sm=True, from_lib=False)

    # 2. Shared RoleFunctionLibrary
    if role_function_library is not None:
        for rf in role_function_library.list_all():
            _upsert(rf, getattr(rf, "namespace", "") or "", from_sm=False, from_lib=True)

    # 3. Enrich with call sites, C blocks, and Python blocks
    records = list(records_by_key.values())
    records.sort(key=lambda r: (r.effective_layer.lower(), r.name.lower()))

    for rec in records:
        eff_layer = rec.effective_layer
        rec.called_by = collect_call_sites(layers, global_defs, eff_layer, rec.name)

        # Match C marker: primary <Layer>_<Pascal>, fallback <Pascal> or <Layer>_<BarePascal>
        c_candidates = [
            rec.c_marker_name,
            c_role_marker_name(eff_layer, bare_role_name(rec.name)),
            to_pascal_case(rec.name),
            to_pascal_case(bare_role_name(rec.name)),
        ]
        c_hit = None
        for cm in c_candidates:
            if cm in c_blocks:
                c_hit = c_blocks[cm]
                rec.c_marker_name = cm
                break
        if c_hit is not None:
            rec.c_status = c_hit["c_status"]
            rec.c_reason = c_hit["c_reason"]
            rec.c_file = c_hit["c_file"]
            rec.c_line = c_hit["c_line"]
            rec.c_body = c_hit["c_body"]
            pro, epi, decls = extract_c_function_context(rec.c_file, rec.c_marker_name)
            rec.c_prologue = pro
            rec.c_epilogue = epi
            rec.c_declared_locals = decls

        # Match Python marker: (eff_layer, F_<name>), (eff_layer, <name>), (eff_layer, <bare>)
        py_hit = None
        for pfn in (rec.py_func_name, rec.name, bare_role_name(rec.name)):
            if (eff_layer, pfn) in py_blocks:
                py_hit = py_blocks[(eff_layer, pfn)]
                rec.py_func_name = pfn
                rec.py_marker_name = f"{eff_layer}.{pfn}" if eff_layer else pfn
                break
        if py_hit is not None:
            rec.py_status = py_hit["py_status"]
            rec.py_file = py_hit["py_file"]
            rec.py_line = py_hit["py_line"]
            rec.py_body = py_hit["py_body"]

    return records


def sync_role_function_to_project(
    layers: Sequence[Tuple[str, Any]],
    role_function_library: Optional[RoleFunctionLibrary],
    new_rf: ModelRoleFunction,
    old_name: str = "",
    old_namespace: str = "",
) -> Tuple[bool, str]:
    """Add or update a RoleFunction in the target layer StateMachine and shared library.

    Preserves XML backward compatibility by keeping reserved signature fields intact.
    """
    target_ns = (new_rf.namespace or "").strip()
    target_sm = None
    for tab_name, sm in layers:
        sm_layer = getattr(sm, "layer_name", "") or tab_name
        if target_ns and (sm_layer == target_ns or tab_name == target_ns):
            target_sm = sm
            break
    if target_sm is None and layers:
        target_sm = layers[0][1]

    # Remove old entry if renamed or moved across layers
    if old_name:
        for tab_name, sm in layers:
            sm_layer = getattr(sm, "layer_name", "") or tab_name
            if old_name in sm.role_functions:
                existing = sm.role_functions[old_name]
                ex_ns = getattr(existing, "namespace", "") or sm_layer
                if not old_namespace or ex_ns == old_namespace or sm_layer == old_namespace:
                    if sm is not None:
                        sm.remove_role_function(old_name)
                    break

    if target_sm is not None:
        if new_rf.name in target_sm.role_functions:
            target_sm.remove_role_function(new_rf.name)
        target_sm.add_role_function(new_rf)

    if role_function_library is not None:
        old_qn = f"{old_namespace}.{old_name}" if old_namespace and old_name else old_name
        if old_qn:
            role_function_library.remove(old_qn)
        new_qn = new_rf.qualified_name
        if role_function_library.get(new_qn) is not None:
            role_function_library.remove(new_qn)
        lib_rf = LibRoleFunction(
            name=new_rf.name,
            namespace=new_rf.namespace,
            description=new_rf.description,
            title=new_rf.title,
            return_type=new_rf.return_type,
            arg1_type=new_rf.arg1_type,
            arg1_name=new_rf.arg1_name,
            arg2_type=new_rf.arg2_type,
            arg2_name=new_rf.arg2_name,
            used_global_vars=list(new_rf.used_global_vars),
            used_events=list(new_rf.used_events),
            used_literals=list(new_rf.used_literals),
        )
        role_function_library.add(lib_rf)

    return True, f"Updated role function '{new_rf.qualified_name}'."


def delete_role_function_from_project(
    layers: Sequence[Tuple[str, Any]],
    role_function_library: Optional[RoleFunctionLibrary],
    name: str,
    namespace: str = "",
) -> Tuple[bool, str]:
    """Delete a RoleFunction from its layer StateMachine and shared library."""
    removed = False
    for tab_name, sm in layers:
        sm_layer = getattr(sm, "layer_name", "") or tab_name
        if name in sm.role_functions:
            rf = sm.role_functions[name]
            rf_ns = getattr(rf, "namespace", "") or sm_layer
            if not namespace or rf_ns == namespace or sm_layer == namespace:
                sm.remove_role_function(name)
                removed = True
    if role_function_library is not None:
        qn = f"{namespace}.{name}" if namespace else name
        if role_function_library.get(qn) is not None:
            role_function_library.remove(qn)
            removed = True
        elif role_function_library.get(name) is not None:
            role_function_library.remove(name)
            removed = True
    if not removed:
        return False, f"Role function '{name}' not found."
    return True, f"Deleted role function '{namespace}.{name}'." if namespace else f"Deleted role function '{name}'."


# ----------------------------------------------------------------------
# Portable Role Pack (.psbrole.json, format "psbrole/v1")
# ----------------------------------------------------------------------
def export_psbrole_pack(
    records: Sequence[RoleFunctionRecord],
    xml_path: str = "",
    include_c_body: bool = True,
) -> Dict[str, Any]:
    """Export implemented role function bodies in PowerSimBuilder psbrole/v1 format."""
    exported: List[Dict[str, Any]] = []
    for rec in records:
        has_py = rec.py_status == "py_implemented" and bool(rec.py_body.strip())
        has_c = include_c_body and rec.c_status == "c_implemented" and bool(rec.c_body.strip())
        if not has_py and not has_c:
            continue
        entry: Dict[str, Any] = {
            "layer": rec.effective_layer,
            "func": rec.py_func_name or python_role_name(rec.name),
            "name": rec.name,
            "title": rec.title,
            "description": rec.description,
            "body": rec.py_body if has_py else "",
        }
        if has_c:
            entry["c_body"] = rec.c_body
            entry["c_marker"] = rec.c_marker_name
        exported.append(entry)

    return {
        "format": "psbrole/v1",
        "exported_count": len(exported),
        "total_functions": len(records),
        "xml_path": (xml_path or "").replace("\\", "/"),
        "functions": exported,
    }


def load_psbrole_pack(pack_path: str) -> Tuple[bool, str, List[Dict[str, Any]]]:
    """Load and validate a psbrole/v1 JSON file."""
    fp = Path(pack_path)
    if not fp.is_file():
        return False, f"Role pack file not found: {pack_path}", []
    try:
        data = json.loads(fp.read_text(encoding="utf-8"))
    except Exception as exc:
        return False, f"Invalid JSON in role pack: {exc}", []
    if not isinstance(data, dict) or data.get("format") != "psbrole/v1":
        return False, "Unsupported role pack format (expected 'psbrole/v1').", []
    funcs = data.get("functions")
    if not isinstance(funcs, list):
        return False, "Role pack missing 'functions' list.", []
    return True, f"Loaded {len(funcs)} function(s) from {fp.name}.", funcs


# ----------------------------------------------------------------------
# Offline PowerSimBuilder Python -> StaTable C Draft Converter (AST)
# ----------------------------------------------------------------------
def convert_python_to_c_snippet(
    py_body: str,
    sys_vars: Sequence[SystemVarMeta] = (),
) -> Tuple[str, List[str], List[str]]:
    """Convert a PowerSimBuilder Python role function body into a StaTable C draft.

    Maps self.globals["var"] -> *var (or var[0] for array vars),
    return expr -> ret = expr;, and Python if/elif/else + boolean ops to C.
    Returns (c_code, referenced_var_names, warnings).
    """
    clean = textwrap.dedent((py_body or "").replace("\r\n", "\n")).strip("\n")
    if not clean.strip():
        return "", [], ["Python body is empty."]

    var_map = {v.name: v for v in sys_vars}
    ref_vars: List[str] = []
    warnings: List[str] = []
    declared_locals: set[str] = set()

    wrapped = "def _psb_fn(self):\n" + textwrap.indent(clean, "    ") + "\n"
    try:
        tree = ast.parse(wrapped)
    except SyntaxError as exc:
        return (
            f"/* [PY-REVIEW] Python syntax error: {exc.msg} */\nret = 0;",
            [],
            [f"Python syntax error: {exc.msg}"],
        )

    fn_node = tree.body[0]
    if not isinstance(fn_node, ast.FunctionDef):
        return "ret = 0;", [], []

    def _c_var_expr(name: str) -> str:
        if name not in ref_vars:
            ref_vars.append(name)
        vm = var_map.get(name)
        if vm is not None and vm.array_size > 0:
            return f"{name}[0]"
        return f"*{name}"

    def _is_globals_attr(node: ast.AST) -> bool:
        return (
            isinstance(node, ast.Attribute)
            and node.attr == "globals"
            and isinstance(node.value, ast.Name)
            and node.value.id == "self"
        )

    def _conv_expr(node: ast.AST) -> str:
        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool):
                return "1" if node.value else "0"
            if node.value is None:
                return "0"
            if isinstance(node.value, (int, float)):
                return repr(node.value)
            return json.dumps(str(node.value))

        if isinstance(node, ast.Name):
            return node.id

        # self.globals["key"]
        if isinstance(node, ast.Subscript) and _is_globals_attr(node.value):
            sl = node.slice
            if isinstance(sl, ast.Constant) and isinstance(sl.value, str):
                return _c_var_expr(sl.value)

        # self.globals.get("key", default)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr == "get" and _is_globals_attr(node.func.value) and node.args:
                arg0 = node.args[0]
                if isinstance(arg0, ast.Constant) and isinstance(arg0.value, str):
                    return _c_var_expr(arg0.value)

        if isinstance(node, ast.UnaryOp):
            operand = _conv_expr(node.operand)
            if isinstance(node.op, ast.Not):
                return f"!({operand})"
            if isinstance(node.op, ast.USub):
                return f"-({operand})" if isinstance(node.operand, ast.BinOp) else f"-{operand}"
            if isinstance(node.op, ast.UAdd):
                return f"+{operand}"
            if isinstance(node.op, ast.Invert):
                return f"~({operand})"

        if isinstance(node, ast.BinOp):
            left = _conv_expr(node.left)
            right = _conv_expr(node.right)
            op_map = {
                ast.Add: "+",
                ast.Sub: "-",
                ast.Mult: "*",
                ast.Div: "/",
                ast.FloorDiv: "/",
                ast.Mod: "%",
                ast.BitAnd: "&",
                ast.BitOr: "|",
                ast.BitXor: "^",
                ast.LShift: "<<",
                ast.RShift: ">>",
            }
            sym = op_map.get(type(node.op))
            if sym:
                return f"({left} {sym} {right})"

        if isinstance(node, ast.BoolOp):
            sym = " && " if isinstance(node.op, ast.And) else " || "
            return "(" + sym.join(f"({_conv_expr(v)})" for v in node.values) + ")"

        if isinstance(node, ast.Compare):
            cmp_map = {
                ast.Eq: "==",
                ast.NotEq: "!=",
                ast.Lt: "<",
                ast.LtE: "<=",
                ast.Gt: ">",
                ast.GtE: ">=",
            }
            parts: List[str] = []
            cur_left = _conv_expr(node.left)
            for op, comp in zip(node.ops, node.comparators):
                cur_right = _conv_expr(comp)
                sym = cmp_map.get(type(op), "==")
                parts.append(f"({cur_left} {sym} {cur_right})")
                cur_left = cur_right
            return parts[0] if len(parts) == 1 else "(" + " && ".join(parts) + ")"

        if isinstance(node, ast.IfExp):
            cond = _conv_expr(node.test)
            t_val = _conv_expr(node.body)
            f_val = _conv_expr(node.orelse)
            return f"(({cond}) ? ({t_val}) : ({f_val}))"

        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            fname = node.func.id
            args = [_conv_expr(a) for a in node.args]
            if fname == "min" and len(args) == 2:
                return f"(({args[0]}) < ({args[1]}) ? ({args[0]}) : ({args[1]}))"
            if fname == "max" and len(args) == 2:
                return f"(({args[0]}) > ({args[1]}) ? ({args[0]}) : ({args[1]}))"
            if fname == "abs" and len(args) == 1:
                return f"(({args[0]}) < 0 ? -({args[0]}) : ({args[0]}))"
            if fname == "int" and len(args) == 1:
                return f"(int32_t)({args[0]})"
            if fname == "float" and len(args) == 1:
                return f"(float)({args[0]})"
            return f"{fname}({', '.join(args)})"

        src_seg = ast.unparse(node) if hasattr(ast, "unparse") else "<expr>"
        warnings.append(f"Review converted expression: {src_seg}")
        return f"/* [PY-REVIEW] {src_seg} */ 0"

    def _conv_stmts(stmts: Sequence[ast.stmt], indent: str = "") -> List[str]:
        out: List[str] = []
        for st in stmts:
            if isinstance(st, ast.Pass):
                out.append(f"{indent}/* pass */")
            elif isinstance(st, ast.Return):
                if st.value is None:
                    out.append(f"{indent}ret = 0;")
                else:
                    val_c = _conv_expr(st.value)
                    out.append(f"{indent}ret = {val_c};")
            elif isinstance(st, ast.Assign) and len(st.targets) == 1:
                tgt = st.targets[0]
                rhs = _conv_expr(st.value)
                if isinstance(tgt, ast.Subscript) and _is_globals_attr(tgt.value):
                    sl = tgt.slice
                    if isinstance(sl, ast.Constant) and isinstance(sl.value, str):
                        lhs = _c_var_expr(sl.value)
                        out.append(f"{indent}{lhs} = {rhs};")
                        continue
                if isinstance(tgt, ast.Name):
                    if tgt.id not in declared_locals:
                        declared_locals.add(tgt.id)
                        ctype = "int32_t" if isinstance(st.value, ast.Constant) and isinstance(st.value.value, int) else "double"
                        out.append(f"{indent}{ctype} {tgt.id} = {rhs};")
                    else:
                        out.append(f"{indent}{tgt.id} = {rhs};")
                    continue
                seg = ast.unparse(st) if hasattr(ast, "unparse") else "<assign>"
                warnings.append(f"Manual review needed: {seg}")
                out.append(f"{indent}/* [PY-REVIEW] {seg} */")
            elif isinstance(st, ast.AugAssign):
                op_map = {
                    ast.Add: "+=",
                    ast.Sub: "-=",
                    ast.Mult: "*=",
                    ast.Div: "/=",
                    ast.BitAnd: "&=",
                    ast.BitOr: "|=",
                }
                sym = op_map.get(type(st.op), "+=")
                lhs = _conv_expr(st.target)
                rhs = _conv_expr(st.value)
                out.append(f"{indent}{lhs} {sym} {rhs};")
            elif isinstance(st, ast.If):
                cond = _conv_expr(st.test)
                out.append(f"{indent}if ({cond}) {{")
                out.extend(_conv_stmts(st.body, indent + "    "))
                cur_else = st.orelse
                while len(cur_else) == 1 and isinstance(cur_else[0], ast.If):
                    elif_node = cur_else[0]
                    ec = _conv_expr(elif_node.test)
                    out.append(f"{indent}}} else if ({ec}) {{")
                    out.extend(_conv_stmts(elif_node.body, indent + "    "))
                    cur_else = elif_node.orelse
                if cur_else:
                    out.append(f"{indent}}} else {{")
                    out.extend(_conv_stmts(cur_else, indent + "    "))
                out.append(f"{indent}}}")
            else:
                seg = ast.unparse(st) if hasattr(ast, "unparse") else "<stmt>"
                warnings.append(f"Manual review needed: {seg}")
                out.append(f"{indent}/* [PY-REVIEW] {seg} */")
        return out

    c_lines = _conv_stmts(fn_node.body, indent="")
    if not c_lines:
        c_lines = ["ret = 0;"]
    return "\n".join(c_lines), ref_vars, warnings


# ----------------------------------------------------------------------
# Structured C User Code Blocks (Locals + Outline-First Single/Multi-Block)
# ----------------------------------------------------------------------
_C_LOCALS_HEADER_RE = re.compile(
    r"^\s*/\*\s*---\s*\[Locals\]\s*.*?---\s*\*/\s*$"
)
_C_LOCALS_HEADER_LINE = "/* --- [Locals] User local variables --- */"
_C_BLOCK_HEADER_RE = re.compile(
    r"^\s*/\*\s*---\s*\[Block\s+\d+\]\s*(?P<title>.*?)\s*---\s*\*/\s*$"
)
_C_BLOCK_INTENT_RE = re.compile(
    r"^\s*/\*\s*Intent:\s*(?P<note>.*?)\s*\*/\s*$"
)
_C_BLOCK_TODO_LINE = "/* TODO: implement */"

_C_BUILTIN_LOCALS = {
    "ret", "from_state", "event", "transition_id", "transition", "ctx",
    "NULL", "true", "false", "TRUE", "FALSE",
}
_C_KEYWORDS_SET = {
    "auto", "break", "case", "char", "const", "continue", "default", "do",
    "double", "else", "enum", "extern", "float", "for", "goto", "if",
    "inline", "int", "long", "register", "restrict", "return", "short",
    "signed", "sizeof", "static", "struct", "switch", "typedef", "union",
    "unsigned", "void", "volatile", "while", "bool",
    "uint8_t", "uint16_t", "uint32_t", "uint64_t",
    "int8_t", "int16_t", "int32_t", "int64_t", "size_t",
}
_C_LOCAL_DECL_LINE_RE = re.compile(
    r"^(?P<indent>[ \t]*)"
    r"(?P<type>(?:(?:const|volatile|static|unsigned|signed)\s+)*"
    r"(?:uint8_t|uint16_t|uint32_t|uint64_t|int8_t|int16_t|int32_t|int64_t|"
    r"size_t|bool|float|double|int|long|short|char))\s+"
    r"(?P<ptr>\*?\s*(?:const\s+)?)"
    r"(?P<name>[A-Za-z_][A-Za-z0-9_]*)"
    r"(?P<arr>\[[^\]]*\])?"
    r"(?:\s*=\s*(?P<init>[^;]+))?\s*;\s*(?P<comment>/\*.*\*/|//.*)?$"
)
_C_ASSIGN_TARGET_RE = re.compile(
    r"^\s*(?P<name>[A-Za-z_][A-Za-z0-9_]*)\s*(?:\+|-|\*|/|&|\|)?=\s*(?P<rhs>[^=][^;]*);"
)

BLOCK_OUTLINE_PRESETS: Dict[str, List[Tuple[str, str]]] = {
    "Single Block (Main)": [
        ("Main", ""),
    ],
    "Guard -> Logic -> Output (3 blocks)": [
        ("Safety / Guard check", "Validate inputs and safety interlocks; set ret = -1 on fault"),
        ("Core logic / calculation", "Compute target control values when ret == 0"),
        ("Apply outputs & status", "Write actuator outputs and finalize ret = 0"),
    ],
    "Read -> Process -> Write (3 blocks)": [
        ("Read inputs / sensors", "Read sensor or state values into local variables"),
        ("Process / update state", "Run control or condition logic"),
        ("Write outputs", "Update SystemVariables and set ret"),
    ],
}


def _sanitize_c_comment_text(text: str) -> str:
    return (text or "").replace("/*", "/ *").replace("*/", "* /").replace("\r", " ").replace("\n", " ").strip()


@dataclass
class CodeBlock:
    """One logical step inside a C Role Function's STABLE_USER_CODE body."""
    title: str = "Main"
    note: str = ""
    code: str = ""

    @property
    def is_filled(self) -> bool:
        """Return True if this block contains real C statements beyond comments/TODO."""
        cleaned = re.sub(r"/\*.*?\*/", "", self.code or "", flags=re.DOTALL)
        cleaned = re.sub(r"//[^\n]*", "", cleaned)
        return bool(cleaned.strip())


def parse_c_user_structure(c_body: str) -> Tuple[str, List[CodeBlock]]:
    """Parse C STABLE_USER_CODE body into (locals_code, blocks).

    Extracts an optional leading `/* --- [Locals] ... --- */` section before
    block headers (or before main code) so user-defined local declarations stay
    editable at the top of the function.
    """
    norm = textwrap.dedent((c_body or "").replace("\r\n", "\n")).strip("\n")
    if not norm.strip():
        return "", [CodeBlock(title="Main", note="", code="")]

    lines = norm.split("\n")
    locals_idx = -1
    marker_indices: List[Tuple[int, str]] = []
    for idx, ln in enumerate(lines):
        if locals_idx < 0 and _C_LOCALS_HEADER_RE.match(ln):
            locals_idx = idx
            continue
        m = _C_BLOCK_HEADER_RE.match(ln)
        if m:
            marker_indices.append((idx, m.group("title").strip()))

    locals_code = ""
    rest_lines = lines
    if locals_idx >= 0:
        if marker_indices:
            locals_end = marker_indices[0][0]
            locals_code = "\n".join(lines[locals_idx + 1 : locals_end]).strip("\n")
            # Shift marker indices relative to rest_lines starting at locals_end
            rest_lines = lines[locals_end:]
            marker_indices = [(idx - locals_end, title) for idx, title in marker_indices]
        else:
            # Split locals from single-block body at first blank line after declarations,
            # or at first non-declaration statement
            decl_lines: List[str] = []
            body_start = len(lines)
            for k in range(locals_idx + 1, len(lines)):
                s = lines[k].strip()
                if not s:
                    if decl_lines:
                        body_start = k + 1
                        break
                    continue
                if _C_LOCAL_DECL_LINE_RE.match(lines[k]) or s.startswith("/*") or s.startswith("//"):
                    decl_lines.append(lines[k])
                else:
                    body_start = k
                    break
            locals_code = "\n".join(decl_lines).strip("\n")
            rest_lines = lines[body_start:]

    if not marker_indices:
        rem = "\n".join(rest_lines).strip("\n")
        return locals_code, [CodeBlock(title="Main", note="", code=rem)]

    blocks: List[CodeBlock] = []
    first_idx = marker_indices[0][0]
    leading = "\n".join(rest_lines[:first_idx]).strip("\n")
    if leading.strip():
        blocks.append(CodeBlock(title="Preamble", note="", code=leading))

    for pos, (start_idx, title) in enumerate(marker_indices):
        end_idx = marker_indices[pos + 1][0] if pos + 1 < len(marker_indices) else len(rest_lines)
        body_lines = list(rest_lines[start_idx + 1 : end_idx])
        note = ""
        if body_lines:
            mi = _C_BLOCK_INTENT_RE.match(body_lines[0])
            if mi:
                note = mi.group("note").strip()
                body_lines = body_lines[1:]
        code_txt = "\n".join(body_lines).strip("\n")
        if code_txt.strip() == _C_BLOCK_TODO_LINE:
            code_txt = ""
        blocks.append(CodeBlock(title=title or f"Block {pos + 1}", note=note, code=code_txt))

    return locals_code, (blocks or [CodeBlock(title="Main", note="", code="")])


def parse_c_code_blocks(c_body: str) -> List[CodeBlock]:
    """Parse C user-code body into 1 or more CodeBlock entries."""
    _locals, blocks = parse_c_user_structure(c_body)
    return blocks


def compose_c_code_blocks(blocks: Sequence[CodeBlock]) -> str:
    """Stitch CodeBlock entries back into a single C STABLE_USER_CODE body."""
    if not blocks:
        return ""
    if (
        len(blocks) == 1
        and (blocks[0].title.strip() in ("", "Main"))
        and not blocks[0].note.strip()
    ):
        return (blocks[0].code or "").replace("\r\n", "\n").strip("\n")

    parts: List[str] = []
    for idx, blk in enumerate(blocks, start=1):
        safe_title = _sanitize_c_comment_text(blk.title) or f"Block {idx}"
        sec: List[str] = [f"/* --- [Block {idx}] {safe_title} --- */"]
        safe_note = _sanitize_c_comment_text(blk.note)
        if safe_note:
            sec.append(f"/* Intent: {safe_note} */")
        code_clean = (blk.code or "").replace("\r\n", "\n").strip("\n")
        if code_clean.strip():
            sec.append(code_clean)
        else:
            sec.append(_C_BLOCK_TODO_LINE)
        parts.append("\n".join(sec))
    return "\n\n".join(parts)


def compose_c_user_structure(locals_code: str, blocks: Sequence[CodeBlock]) -> str:
    """Compose optional top [Locals] declarations + processing blocks into C user code."""
    clean_locals = textwrap.dedent((locals_code or "").replace("\r\n", "\n")).strip("\n")
    body_text = compose_c_code_blocks(blocks)
    if not clean_locals.strip():
        return body_text
    locals_section = f"{_C_LOCALS_HEADER_LINE}\n{clean_locals}"
    if not body_text.strip():
        return locals_section
    return f"{locals_section}\n\n{body_text}"


def _default_c_zero_for_type(c_type: str) -> str:
    t = c_type.strip().lower()
    if "float" in t:
        return "0.0f"
    if "double" in t:
        return "0.0"
    if "bool" in t:
        return "false"
    if t.startswith("uint") or "unsigned" in t:
        return "0U"
    return "0"


def collect_and_hoist_c_locals(
    locals_code: str,
    blocks: Sequence[CodeBlock],
    sys_vars: Sequence[SystemVarMeta] = (),
    event_names: Sequence[str] = (),
    literal_names: Sequence[str] = (),
    layer: str = "",
) -> Tuple[str, List[CodeBlock], List[str]]:
    """Inspect blocks for additional local variables and place declarations into top [Locals].

    1. Hoists top-level inline local declarations inside blocks (e.g. `uint16_t err = *x;`)
       into the top editable [Locals] section (`uint16_t err = 0U;`) and leaves `err = *x;`
       in place (C89/MISRA top-of-function declaration hygiene).
    2. Detects undeclared bare local variable assignments (`duty_cmd = 50;`) that are not
       SystemVariables / built-ins / events / literals and adds default declarations to [Locals].

    Returns (updated_locals_code, updated_blocks, newly_added_names).
    """
    existing_locals = textwrap.dedent((locals_code or "").replace("\r\n", "\n")).strip("\n")
    local_lines: List[str] = existing_locals.split("\n") if existing_locals.strip() else []

    declared: set[str] = set()
    for ln in local_lines:
        dm = _C_LOCAL_DECL_LINE_RE.match(ln)
        if dm:
            declared.add(dm.group("name"))

    known_external: set[str] = set(_C_BUILTIN_LOCALS) | set(_C_KEYWORDS_SET)
    known_external.update(v.name for v in sys_vars)
    known_external.update(literal_names)
    for ev in event_names:
        known_external.add(ev)
        known_external.add(c_event_enum_name(layer, ev))

    added_names: List[str] = []
    updated_blocks: List[CodeBlock] = []

    for blk in blocks:
        lines = (blk.code or "").replace("\r\n", "\n").split("\n") if blk.code else []
        new_lines: List[str] = []
        brace_depth = 0
        for ln in lines:
            dm = _C_LOCAL_DECL_LINE_RE.match(ln) if brace_depth == 0 else None
            if dm and dm.group("name") not in known_external:
                vtype = " ".join(dm.group("type").split())
                vptr = (dm.group("ptr") or "").strip()
                vname = dm.group("name")
                varr = dm.group("arr") or ""
                vinit = (dm.group("init") or "").strip()
                vindent = dm.group("indent") or ""

                vtype_tokens = vtype.split()
                is_static = "static" in vtype_tokens
                is_const = "const" in vtype_tokens
                is_const_literal = bool(
                    vinit
                    and re.match(
                        r"^(?:[-+]?(?:0[xX][0-9A-Fa-f]+|\d+(?:\.\d+)?)[uUlLfF]*|'[^']*'|true|false|[A-Z][A-Z0-9_]*)$",
                        vinit,
                    )
                )

                if vname not in declared:
                    declared.add(vname)
                    added_names.append(vname)
                    if is_static and vinit:
                        decl_str = f"{vtype} {vptr}{vname}{varr} = {vinit};" if vptr else f"{vtype} {vname}{varr} = {vinit};"
                    elif is_const and is_const_literal and not vptr and not varr:
                        decl_str = f"{vtype} {vname} = {vinit};"
                    else:
                        hoist_type = " ".join(t for t in vtype_tokens if t != "const") if is_const else vtype
                        if vptr:
                            decl_str = f"{hoist_type} {vptr} {vname} = NULL;"
                        elif varr:
                            decl_str = f"{hoist_type} {vname}{varr} = {{0}};"
                        else:
                            decl_str = f"{hoist_type} {vname} = {_default_c_zero_for_type(hoist_type)};"
                    local_lines.append(decl_str)

                # Keep runtime assignment in block unless hoisted whole (static / compile-time const / array)
                if vinit and not varr and not is_static and not (is_const and is_const_literal):
                    new_lines.append(f"{vindent}{vname} = {vinit};")
                continue

            # Check for undeclared bare local assignment (even inside if/else blocks)
            stripped_no_comment = re.sub(r"/\*.*?\*/", "", ln)
            stripped_no_comment = re.sub(r"//.*", "", stripped_no_comment)
            am = _C_ASSIGN_TARGET_RE.match(stripped_no_comment)
            if am:
                vname = am.group("name")
                rhs = am.group("rhs").strip()
                if vname not in known_external and vname not in declared:
                    declared.add(vname)
                    added_names.append(vname)
                    inferred = "float" if re.search(r"\b\d+\.\d+", rhs) else "int32_t"
                    local_lines.append(
                        f"{inferred} {vname} = {_default_c_zero_for_type(inferred)};  /* auto-declared */"
                    )

            new_lines.append(ln)
            brace_depth += stripped_no_comment.count("{") - stripped_no_comment.count("}")
            if brace_depth < 0:
                brace_depth = 0

        updated_blocks.append(
            CodeBlock(title=blk.title, note=blk.note, code="\n".join(new_lines).strip("\n"))
        )

    new_locals_text = "\n".join(local_lines).strip("\n")
    return new_locals_text, updated_blocks, added_names


def detect_referenced_c_symbols(
    c_body: str,
    sys_vars: Sequence[SystemVarMeta],
    event_names: Sequence[str] = (),
    literal_names: Sequence[str] = (),
    layer: str = "",
) -> Tuple[List[str], List[str], List[str]]:
    """Auto-detect SystemVariables, Events, and Literals referenced in C user code.

    Ignores comments and `(void)var;` suppression lines so only actively used
    symbols are reported.
    """
    cleaned = strip_c_void_suppressions(c_body or "")
    cleaned = re.sub(r"/\*.*?\*/", " ", cleaned, flags=re.DOTALL)
    cleaned = re.sub(r"//[^\n]*", " ", cleaned)

    used_vars: List[str] = []
    for vm in sys_vars:
        if re.search(rf"\b{re.escape(vm.name)}\b", cleaned):
            used_vars.append(vm.name)

    used_events: List[str] = []
    for ev in event_names:
        enum_nm = c_event_enum_name(layer, ev)
        if re.search(rf"\b(?:{re.escape(enum_nm)}|{re.escape(ev)})\b", cleaned):
            used_events.append(ev)

    used_literals: List[str] = []
    for lit in literal_names:
        if re.search(rf"\b{re.escape(lit)}\b", cleaned):
            used_literals.append(lit)

    return used_vars, used_events, used_literals


def build_full_c_function_with_active_span(
    rec: RoleFunctionRecord,
    sys_vars: Sequence[SystemVarMeta],
    blocks: Sequence[CodeBlock],
    active_idx: int = 0,
    locals_code: str = "",
    highlight_locals: bool = False,
    only_vars: Optional[Iterable[str]] = None,
    selected_events: Optional[Sequence[str]] = None,
    selected_literals: Optional[Sequence[Tuple[str, str]]] = None,
) -> Tuple[str, int, int]:
    """Assemble full C function text and return (full_text, active_start_line, active_end_line).

    Line indices are 0-based inclusive line numbers in full_text corresponding to
    the active block (or [Locals] section), used for live highlighting.
    """
    if rec.c_prologue and only_vars is None:
        prologue = rec.c_prologue
    else:
        prologue = synthesize_c_function_prologue(
            rec,
            sys_vars,
            only_vars=only_vars,
            selected_events=selected_events,
            selected_literals=selected_literals,
        )

    epilogue = rec.c_epilogue or "    return ret;\n}"
    lines: List[str] = prologue.split("\n")
    lines.append("")
    lines.append(f"    /* [[STABLE_USER_CODE_START:{rec.c_marker_name}]] */")

    start_ln = len(lines)
    end_ln = start_ln

    clean_locals = textwrap.dedent((locals_code or "").replace("\r\n", "\n")).strip("\n")
    if clean_locals.strip():
        loc_start = len(lines)
        lines.append(f"    {_C_LOCALS_HEADER_LINE}")
        for ln in clean_locals.split("\n"):
            lines.append(f"    {ln}" if ln.strip() else "")
        loc_end = len(lines) - 1
        lines.append("")
        if highlight_locals:
            start_ln, end_ln = loc_start, loc_end
    elif highlight_locals:
        loc_start = len(lines)
        lines.append(f"    {_C_LOCALS_HEADER_LINE}")
        lines.append("    /* (additional local declarations placed here; edit or click Sync Locals) */")
        loc_end = len(lines) - 1
        lines.append("")
        start_ln, end_ln = loc_start, loc_end

    if not blocks:
        if not highlight_locals:
            start_ln = len(lines)
        lines.append("    /* Write user implementation code here */")
        if not highlight_locals:
            end_ln = len(lines) - 1
    elif (
        len(blocks) == 1
        and (blocks[0].title.strip() in ("", "Main"))
        and not blocks[0].note.strip()
    ):
        if not highlight_locals:
            start_ln = len(lines)
        code_clean = (blocks[0].code or "").replace("\r\n", "\n").strip("\n")
        if code_clean.strip():
            for ln in code_clean.split("\n"):
                lines.append(f"    {ln}" if ln.strip() else "")
        else:
            lines.append("    /* Write user implementation code here */")
        if not highlight_locals:
            end_ln = len(lines) - 1
    else:
        safe_active = max(0, min(active_idx, len(blocks) - 1))
        for idx, blk in enumerate(blocks):
            if idx > 0:
                lines.append("")
            blk_start = len(lines)
            safe_title = _sanitize_c_comment_text(blk.title) or f"Block {idx + 1}"
            lines.append(f"    /* --- [Block {idx + 1}] {safe_title} --- */")
            safe_note = _sanitize_c_comment_text(blk.note)
            if safe_note:
                lines.append(f"    /* Intent: {safe_note} */")
            code_clean = (blk.code or "").replace("\r\n", "\n").strip("\n")
            if code_clean.strip():
                for ln in code_clean.split("\n"):
                    lines.append(f"    {ln}" if ln.strip() else "")
            else:
                lines.append(f"    {_C_BLOCK_TODO_LINE}")
            blk_end = len(lines) - 1
            if not highlight_locals and idx == safe_active:
                start_ln = blk_start
                end_ln = blk_end

    lines.append(f"    /* [[STABLE_USER_CODE_END:{rec.c_marker_name}]] */")
    lines.append("")
    lines.extend(epilogue.split("\n"))

    return "\n".join(lines) + "\n", start_ln, end_ln


# ----------------------------------------------------------------------
# C Build / Compiler Syntax Verification (gcc / clang -fsyntax-only + static)
# ----------------------------------------------------------------------
_STANDARD_C_TYPES = {
    "void", "bool", "_Bool", "char", "short", "int", "long", "float", "double",
    "signed", "unsigned", "const", "volatile", "static", "struct", "enum", "union",
    "int8_t", "int16_t", "int32_t", "int64_t",
    "uint8_t", "uint16_t", "uint32_t", "uint64_t",
    "size_t", "ssize_t", "ptrdiff_t", "intptr_t", "uintptr_t",
}
_C_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


@dataclass
class CBuildDiagnostic:
    """Structured diagnostic mapped back to a specific Block / [Locals] and line."""
    line: int = 0             # 1-based line inside composed STABLE_USER_CODE body
    col: int = 0              # 1-based column (0 if unknown)
    severity: str = "error"   # "error" or "warning"
    message: str = ""
    raw: str = ""
    section_row: int = -1     # 0 = [Locals], 1..N = Block k, -1 = unknown
    section_name: str = ""    # e.g. "[Locals]" or "Block 2: OutPut"
    section_line: int = 0     # 1-based line inside that block's editor
    source_line: str = ""

    def format_pretty(self) -> str:
        loc = f"[{self.section_name}] " if self.section_name else ""
        if self.section_line > 0:
            pos = f"line {self.section_line}" + (f", col {self.col}" if self.col > 0 else "")
        elif self.line > 0:
            pos = f"line {self.line}" + (f", col {self.col}" if self.col > 0 else "")
        else:
            pos = ""
        header = f"{loc}{pos}: {self.message}".strip(": ")
        if self.source_line.strip():
            caret = ""
            if self.col > 0:
                lead = len(self.source_line) - len(self.source_line.lstrip(" "))
                adj_col = max(1, self.col - lead)
                caret = "\n    " + (" " * (adj_col - 1)) + "^"
            return f"{header}\n  > {self.source_line.strip()}{caret}"
        return header


@dataclass
class CBuildCheckResult:
    """Result of C build/syntax check for a Role Function body."""
    ok: bool
    compiler: str = "static"
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    diagnostics: List[CBuildDiagnostic] = field(default_factory=list)

    def error_diagnostics(self) -> List[CBuildDiagnostic]:
        return [d for d in self.diagnostics if d.severity == "error"]

    def summary(self) -> str:
        if self.ok:
            if self.warnings:
                return f"[C OK ({self.compiler}) with {len(self.warnings)} warning(s)] {self.warnings[0]}"
            return f"[C OK ({self.compiler})] Build syntax check passed."
        err_diags = self.error_diagnostics()
        if err_diags:
            d = err_diags[0]
            loc = f"[{d.section_name}] line {d.section_line}" if d.section_name and d.section_line > 0 else f"line {d.line}"
            return f"[C ERROR ({self.compiler})] {loc}: {d.message}"
        first = self.errors[0] if self.errors else "Syntax error."
        return f"[C ERROR ({self.compiler})] {first}"


def map_c_user_line_to_section(user_body: str, user_line_1based: int) -> Tuple[int, str, int, str]:
    """Map a 1-based line inside composed STABLE_USER_CODE to (row, section_name, section_line_1based, text).

    row: 0 = [Locals], 1..N = Block 1..N.
    """
    lines = textwrap.dedent((user_body or "").replace("\r\n", "\n")).strip("\n").split("\n")
    if not lines:
        return 1, "Block 1: Main", 1, ""

    # Clamp out-of-range lines (e.g. gcc reporting error on trailing `return ret;`) to last non-empty line
    target = user_line_1based
    if target < 1:
        target = 1
    if target > len(lines):
        target = len(lines)
        while target > 1 and not lines[target - 1].strip():
            target -= 1

    has_block_headers = any(_C_BLOCK_HEADER_RE.match(ln) for ln in lines)
    cur_row = 1
    cur_name = "Block 1: Main"
    cur_start = 1
    block_num = 0
    saw_locals_decl = False
    skip_intent_line = -1

    for idx, ln in enumerate(lines, start=1):
        if idx == skip_intent_line:
            if _C_BLOCK_INTENT_RE.match(ln):
                cur_start = idx + 1
            if idx == target:
                return cur_row, cur_name, 1, ln
            continue

        if _C_LOCALS_HEADER_RE.match(ln):
            cur_row = 0
            cur_name = "[Locals]"
            cur_start = idx + 1
            saw_locals_decl = False
            if idx == target:
                return cur_row, cur_name, 1, ln
            continue

        bm = _C_BLOCK_HEADER_RE.match(ln)
        if bm:
            block_num += 1
            title = bm.group("title").strip() or f"Block {block_num}"
            cur_row = block_num
            cur_name = f"Block {block_num}: {title}"
            cur_start = idx + 1
            skip_intent_line = idx + 1
            if idx == target:
                return cur_row, cur_name, 1, ln
            continue

        if cur_row == 0 and not has_block_headers:
            s = ln.strip()
            if not s:
                if saw_locals_decl:
                    cur_row = 1
                    cur_name = "Block 1: Main"
                    cur_start = idx + 1
            elif _C_LOCAL_DECL_LINE_RE.match(ln) or s.startswith("/*") or s.startswith("//"):
                saw_locals_decl = True
            else:
                cur_row = 1
                cur_name = "Block 1: Main"
                cur_start = idx

        if idx == target:
            return cur_row, cur_name, max(1, idx - cur_start + 1), ln

    return cur_row, cur_name, max(1, target - cur_start + 1), lines[target - 1]


def map_c_user_line_to_full_preview_line(
    full_text: str,
    marker_name: str,
    user_line_1based: int,
) -> int:
    """Return 0-based line number in Full C Function Preview for a 1-based user_code line (-1 if not found)."""
    if user_line_1based < 1:
        return -1
    lines = (full_text or "").replace("\r\n", "\n").split("\n")
    start_marker_idx = -1
    end_marker_idx = len(lines)
    for i, ln in enumerate(lines):
        ms = C_MARKER_START_RE.match(ln)
        if ms and ms.group("marker") == marker_name:
            start_marker_idx = i
            continue
        if start_marker_idx >= 0:
            me = C_MARKER_END_RE.match(ln)
            if me and me.group("marker") == marker_name:
                end_marker_idx = i
                break
    if start_marker_idx < 0:
        return -1
    target = start_marker_idx + user_line_1based
    if target >= end_marker_idx:
        target = max(start_marker_idx + 1, end_marker_idx - 1)
    return target


def _make_diagnostic(
    user_body: str,
    raw: str,
    severity: str,
    message: str,
    line: int = 0,
    col: int = 0,
) -> CBuildDiagnostic:
    row = -1
    sec_name = ""
    sec_line = 0
    src_line = ""
    if line > 0:
        row, sec_name, sec_line, src_line = map_c_user_line_to_section(user_body, line)
    return CBuildDiagnostic(
        line=line,
        col=col,
        severity=severity,
        message=message.strip(),
        raw=raw.strip(),
        section_row=row,
        section_name=sec_name,
        section_line=sec_line,
        source_line=src_line,
    )


_GCC_DIAG_RE = re.compile(
    r"^(?P<file>[^:\n]+?):(?P<line>\d+)(?::(?P<col>\d+))?:\s*(?P<sev>fatal\s+error|error|warning):\s*(?P<msg>.+)$"
)
_STATIC_LINE_RE = re.compile(r"line\s+(?P<line>\d+)")


def find_c_compiler() -> Optional[str]:
    """Return path to an available C compiler (gcc / clang / cc) on PATH, or None."""
    for cand in ("gcc", "clang", "cc"):
        found = shutil.which(cand)
        if found:
            return found
    return None


def _static_extra_c_checks(code: str) -> Tuple[List[str], List[str]]:
    """Extra static C checks (duplicate local declarations + obvious missing semicolons)."""
    errors: List[str] = []
    warnings: List[str] = []
    src = (code or "").replace("\r\n", "\n")
    # Strip block comments while preserving line count
    no_ml = re.sub(
        r"/\*.*?\*/",
        lambda m: "\n" * m.group(0).count("\n"),
        src,
        flags=re.DOTALL,
    )
    lines = no_ml.split("\n")
    seen_locals: Dict[str, int] = {}
    brace_depth = 0
    for idx, raw_ln in enumerate(lines, start=1):
        ln = re.sub(r"//.*", "", raw_ln).strip()
        if not ln or ln.startswith("#"):
            continue
        if brace_depth == 0:
            dm = _C_LOCAL_DECL_LINE_RE.match(raw_ln)
            if dm:
                nm = dm.group("name")
                if nm in seen_locals:
                    errors.append(
                        f"user_code.c:{idx}: duplicate local declaration '{nm}' (previously declared at line {seen_locals[nm]})."
                    )
                else:
                    seen_locals[nm] = idx

        # Heuristic missing-semicolon check for standalone assignment/return lines
        # (including accidental trailing ':' instead of ';' on an assignment/return)
        if (
            (not ln.endswith((";", "{", "}", ",", "\\", ")")) or (ln.endswith(":") and "=" in ln))
            and not re.match(r"^(?:if|else|for|while|switch|do|case|default)\b", ln)
            and re.match(r"^(?:return\b|\*?[A-Za-z_][A-Za-z0-9_]*\s*(?:\+|-|\*|/|&|\|)?=)", ln)
        ):
            hint = "unexpected ':' (did you mean ';'?)" if ln.endswith(":") else "possible missing ';' at end of statement"
            errors.append(f"user_code.c:{idx}:{len(raw_ln.rstrip())}: error: {hint}")

        brace_depth += ln.count("{") - ln.count("}")
        if brace_depth < 0:
            brace_depth = 0
    return errors, warnings


def _clean_ident(text: str, fallback: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_]+", "_", (text or "").strip()).strip("_")
    if not cleaned or cleaned[0].isdigit():
        return fallback
    return cleaned


def _c_state_enum_name(layer: str, state_name: str) -> str:
    clean_l = _clean_ident(layer, "Layer")
    s1 = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", state_name or "")
    s2 = re.sub(r"[^A-Za-z0-9]+", "_", s1).strip("_").upper() or "STATE"
    return f"STATE_{clean_l}_{s2}"


def _build_synthetic_c_check_unit(
    rec: RoleFunctionRecord,
    user_body: str,
    sys_vars: Sequence[SystemVarMeta],
    state_names: Sequence[str] = (),
    event_names: Sequence[str] = (),
    literal_pairs: Sequence[Tuple[str, str]] = (),
) -> str:
    """Build a self-contained C99 translation unit to syntax-check user C code with gcc/clang."""
    layer = _clean_ident(rec.effective_layer, "Layer")
    lines: List[str] = [
        "#include <stdint.h>",
        "#include <stdbool.h>",
        "#include <stddef.h>",
        "",
    ]

    # Define project literals as macros
    for lit_nm, lit_val in literal_pairs:
        nm = (lit_nm or "").strip()
        val = (lit_val or "").strip()
        if nm and _C_IDENT_RE.match(nm):
            rhs = val if val else "0"
            lines.append(f"#ifndef {nm}")
            lines.append(f"#define {nm} ({rhs})")
            lines.append("#endif")
    if literal_pairs:
        lines.append("")

    # Forward typedef unknown custom variable base types so synthetic TU always compiles
    custom_types: List[str] = []
    for v in sys_vars:
        raw_t = (v.var_type or "int").strip()
        base_no_arr = re.sub(r"\[[^\]]*\]", "", raw_t).replace("*", " ").strip()
        for tok in base_no_arr.split():
            if tok not in _STANDARD_C_TYPES and _C_IDENT_RE.match(tok) and tok not in custom_types:
                custom_types.append(tok)
    for ct in custom_types:
        lines.append(f"typedef int {ct};")
    if custom_types:
        lines.append("")

    # State enum (both UPPER_SNAKE and raw name aliases)
    state_enum_entries: List[str] = []
    seen_st: set[str] = set()
    for st in state_names:
        for cand in (_c_state_enum_name(layer, st), f"STATE_{layer}_{_clean_ident(st, 'S')}"):
            if cand not in seen_st:
                seen_st.add(cand)
                state_enum_entries.append(cand)
    lines.append("typedef enum {")
    for idx, entry in enumerate(state_enum_entries):
        lines.append(f"    {entry} = {idx},")
    lines.append(f"    STATE_{layer}_MAX")
    lines.append(f"}} STATE_{layer}_t;")
    lines.append("")

    # Event enum (both UPPER_SNAKE and raw name aliases)
    event_enum_entries: List[str] = []
    seen_ev: set[str] = set()
    for ev in event_names:
        for cand in (c_event_enum_name(layer, ev), f"EVENT_{layer}_{_clean_ident(ev, 'E')}"):
            if cand not in seen_ev:
                seen_ev.add(cand)
                event_enum_entries.append(cand)
    lines.append("typedef enum {")
    lines.append(f"    EVENT_{layer}_NONE = 0,")
    for idx, entry in enumerate(event_enum_entries, start=1):
        lines.append(f"    {entry} = {idx},")
    lines.append(f"    EVENT_{layer}_MAX")
    lines.append(f"}} EVENT_{layer}_t;")
    lines.append("")

    # TransitionContext & SystemContext structs
    lines.extend([
        "typedef struct {",
        f"    STATE_{layer}_t from_state;",
        f"    EVENT_{layer}_t event;",
        "    uint16_t transition_id;",
        f"}} TransitionContext_{layer}_t;",
        "",
        "typedef struct {",
    ])
    for v in sys_vars:
        if not _C_IDENT_RE.match(v.name):
            continue
        raw_t = (v.var_type or "int").strip()
        arr_m = re.match(r"^(?P<base>.+?)\s*(?P<arr>\[[^\]]*\])$", raw_t)
        if arr_m:
            lines.append(f"    {arr_m.group('base').strip()} {v.name}{arr_m.group('arr')};")
        elif v.array_size > 0:
            lines.append(f"    {raw_t} {v.name}[{v.array_size}];")
        else:
            lines.append(f"    {raw_t} {v.name};")
    lines.extend([
        "    int _statable_dummy;",
        "} SystemData_t;",
        "",
        "typedef struct {",
        "    SystemData_t data;",
        "} SystemContext_t;",
        "",
        "static inline uint16_t Transition_GetId(const void *t, uint16_t fallback) {",
        f"    return (t != NULL) ? ((const TransitionContext_{layer}_t *)t)->transition_id : fallback;",
        "}",
        "",
        f"int {rec.c_func_name}(",
        f"    const TransitionContext_{layer}_t *transition,",
        "    SystemContext_t *ctx",
        ")",
        "{",
        f"    STATE_{layer}_t from_state = STATE_{layer}_MAX;",
        f"    EVENT_{layer}_t event = EVENT_{layer}_NONE;",
        "    if (transition != NULL) {",
        "        from_state = transition->from_state;",
        "        event = transition->event;",
        "    }",
        "    const uint16_t transition_id = Transition_GetId(transition, 0U);",
        "    (void)from_state;",
        "    (void)event;",
        "    (void)transition_id;",
    ])

    for v in sys_vars:
        if not _C_IDENT_RE.match(v.name):
            continue
        raw_t = (v.var_type or "int").strip()
        arr_m = re.match(r"^(?P<base>.+?)\s*(?P<arr>\[[^\]]*\])$", raw_t)
        if arr_m:
            lines.append(f"    {arr_m.group('base').strip()} *const {v.name} = ctx->data.{v.name};")
        elif v.array_size > 0:
            lines.append(f"    {raw_t} *const {v.name} = ctx->data.{v.name};")
        else:
            lines.append(f"    {raw_t} *const {v.name} = &ctx->data.{v.name};")
        lines.append(f"    (void){v.name};")

    lines.append("    int ret = 0;")
    lines.append('#line 1 "user_code.c"')
    clean_body = textwrap.dedent((user_body or "").replace("\r\n", "\n")).strip("\n")
    if clean_body.strip():
        lines.extend(clean_body.split("\n"))
    lines.extend([
        "    return ret;",
        "}",
        "",
    ])
    return "\n".join(lines)


def check_c_build_syntax(
    rec: RoleFunctionRecord,
    user_body: str,
    sys_vars: Sequence[SystemVarMeta],
    *,
    state_names: Sequence[str] = (),
    event_names: Sequence[str] = (),
    literal_pairs: Sequence[Tuple[str, str]] = (),
    allow_empty: bool = False,
    compiler_override: Optional[str] = None,
) -> CBuildCheckResult:
    """Verify that Role Function C user code passes syntax/build checks.

    Runs balanced-delimiter & static C checks first, then (when gcc/clang is
    installed) runs `<compiler> -std=c99 -fsyntax-only -Wall` against a
    self-contained C99 translation unit with exact `#line 1 "user_code.c"`
    error reporting.
    """
    src = textwrap.dedent((user_body or "").replace("\r\n", "\n")).strip("\n")
    if not src.strip():
        if allow_empty:
            return CBuildCheckResult(ok=True, compiler="static", errors=[], warnings=[], diagnostics=[])
        diag = _make_diagnostic(src, "C code body is empty.", "error", "C code body is empty.", line=0)
        return CBuildCheckResult(ok=False, compiler="static", errors=["C code body is empty."], warnings=[], diagnostics=[diag])

    def _parse_diag_lines(raw_lines: Sequence[str], default_sev: str) -> List[CBuildDiagnostic]:
        out: List[CBuildDiagnostic] = []
        for raw_ln in raw_lines:
            gm = _GCC_DIAG_RE.match(raw_ln.strip())
            if gm:
                sev_raw = gm.group("sev")
                sev = "error" if "error" in sev_raw else "warning"
                ln_no = int(gm.group("line"))
                col_no = int(gm.group("col")) if gm.group("col") else 0
                out.append(_make_diagnostic(src, raw_ln, sev, gm.group("msg"), line=ln_no, col=col_no))
            else:
                sm = _STATIC_LINE_RE.search(raw_ln)
                ln_no = int(sm.group("line")) if sm else 0
                out.append(_make_diagnostic(src, raw_ln, default_sev, raw_ln, line=ln_no, col=0))
        return out

    # Layer 1: Fast static syntax check
    ok_static, err_static, warn_static = validate_c_snippet(src)
    if not ok_static:
        diags = _parse_diag_lines([err_static], "error")
        return CBuildCheckResult(
            ok=False,
            compiler="static",
            errors=[d.format_pretty() for d in diags],
            warnings=warn_static,
            diagnostics=diags,
        )

    extra_errs, extra_warns = _static_extra_c_checks(src)
    all_warns: List[str] = list(warn_static) + extra_warns

    compiler = compiler_override if compiler_override is not None else find_c_compiler()
    if not compiler:
        if extra_errs:
            diags = _parse_diag_lines(extra_errs, "error")
            return CBuildCheckResult(
                ok=False,
                compiler="static",
                errors=[d.format_pretty() for d in diags],
                warnings=all_warns,
                diagnostics=diags,
            )
        return CBuildCheckResult(ok=True, compiler="static", errors=[], warnings=all_warns, diagnostics=[])

    # Layer 2: Real C compiler (-std=c99 -fsyntax-only)
    comp_name = Path(compiler).stem.lower()
    tu_src = _build_synthetic_c_check_unit(
        rec=rec,
        user_body=src,
        sys_vars=sys_vars,
        state_names=state_names,
        event_names=event_names,
        literal_pairs=literal_pairs,
    )
    try:
        with tempfile.TemporaryDirectory(prefix="statable_cc_") as td:
            c_path = Path(td) / "check_role.c"
            c_path.write_text(tu_src, encoding="utf-8")
            cmd = [
                compiler,
                "-std=c99",
                "-fsyntax-only",
                "-Wall",
                "-Wno-error=implicit-function-declaration",
                str(c_path),
            ]
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=10,
                creationflags=creationflags,
            )
    except Exception as exc:
        if extra_errs:
            diags = _parse_diag_lines(extra_errs, "error")
            return CBuildCheckResult(
                ok=False,
                compiler="static",
                errors=[d.format_pretty() for d in diags],
                warnings=all_warns,
                diagnostics=diags,
            )
        all_warns.append(f"Compiler check skipped ({exc}); static syntax check passed.")
        return CBuildCheckResult(ok=True, compiler="static", errors=[], warnings=all_warns, diagnostics=[])

    stderr = (proc.stderr or "").replace("\r\n", "\n")
    comp_errors: List[str] = []
    comp_warnings: List[str] = []
    for raw_ln in stderr.split("\n"):
        ln = raw_ln.strip()
        if not ln:
            continue
        if re.search(r":\s*(?:fatal\s+)?error:", ln):
            comp_errors.append(ln)
        elif re.search(r":\s*warning:", ln):
            comp_warnings.append(ln)

    err_diags = _parse_diag_lines(comp_errors, "error")
    warn_diags = _parse_diag_lines(comp_warnings, "warning")

    if proc.returncode != 0 or comp_errors:
        if not err_diags:
            fallback_msg = stderr.strip() or f"{comp_name} returned exit code {proc.returncode}"
            err_diags = [_make_diagnostic(src, fallback_msg, "error", fallback_msg)]
        return CBuildCheckResult(
            ok=False,
            compiler=f"{comp_name} -fsyntax-only",
            errors=[d.format_pretty() for d in err_diags],
            warnings=all_warns + [d.format_pretty() for d in warn_diags],
            diagnostics=err_diags + warn_diags,
        )

    return CBuildCheckResult(
        ok=True,
        compiler=f"{comp_name} -fsyntax-only",
        errors=[],
        warnings=all_warns + [d.format_pretty() for d in warn_diags],
        diagnostics=warn_diags,
    )
