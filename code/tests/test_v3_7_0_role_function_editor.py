# code/tests/test_v3_7_0_role_function_editor.py
"""
Tests for v3.7.0 Role Function Workbench (backend + headless PySide6 GUI).

Covers:
  - Fixed C signature formatting and marker naming (RoleFunc_<Layer>_<Pascal>)
  - Cross-layer RoleFunction aggregation, call-site discovery, and SystemVariables linking
  - C user-code scanning, stub classification (ignoring (void) boilerplate),
    validation, and safe in-place write inside /* [[STABLE_USER_CODE_START:...]] */
  - PowerSimBuilder Python scanning, stub classification, AST validation, and
    safe in-place write inside # STABLE_USER_CODE_START:<Layer>.<Func>
  - Portable .psbrole.json (psbrole/v1) export/load round-trip
  - RoleFunction metadata sync preserving reserved XML signature fields
  - Headless PySide6 RoleFunctionManagerDialog instantiation, filtering, and saving
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("STATABLE_DISABLE_MERMAID", "1")

CODE_DIR = Path(__file__).resolve().parent.parent
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

import pytest

from statable.global_defs import GlobalDefinitions, SystemVariable
from statable.model import (
    ActionStep,
    Event,
    EventKind,
    RoleFunction,
    State,
    StateType,
    Transition,
)
from statable.role_function_code import (
    BLOCK_OUTLINE_PRESETS,
    CodeBlock,
    build_full_c_function_text,
    build_full_c_function_with_active_span,
    c_role_func_name,
    c_role_marker_name,
    check_c_build_syntax,
    classify_c_user_body,
    collect_and_hoist_c_locals,
    collect_role_function_records,
    compose_c_code_blocks,
    compose_c_user_structure,
    convert_python_to_c_snippet,
    delete_role_function_from_project,
    detect_referenced_c_symbols,
    export_psbrole_pack,
    extract_c_function_context,
    extract_system_variables,
    format_fixed_c_signature,
    load_psbrole_pack,
    parse_c_code_blocks,
    parse_c_user_structure,
    python_role_name,
    remove_void_suppression,
    scan_python_user_blocks,
    strip_c_void_suppressions,
    sync_role_function_to_project,
    synthesize_c_function_prologue,
    validate_c_snippet,
    validate_python_body,
    write_c_role_body,
    write_python_role_body,
)
from statable.shared.role_function_library import (
    RoleFunction as LibRoleFunction,
    RoleFunctionLibrary,
)
from statable.state_machine import StateMachine


def _make_sample_project():
    sm = StateMachine()
    sm.layer_name = "MwOven"
    sm.add_state(State(name="Idle", type=StateType.NORMAL))
    sm.add_state(
        State(
            name="Heating",
            type=StateType.NORMAL,
            entry=[ActionStep(role_function="StartOvenPid")],
        )
    )
    sm.add_event(Event(name="EV_START", kind=EventKind.SIGNAL))
    sm.add_role_function(
        RoleFunction(
            name="StartOvenPid",
            namespace="MwOven",
            title="Start oven PID control",
            description="Enable PID loop and initialize top heater duty",
            return_type="int",
            arg1_type="int",
            arg1_name="legacy_arg",
            used_global_vars=["oven_target_temp", "heater_top_duty"],
        )
    )
    sm.add_role_function(
        RoleFunction(
            name="CheckOvenOverheat",
            namespace="MwOven",
            title="Check oven overheat",
            description="Return non-zero if top thermistor exceeds 250 degC",
        )
    )
    sm.add_transition(
        Transition(
            source="Idle",
            event="EV_START",
            target="Heating",
            condition="CheckOvenOverheat() == 0",
            action="StartOvenPid",
        )
    )
    sm.set_initial("Idle")

    gd = GlobalDefinitions()
    gd.variables.append(
        SystemVariable(
            name="oven_target_temp",
            type="uint16_t",
            unit="degC",
            default_value="180",
            group="Oven",
            description="Target oven temperature",
        )
    )
    gd.variables.append(
        SystemVariable(
            name="heater_top_duty",
            type="uint8_t",
            unit="%",
            default_value="0",
            group="Oven",
            description="Top heater PWM duty",
        )
    )
    gd.variables.append(
        SystemVariable(
            name="thermistor_top",
            type="uint16_t",
            unit="degC",
            default_value="25",
            group="Sensor",
            description="Top thermistor reading",
        )
    )

    rf_lib = RoleFunctionLibrary()
    rf_lib.add(
        LibRoleFunction(
            name="StartOvenPid",
            namespace="MwOven",
            title="Start oven PID control",
            description="Enable PID loop and initialize top heater duty",
        )
    )
    return [("MwOven", sm)], gd, rf_lib


SAMPLE_C_FILE = """\
#include "statable_role_functions_MwOven.h"

