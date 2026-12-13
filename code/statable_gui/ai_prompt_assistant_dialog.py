# statable_gui/ai_prompt_assistant_dialog.py
"""
AI Prompt Assistant Dialog (Free Plan Web Chat + Gemini API Free Tier Hybrid).

PySide6 implementation aligned with PowerSimBuilder v1.16.0:
  - Web AI Free Plan first (ChatGPT / Gemini / Claude; zero API keys)
  - Optional Gemini API Free Tier fallback when GEMINI_API_KEY is set
  - UI language auto-linking (en / zh / ja) for prompts and quick presets
  - Free-Plan context compression with live char / token / tier indicator
  - 1-line Goal summary box + double-click / Edit... spacious multi-line
    Goal editor modal (Ctrl+Enter to confirm)
  - 2-pane Reply Extraction Preview (2a Raw AI Reply -> 2b Clean Verified Code/JSON)
  - Explicit Step 3 Apply bar naming exact destination

Pure ASCII source for CI Job 1 (tools/find_all_japanese.py).
"""
from __future__ import annotations

import webbrowser
from typing import Any, Callable, Dict, List, Optional

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from codegen.validate.ai_prompt_engine import (
    VALID_LANGS,
    VALID_MODES,
    build_free_plan_prompt,
    call_gemini_api,
    format_goal_preview,
    format_prompt_stats,
    get_preset_goals,
    parse_ai_reply,
    resolve_prompt_language,
)
from codegen.validate.change_applier import ChangeApplier
from statable.role_function_code import RoleFunctionRecord, extract_system_variables


class _GoalLineEdit(QLineEdit):
    """Single-line Goal summary input that opens the multi-line modal on double-click."""

    doubleClicked = Signal()

    def mouseDoubleClickEvent(self, event) -> None:
        self.doubleClicked.emit()
        super().mouseDoubleClickEvent(event)


