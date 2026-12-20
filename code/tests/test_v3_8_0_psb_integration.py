"""Tests for PowerSimBuilder v1.20.0 Event Schedule & ISR/IRQ UI integration."""

import json
import os
import sys
from pathlib import Path

import pytest

CODE_DIR = Path(__file__).resolve().parent.parent
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

from statable.global_defs import GlobalDefinitions, SystemVariable
from statable.model import Event, EventDeliveryType
from statable.psb_event_schedule import (
    PsbScheduleItem,
    build_default_schedule_from_project,
    export_psb_event_schedule,
    format_psb_irq_label,
    import_psb_event_schedule,
    validate_schedule_against_project,
)
from statable.state_machine import StateMachine


def _make_sample_project():
    sm = StateMachine()
    sm.layer_name = "DriverInput"
    sm.events["DOOR_OPEN"] = Event(
        name="DOOR_OPEN",
        delivery_type=EventDeliveryType.DIRECT,
        description="Door opened",
    )
    sm.events["DOOR_CLOSE"] = Event(
        name="DOOR_CLOSE",
        delivery_type=EventDeliveryType.QUEUE,
        description="Door closed",
    )
    gdefs = GlobalDefinitions()
    gdefs.variables.append(
        SystemVariable(name="stage_mode", type="uint8_t", default_value="1")
    )
    return [sm], gdefs


def test_psb_event_schedule_export_import_roundtrip_bom_free(tmp_path: Path):
    sms, gdefs = _make_sample_project()
    items = build_default_schedule_from_project(sms, gdefs, t_end=300.0)
    assert len(items) == 3

    out_file = tmp_path / "psb_sched.json"
    export_psb_event_schedule(out_file, items)

    raw_bytes = out_file.read_bytes()
    assert not raw_bytes.startswith(b"\xef\xbb\xbf"), "Must write BOM-free UTF-8"

    parsed_json = json.loads(raw_bytes.decode("utf-8"))
    assert len(parsed_json) == 3
    for obj in parsed_json:
        assert set(obj.keys()) == {
            "time",
            "kind",
            "target",
            "layer",
            "event",
            "port",
            "value",
            "enabled",
            "live_button",
        }

    res = import_psb_event_schedule(out_file, sms, gdefs)
    assert res.matched_count == 3
    assert res.warnings == []
    assert res.items[0].layer == "DriverInput"
    assert res.items[0].event == "DOOR_OPEN"
    assert res.items[2].kind == "global"
    assert res.items[2].port == "stage_mode"
    assert res.items[2].value == 1.0


def test_psb_event_schedule_validation_catches_unknown_symbols():
    sms, gdefs = _make_sample_project()
    bad_items = [
        PsbScheduleItem(time=10.0, kind="event", layer="NoSuchLayer", event="DOOR_OPEN"),
        PsbScheduleItem(time=20.0, kind="event", layer="DriverInput", event="UNKNOWN_EV"),
        PsbScheduleItem(time=30.0, kind="global", port="missing_var", value=2.0),
        PsbScheduleItem(time=40.0, kind="input", target="Door Open Switch", port="value", value=1.0),
    ]
    res = validate_schedule_against_project(bad_items, sms, gdefs)
    assert res.matched_count == 1  # HW input port is always accepted
    assert len(res.warnings) == 3


def test_format_psb_irq_label():
    assert format_psb_irq_label(EventDeliveryType.DIRECT, "DOOR_OPEN") == "ISR -> irq_DOOR_OPEN"
    assert format_psb_irq_label(EventDeliveryType.DOUBLE, "DOOR_OPEN") == "ISR (DOUBLE) -> irq_DOOR_OPEN"
    assert format_psb_irq_label(EventDeliveryType.QUEUE, "DOOR_CLOSE") == "SW Queue"
    assert format_psb_irq_label(EventDeliveryType.QUEUE, "DOOR_CLOSE", isr_used=True) == "SW Queue (ISR used)"


def test_gui_event_definition_and_psb_schedule_dialogs(tmp_path: Path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QComboBox

    app = QApplication.instance() or QApplication([])
    sms, gdefs = _make_sample_project()

    from statable_gui.event_definition_dialog import EventDefinitionDialog, EventEditDialog
    from statable_gui.psb_event_schedule_dialog import PsbEventScheduleDialog

    dlg = EventDefinitionDialog(sms[0], gdefs)
    assert dlg.table.columnCount() == 9
    assert dlg.table.rowCount() == 2
    assert dlg.table.item(0, 5).text() == "ISR -> irq_DOOR_OPEN"
    assert dlg.table.item(1, 5).text() == "SW Queue"

    # Inline delivery combo update changes model and ISR / PSB IRQ label
    combo = dlg.table.cellWidget(1, 4)
    assert isinstance(combo, QComboBox)
    idx_direct = combo.findData(EventDeliveryType.DIRECT)
    combo.setCurrentIndex(idx_direct)
    assert sms[0].events["DOOR_CLOSE"].delivery_type == EventDeliveryType.DIRECT
    assert dlg.table.item(1, 5).text() == "ISR -> irq_DOOR_CLOSE"
    dlg.close()

    edit_dlg = EventEditDialog(event=sms[0].events["DOOR_OPEN"], global_defs=gdefs, state_machine=sms[0])
    assert "irq_DOOR_OPEN" in edit_dlg.psb_delivery_hint.text()
    edit_dlg.close()

    sched_dlg = PsbEventScheduleDialog(sms, gdefs, t_end=300.0)
    from PySide6.QtWidgets import QDoubleSpinBox
    assert isinstance(sched_dlg.table.cellWidget(0, 2), QDoubleSpinBox)
    assert isinstance(sched_dlg.table.cellWidget(0, 4), QComboBox)
    assert isinstance(sched_dlg.table.cellWidget(0, 5), QComboBox)
    assert isinstance(sched_dlg.table.cellWidget(0, 6), QComboBox)
    assert sched_dlg.table.cellWidget(0, 5).count() == 2  # DOOR_OPEN, DOOR_CLOSE
    items = sched_dlg.get_items()
    assert len(items) == 3
    sched_dlg.close()

    # Re-opening with initial_items restores saved entries
    sched_dlg2 = PsbEventScheduleDialog(sms, gdefs, t_end=300.0, initial_items=items[:2])
    assert len(sched_dlg2.get_items()) == 2
    sched_dlg2.close()
    _ = tmp_path
    _ = app