int RoleFunc_MwOven_StartOvenPid(
    const TransitionContext_MwOven_t *transition,
    SystemContext_t *ctx
)
{
    int ret = 0;
    /* [[STABLE_USER_CODE_START:MwOven_StartOvenPid]] */
    /* --- auto-generated: unused-variable suppression --- */
    (void)from_state;   /* suppress unused warning */
    (void)event;        /* suppress unused warning */
    (void)oven_target_temp; /* suppress unused warning */
    /* Write user implementation code here */
    /* [[STABLE_USER_CODE_END:MwOven_StartOvenPid]] */
    return ret;
}

int RoleFunc_MwOven_CheckOvenOverheat(
    const TransitionContext_MwOven_t *transition,
    SystemContext_t *ctx
)
{
    int ret = 0;
    /* [[STABLE_USER_CODE_START:MwOven_CheckOvenOverheat]] */
    if (*thermistor_top > 250U) {
        ret = -1;
    }
    /* [[STABLE_USER_CODE_END:MwOven_CheckOvenOverheat]] */
    return ret;
}
"""

SAMPLE_PY_FILE = """\
GLOBAL_VARIABLES = {
    "oven_target_temp": 180,
    "heater_top_duty": 0,
    "thermistor_top": 25,
}

class Controller:
    def __init__(self):
        self.globals = dict(GLOBAL_VARIABLES)

    def F_StartOvenPid(self):
        # STABLE_USER_CODE_START:MwOven.F_StartOvenPid
        return 0
        # STABLE_USER_CODE_END:MwOven.F_StartOvenPid

    def F_CheckOvenOverheat(self):
        # STABLE_USER_CODE_START:MwOven.F_CheckOvenOverheat
        return 1 if self.globals["thermistor_top"] > 250 else 0
        # STABLE_USER_CODE_END:MwOven.F_CheckOvenOverheat