class GoalEditorDialog(QDialog):
    """Spacious multi-line Goal editor modal (Enter=newline, Ctrl+Enter=OK)."""

    def __init__(self, initial_text: str = "", parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWindowTitle(self.tr("Edit AI Goal / Detailed Instructions"))
        self.resize(700, 440)
        self.setMinimumSize(520, 320)

        layout = QVBoxLayout(self)
        hint = QLabel(
            self.tr(
                "Enter your multi-line goal, thresholds, state rules, or constraints "
                "(first line shows in the summary box; press Ctrl+Enter to save):"
            )
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self.txt_multi = QPlainTextEdit()
        self.txt_multi.setObjectName("txtAiGoalMultiline")
        self.txt_multi.setFont(QFont("Consolas", 10))
        self.txt_multi.setPlainText((initial_text or "").replace("\r\n", "\n"))
        layout.addWidget(self.txt_multi, 1)

        bar = QHBoxLayout()
        self.lbl_count = QLabel("0 chars | 0 line(s)")
        bar.addWidget(self.lbl_count, 1)

        btn_clear = QPushButton(self.tr("Clear"))
        btn_clear.clicked.connect(self._clear_text)
        bar.addWidget(btn_clear)

        btn_ok = QPushButton(self.tr("OK"))
        btn_ok.setDefault(True)
        btn_ok.clicked.connect(self.accept)
        bar.addWidget(btn_ok)

        btn_cancel = QPushButton(self.tr("Cancel"))
        btn_cancel.clicked.connect(self.reject)
        bar.addWidget(btn_cancel)
        layout.addLayout(bar)

        self.txt_multi.textChanged.connect(self._update_count)
        self._update_count()

        # Ctrl+Enter shortcut to confirm multi-line Goal
        sc_ret = QShortcut(QKeySequence("Ctrl+Return"), self)
        sc_ret.activated.connect(self.accept)
        sc_ent = QShortcut(QKeySequence("Ctrl+Enter"), self)
        sc_ent.activated.connect(self.accept)

    def _clear_text(self) -> None:
        self.txt_multi.clear()
        self.txt_multi.setFocus()

    def _update_count(self) -> None:
        txt = self.txt_multi.toPlainText().replace("\r\n", "\n")
        lines = 0 if not txt else len(txt.split("\n"))
        self.lbl_count.setText(f"{len(txt)} chars | {lines} line(s)")

    def goal_text(self) -> str:
        return self.txt_multi.toPlainText().replace("\r\n", "\n")


class _GeminiWorker(QThread):
    """Background worker for optional Gemini API Free Tier execution."""

    finished_result = Signal(dict)

    def __init__(self, prompt_text: str, model: str = "gemini-4-hydrogen", parent=None):
        super().__init__(parent)
        self._prompt_text = prompt_text
        self._model = model

    def run(self) -> None:
        res = call_gemini_api(self._prompt_text, model=self._model)
        self.finished_result.emit(res)


class AiPromptAssistantDialog(QDialog):
    """Unified Free-Plan Hybrid AI Prompt & Extraction Assistant for StaTable."""

    def __init__(
        self,
        sm: Any = None,
        gd: Any = None,
        validation_result: Any = None,
        role_record: Optional[RoleFunctionRecord] = None,
        initial_mode: str = "auto",
        initial_goal: str = "",
        extra_code: str = "",
        ui_language: Optional[str] = None,
        on_apply_c: Optional[Callable[[str], None]] = None,
        on_apply_python: Optional[Callable[[str], None]] = None,
        on_apply_changes: Optional[Callable[[List[Any]], None]] = None,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.sm = sm
        self.gd = gd
        self.validation_result = validation_result
        self.role_record = role_record
        self.extra_code = extra_code or ""
        self._on_apply_c = on_apply_c
        self._on_apply_python = on_apply_python
        self._on_apply_changes = on_apply_changes

        self._full_goal_text: str = ""
        self._syncing_goal: bool = False
        self._syncing_presets: bool = False
        self._last_prompt_info: Dict[str, Any] = {}
        self._last_parsed: Dict[str, Any] = {}
        self._worker: Optional[_GeminiWorker] = None
        self._default_lang = resolve_prompt_language(ui_language)

        self.setWindowTitle(self.tr("AI Prompt Assistant (Free Plan & API)"))
        self.resize(1060, 760)
        self.setMinimumSize(860, 580)

        self._setup_ui(initial_mode)
        if initial_goal:
            self.set_goal_text(initial_goal)
        self.rebuild_prompt()

    # ------------------------------------------------------------------
    # Public accessors (useful for tests & callers)
    # ------------------------------------------------------------------
    @property
    def selected_language(self) -> str:
        return self.cmb_lang.currentText() or self._default_lang

    @property
    def current_goal_text(self) -> str:
        return self._full_goal_text

    @property
    def goal_preview_text(self) -> str:
        return self.txt_goal.text()

    @property
    def extracted_preview_text(self) -> str:
        return self.txt_extracted.toPlainText()

    @property
    def last_prompt_info(self) -> Dict[str, Any]:
        return dict(self._last_prompt_info)

    @property
    def last_parsed(self) -> Dict[str, Any]:
        return dict(self._last_parsed)

    # ------------------------------------------------------------------
    # UI Setup
    # ------------------------------------------------------------------
    def _setup_ui(self, initial_mode: str) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 8)
        root.setSpacing(6)

        # ---- Top controls: Row 1 (Mode / Lang / Slim / Validation / Stats) ----
        row1 = QHBoxLayout()
        row1.addWidget(QLabel(self.tr("Mode:")))
        self.cmb_mode = QComboBox()
        self.cmb_mode.setObjectName("cmbAiMode")
        self.cmb_mode.addItems(list(VALID_MODES))
        mode_idx = self.cmb_mode.findText(initial_mode if initial_mode in VALID_MODES else "auto")
        self.cmb_mode.setCurrentIndex(max(0, mode_idx))
        row1.addWidget(self.cmb_mode)

        row1.addWidget(QLabel(self.tr("Prompt Lang:")))
        self.cmb_lang = QComboBox()
        self.cmb_lang.setObjectName("cmbAiLang")
        self.cmb_lang.addItems(list(VALID_LANGS))
        lang_idx = self.cmb_lang.findText(self._default_lang)
        self.cmb_lang.setCurrentIndex(max(0, lang_idx))
        row1.addWidget(self.cmb_lang)

        self.chk_slim = QCheckBox(self.tr("Slim long context for Free Plan"))
        self.chk_slim.setObjectName("chkAiSlim")
        self.chk_slim.setChecked(True)
        row1.addWidget(self.chk_slim)

        has_issues = bool(
            self.validation_result is not None
            and getattr(self.validation_result, "issues", None)
        )
        self.chk_include_val = QCheckBox(self.tr("Attach validation issues"))
        self.chk_include_val.setObjectName("chkAiIncludeVal")
        self.chk_include_val.setChecked(has_issues)
        self.chk_include_val.setEnabled(has_issues)
        row1.addWidget(self.chk_include_val)

        row1.addStretch(1)

        self.lbl_stats = QLabel("~0 chars (~0 tokens)")
        self.lbl_stats.setObjectName("lblAiPromptStats")
        self.lbl_stats.setStyleSheet("font-weight: bold; color: #1b5e20;")
        row1.addWidget(self.lbl_stats)
        root.addLayout(row1)

        # ---- Top controls: Row 2 (Goal 1-line summary + Edit... + Presets + Rebuild) ----
        row2 = QHBoxLayout()
        row2.addWidget(QLabel(self.tr("Goal:")))

        self.txt_goal = _GoalLineEdit()
        self.txt_goal.setObjectName("txtAiGoal")
        self.txt_goal.setPlaceholderText(
            self.tr("Optional 1-line summary (double-click or click Edit... for multi-line details)")
        )
        self.txt_goal.setToolTip(self.tr("Double-click to open the multi-line Goal editor."))
        self.txt_goal.textChanged.connect(self._on_goal_line_changed)
        self.txt_goal.doubleClicked.connect(self.open_goal_editor_dialog)
        row2.addWidget(self.txt_goal, 1)

        self.btn_edit_goal = QPushButton(self.tr("Edit..."))
        self.btn_edit_goal.setObjectName("btnAiEditGoal")
        self.btn_edit_goal.clicked.connect(self.open_goal_editor_dialog)
        row2.addWidget(self.btn_edit_goal)

        self.cmb_presets = QComboBox()
        self.cmb_presets.setObjectName("cmbAiPresets")
        self.cmb_presets.setMinimumWidth(230)
        self.cmb_presets.currentIndexChanged.connect(self._on_preset_selected)
        row2.addWidget(self.cmb_presets)

        self.btn_rebuild = QPushButton(self.tr("Rebuild Prompt"))
        self.btn_rebuild.setObjectName("btnAiRebuild")
        self.btn_rebuild.clicked.connect(self.rebuild_prompt)
        row2.addWidget(self.btn_rebuild)
        root.addLayout(row2)

        # ---- Middle vertical splitter: Step 1 (Prompt) / Step 2 (2a | 2b Extraction) ----
        self.main_split = QSplitter(Qt.Vertical)

        # Step 1: Generated Prompt
        grp_prompt = QGroupBox(
            self.tr("1. Generated Prompt (Copy to Gemini / ChatGPT / Claude Free Plan)")
        )
        p_layout = QVBoxLayout(grp_prompt)
        self.txt_prompt = QPlainTextEdit()
        self.txt_prompt.setObjectName("txtAiPromptPreview")
        self.txt_prompt.setFont(QFont("Consolas", 9))
        p_layout.addWidget(self.txt_prompt, 1)

        p_bar = QHBoxLayout()
        self.btn_copy = QPushButton(self.tr("Copy Prompt"))
        self.btn_copy.setObjectName("btnAiCopyPrompt")
        self.btn_copy.clicked.connect(lambda: self._copy_prompt(None))
        p_bar.addWidget(self.btn_copy)

        self.btn_open_gemini = QPushButton(self.tr("Copy && Open Gemini Web"))
        self.btn_open_gemini.clicked.connect(lambda: self._copy_prompt("https://gemini.google.com/"))
        p_bar.addWidget(self.btn_open_gemini)

        self.btn_open_chatgpt = QPushButton(self.tr("Copy && Open ChatGPT"))
        self.btn_open_chatgpt.clicked.connect(lambda: self._copy_prompt("https://chatgpt.com/"))
        p_bar.addWidget(self.btn_open_chatgpt)

        self.btn_open_claude = QPushButton(self.tr("Copy && Open Claude"))
        self.btn_open_claude.clicked.connect(lambda: self._copy_prompt("https://claude.ai/"))
        p_bar.addWidget(self.btn_open_claude)

        p_bar.addStretch(1)

        self.btn_gemini_api = QPushButton(self.tr("Run Gemini API (if key set)"))
        self.btn_gemini_api.setObjectName("btnAiGeminiApi")
        self.btn_gemini_api.clicked.connect(self._run_gemini_api)
        p_bar.addWidget(self.btn_gemini_api)
        p_layout.addLayout(p_bar)
        self.main_split.addWidget(grp_prompt)

        # Step 2: 2-Pane Extraction (2a Raw AI Reply -> 2b Clean Verified Output)
        grp_reply = QGroupBox(
            self.tr("2. AI Reply -> Clean Extraction (Left: Raw chat reply | Right: Verified output to apply)")
        )
        r_layout = QVBoxLayout(grp_reply)

        r_bar = QHBoxLayout()
        self.btn_paste_extract = QPushButton(self.tr("Paste Clipboard && Extract"))
        self.btn_paste_extract.setObjectName("btnAiPasteExtract")
        self.btn_paste_extract.clicked.connect(self._paste_and_extract)
        r_bar.addWidget(self.btn_paste_extract)

        self.btn_validate = QPushButton(self.tr("Re-Extract && Validate"))
        self.btn_validate.setObjectName("btnAiValidate")
        self.btn_validate.clicked.connect(self.validate_reply)
        r_bar.addWidget(self.btn_validate)

        self.lbl_validation = QLabel(
            self.tr("Paste AI reply on the left -> extracted valid code/JSON appears on the right.")
        )
        self.lbl_validation.setObjectName("lblAiValidation")
        self.lbl_validation.setStyleSheet("color: #555555;")
        r_bar.addWidget(self.lbl_validation, 1)
        r_layout.addLayout(r_bar)

        self.reply_split = QSplitter(Qt.Horizontal)

        grp_raw = QGroupBox(self.tr("2a. Raw AI Reply (Prose / Markdown OK)"))
        raw_l = QVBoxLayout(grp_raw)
        self.txt_reply = QPlainTextEdit()
        self.txt_reply.setObjectName("txtAiReply")
        self.txt_reply.setFont(QFont("Consolas", 9))
        self.txt_reply.setPlaceholderText(
            self.tr("Paste full ChatGPT / Gemini / Claude answer here...")
        )
        raw_l.addWidget(self.txt_reply)
        self.reply_split.addWidget(grp_raw)

        grp_ext = QGroupBox(self.tr("2b. Extracted Valid Output (Will be applied -- editable)"))
        ext_l = QVBoxLayout(grp_ext)
        self.txt_extracted = QPlainTextEdit()
        self.txt_extracted.setObjectName("txtAiExtracted")
        self.txt_extracted.setFont(QFont("Consolas", 9))
        self.txt_extracted.setStyleSheet("background-color: #f7fcf8; color: #0f172a;")
        self.txt_extracted.setPlaceholderText(
            self.tr("Clean verified code or JSON extracted from the AI reply appears here before applying.")
        )
        self.txt_extracted.textChanged.connect(self._on_extracted_edited)
        ext_l.addWidget(self.txt_extracted)
        self.reply_split.addWidget(grp_ext)
        self.reply_split.setSizes([500, 500])

        r_layout.addWidget(self.reply_split, 1)
        self.main_split.addWidget(grp_reply)
        self.main_split.setSizes([310, 320])
        root.addWidget(self.main_split, 1)

        # ---- Step 3: Explicit Apply Actions Bar ----
        apply_bar = QHBoxLayout()
        self.lbl_apply_step = QLabel(self.tr("3. Apply 2b -> Target:"))
        self.lbl_apply_step.setObjectName("lblAiApplyStep")
        self.lbl_apply_step.setStyleSheet("font-weight: bold;")
        apply_bar.addWidget(self.lbl_apply_step)

        self.btn_apply = QPushButton(self.tr("Apply Extracted Output"))
        self.btn_apply.setObjectName("btnAiApply")
        self.btn_apply.setEnabled(False)
        self.btn_apply.clicked.connect(self.apply_extracted)
        apply_bar.addWidget(self.btn_apply)

        apply_bar.addStretch(1)

        btn_close = QPushButton(self.tr("Close"))
        btn_close.clicked.connect(self.accept)
        apply_bar.addWidget(btn_close)
        root.addLayout(apply_bar)

        # ---- Footer Status Bar ----
        self.lbl_status = QLabel(
            self.tr("Ready. Step 1: Copy prompt -> Step 2: Paste & extract reply -> Step 3: Apply safely.")
        )
        self.lbl_status.setObjectName("lblAiStatus")
        self.lbl_status.setStyleSheet(
            "background-color: #eaeef4; color: #2d3748; padding: 4px 8px; border-radius: 3px;"
        )
        root.addWidget(self.lbl_status)

        # Connect mode / language / checkbox changes
        self.cmb_mode.currentIndexChanged.connect(self._on_options_changed)
        self.cmb_lang.currentIndexChanged.connect(self._on_options_changed)
        self.chk_slim.toggled.connect(self.rebuild_prompt)
        self.chk_include_val.toggled.connect(self.rebuild_prompt)

        self._refresh_presets()

    # ------------------------------------------------------------------
    # Goal UI helpers
    # ------------------------------------------------------------------
    def _on_goal_line_changed(self, text: str) -> None:
        if self._syncing_goal or self.txt_goal.isReadOnly():
            return
        self._full_goal_text = text or ""
        self.txt_goal.setToolTip(
            self._full_goal_text or self.tr("Double-click to open the multi-line Goal editor.")
        )

    def set_goal_text(self, full_goal: str) -> None:
        self._full_goal_text = (full_goal or "").replace("\r\n", "\n")
        multi = "\n" in self._full_goal_text
        self._syncing_goal = True
        try:
            self.txt_goal.setText(format_goal_preview(self._full_goal_text))
            self.txt_goal.setReadOnly(multi)
            if multi:
                self.txt_goal.setStyleSheet("background-color: #fffdf0; color: #0f172a;")
            else:
                self.txt_goal.setStyleSheet("")
            self.txt_goal.setToolTip(
                self._full_goal_text or self.tr("Double-click to open the multi-line Goal editor.")
            )
        finally:
            self._syncing_goal = False

    def open_goal_editor_dialog(self) -> None:
        dlg = GoalEditorDialog(self._full_goal_text, self)
        if dlg.exec() == QDialog.Accepted:
            self.set_goal_text(dlg.goal_text())
            self.rebuild_prompt()

    def _effective_mode(self) -> str:
        m = self.cmb_mode.currentText() or "auto"
        if m != "auto":
            return m
        if self.role_record is not None:
            return "role_python" if (self.role_record.py_file and not self.role_record.c_file) else "role_c"
        return "diagnosis"

    def _refresh_presets(self) -> None:
        self._syncing_presets = True
        try:
            self.cmb_presets.clear()
            self.cmb_presets.addItem(self.tr("(Quick Preset Goal...)"))
            lang = self.selected_language
            mode = self._effective_mode()
            for item in get_preset_goals(lang, mode):
                self.cmb_presets.addItem(item)
            self.cmb_presets.setCurrentIndex(0)
        finally:
            self._syncing_presets = False

    def _on_preset_selected(self, idx: int) -> None:
        if self._syncing_presets or idx <= 0:
            return
        self.set_goal_text(self.cmb_presets.itemText(idx))
        self.rebuild_prompt()

    def _on_options_changed(self) -> None:
        self._refresh_presets()
        self.rebuild_prompt()

    # ------------------------------------------------------------------
    # Step 1: Prompt Building & Copy / API
    # ------------------------------------------------------------------
    def rebuild_prompt(self) -> Dict[str, Any]:
        info = build_free_plan_prompt(
            sm=self.sm,
            gd=self.gd,
            validation_result=self.validation_result,
            mode=self.cmb_mode.currentText() or "auto",
            goal=self._full_goal_text,
            lang=self.selected_language,
            slim=self.chk_slim.isChecked(),
            include_validation=self.chk_include_val.isChecked(),
            role_record=self.role_record,
            extra_code=self.extra_code,
        )
        self._last_prompt_info = info
        self.txt_prompt.setPlainText(info["prompt_text"])

        tier = info["free_plan_tier"]
        self.lbl_stats.setText(format_prompt_stats(info["char_count"], tier))
        color = "#1b5e20" if tier == "compact" else ("#9a6700" if tier == "medium" else "#b71c1c")
        self.lbl_stats.setStyleSheet(f"font-weight: bold; color: {color};")

        self._update_apply_bar_labels()
        self.lbl_status.setText(
            f"Prompt built (mode={info['mode_used']}, lang={info['lang']}, slim={info['slimming_applied']})."
        )
        return info

    def _copy_prompt(self, open_url: Optional[str]) -> None:
        txt = self.txt_prompt.toPlainText()
        if not txt.strip():
            return
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(txt)
        if open_url:
            try:
                webbrowser.open(open_url)
            except Exception:
                pass
            self.lbl_status.setText(f"Prompt copied! Opening {open_url}...")
        else:
            self.lbl_status.setText(
                self.tr("Prompt copied to clipboard. Paste into Gemini / ChatGPT / Claude Free Plan.")
            )

    def _run_gemini_api(self) -> None:
        prompt_text = self.txt_prompt.toPlainText()
        if not prompt_text.strip():
            return
        self.btn_gemini_api.setEnabled(False)
        self.lbl_status.setText(self.tr("Calling Gemini API (Free Tier if GEMINI_API_KEY is set)..."))
        self._worker = _GeminiWorker(prompt_text, parent=self)
        self._worker.finished_result.connect(self._on_gemini_finished)
        self._worker.start()

    def _on_gemini_finished(self, res: Dict[str, Any]) -> None:
        self.btn_gemini_api.setEnabled(True)
        if res.get("ok") and res.get("reply_text"):
            self.txt_reply.setPlainText(res["reply_text"])
            self.lbl_status.setText(self.tr("Gemini API reply received. Extracting & validating..."))
            self.validate_reply()
        else:
            err = res.get("error") or "Gemini API unavailable; use 'Copy Prompt' for Free Plan web chat."
            self.lbl_status.setText(err)

    # ------------------------------------------------------------------
    # Step 2: Paste, Extract & Validate (2a -> 2b)
    # ------------------------------------------------------------------
    def _paste_and_extract(self) -> None:
        cb = QApplication.clipboard()
        text = cb.text() if cb is not None else ""
        if not text or not text.strip():
            self.lbl_status.setText(self.tr("Clipboard is empty."))
            return
        self.txt_reply.setPlainText(text)
        self.validate_reply()

    def validate_reply(self) -> Dict[str, Any]:
        raw = self.txt_reply.toPlainText()
        mode_used = self._last_prompt_info.get("mode_used") or self._effective_mode()
        known_globals = [v.name for v in extract_system_variables(self.gd)]

        parsed = parse_ai_reply(
            reply_text=raw,
            mode=mode_used,
            sm=self.sm,
            gd=self.gd,
            target_marker=self.role_record.c_marker_name if self.role_record else "",
            target_layer=self.role_record.effective_layer if self.role_record else "",
            target_func=self.role_record.py_func_name if self.role_record else "",
            known_globals=known_globals,
        )
        self._last_parsed = parsed
        self.txt_extracted.setPlainText(parsed.get("extracted_text", ""))

        ok = bool(parsed.get("ok"))
        warnings = parsed.get("warnings") or []
        apply_kind = parsed.get("apply_kind", "empty")
        line_cnt = len(parsed.get("extracted_text", "").splitlines()) if parsed.get("extracted_text") else 0

        if not ok:
            err = parsed.get("syntax_error") or "Extraction or validation failed."
            self.lbl_validation.setText(f"[ERROR] {err}")
            self.lbl_validation.setStyleSheet("color: #b71c1c; font-weight: bold;")
            self.btn_apply.setEnabled(False)
        elif warnings:
            self.lbl_validation.setText(
                f"[WARN] Valid ({line_cnt} line(s)) -- {warnings[0]}"
            )
            self.lbl_validation.setStyleSheet("color: #9a6700; font-weight: bold;")
            self.btn_apply.setEnabled(True)
        else:
            if apply_kind == "diagnosis_changes":
                n_valid = len(parsed.get("valid_requests") or [])
                self.lbl_validation.setText(f"[OK] {n_valid} validated change(s) ready to apply")
            else:
                self.lbl_validation.setText(f"[OK] Syntax valid -- {line_cnt} clean line(s) extracted")
            self.lbl_validation.setStyleSheet("color: #1b5e20; font-weight: bold;")
            self.btn_apply.setEnabled(True)

        self._update_apply_bar_labels()
        self.lbl_status.setText(self.lbl_validation.text())
        return parsed

    def _on_extracted_edited(self) -> None:
        if not self._last_parsed or self._last_parsed.get("apply_kind") == "empty":
            return
        has_text = bool(self.txt_extracted.toPlainText().strip())
        self.btn_apply.setEnabled(has_text and bool(self._last_parsed.get("syntax_ok", False)))

    # ------------------------------------------------------------------
    # Step 3: Explicit Apply
    # ------------------------------------------------------------------
    def _update_apply_bar_labels(self) -> None:
        mode_used = self._last_prompt_info.get("mode_used") or self._effective_mode()
        target = self._last_prompt_info.get("target_label") or "Target"
        if mode_used == "role_c":
            self.lbl_apply_step.setText(f"3. Apply 2b -> {target}:")
            self.btn_apply.setText(self.tr("Apply C Role Code"))
        elif mode_used == "role_python":
            self.lbl_apply_step.setText(f"3. Apply 2b -> {target}:")
            self.btn_apply.setText(self.tr("Apply Python Role Code"))
        else:
            n_valid = len(self._last_parsed.get("valid_requests") or [])
            self.lbl_apply_step.setText(f"3. Apply 2b -> {target} ({n_valid} valid changes):")
            self.btn_apply.setText(self.tr("Apply Valid Change(s)"))

    def apply_extracted(self) -> bool:
        if not self._last_parsed:
            return False
        mode_used = self._last_prompt_info.get("mode_used") or self._effective_mode()
        code_text = self.txt_extracted.toPlainText().strip("\n")

        if mode_used == "role_c":
            if not code_text.strip():
                return False
            if self._on_apply_c is not None:
                self._on_apply_c(code_text)
                self.lbl_status.setText(self.tr("Applied extracted C role body to editor."))
                return True
            QMessageBox.information(self, self.tr("Apply C Code"), self.tr("No C editor callback attached."))
            return False

        if mode_used == "role_python":
            if not code_text.strip():
                return False
            if self._on_apply_python is not None:
                self._on_apply_python(code_text)
                self.lbl_status.setText(self.tr("Applied extracted Python role body to editor."))
                return True
            QMessageBox.information(self, self.tr("Apply Python Code"), self.tr("No Python editor callback attached."))
            return False

        # Diagnosis / design review: re-parse 2b in case user edited JSON
        reparsed = parse_ai_reply(code_text, mode=mode_used, sm=self.sm, gd=self.gd)
        valid_reqs = reparsed.get("valid_requests") or []
        if not valid_reqs:
            QMessageBox.warning(
                self,
                self.tr("No Valid Changes"),
                self.tr("No validated changes available to apply."),
            )
            return False

        if self._on_apply_changes is not None:
            self._on_apply_changes(valid_reqs)
            self.lbl_status.setText(f"Forwarded {len(valid_reqs)} validated change(s).")
            return True

        if self.sm is not None:
            applier = ChangeApplier(self.sm, self.gd)
            summary = applier.apply_all(valid_reqs)
            self.lbl_status.setText(
                f"Applied {summary['applied']} change(s) (failed: {summary['failed']})."
            )
            QMessageBox.information(
                self,
                self.tr("Apply Complete"),
                f"Applied: {summary['applied']}\nFailed: {summary['failed']}",
            )
            return summary["applied"] > 0
        return False
