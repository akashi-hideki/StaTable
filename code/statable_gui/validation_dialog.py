# statable_gui/validation_dialog.py
"""\nValidation / AI integration dialog\nPySide6 compatible\n"""

import sys
import os
import json
import logging

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'codegen'))

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QPushButton,
    QLabel, QTextEdit, QTreeWidget, QTreeWidgetItem,
    QMessageBox, QTabWidget, QWidget, QGroupBox
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor

from validate.validator import CodeGenerationValidator
from validate.prompt_generator import AIPromptGenerator
from validate.response_parser import AIResponseParser
from validate.response_validator import ResponseValidator
from validate.change_applier import ChangeApplier
from validate.clipboard_manager import ClipboardManager
from validate.models import ValidationResult
from .ai_prompt_assistant_dialog import AiPromptAssistantDialog

logging.basicConfig(level=logging.WARNING, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger("validation_dialog")


class ValidationDialog(QDialog):
    """Validation / AI integration dialog"""
    
    def __init__(self, sm, gd, parent=None):
        super().__init__(parent)
        self.sm = sm
        self.gd = gd
        self.validator = CodeGenerationValidator()
        self.prompt_generator = AIPromptGenerator()
        self.response_parser = AIResponseParser()
        self.response_validator = ResponseValidator()
        self.clipboard = ClipboardManager()
        self.validation_result = None
        self.parsed_changes = []
        self.validation_outcome = None
        
        self.setWindowTitle(self.tr("Pre-generation validation / AI diagnosis"))
        self.setMinimumSize(900, 700)
        
        self._setup_ui()
        self._run_validation()
    
    def _setup_ui(self):
        """Build UI"""
        main_layout = QVBoxLayout(self)
        
        # Tab widget
        self.tab_widget = QTabWidget()
        main_layout.addWidget(self.tab_widget)
        
        # ===== Validation result tab =====
        self.validation_tab = QWidget()
        self._setup_validation_tab()
        self.tab_widget.addTab(self.validation_tab, self.tr("1) Validation result"))
        
        # ===== AI prompt tab =====
        self.prompt_tab = QWidget()
        self._setup_prompt_tab()
        self.tab_widget.addTab(self.prompt_tab, self.tr("2) AI prompt"))
        
        # ===== AI answer tab =====
        self.response_tab = QWidget()
        self._setup_response_tab()
        self.tab_widget.addTab(self.response_tab, self.tr("3) AI answer intake"))
        
        # ===== Change list tab =====
        self.changes_tab = QWidget()
        self._setup_changes_tab()
        self.tab_widget.addTab(self.changes_tab, self.tr("4) Change list / apply"))
        
        # Close button
        button_layout = QHBoxLayout()
        close_btn = QPushButton(self.tr("Close"))
        close_btn.clicked.connect(self.accept)
        button_layout.addStretch()
        button_layout.addWidget(close_btn)
        main_layout.addLayout(button_layout)
    
    def _setup_validation_tab(self):
        """Set up the validation result tab"""
        layout = QVBoxLayout(self.validation_tab)
        
        # Summary label
        self.summary_label = QLabel(self.tr(""))
        self.summary_label.setStyleSheet("font-weight: bold; font-size: 14px;")
        layout.addWidget(self.summary_label)
        
        # Problem list
        self.issue_tree = QTreeWidget()
        self.issue_tree.setHeaderLabels(["Severity", "Category", "Message", "Target", "Suggested fix"])
        self.issue_tree.setColumnWidth(0, 80)
        self.issue_tree.setColumnWidth(1, 100)
        self.issue_tree.setColumnWidth(2, 300)
        self.issue_tree.setColumnWidth(3, 100)
        self.issue_tree.setColumnWidth(4, 300)
        layout.addWidget(self.issue_tree)
        
        # Re-validate + Free-Plan AI Prompt Assistant buttons
        btn_row = QHBoxLayout()
        revalidate_btn = QPushButton(self.tr("Re-validate"))
        revalidate_btn.clicked.connect(self._run_validation)
        btn_row.addWidget(revalidate_btn)

        ai_assist_btn = QPushButton(self.tr("Open AI Prompt Assistant (Free Plan)..."))
        ai_assist_btn.clicked.connect(self._open_free_plan_assistant)
        btn_row.addWidget(ai_assist_btn)
        layout.addLayout(btn_row)
    
    def _setup_prompt_tab(self):
        """Set up the AI prompt tab"""
        layout = QVBoxLayout(self.prompt_tab)
        
        # Description label
        info_label = QLabel(
            self.tr("Perform AI diagnosis with the following steps:\n"
            "1. Click \"Copy\" button to copy the prompt to the clipboard\n"
            "2. Paste into ChatGPT or similar and ask\n"
            "3. Copy the AI answer\n"
            "4. Paste the answer in the \"AI answer intake\" tab")
        )
        info_label.setWordWrap(True)
        layout.addWidget(info_label)
        
        # Copy + Free-Plan Assistant buttons
        prompt_btns = QHBoxLayout()
        copy_btn = QPushButton(self.tr("Copy prompt"))
        copy_btn.clicked.connect(self._copy_prompt)
        prompt_btns.addWidget(copy_btn)

        free_plan_btn = QPushButton(self.tr("AI Prompt Assistant (Free Plan / Slim / 2-Pane)..."))
        free_plan_btn.clicked.connect(self._open_free_plan_assistant)
        prompt_btns.addWidget(free_plan_btn)
        layout.addLayout(prompt_btns)
        
        # Prompt preview
        self.prompt_preview = QTextEdit()
        self.prompt_preview.setReadOnly(True)
        layout.addWidget(self.prompt_preview)
    
    def _setup_response_tab(self):
        """Set up the AI answer tab"""
        layout = QVBoxLayout(self.response_tab)
        
        # Paste button
        paste_btn = QPushButton(self.tr("Paste from clipboard"))
        paste_btn.clicked.connect(self._paste_response)
        layout.addWidget(paste_btn)
        
        # Answer input
        self.response_edit = QTextEdit()
        self.response_edit.setPlaceholderText(self.tr("Paste the AI answer here"))
        layout.addWidget(self.response_edit)
        
        # Parse button
        parse_btn = QPushButton(self.tr("Parse the answer and generate a change list"))
        parse_btn.clicked.connect(self._parse_response)
        layout.addWidget(parse_btn)
    
    def _setup_changes_tab(self):
        """Set up the change list tab"""
        layout = QVBoxLayout(self.changes_tab)
        
        # Change list
        self.change_tree = QTreeWidget()
        self.change_tree.setHeaderLabels([
            "Selection", "Action", "Parameter", "Reason",
            "Priority", "Confidence", "Status",
        ])
        self.change_tree.setColumnWidth(0, 50)
        self.change_tree.setColumnWidth(1, 150)
        self.change_tree.setColumnWidth(2, 340)
        self.change_tree.setColumnWidth(3, 220)
        self.change_tree.setColumnWidth(4, 80)
        self.change_tree.setColumnWidth(5, 80)
        self.change_tree.setColumnWidth(6, 200)
        layout.addWidget(self.change_tree)
        
        # Apply button
        apply_btn = QPushButton(self.tr("Apply selected changes"))
        apply_btn.clicked.connect(self._apply_changes)
        layout.addWidget(apply_btn)
    
    def _run_validation(self):
        """Run validation"""
        logger.debug("_run_validation started")
        self.validation_result = self.validator.validate(self.sm, self.gd)
        
        # Summary update
        summary = (f"Error: {self.validation_result.error_count} | "
                  f"Warning: {self.validation_result.warning_count} | "
                  f"Info: {self.validation_result.info_count}")
        self.summary_label.setText(summary)
        
        # Problem list update
        self.issue_tree.clear()
        severity_colors = {
            'error': QColor(200, 0, 0),      # Red
            'warning': QColor(200, 150, 0),  # Orange
            'info': QColor(0, 0, 200),       # Blue
        }
        
        for issue in self.validation_result.issues:
            item = QTreeWidgetItem([
                issue.severity.value.upper(),
                issue.category,
                issue.message,
                issue.target,
                issue.suggestion,
            ])
            # Severity-based coloring
            color = severity_colors.get(issue.severity.value, QColor(0, 0, 0))
            item.setForeground(0, color)
            self.issue_tree.addTopLevelItem(item)
        
        # Prompt generation
        prompt = self.prompt_generator.generate_diagnosis_prompt(
            self.sm, self.gd, self.validation_result
        )
        self.prompt_preview.setPlainText(prompt)
        
        logger.debug(f"_run_validation completed: {summary}")
    
    def _copy_prompt(self):
        """Copy prompt to clipboard"""
        prompt = self.prompt_generator.generate_diagnosis_prompt(
            self.sm, self.gd, self.validation_result
        )
        if self.clipboard.copy_to_clipboard(prompt):
            QMessageBox.information(self, self.tr("Copy complete"),
                self.tr("Prompt copied to clipboard.\n"
                "Please paste into ChatGPT or similar and ask."))
        else:
            QMessageBox.warning(self, self.tr("Error"), self.tr("Failed to copy to clipboard."))
    
    def _paste_response(self):
        """Paste AI answer from clipboard"""
        text = self.clipboard.get_from_clipboard()
        if text:
            self.response_edit.setPlainText(text)
        else:
            QMessageBox.warning(self, self.tr("Warning"), self.tr("Clipboard is empty."))
    
    def _parse_response(self):
        """Parse AI answer"""
        text = self.response_edit.toPlainText()
        if not text.strip():
            QMessageBox.warning(self, self.tr("Warning"), self.tr("AI answer is empty."))
            return
        
        parsed = self.response_parser.parse(text)
        self.validation_outcome = self.response_validator.validate(
            parsed, self.sm, self.gd
        )
        outcome = self.validation_outcome
        self.parsed_changes = list(outcome.valid_requests)

        # Show change list (valid requests checkable, invalid disabled)
        self.change_tree.clear()
        for change in self.parsed_changes:
            item = QTreeWidgetItem()
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(0, Qt.Checked)
            item.setText(1, change.action.value)
            item.setText(2, json.dumps(change.params, ensure_ascii=False))
            item.setText(3, change.reason)
            item.setText(4, getattr(change, 'priority', 'medium'))
            item.setText(5, f"{getattr(change, 'confidence', 1.0):.2f}")
            item.setText(6, "OK")
            self.change_tree.addTopLevelItem(item)

        for req, reason in outcome.invalid_requests:
            item = QTreeWidgetItem()
            item.setFlags(Qt.ItemIsEnabled)
            item.setText(0, "")
            item.setText(1, req.action.value)
            item.setText(2, json.dumps(req.params, ensure_ascii=False))
            item.setText(3, req.reason)
            item.setText(4, getattr(req, 'priority', 'medium'))
            item.setText(5, f"{getattr(req, 'confidence', 1.0):.2f}")
            item.setText(6, f"EXCLUDED: {reason}")
            self.change_tree.addTopLevelItem(item)

        # Switch the tab to the change list
        self.tab_widget.setCurrentIndex(3)

        n_ok = len(outcome.valid_requests)
        n_ng = len(outcome.invalid_requests)
        msg = f"Parsed {len(parsed)} change(s).\nValid: {n_ok}   Excluded: {n_ng}"
        if outcome.warnings:
            msg += "\n\nWarnings:\n" + "\n".join(f"  * {w}" for w in outcome.warnings)
        QMessageBox.information(self, self.tr("Parse complete"), msg)

    def _open_free_plan_assistant(self):
        """Launch the unified Free-Plan AI Prompt Assistant linked to current validation."""
        def _on_apply(valid_reqs):
            applier = ChangeApplier(self.sm, self.gd)
            result = applier.apply_all(valid_reqs)
            QMessageBox.information(
                self,
                self.tr("Apply complete"),
                f"{result['applied']} change(s) applied.\nFailed: {result['failed']} item(s)",
            )
            self._run_validation()

        dlg = AiPromptAssistantDialog(
            sm=self.sm,
            gd=self.gd,
            validation_result=self.validation_result,
            initial_mode="diagnosis",
            on_apply_changes=_on_apply,
            parent=self,
        )
        dlg.exec()
    
    def _apply_changes(self):
        """Apply selected changes"""
        selected_changes = []
        for i in range(self.change_tree.topLevelItemCount()):
            item = self.change_tree.topLevelItem(i)
            if i < len(self.parsed_changes) and item.checkState(0) == Qt.Checked:
                selected_changes.append(self.parsed_changes[i])
        
        if not selected_changes:
            QMessageBox.warning(self, self.tr("Warning"), self.tr("No changes selected for applying."))
            return
        
        applier = ChangeApplier(self.sm, self.gd)
        result = applier.apply_all(selected_changes)
        
        QMessageBox.information(self, self.tr("Apply complete"),
            f"{result['applied']} change(s) applied.\n"
            f"Failed: {result['failed']} item(s)")
        
        # Re-validate
        self._run_validation()


def show_validation_dialog(sm, gd, parent=None):
    """Helper function to show the validation dialog"""
    dialog = ValidationDialog(sm, gd, parent)
    dialog.exec()