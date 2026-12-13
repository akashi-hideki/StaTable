# code/tests/test_v3_7_0_ai_prompt_freeplan.py
"""
Tests for v3.7.0 Free-Plan Hybrid AI Prompt Assistant (engine + headless PySide6 GUI).

Covers:
  - Language auto-linking (en / zh_CN -> zh / ja) and localized presets
  - Free-Plan context compression (slim=True vs slim=False) for diagnosis, role_c, role_python
  - Size / token / Free-Plan tier classification (compact / medium / large)
  - 1-line Goal preview formatting + multi-line Goal editor modal
  - 2-pane reply extraction & validation (2a Raw AI Reply -> 2b Clean Verified):
      * Diagnosis JSON (<response> + fenced json + ResponseValidator)
      * C Role Function (/* [[STABLE_USER_CODE_START:...]] */ + fenced c + brace check)
      * Python Role Function (# STABLE_USER_CODE_START:<Layer>.<Func> + AST check)
  - Optional Gemini API Free Tier fallback when GEMINI_API_KEY is unset
  - Headless PySide6 AiPromptAssistantDialog + ValidationDialog integration
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("STATABLE_DISABLE_MERMAID", "1")

CODE_DIR = Path(__file__).resolve().parent.parent
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

import pytest

from codegen.validate.ai_prompt_engine import (
    build_free_plan_prompt,
    call_gemini_api,
    classify_prompt_size,
    format_goal_preview,
    format_prompt_stats,
    get_preset_goals,
    parse_ai_reply,
    resolve_prompt_language,
)
from codegen.validate.validator import CodeGenerationValidator
from statable.global_defs import GlobalDefinitions, SystemVariable
from statable.model import Event, EventKind, RoleFunction, State, StateType, Transition
from statable.role_function_code import collect_role_function_records
from statable.state_machine import StateMachine


def _make_large_sm():
    sm = StateMachine()
    sm.layer_name = "MwOven"
    for i in range(25):
        sm.add_state(State(name=f"State_{i}", type=StateType.NORMAL, description=f"Desc {i}"))
    for i in range(15):
        sm.add_event(Event(name=f"EV_{i}", kind=EventKind.SIGNAL))
    for i in range(30):
        src = f"State_{i % 20}"
        tgt = f"State_{(i + 1) % 20}"
        sm.add_transition(Transition(source=src, event=f"EV_{i % 15}", target=tgt))
    sm.add_role_function(
        RoleFunction(
            name="StartOvenPid",
            namespace="MwOven",
            description="Start oven PID heating",
            used_global_vars=["oven_target_temp", "heater_top_duty"],
        )
    )
    # Intentionally leave initial_state unset so validator emits an ERROR
    gd = GlobalDefinitions()
    for i in range(25):
        gd.variables.append(
            SystemVariable(
                name=f"var_{i}",
                type="uint16_t",
                unit="degC",
                default_value="0",
                description=f"Generic variable {i}",
            )
        )
    gd.variables.append(
        SystemVariable(
            name="oven_target_temp",
            type="uint16_t",
            unit="degC",
            default_value="180",
            description="Target oven temperature",
        )
    )
    gd.variables.append(
        SystemVariable(
            name="heater_top_duty",
            type="uint8_t",
            unit="%",
            default_value="0",
            description="Top heater duty",
        )
    )
    return sm, gd


def test_language_resolution_and_presets():
    assert resolve_prompt_language("en") == "en"
    assert resolve_prompt_language("zh_CN") == "zh"
    assert resolve_prompt_language("ja_JP") == "ja"

    en_presets = get_preset_goals("en", "role_c")
    zh_presets = get_preset_goals("zh", "role_c")
    ja_presets = get_preset_goals("ja", "role_c")
    assert en_presets and zh_presets and ja_presets
    assert en_presets[0] != zh_presets[0]
    assert en_presets[0] != ja_presets[0]


def test_size_classification_and_goal_preview():
    assert classify_prompt_size(2000) == "compact"
    assert classify_prompt_size(8000) == "medium"
    assert classify_prompt_size(15000) == "large"
    assert "Free Plan: compact" in format_prompt_stats(2000)

    assert format_goal_preview("Single line goal") == "Single line goal"
    preview = format_goal_preview("Line 1 goal\nLine 2 detail\nLine 3 constraint")
    assert preview.startswith("Line 1 goal")
    assert "(+2 lines)" in preview


def test_context_compression_reduces_prompt_size():
    sm, gd = _make_large_sm()
    val = CodeGenerationValidator().validate(sm, gd)

    slim_res = build_free_plan_prompt(
        sm=sm, gd=gd, validation_result=val, mode="diagnosis", lang="en", slim=True
    )
    full_res = build_free_plan_prompt(
        sm=sm, gd=gd, validation_result=val, mode="diagnosis", lang="en", slim=False
    )
    assert slim_res["slimming_applied"] is True
    assert slim_res["char_count"] < full_res["char_count"]
    assert slim_res["mode_used"] == "diagnosis"

    # Localized zh / ja prompts produce distinct localized headers
    zh_res = build_free_plan_prompt(sm=sm, gd=gd, validation_result=val, mode="diagnosis", lang="zh", slim=True)
    ja_res = build_free_plan_prompt(sm=sm, gd=gd, validation_result=val, mode="diagnosis", lang="ja", slim=True)
    assert zh_res["prompt_text"] != slim_res["prompt_text"]
    assert ja_res["prompt_text"] != slim_res["prompt_text"]


def test_role_c_and_python_prompt_and_reply_extraction():
    sm, gd = _make_large_sm()
    records = collect_role_function_records([("MwOven", sm)], gd)
    rec = records[0]
    rec.c_body = (
        "/* --- auto-generated: unused-variable suppression --- */\n"
        "(void)from_state;\n(void)event;\n"
        "/* Write user implementation code here */"
    )

    p_c = build_free_plan_prompt(sm=sm, gd=gd, mode="role_c", role_record=rec, lang="en", slim=True)
    assert "RoleFunc_MwOven_StartOvenPid" in p_c["prompt_text"]
    assert "oven_target_temp" in p_c["prompt_text"]
    assert p_c["slimming_applied"] is True

    raw_c_reply = (
        "Here is your implementation:\n"
        "```c\n"
        "/* [[STABLE_USER_CODE_START:MwOven_StartOvenPid]] */\n"
        "if (*oven_target_temp > 0U) {\n"
        "    *heater_top_duty = 75U;\n"
        "}\n"
        "ret = 0;\n"
        "/* [[STABLE_USER_CODE_END:MwOven_StartOvenPid]] */\n"
        "```\n"
    )
    parsed_c = parse_ai_reply(raw_c_reply, mode="role_c", target_marker=rec.c_marker_name)
    assert parsed_c["ok"] is True
    assert parsed_c["syntax_ok"] is True
    assert "*heater_top_duty = 75U;" in parsed_c["extracted_text"]
    assert "STABLE_USER_CODE_START" not in parsed_c["extracted_text"]

    # Python role function reply extraction
    raw_py_reply = (
        "Sure! Paste this:\n"
        "```python\n"
        "# STABLE_USER_CODE_START:MwOven.F_StartOvenPid\n"
        'if self.globals["oven_target_temp"] > 0:\n'
        '    self.globals["heater_top_duty"] = 75\n'
        "return 0\n"
        "# STABLE_USER_CODE_END:MwOven.F_StartOvenPid\n"
        "```\n"
    )
    parsed_py = parse_ai_reply(
        raw_py_reply,
        mode="role_python",
        target_layer="MwOven",
        target_func="F_StartOvenPid",
        known_globals=["oven_target_temp", "heater_top_duty"],
    )
    assert parsed_py["ok"] is True
    assert parsed_py["syntax_ok"] is True
    assert 'self.globals["heater_top_duty"] = 75' in parsed_py["extracted_text"]


def test_diagnosis_reply_extraction_filters_invalid_changes():
    sm, gd = _make_large_sm()
    raw_diag = """\
