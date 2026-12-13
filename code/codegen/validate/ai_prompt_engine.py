# codegen/validate/ai_prompt_engine.py
"""
Free-Plan Hybrid AI Prompt & Reply Extraction Engine for StaTable (v3.7.0).

Aligned with PowerSimBuilder v1.16.0 AI Prompt Assistant architecture:
  1. Web AI Free Plan first (zero API keys: ChatGPT / Gemini / Claude / Copilot).
  2. Optional Gemini API Free Tier execution when GEMINI_API_KEY is configured,
     with graceful fallback to Free Plan copy-paste mode on missing key/SDK/quota.
  3. UI-language auto-linking (en / zh / ja) with localized headers and presets
     loaded from codegen/validate/data/ai_prompt_i18n.json (keeping all .py
     source 100% ASCII for CI Job 1 find_all_japanese.py).
  4. Free-Plan context compression (slim=True) with live char/token/tier stats
     (compact / medium / large).
  5. Strict reply extraction and syntax/schema validation for 2-pane preview
     (2a Raw AI Reply -> 2b Clean Verified Code or Validated JSON Changes).
"""
from __future__ import annotations

import json
import os
import re
import sys
import textwrap
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from statable.role_function_code import (
    C_MARKER_END_RE,
    C_MARKER_START_RE,
    PY_MARKER_END_RE,
    PY_MARKER_START_RE,
    RoleFunctionRecord,
    SystemVarMeta,
    extract_system_variables,
    strip_c_void_suppressions,
    validate_c_snippet,
    validate_python_body,
)

from .data.action_definitions import ACTION_DEFINITIONS
from .data.prompt_templates import FEW_SHOT_EXAMPLE_1, OUTPUT_SCHEMA
from .prompt_generator import AIPromptGenerator
from .response_parser import AIResponseParser
from .response_validator import ResponseValidationResult, ResponseValidator

VALID_MODES = (
    "auto",
    "diagnosis",
    "role_c",
    "role_python",
    "design_review",
    "custom",
)
VALID_LANGS = ("en", "zh", "ja")

APPLY_START_TAG = "# === PSB_APPLY_START ==="
APPLY_END_TAG = "# === PSB_APPLY_END ==="
FENCE_ANY_RE = re.compile(
    r"```([A-Za-z0-9_+-]*)[ \t]*\r?\n(.*?)(?:\r?\n```|$)",
    re.DOTALL,
)

_I18N_CACHE: Optional[Dict[str, Any]] = None


# ----------------------------------------------------------------------
# I18n loading & UI language resolution
# ----------------------------------------------------------------------
def _i18n_json_path() -> Path:
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            cand = Path(meipass) / "codegen" / "validate" / "data" / "ai_prompt_i18n.json"
            if cand.is_file():
                return cand
    return Path(__file__).resolve().parent / "data" / "ai_prompt_i18n.json"


def _load_i18n_data() -> Dict[str, Any]:
    global _I18N_CACHE
    if _I18N_CACHE is not None:
        return _I18N_CACHE
    p = _i18n_json_path()
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(data, dict) and "en" in data:
            _I18N_CACHE = data
            return _I18N_CACHE
    except Exception:
        pass
    # Minimal built-in English fallback
    _I18N_CACHE = {
        "en": {
            "headers": {
                "diagnosis": "StaTable State Machine Diagnosis",
                "role_c": "StaTable C Role Function Implementation",
                "role_python": "StaTable Python Role Function Implementation",
                "design_review": "StaTable State Machine Design Review",
                "custom": "StaTable AI Assistance",
            },
            "intro": {
                "diagnosis": "You are an expert in embedded state machine design (StaTable).",
                "role_c": "You are an expert in MISRA C:2012 embedded firmware.",
                "role_python": "You are an expert in PowerSimBuilder Python simulation.",
                "design_review": "You are an expert in embedded state machine architecture.",
                "custom": "You are an expert in embedded state machines (StaTable).",
            },
            "goal_heading": "User Goal",
            "presets": {
                "diagnosis": ["Fix all ERROR validation issues with minimal changes"],
                "role_c": ["Implement this C role function cleanly using local pointers"],
                "role_python": ["Implement this Python role function cleanly using self.globals"],
                "design_review": ["Review state transitions for safety gaps"],
            },
            "c_contract_heading": "StaTable C Role Function Contract",
            "c_contract_lines": [
                "Fixed signature: int RoleFunc_<Layer>_<Name>(const TransitionContext_<Layer>_t *transition, SystemContext_t *ctx).",
                "Write only statements inside STABLE_USER_CODE_START..END and set ret = 0 on success.",
            ],
            "py_contract_heading": "PowerSimBuilder Python Role Function Contract",
            "py_contract_lines": [
                "Use Python stdlib + numpy only; access signals via self.globals[\"var\"] and return 0.",
            ],
            "diagnosis_output_heading": "Output Contract",
            "diagnosis_output_lines": [
                "Output ONE JSON object wrapped in <response>...</response> tags.",
            ],
            "c_output_heading": "Output Contract",
            "c_output_lines": [
                "Output ONE ```c block wrapped with /* [[STABLE_USER_CODE_START:{marker}]] */ .. END.",
            ],
            "py_output_heading": "Output Contract",
            "py_output_lines": [
                "Output ONE ```python block wrapped with # STABLE_USER_CODE_START:{marker} .. END.",
            ],
        }
    }
    return _I18N_CACHE