"""


def test_fixed_c_signature_and_naming():
    assert c_role_func_name("MwOven", "StartOvenPid") == "RoleFunc_MwOven_StartOvenPid"
    assert c_role_marker_name("MwOven", "StartOvenPid") == "MwOven_StartOvenPid"
    assert python_role_name("StartOvenPid") == "F_StartOvenPid"
    assert python_role_name("F_StartOvenPid") == "F_StartOvenPid"
    sig = format_fixed_c_signature("MwOven", "StartOvenPid")
    assert "int RoleFunc_MwOven_StartOvenPid(" in sig
    assert "const TransitionContext_MwOven_t *transition," in sig
    assert "SystemContext_t *ctx" in sig


def test_c_stub_classification_and_void_stripping():
    stub_body = """\
    /* --- auto-generated: unused-variable suppression --- */
    (void)from_state;
    (void)event;
    /* Write user implementation code here */
    """
    status, _ = classify_c_user_body(stub_body)
    assert status == "c_stub"
    assert strip_c_void_suppressions(stub_body) == ""

    impl_body = "*heater_top_duty = 80U;\nret = 0;"
    status2, _ = classify_c_user_body(impl_body)
    assert status2 == "c_implemented"


def test_c_and_python_validators():
    ok, err, _ = validate_c_snippet("if (*thermistor_top > 250U) { ret = -1; }")
    assert ok and not err

    ok_bad, err_bad, _ = validate_c_snippet("if (*thermistor_top > 250U) { ret = -1;")
    assert not ok_bad and "Unclosed '{'" in err_bad

    ok_py, err_py, warns = validate_python_body(
        'self.globals["heater_top_duty"] = 50\nreturn 0',
        known_globals=["heater_top_duty"],
    )
    assert ok_py and not err_py and not warns

    ok_py_warn, _, warns2 = validate_python_body(
        'self.globals["typo_var"] = 1\nreturn 0',
        known_globals=["heater_top_duty"],
    )
    assert ok_py_warn and any("typo_var" in w for w in warns2)

    ok_py_bad, err_py_bad, _ = validate_python_body("if True\n    return 0")
    assert not ok_py_bad and "SyntaxError" in err_py_bad


def test_collect_and_write_c_and_python_bodies(tmp_path: Path):
    layers, gd, rf_lib = _make_sample_project()
    c_file = tmp_path / "statable_role_functions_MwOven.c"
    c_file.write_text(SAMPLE_C_FILE, encoding="utf-8")
    py_file = tmp_path / "CookingHeater_powersim.py"
    py_file.write_text(SAMPLE_PY_FILE, encoding="utf-8")

    records = collect_role_function_records(
        layers=layers,
        global_defs=gd,
        role_function_library=rf_lib,
        c_dir=str(tmp_path),
        py_file=str(py_file),
    )
    by_name = {r.name: r for r in records}
    assert set(by_name.keys()) == {"StartOvenPid", "CheckOvenOverheat"}

    start_rec = by_name["StartOvenPid"]
    assert start_rec.c_status == "c_stub"
    assert start_rec.py_status == "py_stub"
    assert len(start_rec.called_by) >= 2  # Transition + State.Heating.entry

    ov_rec = by_name["CheckOvenOverheat"]
    assert ov_rec.c_status == "c_implemented"
    assert ov_rec.py_status == "py_implemented"

    # Write C body safely
    ok_c, _ = write_c_role_body(
        str(c_file),
        start_rec.c_marker_name,
        "*heater_top_duty = 60U;\nret = 0;",
    )
    assert ok_c

    # Write Python body safely
    ok_py, _ = write_python_role_body(
        str(py_file),
        "MwOven",
        [start_rec.py_func_name, start_rec.name],
        'self.globals["heater_top_duty"] = 60\nreturn 0',
    )
    assert ok_py

    # Re-scan and confirm both became implemented
    records2 = collect_role_function_records(
        layers=layers,
        global_defs=gd,
        role_function_library=rf_lib,
        c_dir=str(tmp_path),
        py_file=str(py_file),
    )
    start_rec2 = {r.name: r for r in records2}["StartOvenPid"]
    assert start_rec2.c_status == "c_implemented"
    assert start_rec2.py_status == "py_implemented"
    assert "*heater_top_duty = 60U;" in start_rec2.c_body
    assert 'self.globals["heater_top_duty"] = 60' in start_rec2.py_body

    # Portable .psbrole.json round-trip
    pack = export_psbrole_pack(records2)
    assert pack["format"] == "psbrole/v1"
    assert pack["exported_count"] == 2
    pack_path = tmp_path / "roles.psbrole.json"
    pack_path.write_text(json.dumps(pack), encoding="utf-8")
    ok_load, _, funcs = load_psbrole_pack(str(pack_path))
    assert ok_load and len(funcs) == 2


def test_sync_and_delete_preserves_reserved_fields():
    layers, _, rf_lib = _make_sample_project()
    sm = layers[0][1]
    orig = sm.role_functions["StartOvenPid"]
    updated = RoleFunction(
        name="StartOvenPidV2",
        namespace="MwOven",
        description="Updated desc",
        title="Start PID v2",
        return_type=orig.return_type,
        arg1_type=orig.arg1_type,
        arg1_name=orig.arg1_name,
        used_global_vars=["oven_target_temp"],
    )
    ok, _ = sync_role_function_to_project(
        layers, rf_lib, updated, old_name="StartOvenPid", old_namespace="MwOven"
    )
    assert ok
    assert "StartOvenPid" not in sm.role_functions
    assert "StartOvenPidV2" in sm.role_functions
    assert sm.role_functions["StartOvenPidV2"].arg1_name == "legacy_arg"
    assert rf_lib.get("MwOven.StartOvenPidV2") is not None

    ok_del, _ = delete_role_function_from_project(layers, rf_lib, "StartOvenPidV2", "MwOven")
    assert ok_del
    assert "StartOvenPidV2" not in sm.role_functions
    assert rf_lib.get("MwOven.StartOvenPidV2") is None


def test_python_to_c_converter_and_psbrole_source(tmp_path: Path):
    layers, gd, _ = _make_sample_project()
    sys_vars = extract_system_variables(gd)

    py_src = (
        'if self.globals["thermistor_top"] > 250:\n'
        '    self.globals["heater_top_duty"] = 0\n'
        "    return -1\n"
        "else:\n"
        '    self.globals["heater_top_duty"] = min(100, self.globals["oven_target_temp"])\n'
        "    return 0\n"
    )
    c_code, ref_vars, warns = convert_python_to_c_snippet(py_src, sys_vars)
    assert not warns
    assert "*thermistor_top > 250" in c_code
    assert "*heater_top_duty = 0;" in c_code
    assert "ret = -1;" in c_code
    assert "ret = 0;" in c_code
    assert set(ref_vars) == {"thermistor_top", "heater_top_duty", "oven_target_temp"}

    # Verify .psbrole.json can be loaded directly as PowerSimBuilder Python reference source
    pack_path = tmp_path / "exported.psbrole.json"
    pack_path.write_text(
        json.dumps(
            {
                "format": "psbrole/v1",
                "functions": [
                    {"layer": "MwOven", "func": "F_StartOvenPid", "body": py_src},
                ],
            }
        ),
        encoding="utf-8",
    )
    blocks = scan_python_user_blocks(str(pack_path))
    assert ("MwOven", "F_StartOvenPid") in blocks
    assert blocks[("MwOven", "F_StartOvenPid")]["py_status"] == "py_implemented"


def test_c_code_blocks_single_and_multi_roundtrip():
    # Single default Main block emits pure C with no extra block marker comments
    single = parse_c_code_blocks("*heater_top_duty = 50U;\nret = 0;")
    assert len(single) == 1
    assert single[0].title == "Main"
    assert single[0].is_filled is True
    composed_single = compose_c_code_blocks(single)
    assert "[Block 1]" not in composed_single
    assert "*heater_top_duty = 50U;" in composed_single

    # Multi-block outline (mix of filled and empty TODO blocks) round-trips cleanly
    blocks = [
        CodeBlock(title="Guard check", note="Stop on overheat", code="if (*thermistor_top > 250U) { ret = -1; }"),
        CodeBlock(title="Apply duty", note="Write PWM duty", code=""),
    ]
    composed = compose_c_code_blocks(blocks)
    assert "/* --- [Block 1] Guard check --- */" in composed
    assert "/* Intent: Stop on overheat */" in composed
    assert "/* --- [Block 2] Apply duty --- */" in composed
    assert "/* TODO: implement */" in composed

    parsed = parse_c_code_blocks(composed)
    assert len(parsed) == 2
    assert parsed[0].title == "Guard check"
    assert parsed[0].note == "Stop on overheat"
    assert parsed[0].is_filled is True
    assert parsed[1].title == "Apply duty"
    assert parsed[1].is_filled is False
    assert parsed[1].code == ""


def test_c_locals_hoist_symbol_detection_and_active_span():
    layers, gd, rf_lib = _make_sample_project()
    sys_vars = extract_system_variables(gd)

    # 1. Hoist inline declarations & auto-declare undeclared locals while ignoring SystemVariables / built-ins
    blocks = [
        CodeBlock(
            title="Compute",
            note="Calculate error and duty",
            code=(
                "uint16_t err = *oven_target_temp;\n"
                "static uint32_t run_cnt = 0U;\n"
                "const int32_t max_duty = 100;\n"
                "duty_cmd = 50;\n"
                "gain_f = 0.75f;\n"
                "*heater_top_duty = (uint8_t)duty_cmd;\n"
                "ret = 0;\n"
            ),
        )
    ]
    new_locals, new_blocks, added = collect_and_hoist_c_locals(
        "",
        blocks,
        sys_vars=sys_vars,
        event_names=["EV_START"],
        literal_names=["MAX_OVEN_TEMP"],
        layer="MwOven",
    )
    assert added == ["err", "run_cnt", "max_duty", "duty_cmd", "gain_f"]
    assert "uint16_t err = 0U;" in new_locals
    assert "static uint32_t run_cnt = 0U;" in new_locals
    assert "const int32_t max_duty = 100;" in new_locals
    assert "int32_t duty_cmd = 0;" in new_locals
    assert "float gain_f = 0.0f;" in new_locals
    assert "err = *oven_target_temp;" in new_blocks[0].code
    assert "run_cnt = 0U;" not in new_blocks[0].code
    assert "max_duty = 100;" not in new_blocks[0].code

    # 2. Compose & parse round-trip with [Locals] + blocks
    composed = compose_c_user_structure(new_locals, new_blocks)
    assert "/* --- [Locals] User local variables --- */" in composed
    parsed_locals, parsed_blocks = parse_c_user_structure(composed)
    assert "uint16_t err = 0U;" in parsed_locals
    assert len(parsed_blocks) == 1
    assert parsed_blocks[0].title == "Compute"

    # 3. Auto-detect referenced SystemVariables, Events, and Literals (ignoring (void) lines)
    sample_code = (
        "(void)thermistor_top;\n"
        "if (event == EVENT_MwOven_EV_START && *oven_target_temp > MAX_OVEN_TEMP) {\n"
        "    *heater_top_duty = 0U;\n"
        "}\n"
    )
    used_v, used_e, used_l = detect_referenced_c_symbols(
        sample_code,
        sys_vars,
        event_names=["EV_START"],
        literal_names=["MAX_OVEN_TEMP"],
        layer="MwOven",
    )
    assert used_v == ["oven_target_temp", "heater_top_duty"]
    assert used_e == ["EV_START"]
    assert used_l == ["MAX_OVEN_TEMP"]

    # 4. Live Full C Function preview with active span highlighting for [Locals] and Block
    records = collect_role_function_records(layers=layers, global_defs=gd, role_function_library=rf_lib)
    rec = {r.name: r for r in records}["StartOvenPid"]
    full_txt, s_loc, e_loc = build_full_c_function_with_active_span(
        rec,
        sys_vars,
        new_blocks,
        active_idx=0,
        locals_code=new_locals,
        highlight_locals=True,
        only_vars=["oven_target_temp", "heater_top_duty"],
    )
    lines = full_txt.splitlines()
    assert 0 <= s_loc <= e_loc < len(lines)
    assert "[Locals]" in lines[s_loc]
    assert "uint16_t *const oven_target_temp = &ctx->data.oven_target_temp;" in full_txt


def test_c_build_syntax_check_compiler_and_static():
    layers, gd, rf_lib = _make_sample_project()
    sys_vars = extract_system_variables(gd)
    records = collect_role_function_records(layers=layers, global_defs=gd, role_function_library=rf_lib)
    rec = {r.name: r for r in records}["StartOvenPid"]

    valid_code = (
        "/* --- [Locals] User local variables --- */\n"
        "uint16_t diff = 0U;\n\n"
        "if (event == EVENT_MwOven_EV_START && *oven_target_temp <= MAX_OVEN_TEMP) {\n"
        "    diff = *oven_target_temp;\n"
        "    *heater_top_duty = (uint8_t)(diff > 100U ? 100U : diff);\n"
        "    ret = 0;\n"
        "}\n"
    )
    res_ok = check_c_build_syntax(
        rec,
        valid_code,
        sys_vars,
        state_names=["Idle", "Heating"],
        event_names=["EV_START"],
        literal_pairs=[("MAX_OVEN_TEMP", "250")],
    )
    assert res_ok.ok, f"Expected valid C to pass: {res_ok.errors}"

    # Broken C: missing semicolon must fail both compiler and static fallback
    bad_semi = "*heater_top_duty = 50U\nret = 0;\n"
    res_bad = check_c_build_syntax(
        rec,
        bad_semi,
        sys_vars,
        state_names=["Idle", "Heating"],
        event_names=["EV_START"],
    )
    assert not res_bad.ok and len(res_bad.errors) >= 1

    res_bad_static = check_c_build_syntax(
        rec,
        bad_semi,
        sys_vars,
        compiler_override="",
    )
    assert not res_bad_static.ok and any(";" in e for e in res_bad_static.errors)

    # Colon typo instead of semicolon in Block 2 maps directly to Block 2, line 1
    colon_typo_code = (
        "/* --- [Locals] User local variables --- */\n"
        "int32_t data = 0;\n\n"
        "/* --- [Block 1] First Block --- */\n"
        "data = *oven_target_temp;\n\n"
        "/* --- [Block 2] OutPut --- */\n"
        "*heater_top_duty = data/1000:\n"
        "data--;\n"
    )
    res_colon = check_c_build_syntax(rec, colon_typo_code, sys_vars)
    assert not res_colon.ok
    err_diags = res_colon.error_diagnostics()
    assert len(err_diags) >= 1
    assert err_diags[0].section_row == 2
    assert "Block 2: OutPut" in err_diags[0].section_name
    assert err_diags[0].section_line == 1
    assert "*heater_top_duty = data/1000:" in err_diags[0].format_pretty()

    # Static fallback also catches trailing ':' on an assignment
    res_colon_static = check_c_build_syntax(rec, colon_typo_code, sys_vars, compiler_override="")
    assert not res_colon_static.ok
    assert res_colon_static.error_diagnostics()[0].section_row == 2

    # Duplicate local declaration caught in static mode too
    dup_locals = "int32_t tmp = 0;\nint32_t tmp = 1;\nret = tmp;\n"
    res_dup = check_c_build_syntax(rec, dup_locals, sys_vars, compiler_override="")
    assert not res_dup.ok and any("duplicate" in e.lower() for e in res_dup.errors)


def test_role_function_manager_dialog_headless(tmp_path: Path):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication
    from statable.shared.literal_library import LiteralDefinition, LiteralLibrary
    from statable_gui.role_function_manager_dialog import RoleFunctionManagerDialog

    _app = QApplication.instance() or QApplication([])
    layers, gd, rf_lib = _make_sample_project()
    lit_lib = LiteralLibrary()
    lit_lib.add(LiteralDefinition(name="MAX_OVEN_TEMP", value="250", literal_type="int", description="Limit"))

    c_file = tmp_path / "statable_role_functions_MwOven.c"
    c_file.write_text(SAMPLE_C_FILE, encoding="utf-8")
    py_file = tmp_path / "CookingHeater_powersim.py"
    py_file.write_text(SAMPLE_PY_FILE, encoding="utf-8")

    dlg = RoleFunctionManagerDialog(
        layers=layers,
        global_defs=gd,
        role_function_library=rf_lib,
        literal_library=lit_lib,
        c_output_dir=str(tmp_path),
        py_controller_file=str(py_file),
    )
    assert dlg.table.rowCount() == 2
    assert dlg.table.columnCount() == 4
    assert dlg.editor_tabs.count() == 2
    assert "C: 1/2" in dlg.lbl_progress.text()
    assert "PSB: 1/2" in dlg.lbl_progress.text()
    assert dlg.main_splitter.childrenCollapsible() is False
    assert dlg.left_panel.minimumWidth() >= 240
    assert dlg.txt_py_body.isReadOnly() is True
    assert dlg.txt_full_c.isReadOnly() is True

    # Verify Float List / Dock List toggle works cleanly
    dlg.float_function_list()
    assert dlg.is_list_floating is True
    dlg.dock_function_list()
    assert dlg.is_list_floating is False

    # Filter by keyword
    dlg.txt_search.setText("Overheat")
    assert dlg.table.rowCount() == 1
    assert dlg.filtered_records[0].name == "CheckOvenOverheat"

    # Reflect PowerSimBuilder Python reference -> C draft for CheckOvenOverheat (switches to Tab 0)
    assert dlg.draft_c_from_powersim_python() is True
    assert dlg.editor_tabs.currentIndex() == 0
    assert "*thermistor_top > 250" in dlg.txt_c_body.toPlainText()
    assert "*thermistor_top > 250" in dlg.txt_full_c.toPlainText()
    assert "thermistor_top" in dlg._selected.used_global_vars

    # Clear filter, select StartOvenPid
    dlg.txt_search.setText("")
    assert dlg.table.rowCount() == 2
    for row, rec in enumerate(dlg.filtered_records):
        if rec.name == "StartOvenPid":
            dlg.table.selectRow(row)
            dlg._on_row_selected(row)
            break

    # Test right-click Symbol context menu in C editor -> inserts *var, Event, Literal & live-updates Full Function
    dlg.editor_tabs.setCurrentIndex(0)
    dlg.lst_c_blocks.setCurrentRow(1)
    dlg.txt_c_body.setPlainText("(void)oven_target_temp;\n")
    c_menu = dlg.build_editor_context_menu(dlg.txt_c_body, include_standard=False)
    menu_titles = [a.text() for a in c_menu.actions()]
    assert not any("Local Copy" in t for t in menu_titles)
    var_sub = c_menu.actions()[0].menu()
    ev_sub = c_menu.actions()[1].menu()
    lit_sub = c_menu.actions()[2].menu()
    assert var_sub is not None and ev_sub is not None and lit_sub is not None

    oven_act = next(a for a in var_sub.actions() if "*oven_target_temp" in a.text())
    oven_act.trigger()
    c_after = dlg.txt_c_body.toPlainText()
    assert "*oven_target_temp" in c_after
    assert "(void)oven_target_temp;" not in c_after

    dlg.txt_c_body.insertPlainText(" + ")
    ev_sub.actions()[0].trigger()
    dlg.txt_c_body.insertPlainText(" + ")
    lit_sub.actions()[0].trigger()
    c_after2 = dlg.txt_c_body.toPlainText()
    assert "EVENT_MwOven_EV_START" in c_after2
    assert "MAX_OVEN_TEMP" in c_after2

    # Live Full C Function preview auto-reflects used SystemVariables, Events, and Literals
    full_live = dlg.txt_full_c.toPlainText()
    assert "RoleFunc_MwOven_StartOvenPid" in full_live
    assert "uint16_t *const oven_target_temp = &ctx->data.oven_target_temp;" in full_live
    assert "EVENT_MwOven_EV_START" in full_live
    assert "MAX_OVEN_TEMP=250" in full_live
    assert len(dlg.txt_full_c.extraSelections()) > 0

    # Block-first outline + inline block rename on list + automatic [Locals] sync (no button!)
    dlg.apply_c_block_preset("Guard -> Logic -> Output (3 blocks)")
    # Row 0 = [Locals] (not renameable), Rows 1..3 = 3 processing blocks (directly editable!)
    assert dlg.lst_c_blocks.count() == 4
    assert "[Locals]" in dlg.lst_c_blocks.item(0).text()
    assert not (dlg.lst_c_blocks.item(0).flags() & Qt.ItemIsEditable)
    assert bool(dlg.lst_c_blocks.item(1).flags() & Qt.ItemIsEditable)
    assert dlg.lst_c_blocks.item(1).data(Qt.UserRole) == "Safety / Guard check"

    # Inline rename directly on the block list updates item & Full C Function live preview
    dlg.rename_c_block(1, "Overheat interlock")
    assert "Overheat interlock" in dlg.lst_c_blocks.item(1).text()
    assert dlg.lst_c_blocks.item(1).data(Qt.UserRole) == "Overheat interlock"
    assert "[Block 1] Overheat interlock" in dlg.txt_full_c.toPlainText()

    dlg.lst_c_blocks.setCurrentRow(1)
    dlg.txt_c_body.setPlainText("if (*thermistor_top > 250U) { ret = -1; }")
    dlg.lst_c_blocks.setCurrentRow(2)
    dlg.txt_c_body.setPlainText("uint16_t target_diff = *oven_target_temp;\nduty_cmd = 60;")

    # Without clicking any Sync button, Row 0 [Locals] & live Full Function ALREADY reflect both locals!
    assert "2 var(s)" in dlg.lst_c_blocks.item(0).text()
    assert "uint16_t target_diff = 0U;" in dlg.txt_full_c.toPlainText()
    assert "int32_t duty_cmd = 0;" in dlg.txt_full_c.toPlainText()

    # Switching to Block 3 and then clicking Row 0 [Locals] commits declarations automatically
    dlg.lst_c_blocks.setCurrentRow(3)
    dlg.txt_c_body.setPlainText("*heater_top_duty = (uint8_t)(duty_cmd + (target_diff > 0U ? 1 : 0));\nret = 0;")
    assert "3/3 filled" in dlg.lbl_blocks_progress.text()

    dlg.lst_c_blocks.setCurrentRow(0)
    assert "uint16_t target_diff = 0U;" in dlg.txt_c_body.toPlainText()
    assert "int32_t duty_cmd = 0;" in dlg.txt_c_body.toPlainText()

    # Syntax check catches colon typo in Block 3, shows error banner, marks [ERR], highlights red, and jumps to Block 3!
    dlg.lst_c_blocks.setCurrentRow(3)
    dlg.txt_c_body.setPlainText("*heater_top_duty = 50U:\nret = 0;")
    dlg.lst_c_blocks.setCurrentRow(1)  # move away to verify Validate auto-jumps back to Block 3!
    assert dlg._on_validate_c() is False
    assert dlg.lst_c_blocks.currentRow() == 3
    assert "[ERR]" in dlg.lst_c_blocks.item(3).text()
    assert dlg.lbl_c_error_banner.isHidden() is False
    assert "*heater_top_duty = 50U:" in dlg.lbl_c_error_banner.text()
    assert len(dlg.txt_c_body.extraSelections()) >= 1
    assert dlg.check_before_close(interactive=False) is False

    # Fix typo -> Validate clears [ERR], hides banner, and passes check_before_close
    dlg.txt_c_body.setPlainText("*heater_top_duty = (uint8_t)(duty_cmd + (target_diff > 0U ? 1 : 0));\nret = 0;")
    assert dlg._on_validate_c() is True
    assert dlg.lbl_c_error_banner.isHidden() is True
    assert "[ERR]" not in dlg.lst_c_blocks.item(3).text()
    assert dlg.check_before_close(interactive=False) is True

    # Save C Body writes [Locals] + 3 blocks cleanly inside STABLE_USER_CODE_START..END
    assert dlg._on_save_c_body() is True
    saved_c = c_file.read_text(encoding="utf-8")
    assert "/* --- [Locals] User local variables --- */" in saved_c
    assert "uint16_t target_diff = 0U;" in saved_c
    assert "int32_t duty_cmd = 0;" in saved_c
    assert "/* --- [Block 1] Overheat interlock --- */" in saved_c
    assert "/* --- [Block 3] Apply outputs & status --- */" in saved_c

    dlg.close()


def test_e2e_full_project_role_function_compile_and_run(tmp_path: Path):
    """End-to-end test: generate 7-layer C project, write multi-block Role Functions
    with hoisted [Locals], re-generate to verify preservation, compile ALL generated
    .c files with gcc -std=c99 -Wall -Wextra, link a test harness, and execute it!
    """
    import subprocess
    from codegen.c_code_generator import CCodeGenerator
    from codegen.config import ConfigManager
    from statable.role_function_code import find_c_compiler
    from statable.xml_io import project_from_xml

    compiler = find_c_compiler()
    if not compiler:
        pytest.skip("No C compiler (gcc/clang) available on PATH")

    sample_xml = CODE_DIR / "docs" / "samples" / "cooking_heater_controller.xml"
    assert sample_xml.is_file()

    tabs, gd, role_lib, _cond_lib, _lit_lib, ps = project_from_xml(str(sample_xml))
    layers = list(tabs.values()) if isinstance(tabs, dict) else [
        t[1] if isinstance(t, tuple) else t for t in tabs
    ]
    cm = ConfigManager()
    cfg = cm.get_config()
    if ps is not None:
        items = ps.items() if isinstance(ps, dict) else vars(ps).items()
        for k, v in items:
            if hasattr(cfg, k):
                try:
                    setattr(cfg, k, v)
                except Exception:
                    pass
    cfg.folder_structure = "by_layer"
    cfg.enable_merge = True

    out_dir = tmp_path / "generated_c"
    gen = CCodeGenerator(config=cfg)
    files = gen.generate_all_layers(layers, gd, role_lib)
    gen.save_generated_code(files, str(out_dir))

    # Write real multi-block C implementations with auto-hoisted [Locals]
    sys_vars = extract_system_variables(gd)
    oven_blocks = [
        CodeBlock(
            title="Overheat interlock",
            note="Abort if top thermistor exceeds 250 degC",
            code="if (*thermistor_top > 250U) {\n    *heater_top_duty = 0U;\n    ret = -1;\n}",
        ),
        CodeBlock(
            title="Compute PID duty",
            note="Proportional duty clamped to 0..100",
            code=(
                "if (ret == 0) {\n"
                "    int32_t err = (int32_t)(*oven_target_temp) - (int32_t)(*oven_current_temp);\n"
                "    duty_cmd = (err > 0) ? (err * 2) : 0;\n"
                "    if (duty_cmd > 100) { duty_cmd = 100; }\n"
                "}"
            ),
        ),
        CodeBlock(
            title="Apply outputs",
            code="if (ret == 0) {\n    *heater_top_duty = (uint8_t)duty_cmd;\n    ret = 0;\n}",
        ),
    ]
    hoisted_locals, hoisted_blocks, added = collect_and_hoist_c_locals(
        "", oven_blocks, sys_vars=sys_vars, layer="MwOven"
    )
    assert "duty_cmd" in added
    oven_body = compose_c_user_structure(hoisted_locals, hoisted_blocks)
    oven_c = out_dir / "MwOven" / "statable_role_functions_MwOven.c"
    ok_w1, msg_w1 = write_c_role_body(str(oven_c), "MwOven_StartOvenPid", oven_body)
    assert ok_w1, msg_w1

    app_blocks = [
        CodeBlock(title="First Block", code="data = *mw_target_power;"),
        CodeBlock(title="OutPut", code="*heater_top_duty = (uint8_t)(data / 1000);\nret = 0;"),
    ]
    app_locals, app_hoisted, app_added = collect_and_hoist_c_locals(
        "", app_blocks, sys_vars=sys_vars, layer="Application"
    )
    assert "data" in app_added
    app_body = compose_c_user_structure(app_locals, app_hoisted)
    app_c = out_dir / "Application" / "statable_role_functions_Application.c"
    ok_w2, msg_w2 = write_c_role_body(str(app_c), "Application_CheckStageDone", app_body)
    assert ok_w2, msg_w2

    # Regenerate ALL layers on top of out_dir using merge and verify user code survived intact!
    files2 = gen.generate_all_layers(layers, gd, role_lib)
    gen.save_generated_code_with_merge(files2, str(out_dir))
    oven_after = oven_c.read_text(encoding="utf-8")
    app_after = app_c.read_text(encoding="utf-8")
    assert "/* --- [Locals] User local variables --- */" in oven_after
    assert "/* --- [Block 1] Overheat interlock --- */" in oven_after
    assert "int32_t duty_cmd = 0;" in oven_after
    assert "/* --- [Block 2] OutPut --- */" in app_after
    assert "*heater_top_duty = (uint8_t)(data / 1000);" in app_after

    # Compile ALL generated .c files with real gcc/clang (-std=c99 -Wall -Wextra)
    inc_dirs = [out_dir] + sorted(p for p in out_dir.iterdir() if p.is_dir())
    inc_flags = [f"-I{d}" for d in inc_dirs]
    c_files = sorted(out_dir.rglob("*.c"))
    assert len(c_files) >= 20, f"Expected full 7-layer generated C project, got {len(c_files)}"

    obj_dir = tmp_path / "obj"
    obj_dir.mkdir()
    objs = []
    for cf in c_files:
        obj = obj_dir / (cf.relative_to(out_dir).as_posix().replace("/", "_") + ".o")
        cmd = [compiler, "-std=c99", "-Wall", "-Wextra", *inc_flags, "-c", str(cf), "-o", str(obj)]
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        assert proc.returncode == 0, (
            f"Compile failed for {cf.name}:\n{proc.stderr}\n{proc.stdout}"
        )
        objs.append(str(obj))

    # Link & execute a real C test harness calling our implemented Role Functions!
    harness_c = tmp_path / "test_harness.c"
    harness_c.write_text(
        '#include <stdio.h>\n'
        '#include <string.h>\n'
        '#include "statable_all.h"\n\n'
        'int main(void) {\n'
        '    SystemContext_t ctx;\n'
        '    memset(&ctx, 0, sizeof(ctx));\n'
        '    TransitionContext_MwOven_t tr_ov;\n'
        '    memset(&tr_ov, 0, sizeof(tr_ov));\n\n'
        '    /* Case 1: Normal PID heating */\n'
        '    ctx.data.thermistor_top = 120U;\n'
        '    ctx.data.oven_target_temp = 200U;\n'
        '    ctx.data.oven_current_temp = 170U;\n'
        '    int r1 = RoleFunc_MwOven_StartOvenPid(&tr_ov, &ctx);\n'
        '    if (r1 != 0 || ctx.data.heater_top_duty != 60U) {\n'
        '        fprintf(stderr, "Case1 FAIL: r1=%d duty=%u\\n", r1, (unsigned)ctx.data.heater_top_duty);\n'
        '        return 1;\n'
        '    }\n\n'
        '    /* Case 2: Overheat interlock */\n'
        '    ctx.data.thermistor_top = 260U;\n'
        '    int r2 = RoleFunc_MwOven_StartOvenPid(&tr_ov, &ctx);\n'
        '    if (r2 != -1 || ctx.data.heater_top_duty != 0U) {\n'
        '        fprintf(stderr, "Case2 FAIL: r2=%d duty=%u\\n", r2, (unsigned)ctx.data.heater_top_duty);\n'
        '        return 2;\n'
        '    }\n\n'
        '    /* Case 3: Application_CheckStageDone */\n'
        '    TransitionContext_Application_t tr_app;\n'
        '    memset(&tr_app, 0, sizeof(tr_app));\n'
        '    ctx.data.mw_target_power = 8000U;\n'
        '    int r3 = RoleFunc_Application_CheckStageDone(&tr_app, &ctx);\n'
        '    if (r3 != 0 || ctx.data.heater_top_duty != 8U) {\n'
        '        fprintf(stderr, "Case3 FAIL: r3=%d duty=%u\\n", r3, (unsigned)ctx.data.heater_top_duty);\n'
        '        return 3;\n'
        '    }\n'
        '    printf("E2E_ROLE_FUNC_RUN_OK\\n");\n'
        '    return 0;\n'
        '}\n',
        encoding="utf-8",
    )
    exe_path = tmp_path / ("test_harness.exe" if os.name == "nt" else "test_harness")
    # Link harness with role-function objects (and common objects)
    link_objs = [
        o for o in objs
        if "statable_role_functions_MwOven.c.o" in o
        or "statable_role_functions_Application.c.o" in o
        or "osal.c.o" in o
    ]
    link_cmd = [compiler, "-std=c99", "-Wall", "-Wextra", *inc_flags, str(harness_c), *link_objs, "-o", str(exe_path)]
    link_proc = subprocess.run(link_cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert link_proc.returncode == 0, f"Link failed:\n{link_proc.stderr}"

    run_proc = subprocess.run([str(exe_path)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10)
    assert run_proc.returncode == 0, f"Harness execution failed:\n{run_proc.stderr}\n{run_proc.stdout}"
    assert "E2E_ROLE_FUNC_RUN_OK" in run_proc.stdout
