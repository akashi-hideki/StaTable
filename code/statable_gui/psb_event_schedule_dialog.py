"""PowerSimBuilder Event Schedule JSON export/import dialog for StaTable."""

from __future__ import annotations

from typing import List, Optional, Sequence

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QCompleter,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from statable.global_defs import GlobalDefinitions
from statable.psb_event_schedule import (
    PsbScheduleItem,
    build_default_schedule_from_project,
    export_psb_event_schedule,
    import_psb_event_schedule,
    validate_schedule_against_project,
)
from statable.psb_trace_coverage import compute_transition_coverage, parse_psb_irq_log
from statable.state_machine import StateMachine


class PsbIrqLogCoverageDialog(QDialog):
    """Paste or load PowerSimBuilder IRQ Log and inspect transition coverage."""

    def __init__(self, state_machines: Sequence[StateMachine], parent=None):
        super().__init__(parent)
        self.state_machines = list(state_machines)
        self.setWindowTitle(self.tr("PowerSimBuilder IRQ Log Coverage"))
        self.setMinimumSize(780, 520)

        layout = QVBoxLayout(self)
        layout.addWidget(
            QLabel(
                self.tr(
                    "Paste lines from PowerSimBuilder LivePlotMonitorForm IRQ Log "
                    "(or load a .txt/.log file) to check state-transition coverage:"
                )
            )
        )

        self.log_edit = QPlainTextEdit()
        self.log_edit.setPlaceholderText(
            "[t=30.081s] [IRQ  ] irq_DOOR_OPEN -> DriverInput:DOOR_OPEN\n"
            "[t=30.081s] [STATE] DriverInput: InIdle -> InDoorOpen"
        )
        self.log_edit.setFont(QFont("Consolas", 9))
        layout.addWidget(self.log_edit, stretch=1)

        btn_row = QHBoxLayout()
        btn_load = QPushButton(self.tr("Load Log File..."))
        btn_load.clicked.connect(self._on_load_file)
        btn_analyze = QPushButton(self.tr("Analyze Coverage"))
        btn_analyze.clicked.connect(self.analyze)
        btn_row.addWidget(btn_load)
        btn_row.addWidget(btn_analyze)
        btn_row.addStretch()
        layout.addLayout(btn_row)

        self.summary_label = QLabel("")
        self.summary_label.setFont(QFont("Segoe UI", 9, QFont.Bold))
        layout.addWidget(self.summary_label)

        self.report_edit = QPlainTextEdit()
        self.report_edit.setReadOnly(True)
        self.report_edit.setFont(QFont("Consolas", 9))
        layout.addWidget(self.report_edit, stretch=1)

        close_btn = QPushButton(self.tr("Close"))
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn, alignment=Qt.AlignRight)

    def _on_load_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, self.tr("Open PowerSimBuilder IRQ Log"), "", "Log/Text Files (*.txt *.log);;All Files (*)"
        )
        if not path:
            return
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            self.log_edit.setPlainText(f.read())
        self.analyze()

    def analyze(self) -> None:
        entries = parse_psb_irq_log(self.log_edit.toPlainText())
        rep = compute_transition_coverage(entries, self.state_machines)
        self.summary_label.setText(
            f"Transition Coverage: {rep.covered_transitions}/{rep.total_transitions} "
            f"({rep.coverage_percent:.1f}%)  |  Events fired: {len(rep.fired_events)}"
        )
        lines = [
            f"=== Covered Transitions ({len(rep.covered_list)}) ===",
            *(rep.covered_list or ["(none)"]),
            "",
            f"=== Uncovered Transitions ({len(rep.uncovered_list)}) ===",
            *(rep.uncovered_list or ["(none)"]),
            "",
            f"=== Fired Events ({len(rep.fired_events)}) ===",
            *(rep.fired_events or ["(none)"]),
            "",
            f"=== Unfired Events ({len(rep.unfired_events)}) ===",
            *(rep.unfired_events or ["(none)"]),
        ]
        if rep.unexpected_transitions:
            lines.extend(["", f"=== Unexpected Transitions ({len(rep.unexpected_transitions)}) ===", *rep.unexpected_transitions])
        self.report_edit.setPlainText("\n".join(lines))


