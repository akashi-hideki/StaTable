"""Cross-repo PowerSimBuilder contract tests, IRQ Log coverage, and legacy XML compatibility."""

import json
import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

CODE_DIR = Path(__file__).resolve().parent.parent
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

from statable.global_defs import GlobalDefinitions, SystemVariable
from statable.model import Event, EventDeliveryType, State, Transition
from statable.psb_event_schedule import (
    build_default_schedule_from_project,
    export_psb_event_schedule,
)
from statable.psb_trace_coverage import compute_transition_coverage, parse_psb_irq_log
from statable.state_machine import StateMachine
from statable.xml_io import project_from_xml, project_to_xml


def _make_oven_driver_sm():
    sm = StateMachine()
    sm.layer_name = "DriverInput"
    sm.add_state(State(name="InIdle"))
    sm.add_state(State(name="InDoorOpen"))
    sm.add_event(Event(name="DOOR_OPEN", delivery_type=EventDeliveryType.DIRECT))
    sm.add_event(Event(name="DOOR_CLOSE", delivery_type=EventDeliveryType.DIRECT))
    sm.transitions.append(
        Transition(source="InIdle", event="DOOR_OPEN", target="InDoorOpen")
    )
    sm.transitions.append(
        Transition(source="InDoorOpen", event="DOOR_CLOSE", target="InIdle")
    )
    gdefs = GlobalDefinitions()
    gdefs.variables.append(SystemVariable(name="stage_mode", type="uint8_t", default_value="1"))
    return sm, gdefs


def test_psb_irq_log_parse_and_transition_coverage_100_percent():
    sm, _ = _make_oven_driver_sm()
    log_text = """
[t=30.081s] [IRQ  ] irq_DOOR_OPEN -> DriverInput:DOOR_OPEN
[t=30.081s] [STATE] DriverInput: InIdle -> InDoorOpen
[t=60.183s] [IRQ  ] irq_DOOR_CLOSE -> DriverInput:DOOR_CLOSE
[t=60.183s] [STATE] DriverInput: InDoorOpen -> InIdle
"""
    entries = parse_psb_irq_log(log_text)
    assert len(entries) == 4
    rep = compute_transition_coverage(entries, [sm])
    assert rep.total_transitions == 2
    assert rep.covered_transitions == 2
    assert rep.coverage_percent == 100.0
    assert rep.uncovered_list == []
    assert rep.unfired_events == []
    assert rep.fired_events == ["DriverInput:DOOR_CLOSE", "DriverInput:DOOR_OPEN"]


def test_psb_irq_log_coverage_dialog_smoke():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    from statable_gui.psb_event_schedule_dialog import PsbIrqLogCoverageDialog

    sm, _ = _make_oven_driver_sm()
    dlg = PsbIrqLogCoverageDialog([sm])
    dlg.log_edit.setPlainText("[t=30.0s] [STATE] DriverInput: InIdle -> InDoorOpen")
    dlg.analyze()
    assert "1/2 (50.0%)" in dlg.summary_label.text()
    assert "DriverInput: InDoorOpen -> InIdle" in dlg.report_edit.toPlainText()
    dlg.close()
    _ = app


def test_cross_repo_contract_xml_and_event_schedule_compatible_with_powersimbuilder(tmp_path: Path):
    """Verify XML attributes and Event Schedule JSON match PowerSimBuilder's contract."""
    sm, gdefs = _make_oven_driver_sm()
    xml_path = tmp_path / "oven_contract.xml"
    project_to_xml([("DriverInput", sm)], gdefs, str(xml_path))

    tree = ET.parse(xml_path)
    root = tree.getroot()
    ev_elems = root.findall(".//Event")
    by_name = {e.get("name"): e for e in ev_elems}
    assert by_name["DOOR_OPEN"].get("delivery_type") == "direct"
    assert by_name["DOOR_CLOSE"].get("delivery_type") == "direct"
    var_elems = root.findall(".//SystemVariables/Variable")
    assert any(v.get("name") == "stage_mode" for v in var_elems)

    sched_path = tmp_path / "sched.json"
    items = build_default_schedule_from_project([sm], gdefs, t_end=100.0)
    export_psb_event_schedule(sched_path, items)
    loaded_sched = json.loads(sched_path.read_text(encoding="utf-8"))

    # If PowerSimBuilder repo is adjacent locally, validate directly against LiveEventDispatcher
    psb_src = CODE_DIR.parent.parent / "PowerSimBuilder" / "src"
    if (psb_src / "python_runtime" / "live_events.py").is_file():
        sys.path.insert(0, str(psb_src))
        from python_runtime.live_events import LiveEventDispatcher  # type: ignore

        disp = LiveEventDispatcher(schedule=loaded_sched)
        assert len(disp._schedule) == 2  # only enabled=True events queued for auto-fire


def test_legacy_xml_without_trigger_or_delivery_type_loads_cleanly(tmp_path: Path):
    """Simulate legacy v2.x/v3.5 XML missing newer attributes and verify clean load."""
    legacy_xml = """<?xml version="1.0" encoding="utf-8"?>
<Project name="LegacyProj">
  <GlobalDefinitions>
    <SystemVariables>
      <Variable name="legacy_mode" type="uint8_t" default="0" />
    </SystemVariables>
  </GlobalDefinitions>
  <Tab name="LegacyLayer">
    <StateMachine layer_name="LegacyLayer">
      <States>
        <State name="Idle" initial="true" />
        <State name="Run" />
      </States>
      <Events>
        <Event name="GO" id="1" />
      </Events>
      <Transitions>
        <Transition source="Idle" event="GO" target="Run" />
      </Transitions>
    </StateMachine>
  </Tab>
</Project>
"""
    p = tmp_path / "legacy.xml"
    p.write_text(legacy_xml, encoding="utf-8")
    loaded = project_from_xml(str(p))
    tabs = loaded[0]
    gdefs = loaded[1]
    assert len(tabs) == 1
    tab_name, sm = tabs[0]
    assert tab_name == "LegacyLayer"
    assert "GO" in sm.events
    assert sm.events["GO"].delivery_type == EventDeliveryType.DIRECT
    assert any(v.name == "legacy_mode" for v in gdefs.variables)