def resolve_prompt_language(ui_lang: Optional[str] = None) -> str:
    """Map StaTable UI language ('en', 'zh_CN', 'ja') to prompt lang ('en', 'zh', 'ja')."""
    raw = ui_lang
    if raw is None:
        try:
            from statable_gui.i18n import load_preferred_language
            raw = load_preferred_language()
        except Exception:
            raw = "en"
    norm = (raw or "en").strip().lower()
    if norm.startswith("zh"):
        return "zh"
    if norm.startswith("ja"):
        return "ja"
    return "en"


def get_lang_bundle(lang: str) -> Dict[str, Any]:
    data = _load_i18n_data()
    key = lang if lang in VALID_LANGS and lang in data else "en"
    return data.get(key, data["en"])


def get_preset_goals(lang: str, mode: str = "diagnosis") -> List[str]:
    """Return localized Quick Preset Goal items for the selected language and mode."""
    bundle = get_lang_bundle(lang)
    presets_map = bundle.get("presets", {})
    key = mode if mode in presets_map else "diagnosis"
    items = presets_map.get(key) or presets_map.get("diagnosis") or []
    return [str(x) for x in items]


# ----------------------------------------------------------------------
# Size estimation & Free-Plan tier classification
# ----------------------------------------------------------------------
def classify_prompt_size(char_count: int) -> str:
    if char_count <= 4500:
        return "compact"
    if char_count <= 12000:
        return "medium"
    return "large"