class PsbEventScheduleDialog(QDialog):
    """Edit, validate, import, and export PowerSimBuilder v1.20.0 Event Schedule JSON."""

    def __init__(
        self,
        state_machines: Sequence[StateMachine],
        global_defs: Optional[GlobalDefinitions] = None,
        t_end: float = 300.0,
        parent=None,
    ):
        super().__init__(parent)
        self.state_machines = list(state_machines)
        self.global_defs = global_defs
        self.t_end = float(t_end if t_end > 0 else 300.0)

        self.setWindowTitle(self.tr("PowerSimBuilder Event Schedule (Export / Import)"))
        self.setMinimumSize(940, 540)

        layout = QVBoxLayout(self)

        hint = QLabel(
            self.tr(
                "Author or validate Event Schedule JSON compatible with PowerSimBuilder v1.20.0 "
                "(PSB_EVENT_SCHEDULE_FILE / EventScheduleForm)."
            )
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)

        # Toolbar
        top_bar = QHBoxLayout()
        btn_gen = QPushButton(self.tr("Generate from Project"))
        btn_gen.clicked.connect(self._on_generate)
        btn_add_ev = QPushButton(self.tr("+ Add Event"))
        btn_add_ev.clicked.connect(self._on_add_event)
        btn_add_var = QPushButton(self.tr("+ Add Variable"))
        btn_add_var.clicked.connect(self._on_add_variable)
        btn_remove = QPushButton(self.tr("- Remove"))
        btn_remove.clicked.connect(self._on_remove)
        top_bar.addWidget(btn_gen)
        top_bar.addWidget(btn_add_ev)
        top_bar.addWidget(btn_add_var)
        top_bar.addWidget(btn_remove)
        top_bar.addStretch()

        top_bar.addWidget(QLabel(self.tr("t_end (s):")))
        self.t_end_spin = QDoubleSpinBox()
        self.t_end_spin.setRange(1.0, 100000.0)
        self.t_end_spin.setValue(self.t_end)
        top_bar.addWidget(self.t_end_spin)
        layout.addLayout(top_bar)

        # Table: On | Live Btn | Time (s) | Kind | Layer | Event / Variable | Value
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(
            ["On", "Live Btn", "Time (s)", "Kind", "Layer", "Event / Variable", "Value"]
        )
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setFont(QFont("Consolas", 10))
        layout.addWidget(self.table, stretch=1)

        self.status_label = QLabel("")
        self.status_label.setStyleSheet("color: #374151;")
        layout.addWidget(self.status_label)

        # Bottom Export / Import / Close
        bottom = QHBoxLayout()
        btn_import = QPushButton(self.tr("Import JSON..."))
        btn_import.clicked.connect(self._on_import_json)
        btn_export = QPushButton(self.tr("Export JSON..."))
        btn_export.clicked.connect(self._on_export_json)
        btn_validate = QPushButton(self.tr("Validate"))
        btn_validate.clicked.connect(self._on_validate)
        btn_cov = QPushButton(self.tr("IRQ Log Coverage..."))
        btn_cov.clicked.connect(self._on_open_coverage)
        bottom.addWidget(btn_import)
        bottom.addWidget(btn_export)
        bottom.addWidget(btn_validate)
        bottom.addWidget(btn_cov)
        bottom.addStretch()

        btn_close = QPushButton(self.tr("Close"))
        btn_close.clicked.connect(self.accept)
        bottom.addWidget(btn_close)
        layout.addLayout(bottom)

        self._on_generate()

    def _layer_names(self) -> List[str]:
        out: List[str] = []
        for sm in self.state_machines:
            ln = (getattr(sm, "layer_name", "") or getattr(sm, "name", "") or "").strip()
            if ln:
                out.append(ln)
        return out

    def _event_candidates(self) -> List[str]:
        seen = set()
        out: List[str] = []
        for sm in self.state_machines:
            for name in sm.events.keys():
                if name and name not in seen:
                    seen.add(name)
                    out.append(name)
        return out

    def _var_candidates(self) -> List[str]:
        if self.global_defs is None:
            return []
        vars_seq = getattr(self.global_defs, "variables", None)
        if vars_seq is None:
            vars_seq = getattr(self.global_defs, "system_variables", []) or []
        return [
            (getattr(v, "name", "") or "").strip()
            for v in vars_seq
            if (getattr(v, "name", "") or "").strip()
        ]

    def set_items(self, items: Sequence[PsbScheduleItem]) -> None:
        self.table.setRowCount(0)
        for item in items:
            self._append_row(item)
        self._update_status()

    def _make_prefix_combo(self, candidates: Sequence[str], current_text: str) -> QComboBox:
        cmb = QComboBox()
        cmb.setEditable(True)
        cmb.setInsertPolicy(QComboBox.NoInsert)
        for c in candidates:
            cmb.addItem(c)
        completer = QCompleter(list(candidates), cmb)
        completer.setCaseSensitivity(Qt.CaseInsensitive)
        completer.setFilterMode(Qt.MatchStartsWith)
        cmb.setCompleter(completer)
        cmb.setCurrentText(current_text)
        return cmb

    def _events_for_layer(self, layer_name: str) -> List[str]:
        if layer_name:
            for sm in self.state_machines:
                ln = (getattr(sm, "layer_name", "") or getattr(sm, "name", "") or "").strip()
                if ln == layer_name:
                    return [n for n in sm.events.keys() if n]
        return self._event_candidates()

    def _refresh_target_combo(self, cmb_kind: QComboBox, cmb_layer: QComboBox, cmb_target: QComboBox) -> None:
        kind = cmb_kind.currentText().strip().lower()
        cur = cmb_target.currentText().strip()
        if kind == "global":
            cands = self._var_candidates()
            cmb_layer.setEnabled(False)
        elif kind == "input":
            cands = ["Door Open Switch.value", "OvenMcuUnit.door_pin"]
            cmb_layer.setEnabled(False)
        else:
            cands = self._events_for_layer(cmb_layer.currentText().strip())
            cmb_layer.setEnabled(True)
        cmb_target.blockSignals(True)
        cmb_target.clear()
        for c in cands:
            cmb_target.addItem(c)
        completer = QCompleter(cands, cmb_target)
        completer.setCaseSensitivity(Qt.CaseInsensitive)
        completer.setFilterMode(Qt.MatchStartsWith)
        cmb_target.setCompleter(completer)
        if cur and (cur in cands or kind == "input"):
            cmb_target.setCurrentText(cur)
        elif cands:
            cmb_target.setCurrentText(cands[0])
        else:
            cmb_target.setCurrentText(cur)
        cmb_target.blockSignals(False)

    def _append_row(self, item: PsbScheduleItem) -> None:
        row = self.table.rowCount()
        self.table.insertRow(row)

        chk_on = QCheckBox()
        chk_on.setChecked(item.enabled)
        self.table.setCellWidget(row, 0, chk_on)

        chk_live = QCheckBox()
        chk_live.setChecked(item.live_button)
        self.table.setCellWidget(row, 1, chk_live)

        spn_time = QDoubleSpinBox()
        spn_time.setRange(0.0, 100000.0)
        spn_time.setDecimals(2)
        spn_time.setSingleStep(5.0)
        spn_time.setValue(float(item.time))
        self.table.setCellWidget(row, 2, spn_time)

        cmb_kind = QComboBox()
        cmb_kind.addItems(["event", "global", "input"])
        idx = cmb_kind.findText(item.kind or "event")
        if idx >= 0:
            cmb_kind.setCurrentIndex(idx)
        self.table.setCellWidget(row, 3, cmb_kind)

        cmb_layer = self._make_prefix_combo(self._layer_names(), item.layer)
        self.table.setCellWidget(row, 4, cmb_layer)

        target_name = item.port if item.kind in ("global", "input") else item.event
        if item.kind == "input" and item.target and item.port:
            target_name = f"{item.target}.{item.port}"
        init_cands = (
            self._var_candidates()
            if item.kind == "global"
            else (self._events_for_layer(item.layer) if item.kind == "event" else ["Door Open Switch.value"])
        )
        cmb_target = self._make_prefix_combo(init_cands, target_name)
        self.table.setCellWidget(row, 5, cmb_target)

        cmb_val = self._make_prefix_combo(["0", "1", "2", "3", "180", "200"], f"{item.value:g}")
        self.table.setCellWidget(row, 6, cmb_val)

        if item.kind != "event":
            cmb_layer.setEnabled(False)

        cmb_kind.currentIndexChanged.connect(
            lambda _i: (self._refresh_target_combo(cmb_kind, cmb_layer, cmb_target), self._update_status())
        )
        cmb_layer.currentTextChanged.connect(
            lambda _t: (self._refresh_target_combo(cmb_kind, cmb_layer, cmb_target), self._update_status())
        )
        cmb_target.currentTextChanged.connect(lambda _t: self._update_status())

    def get_items(self) -> List[PsbScheduleItem]:
        out: List[PsbScheduleItem] = []
        for row in range(self.table.rowCount()):
            chk_on = self.table.cellWidget(row, 0)
            chk_live = self.table.cellWidget(row, 1)
            spn_time = self.table.cellWidget(row, 2)
            cmb_kind = self.table.cellWidget(row, 3)
            cmb_layer = self.table.cellWidget(row, 4)
            cmb_target = self.table.cellWidget(row, 5)
            cmb_val = self.table.cellWidget(row, 6)

            enabled = bool(chk_on.isChecked()) if isinstance(chk_on, QCheckBox) else True
            live_btn = bool(chk_live.isChecked()) if isinstance(chk_live, QCheckBox) else True
            t_val = float(spn_time.value()) if isinstance(spn_time, QDoubleSpinBox) else 0.0
            kind = cmb_kind.currentText().strip().lower() if isinstance(cmb_kind, QComboBox) else "event"
            layer = cmb_layer.currentText().strip() if isinstance(cmb_layer, QComboBox) else ""
            name_txt = cmb_target.currentText().strip() if isinstance(cmb_target, QComboBox) else ""
            try:
                val = float((cmb_val.currentText() if isinstance(cmb_val, QComboBox) else "1") or 1.0)
            except ValueError:
                val = 1.0

            target = ""
            event = ""
            port = ""
            if kind == "global":
                port = name_txt
            elif kind == "input":
                if "." in name_txt:
                    target, port = (p.strip() for p in name_txt.split(".", 1))
                else:
                    port = name_txt
            else:
                event = name_txt

            out.append(
                PsbScheduleItem(
                    time=t_val,
                    kind=kind,
                    target=target,
                    layer=layer,
                    event=event,
                    port=port,
                    value=val,
                    enabled=enabled,
                    live_button=live_btn,
                )
            )
        return out

    def _on_generate(self) -> None:
        items = build_default_schedule_from_project(
            self.state_machines,
            self.global_defs,
            t_end=float(self.t_end_spin.value()),
            include_globals=True,
        )
        self.set_items(items)

    def _on_add_event(self) -> None:
        layers = self._layer_names()
        events = self._event_candidates()
        self._append_row(
            PsbScheduleItem(
                time=round(float(self.t_end_spin.value()) * 0.25, 2),
                kind="event",
                layer=layers[0] if layers else "",
                event=events[0] if events else "",
                value=1.0,
                enabled=True,
                live_button=True,
            )
        )
        self._update_status()

    def _on_add_variable(self) -> None:
        vars_list = self._var_candidates()
        self._append_row(
            PsbScheduleItem(
                time=0.0,
                kind="global",
                port=vars_list[0] if vars_list else "",
                value=0.0,
                enabled=True,
                live_button=True,
            )
        )
        self._update_status()

    def _on_remove(self) -> None:
        row = self.table.currentRow()
        if row >= 0:
            self.table.removeRow(row)
            self._update_status()

    def _update_status(self) -> None:
        res = validate_schedule_against_project(
            self.get_items(), self.state_machines, self.global_defs
        )
        if res.warnings:
            self.status_label.setText(
                f"{len(res.items)} entries ({res.matched_count} matched, {len(res.warnings)} warning(s)): "
                + res.warnings[0]
            )
        else:
            self.status_label.setText(
                f"{len(res.items)} entries — all matched with current StaTable project."
            )

    def _on_open_coverage(self) -> None:
        dlg = PsbIrqLogCoverageDialog(self.state_machines, parent=self)
        dlg.exec()

    def _on_validate(self) -> None:
        res = validate_schedule_against_project(
            self.get_items(), self.state_machines, self.global_defs
        )
        self._update_status()
        if res.warnings:
            QMessageBox.warning(
                self,
                self.tr("Schedule Validation"),
                "\n".join(res.warnings[:15]),
            )
        else:
            QMessageBox.information(
                self,
                self.tr("Schedule Validation"),
                self.tr("All schedule entries match current StaTable layers, events, and variables."),
            )

    def load_from_file(self, path: str) -> None:
        res = import_psb_event_schedule(path, self.state_machines, self.global_defs)
        self.set_items(res.items)
        if res.warnings:
            self.status_label.setText(
                f"Imported {len(res.items)} entries ({len(res.warnings)} warning(s)): {res.warnings[0]}"
            )

    def save_to_file(self, path: str) -> None:
        export_psb_event_schedule(path, self.get_items())

    def _on_import_json(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            self.tr("Import PowerSimBuilder Event Schedule JSON"),
            "",
            "JSON Files (*.json);;All Files (*)",
        )
        if not path:
            return
        try:
            self.load_from_file(path)
        except Exception as exc:
            QMessageBox.critical(self, self.tr("Import Error"), str(exc))

    def _on_export_json(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self,
            self.tr("Export PowerSimBuilder Event Schedule JSON"),
            "psb_event_schedule.json",
            "JSON Files (*.json);;All Files (*)",
        )
        if not path:
            return
        try:
            self.save_to_file(path)
            self.status_label.setText(f"Exported {self.table.rowCount()} entries to {path}")
        except Exception as exc:
            QMessageBox.critical(self, self.tr("Export Error"), str(exc))
