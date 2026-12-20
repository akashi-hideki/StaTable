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
    assert "psb_event_schedule" not in loaded[5]


def test_regression_existing_then_added_then_reload_existing_preserves_all_data(tmp_path: Path):
    """Regression: (1) existing XML without schedule -> (2) add schedule -> (3) clear/reload existing."""
    sm, gdefs = _make_oven_driver_sm()

    # Pattern 1: Existing data (no schedule) -> save -> reload -> still no <PowerSimEventSchedule>
    p_existing = tmp_path / "existing.xml"
    project_to_xml([("DriverInput", sm)], gdefs, str(p_existing))
    assert "<PowerSimEventSchedule>" not in p_existing.read_text(encoding="utf-8")
    tabs1, gd1, _, _, _, ps1 = project_from_xml(str(p_existing))
    assert ps1.get("psb_event_schedule", []) == []
    assert len(tabs1[0][1].events) == 2
    assert len(tabs1[0][1].transitions) == 2

    # Pattern 2: Add Event Schedule (event + global + input, mixed enabled/live_button) -> save -> reload
    added_sched = [
        {
            "time": 12.5,
            "kind": "event",
            "target": "",
            "layer": "DriverInput",
            "event": "DOOR_OPEN",
            "port": "",
            "value": 1.0,
            "enabled": True,
            "live_button": True,
        },
        {
            "time": 0.0,
            "kind": "global",
            "target": "",
            "layer": "",
            "event": "",
            "port": "stage_mode",
            "value": 3.0,
            "enabled": False,
            "live_button": True,
        },
        {
            "time": 45.0,
            "kind": "input",
            "target": "Door Open Switch",
            "layer": "",
            "event": "",
            "port": "value",
            "value": 0.0,
            "enabled": True,
            "live_button": False,
        },
    ]
    p_added = tmp_path / "added.xml"
    project_to_xml(tabs1, gd1, str(p_added), project_settings={"psb_event_schedule": added_sched})
    assert "<PowerSimEventSchedule>" in p_added.read_text(encoding="utf-8")
    tabs2, gd2, _, _, _, ps2 = project_from_xml(str(p_added))
    reloaded = ps2["psb_event_schedule"]
    assert reloaded == added_sched
    # Existing SM data must be completely intact
    assert set(tabs2[0][1].events.keys()) == {"DOOR_OPEN", "DOOR_CLOSE"}
    assert len(tabs2[0][1].transitions) == 2
    assert gd2.variables[0].name == "stage_mode"

    # Pattern 3: Reload original existing data after added data -> schedule resets to empty cleanly
    tabs3, gd3, _, _, _, ps3 = project_from_xml(str(p_existing))
    assert ps3.get("psb_event_schedule", []) == []
    assert set(tabs3[0][1].events.keys()) == {"DOOR_OPEN", "DOOR_CLOSE"}
    assert len(tabs3[0][1].transitions) == 2
    _ = gd3


def test_regression_existing_sample_xml_files_load_and_roundtrip_without_schedule(tmp_path: Path):
    """Load any existing sample XMLs in repo and verify clean load + zero-schedule preservation."""
    repo_root = CODE_DIR.parent
    sample_xmls = list((repo_root / "examples").glob("**/*.xml")) if (repo_root / "examples").is_dir() else []
    for x in sample_xmls[:5]:
        tabs, gd, rf_lib, cond_lib, lit_lib, ps = project_from_xml(str(x))
        assert len(tabs) >= 1
        out_x = tmp_path / x.name
        project_to_xml(
            tabs,
            gd,
            str(out_x),
            role_function_library=rf_lib,
            condition_library=cond_lib,
            literal_library=lit_lib,
            project_settings=ps,
        )
        assert "<PowerSimEventSchedule>" not in out_x.read_text(encoding="utf-8")
