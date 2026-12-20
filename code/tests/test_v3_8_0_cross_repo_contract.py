"""Cross-repo PowerSimBuilder contract tests and legacy XML compatibility."""

import json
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


def test_cross_repo_contract_xml_and_event_schedule_compatible_with_powersimbuilder(tmp_path: Path):
    """Verify XML attributes and optional <PowerSimEventSchedule> round-trip + zero-tag when unset."""
    sm, gdefs = _make_oven_driver_sm()

    # 1. Without schedule: NO <PowerSimEventSchedule> tag emitted (100% identical to legacy XML)
    xml_plain = tmp_path / "oven_plain.xml"
    project_to_xml([("DriverInput", sm)], gdefs, str(xml_plain))
    tree = ET.parse(xml_plain)
    root = tree.getroot()
    assert root.find("PowerSimEventSchedule") is None
    ev_elems = root.findall(".//Event")
    by_name = {e.get("name"): e for e in ev_elems}
    assert by_name["DOOR_OPEN"].get("delivery_type") == "direct"
    assert by_name["DOOR_CLOSE"].get("delivery_type") == "direct"
    var_elems = root.findall(".//SystemVariables/Variable")
    assert any(v.get("name") == "stage_mode" for v in var_elems)

    # 2. With schedule in project_settings: <PowerSimEventSchedule> round-trips in single XML
    items = build_default_schedule_from_project([sm], gdefs, t_end=100.0)
    xml_with_sched = tmp_path / "oven_with_sched.xml"
    project_to_xml(
        [("DriverInput", sm)],
        gdefs,
        str(xml_with_sched),
        project_settings={"psb_event_schedule": [it.to_dict() for it in items]},
    )
    loaded = project_from_xml(str(xml_with_sched))
    loaded_sched = loaded[5].get("psb_event_schedule", [])
    assert len(loaded_sched) == len(items)
    assert loaded_sched[0]["layer"] == "DriverInput"
    assert loaded_sched[0]["event"] == "DOOR_OPEN"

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