Here is the diagnosis fix:
<response>
{
  "version": "1.0",
  "summary": "Set initial state and test invalid ref",
  "changes": [
    {
      "id": "C-001",
      "action": "set_initial",
      "params": {"state": "State_0"},
      "reason": "Initial state was missing.",
      "evidence": ["STATE_NO_INITIAL"],
      "priority": "high",
      "confidence": 0.95
    },
    {
      "id": "C-002",
      "action": "add_transition",
      "params": {"source": "GhostState", "event": "EV_0", "target": "State_0"},
      "reason": "Invalid state reference test.",
      "evidence": ["TEST"],
      "priority": "low",
      "confidence": 0.8
    }
  ]
}
</response>
"""
    parsed = parse_ai_reply(raw_diag, mode="diagnosis", sm=sm, gd=gd)
    assert parsed["ok"] is True
    assert len(parsed["valid_requests"]) == 1
    assert len(parsed["invalid_requests"]) == 1
    assert "State_0" in parsed["extracted_text"]
    assert "GhostState" not in parsed["extracted_text"]


def test_gemini_api_fallback_when_no_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    res = call_gemini_api("hello")
    assert res["ok"] is False
    assert res["fallback_to_free_plan_prompt"] is True
    assert "GEMINI_API_KEY" in res["error"]


def test_ai_prompt_assistant_dialog_headless():
    from PySide6.QtWidgets import QApplication
    from statable_gui.ai_prompt_assistant_dialog import AiPromptAssistantDialog

    _app = QApplication.instance() or QApplication([])
    sm, gd = _make_large_sm()
    val = CodeGenerationValidator().validate(sm, gd)

    applied_holder = []
    dlg = AiPromptAssistantDialog(
        sm=sm,
        gd=gd,
        validation_result=val,
        initial_mode="diagnosis",
        ui_language="zh_CN",
        on_apply_changes=lambda reqs: applied_holder.extend(reqs),
    )
    assert dlg.selected_language == "zh"
    assert dlg.txt_prompt.toPlainText().strip()

    # Test multi-line Goal 1-line summary
    dlg.set_goal_text("Fix initial state\nKeep transitions minimal\nCheck safety")
    assert "(+2 lines)" in dlg.goal_preview_text
    assert dlg.txt_goal.isReadOnly() is True
    assert "Check safety" in dlg.current_goal_text

    # Test 2a -> 2b extraction & apply
    dlg.txt_reply.setPlainText(
        '<response>{"version":"1.0","changes":[{"id":"C-1","action":"set_initial",'
        '"params":{"state":"State_0"},"reason":"Set initial","evidence":["E1"],"priority":"high","confidence":0.95}]}</response>'
    )
    parsed = dlg.validate_reply()
    assert parsed["ok"] is True
    assert dlg.btn_apply.isEnabled() is True
    assert "State_0" in dlg.extracted_preview_text

    assert dlg.apply_extracted() is True
    assert len(applied_holder) == 1
    assert applied_holder[0].params["state"] == "State_0"

    dlg.close()