def estimate_tokens(char_count: int) -> int:
    return max(1, (char_count + 3) // 4) if char_count > 0 else 0


def format_prompt_stats(char_count: int, tier: Optional[str] = None) -> str:
    tokens = estimate_tokens(char_count)
    resolved = tier or classify_prompt_size(char_count)
    return f"~{char_count:,} chars (~{tokens:,} tokens)  [Free Plan: {resolved}]"


def format_goal_preview(full_goal: str) -> str:
    """Format 1-line Goal summary box text (mirrors PowerSimBuilder v1.16.0)."""
    norm = (full_goal or "").replace("\r\n", "\n")
    if not norm:
        return ""
    lines = norm.split("\n")
    if len(lines) <= 1:
        return lines[0]
    first = lines[0].strip() or "(multi-line goal)"
    if len(first) > 80:
        first = first[:77] + "..."
    return f"{first}  (+{len(lines) - 1} lines)"


# ----------------------------------------------------------------------
# Context compression builders
# ----------------------------------------------------------------------
def _collect_issue_targets(validation_result: Any) -> set[str]:
    targets: set[str] = set()
    if validation_result is None:
        return targets
    for issue in getattr(validation_result, "issues", []) or []:
        t = (getattr(issue, "target", "") or "").strip()
        if t:
            targets.add(t)
            for part in re.split(r"[\s,.:/->]+", t):
                if part:
                    targets.add(part)
    return targets


def _build_slim_sm_context(sm: Any, gd: Any, validation_result: Any) -> Tuple[str, bool]:
    """Build a Free-Plan-friendly compressed StateMachine context summary."""
    states = getattr(sm, "states", None) or {}
    events = getattr(sm, "events", None) or {}
    transitions = getattr(sm, "transitions", None) or []
    rfs = getattr(sm, "role_functions", None) or {}
    sys_vars = extract_system_variables(gd)

    issue_targets = _collect_issue_targets(validation_result)
    slimming_applied = False

    lines: List[str] = []
    layer_name = getattr(sm, "layer_name", "") or "Untitled"
    initial = getattr(sm, "initial_state", None) or "(unset)"
    lines.append(
        f"Layer: {layer_name} (priority={getattr(sm, 'layer_priority', 5)}, initial={initial})"
    )

    # States
    state_names = list(states.keys())
    if len(state_names) > 20 and issue_targets:
        slimming_applied = True
        kept = [s for s in state_names if s in issue_targets or s == initial]
        for s in state_names:
            if len(kept) >= 20:
                break
            if s not in kept:
                kept.append(s)
        state_items = [
            f"{s}({states[s].type.value})" for s in kept
        ]
        lines.append(
            f"States ({len(kept)}/{len(state_names)} shown): "
            + ", ".join(state_items)
            + f" ... [+{len(state_names) - len(kept)} omitted]"
        )
    else:
        lines.append(
            f"States ({len(state_names)}): "
            + (", ".join(f"{s}({states[s].type.value})" for s in state_names) or "(none)")
        )

    # Events
    event_names = list(events.keys())
    if len(event_names) > 20 and issue_targets:
        slimming_applied = True
        kept_ev = [e for e in event_names if e in issue_targets]
        for e in event_names:
            if len(kept_ev) >= 20:
                break
            if e not in kept_ev:
                kept_ev.append(e)
        lines.append(
            f"Events ({len(kept_ev)}/{len(event_names)} shown): "
            + ", ".join(kept_ev)
            + f" ... [+{len(event_names) - len(kept_ev)} omitted]"
        )
    else:
        lines.append(
            f"Events ({len(event_names)}): " + (", ".join(event_names) or "(none)")
        )

    # Transitions (prioritize issue-related transitions when large)
    max_trans = 24
    if len(transitions) > max_trans:
        slimming_applied = True
        prioritized = [
            t for t in transitions
            if (t.source in issue_targets or t.target in issue_targets or t.event in issue_targets)
        ]
        for t in transitions:
            if len(prioritized) >= max_trans:
                break
            if t not in prioritized:
                prioritized.append(t)
        shown_trans = prioritized[:max_trans]
    else:
        shown_trans = list(transitions)

    if shown_trans:
        lines.append(f"Transitions ({len(shown_trans)}/{len(transitions)}):")
        for t in shown_trans:
            cond = f" [{t.condition}]" if t.condition else ""
            act = f" / {t.action}" if t.action else ""
            lines.append(f"  - {t.source} --({t.event or 'completion'}{cond}{act})--> {t.target or '(internal)'}")
        if len(transitions) > len(shown_trans):
            lines.append(f"  ... [{len(transitions) - len(shown_trans)} transitions omitted for Free Plan compactness]")
    else:
        lines.append("Transitions: (none)")

    # Role functions
    rf_list = list(rfs.values())
    if rf_list:
        max_rfs = 20
        if len(rf_list) > max_rfs:
            slimming_applied = True
        shown_rfs = rf_list[:max_rfs]
        lines.append(
            f"RoleFunctions ({len(shown_rfs)}/{len(rf_list)}): "
            + ", ".join(rf.qualified_name for rf in shown_rfs)
        )

    # SystemVariables
    if sys_vars:
        max_vars = 20
        if len(sys_vars) > max_vars:
            slimming_applied = True
        shown_vars = sys_vars[:max_vars]
        lines.append(
            f"SystemVariables ({len(shown_vars)}/{len(sys_vars)}): "
            + ", ".join(f"{v.name}:{v.var_type}" for v in shown_vars)
        )

    return "\n".join(lines), slimming_applied


def _select_relevant_vars(
    sys_vars: Sequence[SystemVarMeta],
    role_record: Optional[RoleFunctionRecord],
    slim: bool,
    max_vars: int = 18,
) -> Tuple[List[SystemVarMeta], bool]:
    """Select relevant SystemVariables for a Role Function prompt (compressed if slim=True)."""
    if not sys_vars:
        return [], False
    if not slim or len(sys_vars) <= max_vars:
        return list(sys_vars), False

    # Priority 1: explicitly marked used_global_vars
    explicit = set(role_record.used_global_vars if role_record else [])
    # Priority 2: tokens appearing in role name / description / existing body
    haystack = " ".join([
        role_record.name if role_record else "",
        role_record.description if role_record else "",
        role_record.c_body if role_record else "",
        role_record.py_body if role_record else "",
    ]).lower()
    keywords = {tok for tok in re.split(r"[^a-z0-9]+", haystack) if len(tok) >= 3}

    scored: List[Tuple[int, int, SystemVarMeta]] = []
    for idx, v in enumerate(sys_vars):
        score = 0
        if v.name in explicit:
            score += 100
        vlow = v.name.lower()
        if vlow in haystack:
            score += 50
        v_tokens = {t for t in re.split(r"[^a-z0-9]+", vlow) if len(t) >= 3}
        score += 10 * len(v_tokens & keywords)
        scored.append((-score, idx, v))

    scored.sort()
    chosen = [v for _, _, v in scored[:max_vars]]
    return chosen, True


def _format_compact_actions() -> str:
    """Compact 1-line-per-action summary for Free Plan diagnosis prompts."""
    lines = ["<actions>"]
    for name, info in ACTION_DEFINITIONS.items():
        params = info.get("params", {})
        p_parts = []
        for pname, pinfo in params.items():
            req = "*" if pinfo.get("required") else ""
            p_parts.append(f"{pname}{req}")
        lines.append(f"  - {name}({', '.join(p_parts)})")
    lines.append("</actions>")
    return "\n".join(lines)


# ----------------------------------------------------------------------
# Main prompt builder
# ----------------------------------------------------------------------
def build_free_plan_prompt(
    sm: Any = None,
    gd: Any = None,
    validation_result: Any = None,
    mode: str = "auto",
    goal: str = "",
    lang: str = "en",
    slim: bool = True,
    include_validation: bool = True,
    role_record: Optional[RoleFunctionRecord] = None,
    extra_code: str = "",
) -> Dict[str, Any]:
    """Assemble a concise, localized, Free-Plan-ready AI prompt."""
    chosen_mode = mode if mode in VALID_MODES else "auto"
    if chosen_mode == "auto":
        if role_record is not None:
            if role_record.py_file and not role_record.c_file:
                chosen_mode = "role_python"
            else:
                chosen_mode = "role_c"
        elif validation_result is not None and getattr(validation_result, "issues", None):
            chosen_mode = "diagnosis"
        elif sm is not None:
            chosen_mode = "diagnosis"
        else:
            chosen_mode = "custom"

    lang_norm = lang if lang in VALID_LANGS else resolve_prompt_language(lang)
    bundle = get_lang_bundle(lang_norm)
    title = bundle["headers"].get(chosen_mode, bundle["headers"]["custom"])
    intro = bundle["intro"].get(chosen_mode, bundle["intro"]["custom"])

    sections: List[str] = [f"# {title}", intro]
    slimming_applied = False
    target_label = ""

    if goal and goal.strip():
        sections.append(f"## {bundle['goal_heading']}\n{goal.strip()}")

    # ------------------------------------------------------------------
    # Mode A: C Role Function
    # ------------------------------------------------------------------
    if chosen_mode == "role_c":
        marker = role_record.c_marker_name if role_record else "<Layer>_<Func>"
        target_label = f"C RoleFunc: {role_record.qualified_name}" if role_record else "C RoleFunc"

        contract = [f"## {bundle['c_contract_heading']}"]
        contract.extend(f"- {ln}" for ln in bundle["c_contract_lines"])
        sections.append("\n".join(contract))

        ctx_lines = ["## Role Function Context"]
        if role_record is not None:
            ctx_lines.append(f"- Qualified Name: `{role_record.qualified_name}`")
            ctx_lines.append(f"- Marker: `{role_record.c_marker_name}`")
            if role_record.description:
                ctx_lines.append(f"- Description: {role_record.description}")
            if role_record.called_by:
                ctx_lines.append(f"- Called by: {'; '.join(role_record.called_by[:8])}")
            ctx_lines.append(f"- Fixed C Signature:\n```c\n{role_record.c_signature}\n```")

        sys_vars = extract_system_variables(gd)
        chosen_vars, var_slim = _select_relevant_vars(sys_vars, role_record, slim=slim)
        slimming_applied = slimming_applied or var_slim
        if chosen_vars:
            hdr = f"- Available SystemVariables ({len(chosen_vars)}/{len(sys_vars)}):"
            ctx_lines.append(hdr)
            for v in chosen_vars:
                ctx_lines.append(f"  - `{v.summary_line()}`")

        cur_c = extra_code if extra_code else (role_record.c_body if role_record else "")
        if cur_c.strip():
            display_c = strip_c_void_suppressions(cur_c) if slim else cur_c
            if slim and len(display_c) < len(cur_c):
                slimming_applied = True
            if display_c.strip():
                ctx_lines.append(f"- Current C User Body:\n```c\n{display_c[:2000]}\n```")
            else:
                ctx_lines.append("- Current C User Body: (unimplemented stub; boilerplate (void) lines omitted)")

        if role_record is not None and role_record.py_body.strip():
            ref_py = role_record.py_body[:1200] if slim else role_record.py_body
            ctx_lines.append(f"- Reference Python Body (PowerSimBuilder):\n```python\n{ref_py}\n```")

        sections.append("\n".join(ctx_lines))

        out_lines = [f"## {bundle['c_output_heading']}"]
        out_lines.extend(f"- {ln.format(marker=marker)}" for ln in bundle["c_output_lines"])
        sections.append("\n".join(out_lines))

    # ------------------------------------------------------------------
    # Mode B: Python Role Function (PowerSimBuilder *_powersim.py)
    # ------------------------------------------------------------------
    elif chosen_mode == "role_python":
        marker = role_record.py_marker_name if role_record else "<Layer>.<Func>"
        target_label = f"Python RoleFunc: {marker}" if role_record else "Python RoleFunc"

        contract = [f"## {bundle['py_contract_heading']}"]
        contract.extend(f"- {ln}" for ln in bundle["py_contract_lines"])
        sections.append("\n".join(contract))

        ctx_lines = ["## Role Function Context"]
        if role_record is not None:
            ctx_lines.append(f"- Target Marker: `{role_record.py_marker_name}`")
            if role_record.description:
                ctx_lines.append(f"- Description: {role_record.description}")
            if role_record.called_by:
                ctx_lines.append(f"- Called by: {'; '.join(role_record.called_by[:8])}")

        sys_vars = extract_system_variables(gd)
        chosen_vars, var_slim = _select_relevant_vars(sys_vars, role_record, slim=slim)
        slimming_applied = slimming_applied or var_slim
        if chosen_vars:
            ctx_lines.append(f"- Allowed `self.globals` keys ({len(chosen_vars)}/{len(sys_vars)}):")
            for v in chosen_vars:
                ctx_lines.append(f"  - `{v.summary_line()}`")

        cur_py = extra_code if extra_code else (role_record.py_body if role_record else "")
        if cur_py.strip():
            ctx_lines.append(f"- Current Python Body:\n```python\n{cur_py[:2000]}\n```")

        if role_record is not None and role_record.c_body.strip():
            ref_c = strip_c_void_suppressions(role_record.c_body) if slim else role_record.c_body
            if slim and len(ref_c) < len(role_record.c_body):
                slimming_applied = True
            if ref_c.strip():
                ctx_lines.append(f"- Reference C Body ({role_record.c_status}):\n```c\n{ref_c[:1500]}\n```")

        sections.append("\n".join(ctx_lines))

        out_lines = [f"## {bundle['py_output_heading']}"]
        out_lines.extend(f"- {ln.format(marker=marker)}" for ln in bundle["py_output_lines"])
        sections.append("\n".join(out_lines))

    # ------------------------------------------------------------------
    # Mode C: Diagnosis / Design Review / Custom (StateMachine JSON)
    # ------------------------------------------------------------------
    else:
        layer_name = getattr(sm, "layer_name", "") or "StateMachine" if sm is not None else "StateMachine"
        target_label = f"StateMachine: {layer_name}"
        legacy_gen = AIPromptGenerator()

        if sm is not None:
            if slim:
                sm_ctx, did_slim = _build_slim_sm_context(sm, gd, validation_result if include_validation else None)
                slimming_applied = slimming_applied or did_slim or True
                sections.append(f"<context>\n{sm_ctx}\n</context>")
            else:
                full_ctx = legacy_gen._format_data(sm, gd)
                sections.append(f"<context>\n{full_ctx}\n</context>")

        if include_validation and validation_result is not None:
            val_xml = legacy_gen._format_validation(validation_result)
            if slim and len(val_xml) > 2500:
                slimming_applied = True
                val_lines = val_xml.splitlines()[:35]
                val_lines.append("  <!-- additional issues omitted for Free Plan compactness -->")
                val_xml = "\n".join(val_lines)
            sections.append(f"<validation>\n{val_xml}\n</validation>")

        if slim:
            sections.append(_format_compact_actions())
            sections.append(f"<output_schema>\n{OUTPUT_SCHEMA}\n</output_schema>")
            sections.append(f"<example>\n{FEW_SHOT_EXAMPLE_1}\n</example>")
        else:
            sections.append(f"<actions>\n{legacy_gen._format_actions()}\n</actions>")
            sections.append(f"<output_schema>\n{OUTPUT_SCHEMA}\n</output_schema>")
            sections.append(f"<example>\n{FEW_SHOT_EXAMPLE_1}\n</example>")

        out_lines = [f"## {bundle['diagnosis_output_heading']}"]
        out_lines.extend(f"- {ln}" for ln in bundle["diagnosis_output_lines"])
        sections.append("\n".join(out_lines))

    prompt_text = "\n\n".join(sections).strip() + "\n"
    chars = len(prompt_text)
    tier = classify_prompt_size(chars)
    return {
        "mode_used": chosen_mode,
        "lang": lang_norm,
        "prompt_text": prompt_text,
        "char_count": chars,
        "line_count": len(prompt_text.splitlines()),
        "approx_tokens": estimate_tokens(chars),
        "free_plan_tier": tier,
        "slimming_applied": slimming_applied,
        "target_label": target_label,
    }


# ----------------------------------------------------------------------
# Reply extraction & validation (2a Raw AI Reply -> 2b Clean Verified)
# ----------------------------------------------------------------------
def _extract_fenced_blocks(raw: str, preferred_langs: Sequence[str] = ()) -> List[str]:
    pref = {x.lower() for x in preferred_langs}
    preferred_hits: List[str] = []
    other_hits: List[str] = []
    for m in FENCE_ANY_RE.finditer(raw):
        lang_tag = (m.group(1) or "").strip().lower()
        body = m.group(2).strip("\n")
        if not body.strip():
            continue
        if not pref or lang_tag in pref:
            preferred_hits.append(body)
        else:
            other_hits.append(body)
    return preferred_hits if preferred_hits else other_hits


def _unwrap_c_function_body(code: str) -> str:
    """If the AI returned a full `int RoleFunc_xxx(...) { ... }` wrapper, extract inner body."""
    m = re.match(
        r"^\s*(?:static\s+)?[A-Za-z_][A-Za-z0-9_\s\*]*\bRoleFunc_[A-Za-z0-9_]+\s*\([^)]*\)\s*\{(.*)\}\s*$",
        code.strip(),
        re.DOTALL,
    )
    if not m:
        return code
    return textwrap.dedent(m.group(1)).strip("\n")


def parse_ai_reply(
    reply_text: str,
    mode: str = "diagnosis",
    sm: Any = None,
    gd: Any = None,
    target_marker: str = "",
    target_layer: str = "",
    target_func: str = "",
    known_globals: Optional[Iterable[str]] = None,
) -> Dict[str, Any]:
    """Extract and validate clean apply-ready output from a raw AI chat reply."""
    raw = (reply_text or "").replace("\r\n", "\n")
    if not raw.strip():
        return {
            "ok": False,
            "apply_kind": "empty",
            "extracted_text": "",
            "syntax_ok": False,
            "syntax_error": "Reply is empty.",
            "warnings": [],
            "valid_requests": [],
            "invalid_requests": [],
            "role_items": [],
        }

    # ------------------------------------------------------------------
    # 1. C Role Function extraction
    # ------------------------------------------------------------------
    if mode == "role_c":
        blocks = _extract_fenced_blocks(raw, preferred_langs=("c", "cpp", "h", ""))
        candidate = max(blocks, key=len) if blocks else raw.strip("\n")

        # Look for /* [[STABLE_USER_CODE_START:...]] */ .. END inside candidate
        extracted = ""
        lines = candidate.split("\n")
        for i, ln in enumerate(lines):
            ms = C_MARKER_START_RE.match(ln)
            if not ms:
                continue
            m_name = ms.group("marker")
            if target_marker and m_name != target_marker and target_marker in candidate:
                continue
            body_lines: List[str] = []
            for j in range(i + 1, len(lines)):
                me = C_MARKER_END_RE.match(lines[j])
                if me and me.group("marker") == m_name:
                    extracted = textwrap.dedent("\n".join(body_lines)).strip("\n")
                    break
                body_lines.append(lines[j])
            if extracted:
                break

        if not extracted:
            extracted = _unwrap_c_function_body(textwrap.dedent(candidate).strip("\n"))

        syn_ok, syn_err, warnings = validate_c_snippet(extracted)
        return {
            "ok": syn_ok,
            "apply_kind": "role_c",
            "extracted_text": extracted,
            "syntax_ok": syn_ok,
            "syntax_error": syn_err,
            "warnings": warnings,
            "valid_requests": [],
            "invalid_requests": [],
            "role_items": [],
        }

    # ------------------------------------------------------------------
    # 2. Python Role Function extraction (PowerSimBuilder *_powersim.py)
    # ------------------------------------------------------------------
    if mode == "role_python":
        extracted = ""
        role_items: List[Dict[str, Any]] = []

        if APPLY_START_TAG in raw and APPLY_END_TAG in raw:
            m = re.search(
                re.escape(APPLY_START_TAG) + r"\s*\n(.*?)\n\s*" + re.escape(APPLY_END_TAG),
                raw,
                re.DOTALL,
            )
            if m:
                extracted = textwrap.dedent(m.group(1)).strip("\n")

        if not extracted:
            blocks = _extract_fenced_blocks(raw, preferred_langs=("python", "py", ""))
            combined = "\n\n".join(blocks) if blocks else raw.strip("\n")
            if "STABLE_USER_CODE_START:" in combined:
                lines = combined.split("\n")
                i = 0
                while i < len(lines):
                    ms = PY_MARKER_START_RE.match(lines[i])
                    if not ms:
                        i += 1
                        continue
                    lyr, fn = ms.group("layer"), ms.group("func")
                    j = i + 1
                    body_lines = []
                    while j < len(lines):
                        me = PY_MARKER_END_RE.match(lines[j])
                        if me and me.group("layer") == lyr and me.group("func") == fn:
                            break
                        body_lines.append(lines[j])
                        j += 1
                    body = textwrap.dedent("\n".join(body_lines)).strip("\n")
                    ok_i, err_i, warn_i = validate_python_body(body, known_globals=known_globals)
                    role_items.append({
                        "layer": lyr,
                        "func": fn,
                        "body": body,
                        "syntax_ok": ok_i,
                        "syntax_error": err_i,
                        "warnings": warn_i,
                    })
                    i = j + 1
                if role_items:
                    # Prefer matching target_layer/target_func if present
                    selected = role_items[0]
                    for it in role_items:
                        if target_layer and it["layer"] == target_layer and (not target_func or it["func"] == target_func):
                            selected = it
                            break
                    all_ok = all(it["syntax_ok"] for it in role_items)
                    all_warns: List[str] = []
                    for it in role_items:
                        all_warns.extend(it["warnings"])
                    first_err = next((it["syntax_error"] for it in role_items if not it["syntax_ok"]), "")
                    return {
                        "ok": all_ok,
                        "apply_kind": "role_python",
                        "extracted_text": selected["body"],
                        "syntax_ok": all_ok,
                        "syntax_error": first_err,
                        "warnings": all_warns,
                        "valid_requests": [],
                        "invalid_requests": [],
                        "role_items": role_items,
                    }

            primary = max(blocks, key=len) if blocks else raw.strip("\n")
            dedented = textwrap.dedent(primary).strip("\n")
            if target_func:
                fn_m = re.match(
                    rf"^\s*def\s+{re.escape(target_func)}\s*\([^)]*\)\s*:\s*\n(.*)$",
                    dedented,
                    re.DOTALL,
                )
                if fn_m:
                    dedented = textwrap.dedent(fn_m.group(1)).strip("\n")
            extracted = dedented

        syn_ok, syn_err, warnings = validate_python_body(extracted, known_globals=known_globals)
        return {
            "ok": syn_ok,
            "apply_kind": "role_python",
            "extracted_text": extracted,
            "syntax_ok": syn_ok,
            "syntax_error": syn_err,
            "warnings": warnings,
            "valid_requests": [],
            "invalid_requests": [],
            "role_items": role_items,
        }

    # ------------------------------------------------------------------
    # 3. Diagnosis / Design Review JSON ChangeRequests extraction
    # ------------------------------------------------------------------
    parser = AIResponseParser()
    validator = ResponseValidator()

    json_payload = parser._extract_json(raw)
    if not json_payload:
        json_blocks = _extract_fenced_blocks(raw, preferred_langs=("json", ""))
        for blk in json_blocks:
            try:
                json.loads(blk)
                json_payload = blk
                break
            except Exception:
                continue

    parsed = parser.parse(json_payload or raw)
    outcome: ResponseValidationResult = validator.validate(parsed, sm, gd)

    if not parsed and not json_payload:
        return {
            "ok": False,
            "apply_kind": "empty",
            "extracted_text": "",
            "syntax_ok": False,
            "syntax_error": "No valid JSON <response> or StaTable change directives found in reply.",
            "warnings": [],
            "valid_requests": [],
            "invalid_requests": [],
            "role_items": [],
        }

    # Format clean JSON preview for pane 2b
    clean_obj = {
        "version": "1.0",
        "changes": [
            {
                "id": req.id or f"C-{idx + 1:03d}",
                "action": req.action.value,
                "params": req.params,
                "reason": req.reason,
                "evidence": list(req.evidence),
                "priority": req.priority,
                "confidence": req.confidence,
            }
            for idx, req in enumerate(outcome.valid_requests)
        ],
    }
    extracted_json = json.dumps(clean_obj, indent=2, ensure_ascii=False)
    warnings = list(outcome.warnings)
    if outcome.invalid_requests:
        warnings.append(
            f"{len(outcome.invalid_requests)} change(s) excluded by ResponseValidator."
        )

    syn_ok = True
    syn_err = ""
    if json_payload:
        try:
            json.loads(json_payload)
        except json.JSONDecodeError as exc:
            syn_ok = False
            syn_err = f"Invalid JSON: {exc}"

    return {
        "ok": syn_ok and (len(outcome.valid_requests) > 0 or len(parsed) == 0),
        "apply_kind": "diagnosis_changes",
        "extracted_text": extracted_json,
        "syntax_ok": syn_ok,
        "syntax_error": syn_err,
        "warnings": warnings,
        "valid_requests": list(outcome.valid_requests),
        "invalid_requests": list(outcome.invalid_requests),
        "role_items": [],
    }


# ----------------------------------------------------------------------
# Optional Gemini API Free Tier execution with clean Free-Plan fallback
# ----------------------------------------------------------------------
def call_gemini_api(
    prompt_text: str,
    model: str = "gemini-4-hydrogen",
) -> Dict[str, Any]:
    """Optional Gemini API Free Tier call; falls back cleanly to Web AI Free Plan."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return {
            "ok": False,
            "fallback_to_free_plan_prompt": True,
            "error": (
                "GEMINI_API_KEY is not set. Copy the prompt above into your "
                "Web AI Free Plan chat (Gemini / ChatGPT / Claude)."
            ),
            "reply_text": "",
        }

    try:
        from google import genai
    except Exception as exc:
        return {
            "ok": False,
            "fallback_to_free_plan_prompt": True,
            "error": f"google-genai SDK unavailable ({exc}). Use Free Plan copy-paste instead.",
            "reply_text": "",
        }

    try:
        client = genai.Client(api_key=api_key)
        out_text = ""
        if hasattr(client, "interactions"):
            resp_i: Any = client.interactions.create(
                model=model,
                input=prompt_text,
                store=False,
            )
            for item in getattr(resp_i, "outputs", []) or []:
                txt = getattr(item, "text", None)
                if txt:
                    out_text += str(txt)
            if not out_text.strip() and hasattr(resp_i, "text"):
                out_text = str(getattr(resp_i, "text", "") or "")
        else:
            resp_g: Any = client.models.generate_content(
                model=model,
                contents=prompt_text,
            )
            out_text = str(getattr(resp_g, "text", "") or "")

        out_text = out_text.strip()
        return {
            "ok": bool(out_text),
            "fallback_to_free_plan_prompt": not bool(out_text),
            "error": "" if out_text else "Empty response from Gemini API.",
            "reply_text": out_text,
        }
    except Exception as exc:
        return {
            "ok": False,
            "fallback_to_free_plan_prompt": True,
            "error": f"Gemini API Free Tier error ({exc}). Copy prompt to Web AI Free Plan instead.",
            "reply_text": "",
        }
