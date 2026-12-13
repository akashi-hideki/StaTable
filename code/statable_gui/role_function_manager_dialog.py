# statable_gui/role_function_manager_dialog.py
"""
Role Function Workbench Dialog for StaTable (v3.7.0).

Block-First Integrated Workbench with Large Live Full C Function Preview:
  - Left pane: Cross-layer Role Function list (non-collapsible, plus "Float List /
    Dock List" toggle to maximize editor width).
  - Right pane (2 tabs):
      1. C Workbench (Blocks & Live Full Function):
         - Compact 1-row function metadata strip (Name / Layer / Description / Save Meta).
         - Left column (~40%):
             * Top (~45% height): Tall Block Outline list (Row 0 = editable top
               `[Locals]` declarations + Rows 1..N = Processing Blocks, 80-100% visible,
               with +Add, Preset, Up/Down, Remove, and Sync Locals).
             * Bottom (~55% height): Active Block / `[Locals]` editor with right-click
               Symbol Insertion menu (SystemVariables, Events, Literals, Context) and
               "AI Fill Block...".
         - Right column (~60% width, FULL height):
             * Large Live Full C Function Preview updating on every edit, with
               active-block / `[Locals]` line highlighting, auto-detected local pointer
               declarations, Copy Full, Validate C, AI Prompt (Full), and Save C Body
               (which automatically collects/hoists additional local variables into the
               top editable `[Locals]` section before writing).
      2. Python Reference (PowerSimBuilder -- Read-Only):
         - Displays linked PowerSimBuilder `*_powersim.py` or `.psbrole.json`
           with "Draft C from Python (Offline)" and "Port Python -> C with AI...".

Pure ASCII source for CI Job 1 (tools/find_all_japanese.py).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from PySide6.QtCore import QModelIndex, QPoint, QSettings, Qt
from PySide6.QtGui import QColor, QFont, QTextCursor, QTextFormat
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QStyledItemDelegate,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from statable.model import RoleFunction as ModelRoleFunction
from statable.role_function_code import (
    BLOCK_OUTLINE_PRESETS,
    CBuildCheckResult,
    CBuildDiagnostic,
    CodeBlock,
    RoleFunctionRecord,
    SystemVarMeta,
    build_full_c_function_with_active_span,
    c_event_enum_name,
    check_c_build_syntax,
    collect_and_hoist_c_locals,
    collect_role_function_records,
    compose_c_user_structure,
    convert_python_to_c_snippet,
    delete_role_function_from_project,
    detect_referenced_c_symbols,
    export_psbrole_pack,
    extract_system_variables,
    load_psbrole_pack,
    map_c_user_line_to_full_preview_line,
    parse_c_user_structure,
    remove_void_suppression,
    strip_c_void_suppressions,
    sync_role_function_to_project,
    validate_c_snippet,
    write_c_role_body,
)
from .ai_prompt_assistant_dialog import AiPromptAssistantDialog


def _make_non_expanding_label(text: str = "") -> QLabel:
    """Create a QLabel that never forces its parent splitter pane wider than available."""
    lbl = QLabel(text)
    lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    return lbl


class _BlockTitleDelegate(QStyledItemDelegate):
    """Inline editor delegate for lst_c_blocks: edits pure block title stored in Qt.UserRole."""

    def __init__(self, on_renamed: Callable[[int, str], None], parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._on_renamed = on_renamed

    def createEditor(self, parent: QWidget, option: Any, index: QModelIndex) -> QWidget:
        editor = QLineEdit(parent)
        editor.setPlaceholderText("Block name...")
        return editor

    def setEditorData(self, editor: QWidget, index: QModelIndex) -> None:
        if isinstance(editor, QLineEdit):
            raw_title = index.data(Qt.UserRole)
            editor.setText(str(raw_title or ""))
            editor.selectAll()

    def setModelData(self, editor: QWidget, model: Any, index: QModelIndex) -> None:
        if isinstance(editor, QLineEdit):
            self._on_renamed(index.row(), editor.text().strip())


class _FloatingListDialog(QDialog):
    """Floating container window hosting the Role Function list when detached."""

    def __init__(self, on_redock: Callable[[], None], parent: Optional[QWidget] = None):
        super().__init__(parent, Qt.Tool)
        self._on_redock = on_redock
        self.setWindowTitle(self.tr("Role Functions (Floating List)"))
        self.resize(360, 680)
        self.setMinimumSize(250, 360)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(6, 6, 6, 6)

    def set_content_widget(self, widget: QWidget) -> None:
        self._layout.addWidget(widget)

    def closeEvent(self, event) -> None:
        self._on_redock()
        event.accept()


class RoleFunctionManagerDialog(QDialog):
    """Block-first Role Function C workbench with large live Full Function Preview."""

    PSB_SETTINGS_KEY = "psb/last_source_path"
    LOCALS_ROW = 0  # Row 0 in lst_c_blocks is always the editable top [Locals] section

    def __init__(
        self,
        layers: Sequence[Tuple[str, Any]],
        global_defs: Any = None,
        role_function_library: Any = None,
        literal_library: Any = None,
        c_output_dir: str = "",
        py_controller_file: str = "",
        on_modified: Optional[Callable[[], None]] = None,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.setWindowFlags(
            self.windowFlags()
            | Qt.WindowMaximizeButtonHint
            | Qt.WindowMinimizeButtonHint
        )
        self.layers: List[Tuple[str, Any]] = list(layers or [])
        self.global_defs = global_defs
        self.role_function_library = role_function_library
        self.literal_library = literal_library
        self.c_output_dir = c_output_dir or ""
        self.py_controller_file = py_controller_file or self._load_saved_psb_path()
        self._on_modified = on_modified

        self.records: List[RoleFunctionRecord] = []
        self.filtered_records: List[RoleFunctionRecord] = []
        self.sys_vars: List[SystemVarMeta] = extract_system_variables(global_defs)
        self._var_map: Dict[str, SystemVarMeta] = {v.name: v for v in self.sys_vars}
        self._selected: Optional[RoleFunctionRecord] = None
        self._raw_c_body_cache: str = ""
        self._modified: bool = False

        self._syncing_blocks: bool = False
        self._c_locals: str = ""
        self._c_blocks: List[CodeBlock] = [CodeBlock(title="Main")]
        self._active_list_row: int = 1  # 0 = [Locals], 1..N = Block 1..N
        self._c_dirty: bool = False
        self._closing_confirmed: bool = False
        self._c_error_diagnostics: List[CBuildDiagnostic] = []

        self._floating_list_dlg: Optional[_FloatingListDialog] = None
        self._is_list_floating: bool = False
        self._dark_mode: bool = self.palette().window().color().lightness() < 128

        self.setWindowTitle(self.tr("Role Function Workbench & C Editor"))
        self.resize(1440, 840)
        self.setMinimumSize(1020, 640)

        self._setup_ui()
        self.refresh_all()

    def _theme_color(self, light_hex: str, dark_hex: str) -> str:
        return dark_hex if self._dark_mode else light_hex

    @property
    def is_modified(self) -> bool:
        return self._modified

    @property
    def is_list_floating(self) -> bool:
        return self._is_list_floating

    # ------------------------------------------------------------------
    # Persistent PowerSimBuilder Source Path
    # ------------------------------------------------------------------
    @classmethod
    def _load_saved_psb_path(cls) -> str:
        try:
            settings = QSettings("StaTable", "StaTable")
            val = str(settings.value(cls.PSB_SETTINGS_KEY, "") or "")
            if val and Path(val).is_file():
                return val
        except Exception:
            pass
        return ""

    @classmethod
    def _save_psb_path(cls, path: str) -> None:
        try:
            settings = QSettings("StaTable", "StaTable")
            settings.setValue(cls.PSB_SETTINGS_KEY, path or "")
        except Exception:
            pass

    # ------------------------------------------------------------------
    # UI Construction
    # ------------------------------------------------------------------
    def _setup_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(8, 6, 8, 6)
        root.setSpacing(5)

        # ---- Top Toolbar: Filter + Float List + Add/Delete + Role Pack ----
        top_bar = QHBoxLayout()
        top_bar.setSpacing(5)
        self.txt_search = QLineEdit()
        self.txt_search.setObjectName("txtRoleSearch")
        self.txt_search.setPlaceholderText(self.tr("Search function / description..."))
        self.txt_search.textChanged.connect(self._apply_filters)
        top_bar.addWidget(self.txt_search, 1)

        self.cmb_layer_filter = QComboBox()
        self.cmb_layer_filter.setObjectName("cmbRoleLayerFilter")
        self.cmb_layer_filter.setMinimumWidth(130)
        self.cmb_layer_filter.currentIndexChanged.connect(self._apply_filters)
        top_bar.addWidget(self.cmb_layer_filter)

        self.chk_stubs_only = QCheckBox(self.tr("Stubs only"))
        self.chk_stubs_only.setObjectName("chkRoleStubsOnly")
        self.chk_stubs_only.toggled.connect(self._apply_filters)
        top_bar.addWidget(self.chk_stubs_only)

        self.btn_float_list = QPushButton(self.tr("Float List"))
        self.btn_float_list.setObjectName("btnFloatRoleList")
        self.btn_float_list.setToolTip(
            self.tr("Detach Role Function list into a floating window to maximize the Full Function view")
        )
        self.btn_float_list.clicked.connect(self.toggle_float_list)
        top_bar.addWidget(self.btn_float_list)

        btn_add = QPushButton(self.tr("+ New Role"))
        btn_add.setObjectName("btnRoleAdd")
        btn_add.clicked.connect(self._on_add_role)
        top_bar.addWidget(btn_add)

        btn_del = QPushButton(self.tr("Delete"))
        btn_del.setObjectName("btnRoleDelete")
        btn_del.clicked.connect(self._on_delete_role)
        top_bar.addWidget(btn_del)

        self.btn_pack = QPushButton(self.tr("Role Pack..."))
        self.btn_pack.setObjectName("btnRolePack")
        pack_menu = QMenu(self)
        pack_menu.addAction(self.tr("Export .psbrole.json..."), self._on_export_pack)
        pack_menu.addAction(self.tr("Import .psbrole.json..."), self._on_import_pack)
        self.btn_pack.setMenu(pack_menu)
        top_bar.addWidget(self.btn_pack)
        root.addLayout(top_bar)

        # ---- Source Bar: C Output Folder & PowerSimBuilder Link ----
        src_bar = QHBoxLayout()
        src_bar.setSpacing(5)
        self.lbl_c_dir = _make_non_expanding_label("C Dir: (not set)")
        self.lbl_c_dir.setStyleSheet("color: #444;")
        src_bar.addWidget(self.lbl_c_dir, 1)

        btn_c_dir = QPushButton(self.tr("Locate C Folder..."))
        btn_c_dir.clicked.connect(self._on_locate_c_dir)
        src_bar.addWidget(btn_c_dir)

        self.lbl_py_file = _make_non_expanding_label("PowerSimBuilder: (not linked)")
        self.lbl_py_file.setStyleSheet("color: #444;")
        src_bar.addWidget(self.lbl_py_file, 1)

        btn_py_file = QPushButton(self.tr("Link PowerSimBuilder..."))
        btn_py_file.clicked.connect(self._on_locate_psb_source)
        src_bar.addWidget(btn_py_file)

        btn_reload = QPushButton(self.tr("Reload"))
        btn_reload.clicked.connect(self.refresh_all)
        src_bar.addWidget(btn_reload)
        root.addLayout(src_bar)

        # ---- Main Horizontal Splitter: [Left Function List] | [Right Workbench Tabs] ----
        self.main_splitter = QSplitter(Qt.Horizontal)
        self.main_splitter.setChildrenCollapsible(False)

        # Left pane: Compact, non-collapsible Role Function list
        self.left_panel = QWidget()
        self.left_panel.setMinimumWidth(240)
        left_l = QVBoxLayout(self.left_panel)
        left_l.setContentsMargins(0, 0, 0, 0)

        self.table = QTableWidget(0, 4)
        self.table.setObjectName("tblRoleFunctions")
        self.table.setHorizontalHeaderLabels([
            self.tr("Function"),
            self.tr("Layer"),
            self.tr("C"),
            self.tr("PSB"),
        ])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.table.currentCellChanged.connect(self._on_row_selected)
        left_l.addWidget(self.table, 1)

        self.lbl_progress = _make_non_expanding_label("Total: 0 | C Impl: 0/0 | PSB Ref: 0/0")
        self.lbl_progress.setObjectName("lblRoleProgress")
        self.lbl_progress.setStyleSheet("color: #555; padding: 2px;")
        left_l.addWidget(self.lbl_progress)
        self.main_splitter.addWidget(self.left_panel)

        # Right pane: 2 clean tabs (Integrated C Workbench + PowerSimBuilder Python Reference)
        self.right_panel = QWidget()
        self.right_panel.setMinimumWidth(680)
        right_l = QVBoxLayout(self.right_panel)
        right_l.setContentsMargins(2, 0, 0, 0)
        right_l.setSpacing(4)

        self.editor_tabs = QTabWidget()
        self.editor_tabs.setObjectName("tabRoleEditor")
        self._setup_c_workbench_tab()
        self._setup_py_ref_tab()
        right_l.addWidget(self.editor_tabs, 1)
        self.main_splitter.addWidget(self.right_panel)

        self.main_splitter.setStretchFactor(0, 0)
        self.main_splitter.setStretchFactor(1, 1)
        self.main_splitter.setSizes([270, 1150])
        root.addWidget(self.main_splitter, 1)

        # ---- Footer Status & Close ----
        footer = QHBoxLayout()
        self.lbl_status = _make_non_expanding_label(self.tr("Ready."))
        self.lbl_status.setObjectName("lblRoleStatus")
        self.lbl_status.setStyleSheet(
            "background-color: #eaeef4; color: #2d3748; padding: 4px 8px; border-radius: 3px;"
        )
        footer.addWidget(self.lbl_status, 1)

        btn_close = QPushButton(self.tr("Check && Close"))
        btn_close.setObjectName("btnCloseRoleDialog")
        btn_close.setToolTip(
            self.tr("Run C build syntax check before closing this dialog")
        )
        btn_close.clicked.connect(self._on_request_close)
        footer.addWidget(btn_close)
        root.addLayout(footer)

    # ------------------------------------------------------------------
    # Tab 1: Integrated C Workbench (Blocks Left + LARGE Full Function Right)
    # ------------------------------------------------------------------
    def _setup_c_workbench_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(5)

        # ---- Compact 1-row Function Metadata Strip ----
        meta_row = QHBoxLayout()
        meta_row.setSpacing(5)
        meta_row.addWidget(QLabel(self.tr("Name:")))
        self.ed_name = QLineEdit()
        self.ed_name.setObjectName("edRoleName")
        self.ed_name.setMaximumWidth(200)
        meta_row.addWidget(self.ed_name)

        meta_row.addWidget(QLabel(self.tr("Layer:")))
        self.cmb_ns = QComboBox()
        self.cmb_ns.setObjectName("cmbRoleNamespace")
        self.cmb_ns.setEditable(True)
        self.cmb_ns.setMinimumWidth(115)
        self.cmb_ns.setMaximumWidth(160)
        meta_row.addWidget(self.cmb_ns)

        meta_row.addWidget(QLabel(self.tr("Desc:")))
        self.ed_desc = QLineEdit()
        self.ed_desc.setObjectName("edRoleDesc")
        self.ed_desc.setPlaceholderText(self.tr("Role function description..."))
        meta_row.addWidget(self.ed_desc, 1)

        self.btn_save_meta = QPushButton(self.tr("Save Meta"))
        self.btn_save_meta.setObjectName("btnSaveRoleMeta")
        self.btn_save_meta.clicked.connect(self._on_save_metadata)
        meta_row.addWidget(self.btn_save_meta)
        layout.addLayout(meta_row)

        self.lbl_called_by = _make_non_expanding_label("")
        self.lbl_called_by.setStyleSheet(
            f"color: {self._theme_color('#475569', '#cbd5e1')}; font-size: 11px;"
        )
        layout.addWidget(self.lbl_called_by)

        # ---- Main Workbench Split: [Left: Block List + Active Editor (40%)] | [Right: LARGE Full Function (60%)] ----
        self.workbench_split = QSplitter(Qt.Horizontal)
        self.workbench_split.setChildrenCollapsible(False)

        # === Left Column: Block List (top, tall!) + Active Block/Locals Editor (bottom) ===
        left_col = QWidget()
        left_col.setMinimumWidth(360)
        left_col_l = QVBoxLayout(left_col)
        left_col_l.setContentsMargins(0, 0, 2, 0)
        left_col_l.setSpacing(4)

        self.left_wb_split = QSplitter(Qt.Vertical)
        self.left_wb_split.setChildrenCollapsible(False)

        # -- Top-Left: Tall Processing Block List (80-100% visible) --
        blk_panel = QWidget()
        blk_l = QVBoxLayout(blk_panel)
        blk_l.setContentsMargins(0, 0, 0, 0)
        blk_l.setSpacing(3)

        blk_hdr = QHBoxLayout()
        blk_hdr.setSpacing(3)
        self.lbl_blocks_progress = _make_non_expanding_label("1. Block Outline (0/1 filled)")
        self.lbl_blocks_progress.setObjectName("lblCBlocksProgress")
        self.lbl_blocks_progress.setStyleSheet(
            f"font-weight: bold; color: {self._theme_color('#1e293b', '#f1f5f9')};"
        )
        blk_hdr.addWidget(self.lbl_blocks_progress, 1)
        blk_l.addLayout(blk_hdr)

        blk_btns = QHBoxLayout()
        blk_btns.setSpacing(3)
        btn_add_blk = QPushButton(self.tr("+ Add Block"))
        btn_add_blk.setObjectName("btnAddCBlock")
        btn_add_blk.clicked.connect(self._on_add_c_block)
        blk_btns.addWidget(btn_add_blk)

        self.btn_blk_preset = QPushButton(self.tr("Preset..."))
        self.btn_blk_preset.setObjectName("btnCBlockPreset")
        preset_menu = QMenu(self)
        for pname in BLOCK_OUTLINE_PRESETS:
            preset_menu.addAction(
                pname,
                lambda _c=False, pn=pname: self.apply_c_block_preset(pn),
            )
        self.btn_blk_preset.setMenu(preset_menu)
        blk_btns.addWidget(self.btn_blk_preset)

        btn_blk_up = QPushButton(self.tr("Up"))
        btn_blk_up.clicked.connect(lambda: self._move_c_block(-1))
        blk_btns.addWidget(btn_blk_up)

        btn_blk_dn = QPushButton(self.tr("Down"))
        btn_blk_dn.clicked.connect(lambda: self._move_c_block(1))
        blk_btns.addWidget(btn_blk_dn)

        btn_blk_del = QPushButton(self.tr("Del"))
        btn_blk_del.clicked.connect(self._on_remove_c_block)
        blk_btns.addWidget(btn_blk_del)
        blk_btns.addStretch(1)
        blk_l.addLayout(blk_btns)

        self.lst_c_blocks = QListWidget()
        self.lst_c_blocks.setObjectName("lstCBlocks")
        self.lst_c_blocks.setFont(QFont("Consolas", 9))
        self.lst_c_blocks.setToolTip(
            self.tr("Double-click or press F2 on a block to rename it directly. Row 0 [Locals] auto-collects local variables.")
        )
        self.lst_c_blocks.setEditTriggers(
            QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed
        )
        self._block_title_delegate = _BlockTitleDelegate(self.rename_c_block, self.lst_c_blocks)
        self.lst_c_blocks.setItemDelegate(self._block_title_delegate)
        self.lst_c_blocks.setContextMenuPolicy(Qt.CustomContextMenu)
        self.lst_c_blocks.customContextMenuRequested.connect(self._on_block_list_context_menu)
        self.lst_c_blocks.currentRowChanged.connect(self._on_c_block_selected)
        blk_l.addWidget(self.lst_c_blocks, 1)
        self.left_wb_split.addWidget(blk_panel)

        # -- Bottom-Left: Active Block / [Locals] Editor --
        edit_panel = QWidget()
        edit_l = QVBoxLayout(edit_panel)
        edit_l.setContentsMargins(0, 4, 0, 0)
        edit_l.setSpacing(3)

        self.lbl_active_editor_title = _make_non_expanding_label("2. Edit Selected Block")
        self.lbl_active_editor_title.setStyleSheet(
            "background-color: #dcfce7; color: #166534; padding: 3px 6px; font-weight: bold; border: 1px solid #86efac;"
        )
        edit_l.addWidget(self.lbl_active_editor_title)

        self.blk_meta_widget = QWidget()
        blk_meta_l = QVBoxLayout(self.blk_meta_widget)
        blk_meta_l.setContentsMargins(0, 0, 0, 0)
        blk_meta_l.setSpacing(3)

        note_row = QHBoxLayout()
        note_row.setSpacing(4)
        note_row.addWidget(QLabel(self.tr("Intent:")))
        self.ed_block_note = QLineEdit()
        self.ed_block_note.setObjectName("edCBlockNote")
        self.ed_block_note.setPlaceholderText(
            self.tr("Optional 1-line goal for this block (double-click block above to rename)")
        )
        self.ed_block_note.textChanged.connect(self._on_active_block_meta_changed)
        note_row.addWidget(self.ed_block_note, 1)
        blk_meta_l.addLayout(note_row)
        edit_l.addWidget(self.blk_meta_widget)

        edit_bar = QHBoxLayout()
        edit_bar.setSpacing(4)
        self.btn_insert_meta_c = QPushButton(self.tr("Insert Symbol..."))
        self.btn_insert_meta_c.setObjectName("btnInsertMetaC")
        self.btn_insert_meta_c.clicked.connect(self._on_click_insert_meta_c)
        edit_bar.addWidget(self.btn_insert_meta_c)

        self.btn_blk_ai = QPushButton(self.tr("AI Fill Block..."))
        self.btn_blk_ai.setObjectName("btnAiFillCBlock")
        self.btn_blk_ai.clicked.connect(self._on_ai_fill_active_block)
        edit_bar.addWidget(self.btn_blk_ai)

        self.btn_draft_from_psb_c = QPushButton(self.tr("Draft from PSB"))
        self.btn_draft_from_psb_c.setObjectName("btnDraftFromPsbC")
        self.btn_draft_from_psb_c.clicked.connect(self.draft_c_from_powersim_python)
        edit_bar.addWidget(self.btn_draft_from_psb_c)
        edit_bar.addStretch(1)
        edit_l.addLayout(edit_bar)

        self.txt_c_body = QPlainTextEdit()
        self.txt_c_body.setObjectName("txtRoleCBody")
        self.txt_c_body.setFont(QFont("Consolas", 10))
        self.txt_c_body.setContextMenuPolicy(Qt.CustomContextMenu)
        self.txt_c_body.customContextMenuRequested.connect(self._on_c_context_menu)
        self.txt_c_body.textChanged.connect(self._on_c_body_text_changed)
        self.txt_c_body.setPlaceholderText(
            self.tr(
                "Write C statements for the selected block (right-click to insert SystemVariables, Events, Literals).\n"
                "Additional local variables are automatically collected into top [Locals] as you edit."
            )
        )
        edit_l.addWidget(self.txt_c_body, 1)
        self.left_wb_split.addWidget(edit_panel)

        # Give Block List generous height (~45%) so 80-100% of blocks are visible at once
        self.left_wb_split.setSizes([270, 340])
        left_col_l.addWidget(self.left_wb_split, 1)
        self.workbench_split.addWidget(left_col)

        # === Right Column (LARGE ~60% width, FULL height): Live Full C Function Preview ===
        right_col = QWidget()
        right_col.setMinimumWidth(460)
        right_col_l = QVBoxLayout(right_col)
        right_col_l.setContentsMargins(4, 0, 0, 0)
        right_col_l.setSpacing(4)

        full_hdr = QHBoxLayout()
        full_hdr.setSpacing(6)
        self.lbl_c_marker = _make_non_expanding_label("3. Full C Function (Live Preview)")
        self.lbl_c_marker.setStyleSheet(
            f"font-weight: bold; color: {self._theme_color('#1e3a8a', '#93c5fd')};"
        )
        full_hdr.addWidget(self.lbl_c_marker, 1)

        self.chk_selected_vars_only = QCheckBox(self.tr("Used vars only"))
        self.chk_selected_vars_only.setObjectName("chkHeaderSelectedVars")
        self.chk_selected_vars_only.setChecked(True)
        self.chk_selected_vars_only.toggled.connect(lambda: self._refresh_full_c_preview(scroll_to_active=False))
        full_hdr.addWidget(self.chk_selected_vars_only)

        self.chk_strip_void = QCheckBox(self.tr("Hide (void)"))
        self.chk_strip_void.setChecked(True)
        self.chk_strip_void.toggled.connect(self._on_toggle_strip_void)
        full_hdr.addWidget(self.chk_strip_void)
        right_col_l.addLayout(full_hdr)

        full_actions = QHBoxLayout()
        full_actions.setSpacing(4)
        btn_copy_full = QPushButton(self.tr("Copy Full C"))
        btn_copy_full.clicked.connect(self._on_copy_full_c)
        full_actions.addWidget(btn_copy_full)

        btn_val_c = QPushButton(self.tr("Validate C"))
        btn_val_c.clicked.connect(self._on_validate_c)
        full_actions.addWidget(btn_val_c)

        btn_ai_full = QPushButton(self.tr("AI Prompt (Full)..."))
        btn_ai_full.setObjectName("btnRoleAiC")
        btn_ai_full.clicked.connect(lambda: self._open_ai_prompt("role_c"))
        full_actions.addWidget(btn_ai_full)

        full_actions.addStretch(1)

        self.btn_save_c = QPushButton(self.tr("Save C Body"))
        self.btn_save_c.setObjectName("btnSaveRoleC")
        self.btn_save_c.setStyleSheet("font-weight: bold;")
        self.btn_save_c.clicked.connect(self._on_save_c_body)
        full_actions.addWidget(self.btn_save_c)
        right_col_l.addLayout(full_actions)

        self.lbl_c_error_banner = QLabel("")
        self.lbl_c_error_banner.setObjectName("lblCErrorBanner")
        self.lbl_c_error_banner.setFont(QFont("Consolas", 9))
        self.lbl_c_error_banner.setWordWrap(True)
        self.lbl_c_error_banner.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.lbl_c_error_banner.setStyleSheet(
            "background-color: #fef2f2; color: #991b1b; border: 1px solid #f87171; "
            "padding: 5px 8px; border-radius: 3px;"
        )
        self.lbl_c_error_banner.setVisible(False)
        right_col_l.addWidget(self.lbl_c_error_banner)

        self.txt_full_c = QPlainTextEdit()
        self.txt_full_c.setObjectName("txtFullCPreview")
        self.txt_full_c.setReadOnly(True)
        self.txt_full_c.setFont(QFont("Consolas", 10))
        self.txt_full_c.setStyleSheet(
            "background-color: #f8fafc; color: #0f172a; border: 1px solid #cbd5e1;"
        )
        right_col_l.addWidget(self.txt_full_c, 1)
        self.workbench_split.addWidget(right_col)

        # Allocate ~60% width to the Full C Function Preview (and stretch it preferentially!)
        self.workbench_split.setStretchFactor(0, 2)
        self.workbench_split.setStretchFactor(1, 3)
        self.workbench_split.setSizes([450, 690])
        layout.addWidget(self.workbench_split, 1)

        self.editor_tabs.addTab(tab, self.tr("C Workbench (Blocks && Full Function)"))

    # ------------------------------------------------------------------
    # Tab 2: Python Reference (PowerSimBuilder -- Read-Only)
    # ------------------------------------------------------------------
    def _setup_py_ref_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(6)

        info = QLabel(
            self.tr(
                "Read-only reference of verified PowerSimBuilder simulation logic (*_powersim.py or .psbrole.json). "
                "Edit Python inside PowerSimBuilder, then reflect it into C Workbench below."
            )
        )
        info.setWordWrap(True)
        info.setStyleSheet(
            "background-color: #f8fafc; color: #334155; border: 1px solid #cbd5e1; padding: 5px 8px; font-size: 11px;"
        )
        layout.addWidget(info)

        bar = QHBoxLayout()
        self.lbl_py_marker = _make_non_expanding_label("PowerSimBuilder Source: (not linked)")
        self.lbl_py_marker.setStyleSheet(
            f"font-weight: bold; color: {self._theme_color('#334155', '#e2e8f0')};"
        )
        bar.addWidget(self.lbl_py_marker, 1)

        btn_link = QPushButton(self.tr("Link PowerSimBuilder..."))
        btn_link.clicked.connect(self._on_locate_psb_source)
        bar.addWidget(btn_link)

        self.btn_draft_c_offline = QPushButton(self.tr("Draft C from Python (Offline)"))
        self.btn_draft_c_offline.setObjectName("btnDraftCFromPython")
        self.btn_draft_c_offline.clicked.connect(self.draft_c_from_powersim_python)
        bar.addWidget(self.btn_draft_c_offline)

        self.btn_port_ai = QPushButton(self.tr("Port Python -> C with AI..."))
        self.btn_port_ai.setObjectName("btnPortPyToCAi")
        self.btn_port_ai.clicked.connect(self._on_port_python_to_c_ai)
        bar.addWidget(self.btn_port_ai)
        layout.addLayout(bar)

        self.lbl_py_start_banner = _make_non_expanding_label("def F_...(self):   # STABLE_USER_CODE_START:...")
        self.lbl_py_start_banner.setFont(QFont("Consolas", 9))
        self.lbl_py_start_banner.setStyleSheet(
            "background-color: #e2e8f0; color: #334155; padding: 3px 6px; font-weight: bold; border: 1px solid #cbd5e1;"
        )
        layout.addWidget(self.lbl_py_start_banner)

        self.txt_py_body = QPlainTextEdit()
        self.txt_py_body.setObjectName("txtRolePyBody")
        self.txt_py_body.setReadOnly(True)
        self.txt_py_body.setFont(QFont("Consolas", 10))
        self.txt_py_body.setStyleSheet("background-color: #f8fafc; color: #1e293b;")
        self.txt_py_body.setPlaceholderText(
            self.tr(
                "No PowerSimBuilder source linked.\n"
                "Click 'Link PowerSimBuilder...' to load a verified *_powersim.py or .psbrole.json file,\n"
                "then click 'Draft C from Python (Offline)' or 'Port Python -> C with AI...' to reflect into C Workbench."
            )
        )
        layout.addWidget(self.txt_py_body, 1)

        self.lbl_py_end_banner = _make_non_expanding_label("# STABLE_USER_CODE_END:...")
        self.lbl_py_end_banner.setFont(QFont("Consolas", 9))
        self.lbl_py_end_banner.setStyleSheet(
            "background-color: #f1f5f9; color: #334155; padding: 3px 6px; border: 1px solid #cbd5e1;"
        )
        layout.addWidget(self.lbl_py_end_banner)

        self.editor_tabs.addTab(tab, self.tr("Python Reference (PowerSimBuilder)"))

    # ------------------------------------------------------------------
    # Float / Dock Function List
    # ------------------------------------------------------------------
    def toggle_float_list(self) -> None:
        if self._is_list_floating:
            self.dock_function_list()
        else:
            self.float_function_list()

    def float_function_list(self) -> None:
        if self._is_list_floating:
            return
        self._is_list_floating = True
        self._floating_list_dlg = _FloatingListDialog(self.dock_function_list, self)
        self._floating_list_dlg.set_content_widget(self.left_panel)
        self.left_panel.show()
        self.btn_float_list.setText(self.tr("Dock List"))
        pos = self.pos()
        self._floating_list_dlg.move(max(0, pos.x() - 370), max(0, pos.y()))
        self._floating_list_dlg.show()

    def dock_function_list(self) -> None:
        if not self._is_list_floating:
            return
        self._is_list_floating = False
        self.main_splitter.insertWidget(0, self.left_panel)
        self.left_panel.show()
        self.main_splitter.setSizes([270, max(680, self.width() - 290)])
        self.btn_float_list.setText(self.tr("Float List"))
        dlg = self._floating_list_dlg
        self._floating_list_dlg = None
        if dlg is not None:
            dlg.hide()
            dlg.deleteLater()

    def _on_request_close(self) -> None:
        if not self.check_before_close(interactive=True):
            return
        self._closing_confirmed = True
        self.accept()

    def reject(self) -> None:
        if not self._closing_confirmed:
            if not self.check_before_close(interactive=True):
                return
            self._closing_confirmed = True
        super().reject()

    def closeEvent(self, event) -> None:
        if not self._closing_confirmed:
            if not self.check_before_close(interactive=True):
                event.ignore()
                return
            self._closing_confirmed = True
        if self._is_list_floating:
            self.dock_function_list()
        super().closeEvent(event)

    # ------------------------------------------------------------------
    # Data Refresh & Filtering
    # ------------------------------------------------------------------
    def _layer_names(self) -> List[str]:
        names: List[str] = []
        for tab_name, sm in self.layers:
            ln = getattr(sm, "layer_name", "") or tab_name
            if ln and ln not in names:
                names.append(ln)
        for rec in self.records:
            if rec.effective_layer and rec.effective_layer not in names:
                names.append(rec.effective_layer)
        return names

    def _literal_value_map(self) -> Dict[str, str]:
        out: Dict[str, str] = {}
        if self.literal_library is None:
            return out
        try:
            for lit in self.literal_library.list_all():
                nm = (getattr(lit, "name", "") or "").strip()
                if nm:
                    out[nm] = str(getattr(lit, "value", "") or "")
        except Exception:
            pass
        return out

    def _find_layer_sm(self, layer_name: str) -> Any:
        for tab_name, sm in self.layers:
            if (getattr(sm, "layer_name", "") or tab_name) == layer_name or tab_name == layer_name:
                return sm
        return self.layers[0][1] if self.layers else None

    def _all_layer_states(self) -> List[str]:
        if self._selected is None:
            return []
        sm = self._find_layer_sm(self._selected.effective_layer)
        return list((getattr(sm, "states", None) or {}).keys()) if sm is not None else []

    def _all_layer_events(self) -> List[str]:
        if self._selected is None:
            return []
        sm = self._find_layer_sm(self._selected.effective_layer)
        return list((getattr(sm, "events", None) or {}).keys()) if sm is not None else []

    def refresh_all(self, select_qualified: str = "") -> None:
        prev_qn = select_qualified or (self._selected.qualified_name if self._selected else "")

        self.records = collect_role_function_records(
            layers=self.layers,
            global_defs=self.global_defs,
            role_function_library=self.role_function_library,
            c_dir=self.c_output_dir,
            py_file=self.py_controller_file,
        )

        if self.c_output_dir and Path(self.c_output_dir).exists():
            self.lbl_c_dir.setText(f"C Dir: {self.c_output_dir}")
            self.lbl_c_dir.setToolTip(self.c_output_dir)
            self.lbl_c_dir.setStyleSheet(f"color: {self._theme_color('#1b5e20', '#4ade80')};")
        else:
            self.lbl_c_dir.setText("C Dir: (not set / missing)")
            self.lbl_c_dir.setToolTip("")
            self.lbl_c_dir.setStyleSheet(f"color: {self._theme_color('#777', '#94a3b8')};")

        if self.py_controller_file and Path(self.py_controller_file).is_file():
            self.lbl_py_file.setText(f"PSB Ref: {Path(self.py_controller_file).name}")
            self.lbl_py_file.setToolTip(self.py_controller_file)
            self.lbl_py_file.setStyleSheet(f"color: {self._theme_color('#1b5e20', '#4ade80')};")
        else:
            self.lbl_py_file.setText("PowerSimBuilder: (not linked)")
            self.lbl_py_file.setToolTip("")
            self.lbl_py_file.setStyleSheet(f"color: {self._theme_color('#777', '#94a3b8')};")

        cur_layer = self.cmb_layer_filter.currentText()
        self.cmb_layer_filter.blockSignals(True)
        self.cmb_layer_filter.clear()
        self.cmb_layer_filter.addItem("(All Layers)")
        all_layers = self._layer_names()
        for ln in all_layers:
            self.cmb_layer_filter.addItem(ln)
        idx = self.cmb_layer_filter.findText(cur_layer)
        self.cmb_layer_filter.setCurrentIndex(max(0, idx))
        self.cmb_layer_filter.blockSignals(False)

        self.cmb_ns.clear()
        self.cmb_ns.addItem("")
        for ln in all_layers:
            self.cmb_ns.addItem(ln)

        total = len(self.records)
        c_impl = sum(1 for r in self.records if r.c_status == "c_implemented")
        py_impl = sum(1 for r in self.records if r.py_status == "py_implemented")
        self.lbl_progress.setText(
            f"Total: {total} | C: {c_impl}/{total} | PSB: {py_impl}/{total}"
        )

        self._apply_filters(select_qualified=prev_qn)

    def _apply_filters(self, *_args, select_qualified: str = "") -> None:
        q = (self.txt_search.text() or "").strip().lower()
        layer_f = self.cmb_layer_filter.currentText()
        stubs_only = self.chk_stubs_only.isChecked()

        filtered: List[RoleFunctionRecord] = []
        for rec in self.records:
            if layer_f and layer_f != "(All Layers)" and rec.effective_layer != layer_f:
                continue
            if stubs_only and rec.c_status == "c_implemented":
                continue
            if q:
                hay = f"{rec.name} {rec.py_func_name} {rec.effective_layer} {rec.description} {rec.title}".lower()
                if q not in hay:
                    continue
            filtered.append(rec)

        self.filtered_records = filtered
        self.table.blockSignals(True)
        self.table.setRowCount(len(filtered))

        target_row = 0
        for row, rec in enumerate(filtered):
            self.table.setItem(row, 0, QTableWidgetItem(rec.name))
            self.table.setItem(row, 1, QTableWidgetItem(rec.effective_layer))

            c_item = QTableWidgetItem(self._short_status(rec.c_status))
            c_item.setForeground(self._status_color(rec.c_status))
            self.table.setItem(row, 2, c_item)

            py_item = QTableWidgetItem(self._short_status(rec.py_status))
            py_item.setForeground(self._status_color(rec.py_status))
            self.table.setItem(row, 3, py_item)

            if select_qualified and rec.qualified_name == select_qualified:
                target_row = row

        self.table.blockSignals(False)
        if filtered:
            self.table.selectRow(target_row)
            self._load_record(filtered[target_row])
        else:
            self._selected = None
            self._clear_detail_pane()

    @staticmethod
    def _short_status(status: str) -> str:
        if status in ("c_implemented", "py_implemented"):
            return "impl"
        if status in ("c_stub", "py_stub"):
            return "stub"
        return "-"

    def _status_color(self, status: str) -> QColor:
        if status in ("c_implemented", "py_implemented"):
            return QColor(self._theme_color("#1b5e20", "#4ade80"))
        if status in ("c_stub", "py_stub"):
            return QColor(self._theme_color("#b45309", "#fbbf24"))
        return QColor(self._theme_color("#888888", "#94a3b8"))

    # ------------------------------------------------------------------
    # Record Binding + Block Outline + Live Full Function Preview
    # ------------------------------------------------------------------
    def _on_row_selected(self, row: int, *_args) -> None:
        if 0 <= row < len(self.filtered_records):
            self._load_record(self.filtered_records[row])

    def _clear_detail_pane(self) -> None:
        self.ed_name.clear()
        self.ed_desc.clear()
        self.lbl_called_by.setText("")
        self.lst_c_blocks.clear()
        self.txt_c_body.clear()
        self.txt_full_c.clear()
        self.txt_py_body.clear()

    def _load_record(self, rec: RoleFunctionRecord) -> None:
        self._selected = rec
        self.ed_name.setText(rec.name)
        ns_idx = self.cmb_ns.findText(rec.namespace or rec.layer)
        if ns_idx >= 0:
            self.cmb_ns.setCurrentIndex(ns_idx)
        else:
            self.cmb_ns.setEditText(rec.namespace or rec.layer)
        self.ed_desc.setText(rec.description)

        if rec.called_by:
            shown = "; ".join(rec.called_by[:5])
            more = f" (+{len(rec.called_by) - 5} more)" if len(rec.called_by) > 5 else ""
            self.lbl_called_by.setText(f"Called by ({len(rec.called_by)}): {shown}{more}")
        else:
            self.lbl_called_by.setText("Called by: (no direct call sites found)")

        # C Workbench
        self._raw_c_body_cache = rec.c_body or ""
        self._c_dirty = False
        self._clear_c_error_state()
        if rec.c_file:
            self.lbl_c_marker.setText(
                f"3. Full C Function -- {Path(rec.c_file).name}:{rec.c_line} [{rec.c_status}]"
            )
            self.btn_save_c.setEnabled(True)
        else:
            self.lbl_c_marker.setText(
                f"3. Full C Function -- {rec.c_func_name} (No .c file linked yet)"
            )
            self.btn_save_c.setEnabled(False)
        self._render_c_structure()

        # Python Reference tab (Read-Only PowerSimBuilder source)
        has_py_impl = bool(rec.py_body and rec.py_body.strip())
        self.btn_draft_from_psb_c.setEnabled(has_py_impl)
        self.btn_draft_c_offline.setEnabled(has_py_impl)
        self.btn_port_ai.setEnabled(has_py_impl)

        if rec.py_file:
            self.lbl_py_marker.setText(
                f"{Path(rec.py_file).name}:{rec.py_line}  [{rec.py_status}]  (Read-Only)"
            )
        else:
            self.lbl_py_marker.setText(
                f"{rec.py_marker_name}  (No PowerSimBuilder source linked)"
            )
        self.lbl_py_start_banner.setText(
            f"def {rec.py_func_name}(self):   # STABLE_USER_CODE_START:{rec.py_marker_name}"
        )
        self.lbl_py_end_banner.setText(f"# STABLE_USER_CODE_END:{rec.py_marker_name}")
        self.txt_py_body.setPlainText(rec.py_body or "")

    def _render_c_structure(self) -> None:
        raw = (
            strip_c_void_suppressions(self._raw_c_body_cache)
            if self.chk_strip_void.isChecked()
            else self._raw_c_body_cache
        )
        self._c_locals, self._c_blocks = parse_c_user_structure(raw)
        if not self._c_blocks:
            self._c_blocks = [CodeBlock(title="Main")]
        # Default to Block 1 (row 1) so user can edit code immediately
        self._refresh_c_blocks_ui(select_row=1)

    def _sync_active_editor_into_model(self) -> None:
        if self._syncing_blocks:
            return
        if self._active_list_row == self.LOCALS_ROW:
            self._c_locals = self.txt_c_body.toPlainText()
        else:
            blk_idx = self._active_list_row - 1
            if 0 <= blk_idx < len(self._c_blocks):
                self._c_blocks[blk_idx].code = self.txt_c_body.toPlainText()

    def _compute_effective_c_structure(self) -> Tuple[str, List[CodeBlock], List[str]]:
        """Non-destructively compute effective ([Locals], blocks, newly_added) for live preview."""
        layer = self._selected.effective_layer if self._selected else ""
        # While actively editing Row 0 [Locals], respect the user's in-progress text directly
        if self._active_list_row == self.LOCALS_ROW:
            return self._c_locals, list(self._c_blocks), []
        return collect_and_hoist_c_locals(
            self._c_locals,
            self._c_blocks,
            sys_vars=self.sys_vars,
            event_names=self._all_layer_events(),
            literal_names=list(self._literal_value_map().keys()),
            layer=layer,
        )

    def _current_composed_c_body(self, *, auto_hoist: bool = True) -> str:
        self._sync_active_editor_into_model()
        if auto_hoist:
            eff_locals, eff_blocks, _ = self._compute_effective_c_structure()
            return compose_c_user_structure(eff_locals, eff_blocks)
        return compose_c_user_structure(self._c_locals, self._c_blocks)

    @staticmethod
    def _count_local_decls_text(locals_text: str) -> int:
        lines = [
            ln.strip()
            for ln in (locals_text or "").splitlines()
            if ln.strip() and not ln.strip().startswith(("/*", "//", "*"))
        ]
        return len(lines)

    def _count_local_decls(self) -> int:
        return self._count_local_decls_text(self._c_locals)

    def _refresh_c_blocks_ui(self, select_row: int = 1) -> None:
        if not self._c_blocks:
            self._c_blocks = [CodeBlock(title="Main")]
        max_row = len(self._c_blocks)
        row = max(0, min(select_row, max_row))
        self._active_list_row = row

        self._syncing_blocks = True
        try:
            self.lst_c_blocks.clear()

            # Row 0: Dedicated top [Locals] editable declarations area (title not renameable)
            eff_locals, _eff_blocks, _ = self._compute_effective_c_structure()
            loc_cnt = self._count_local_decls_text(eff_locals)
            loc_label = (
                f"0. [Locals] Top local declarations ({loc_cnt} var(s))"
                if loc_cnt > 0
                else "0. [Locals] Top local declarations (auto)"
            )
            loc_item = QListWidgetItem(loc_label)
            loc_item.setFlags(loc_item.flags() & ~Qt.ItemIsEditable)
            loc_item.setForeground(
                QColor(self._theme_color("#1d4ed8", "#60a5fa"))
                if loc_cnt > 0
                else QColor(self._theme_color("#64748b", "#94a3b8"))
            )
            self.lst_c_blocks.addItem(loc_item)

            # Rows 1..N: Processing Blocks (directly renameable inline via double-click / F2)
            filled_cnt = 0
            for i, blk in enumerate(self._c_blocks, start=1):
                if blk.is_filled:
                    filled_cnt += 1
                    tag = "[OK]"
                else:
                    tag = "[TODO]"
                title = blk.title or f"Block {i}"
                line = f"{i}. {tag} {title}"
                if blk.note:
                    line += f"  -- {blk.note}"
                it = QListWidgetItem(line)
                it.setData(Qt.UserRole, title)
                it.setFlags(it.flags() | Qt.ItemIsEditable)
                it.setForeground(
                    QColor(self._theme_color("#166534", "#4ade80"))
                    if blk.is_filled
                    else QColor(self._theme_color("#b45309", "#fbbf24"))
                )
                self.lst_c_blocks.addItem(it)

            self.lst_c_blocks.setCurrentRow(row)
            total = len(self._c_blocks)
            mode_tag = "Single Block" if total == 1 else f"{total} Blocks"
            self.lbl_blocks_progress.setText(
                f"1. Block Outline ({mode_tag} | {filled_cnt}/{total} filled | double-click to rename)"
            )

            self._load_active_row_into_editor(row)
        finally:
            self._syncing_blocks = False

        self._refresh_full_c_preview(scroll_to_active=True)

    def _load_active_row_into_editor(self, row: int) -> None:
        if row == self.LOCALS_ROW:
            self.blk_meta_widget.setVisible(False)
            self.btn_blk_ai.setEnabled(False)
            self.lbl_active_editor_title.setText(
                self.tr("2. Edit [Locals] -- Auto-collected local variable declarations (top of user code)")
            )
            self.lbl_active_editor_title.setStyleSheet(
                "background-color: #dbeafe; color: #1e40af; padding: 3px 6px; font-weight: bold; border: 1px solid #93c5fd;"
            )
            self.txt_c_body.setPlainText(self._c_locals)
        else:
            blk_idx = max(0, min(row - 1, len(self._c_blocks) - 1))
            active = self._c_blocks[blk_idx]
            self.blk_meta_widget.setVisible(True)
            self.btn_blk_ai.setEnabled(True)
            self.lbl_active_editor_title.setText(
                f"2. Edit Block {blk_idx + 1}: {active.title or f'Block {blk_idx + 1}'}   (Right-click to insert symbols)"
            )
            self.lbl_active_editor_title.setStyleSheet(
                "background-color: #dcfce7; color: #166534; padding: 3px 6px; font-weight: bold; border: 1px solid #86efac;"
            )
            self.ed_block_note.setText(active.note)
            self.txt_c_body.setPlainText(active.code)

    def _on_c_block_selected(self, row: int) -> None:
        if self._syncing_blocks or row < 0 or row > len(self._c_blocks):
            return
        prev_row = self._active_list_row
        self._sync_active_editor_into_model()

        # Automatically commit local variable declarations when leaving a processing block
        added_auto: List[str] = []
        if prev_row != self.LOCALS_ROW:
            new_locals, new_blocks, added_auto = self._compute_effective_c_structure()
            if new_locals != self._c_locals or any(
                nb.code != ob.code for nb, ob in zip(new_blocks, self._c_blocks)
            ):
                self._c_locals = new_locals
                self._c_blocks = new_blocks

        self._active_list_row = row
        self._syncing_blocks = True
        try:
            self._update_list_row_label(self.LOCALS_ROW)
            if prev_row != self.LOCALS_ROW:
                self._update_list_row_label(prev_row)
            self._load_active_row_into_editor(row)
        finally:
            self._syncing_blocks = False
        self._apply_editor_error_highlights()
        self._refresh_full_c_preview(scroll_to_active=True)
        if added_auto:
            self.lbl_status.setText(
                f"Auto-collected {len(added_auto)} local variable(s) into [Locals]: {', '.join(added_auto)}"
            )

    def rename_c_block(self, row: int, new_title: str) -> None:
        """Commit an inline block rename from lst_c_blocks (Rows 1..N)."""
        if row <= self.LOCALS_ROW:
            return
        blk_idx = row - 1
        if not (0 <= blk_idx < len(self._c_blocks)):
            return
        clean = (new_title or "").strip() or f"Block {row}"
        self._c_blocks[blk_idx].title = clean
        self._c_dirty = True
        self._syncing_blocks = True
        try:
            self._update_list_row_label(row)
        finally:
            self._syncing_blocks = False
        self._refresh_full_c_preview(scroll_to_active=False)
        self.lbl_status.setText(f"Renamed Block {row} to '{clean}'.")

    def _on_block_list_context_menu(self, pos: QPoint) -> None:
        item = self.lst_c_blocks.itemAt(pos)
        row = self.lst_c_blocks.row(item) if item is not None else -1
        menu = QMenu(self)
        if row > self.LOCALS_ROW and item is not None:
            menu.addAction(
                self.tr("Rename Block (F2)"),
                lambda _c=False, it=item: self.lst_c_blocks.editItem(it),
            )
            menu.addSeparator()
        menu.addAction(self.tr("+ Add Block"), self._on_add_c_block)
        if row > self.LOCALS_ROW:
            menu.addAction(self.tr("Move Up"), lambda: self._move_c_block(-1))
            menu.addAction(self.tr("Move Down"), lambda: self._move_c_block(1))
            menu.addAction(self.tr("Delete Block"), self._on_remove_c_block)
        menu.exec(self.lst_c_blocks.mapToGlobal(pos))

    def _on_active_block_meta_changed(self, *_args) -> None:
        if self._syncing_blocks or self._active_list_row == self.LOCALS_ROW:
            return
        blk_idx = self._active_list_row - 1
        if 0 <= blk_idx < len(self._c_blocks):
            self._c_blocks[blk_idx].note = self.ed_block_note.text()
            self._c_dirty = True
            self._update_list_row_label(self._active_list_row)
            self._refresh_full_c_preview(scroll_to_active=False)

    def _on_c_body_text_changed(self) -> None:
        if self._syncing_blocks:
            return
        self._c_dirty = True
        if self._c_error_diagnostics:
            # Clear stale red line highlights while user edits; banner stays visible for reference
            self._c_error_diagnostics = []
            self.txt_c_body.setExtraSelections([])
        self._sync_active_editor_into_model()
        self._update_list_row_label(self._active_list_row)
        self._refresh_full_c_preview(scroll_to_active=False)

    def _clear_c_error_state(self) -> None:
        self._c_error_diagnostics = []
        if hasattr(self, "lbl_c_error_banner"):
            self.lbl_c_error_banner.clear()
            self.lbl_c_error_banner.setVisible(False)
        if hasattr(self, "txt_c_body"):
            self.txt_c_body.setExtraSelections([])

    def _error_rows(self) -> set[int]:
        return {d.section_row for d in self._c_error_diagnostics if d.severity == "error" and d.section_row >= 0}

    def _apply_editor_error_highlights(self, jump_diag: Optional[CBuildDiagnostic] = None) -> None:
        """Highlight error lines in active txt_c_body editor and optionally move cursor to jump_diag."""
        selections: List[QTextEdit.ExtraSelection] = []
        doc = self.txt_c_body.document()
        err_bg = QColor("#fee2e2")
        err_fg = QColor("#991b1b")
        for d in self._c_error_diagnostics:
            if d.severity != "error" or d.section_row != self._active_list_row or d.section_line < 1:
                continue
            blk = doc.findBlockByNumber(d.section_line - 1)
            if not blk.isValid():
                continue
            sel = QTextEdit.ExtraSelection()
            sel.format.setBackground(err_bg)
            sel.format.setForeground(err_fg)
            sel.format.setProperty(QTextFormat.FullWidthSelection, True)
            sel.cursor = QTextCursor(blk)
            selections.append(sel)
        self.txt_c_body.setExtraSelections(selections)

        if jump_diag is not None and jump_diag.section_row == self._active_list_row and jump_diag.section_line >= 1:
            blk = doc.findBlockByNumber(jump_diag.section_line - 1)
            if blk.isValid():
                cur = QTextCursor(blk)
                if jump_diag.col > 1:
                    col_offset = min(jump_diag.col - 1, max(0, len(blk.text())))
                    cur.movePosition(QTextCursor.Right, QTextCursor.MoveAnchor, col_offset)
                self.txt_c_body.setTextCursor(cur)
                self.txt_c_body.centerCursor()
                self.txt_c_body.setFocus()

    def apply_c_diagnostics(self, res: CBuildCheckResult, *, jump_to_first: bool = True) -> None:
        """Visually highlight syntax errors in Block List, Active Editor, Error Banner, and Full C Preview."""
        self.lbl_status.setText(res.summary())
        if res.ok:
            self._clear_c_error_state()
            for r in range(self.lst_c_blocks.count()):
                self._update_list_row_label(r)
            self._refresh_full_c_preview(scroll_to_active=False)
            return

        err_diags = res.error_diagnostics()
        self._c_error_diagnostics = list(err_diags)

        # Show concise, exact error banner above Full Function Preview (stays visible while fixing!)
        banner_lines = [f"Syntax Error ({res.compiler}) -- {len(res.errors)} issue(s):"]
        for err_txt in res.errors[:4]:
            banner_lines.append(err_txt)
        if len(res.errors) > 4:
            banner_lines.append(f"... (+{len(res.errors) - 4} more error(s))")
        self.lbl_c_error_banner.setText("\n".join(banner_lines))
        self.lbl_c_error_banner.setVisible(True)

        # Jump straight to the block containing the first error
        first_diag = err_diags[0] if err_diags else None
        if jump_to_first and first_diag is not None and 0 <= first_diag.section_row <= len(self._c_blocks):
            if self._active_list_row != first_diag.section_row:
                self.lst_c_blocks.setCurrentRow(first_diag.section_row)

        for r in range(self.lst_c_blocks.count()):
            self._update_list_row_label(r)
        self._apply_editor_error_highlights(jump_diag=first_diag if jump_to_first else None)
        self._refresh_full_c_preview(scroll_to_active=False)

    def _update_list_row_label(self, row: int, locals_text_override: Optional[str] = None) -> None:
        it = self.lst_c_blocks.item(row)
        if it is None:
            return
        err_rows = self._error_rows()
        if row == self.LOCALS_ROW:
            loc_txt = self._c_locals if locals_text_override is None else locals_text_override
            loc_cnt = self._count_local_decls_text(loc_txt)
            err_prefix = "[ERR] " if row in err_rows else ""
            it.setText(
                f"0. {err_prefix}[Locals] Top local declarations ({loc_cnt} var(s))"
                if loc_cnt > 0
                else f"0. {err_prefix}[Locals] Top local declarations (auto)"
            )
            if row in err_rows:
                it.setForeground(QColor(self._theme_color("#dc2626", "#f87171")))
            else:
                it.setForeground(
                    QColor(self._theme_color("#1d4ed8", "#60a5fa"))
                    if loc_cnt > 0
                    else QColor(self._theme_color("#64748b", "#94a3b8"))
                )
        else:
            blk_idx = row - 1
            if 0 <= blk_idx < len(self._c_blocks):
                blk = self._c_blocks[blk_idx]
                if row in err_rows:
                    tag = "[ERR]"
                else:
                    tag = "[OK]" if blk.is_filled else "[TODO]"
                title = blk.title or f"Block {blk_idx + 1}"
                line = f"{blk_idx + 1}. {tag} {title}"
                if blk.note:
                    line += f"  -- {blk.note}"
                it.setData(Qt.UserRole, title)
                it.setText(line)
                if row in err_rows:
                    it.setForeground(QColor(self._theme_color("#dc2626", "#f87171")))
                else:
                    it.setForeground(
                        QColor(self._theme_color("#166534", "#4ade80"))
                        if blk.is_filled
                        else QColor(self._theme_color("#b45309", "#fbbf24"))
                    )
                if row == self._active_list_row:
                    self.lbl_active_editor_title.setText(
                        f"2. Edit Block {blk_idx + 1}: {title}   (Right-click to insert symbols)"
                    )

        filled_cnt = sum(1 for b in self._c_blocks if b.is_filled)
        total = len(self._c_blocks)
        mode_tag = "Single Block" if total == 1 else f"{total} Blocks"
        self.lbl_blocks_progress.setText(
            f"1. Block Outline ({mode_tag} | {filled_cnt}/{total} filled | double-click to rename)"
        )

    def _auto_detect_used_symbols(self) -> Tuple[List[str], List[str], List[Tuple[str, str]]]:
        """Auto-detect SystemVariables, Events, and Literals used in the current C code."""
        if self._selected is None:
            return [], [], []
        composed = self._current_composed_c_body()
        all_events = self._all_layer_events()
        lit_map = self._literal_value_map()
        det_vars, det_events, det_lits = detect_referenced_c_symbols(
            composed,
            self.sys_vars,
            event_names=all_events,
            literal_names=list(lit_map.keys()),
            layer=self._selected.effective_layer,
        )
        # Merge with any previously saved used_* so nothing vanishes while editing
        merged_vars = list(dict.fromkeys(det_vars + [v for v in self._selected.used_global_vars if v in self._var_map]))
        merged_events = list(dict.fromkeys(det_events + list(self._selected.used_events)))
        merged_lits = list(dict.fromkeys(det_lits + list(self._selected.used_literals)))
        self._selected.used_global_vars = merged_vars
        self._selected.used_events = merged_events
        self._selected.used_literals = merged_lits
        lit_pairs = [(nm, lit_map.get(nm, "")) for nm in merged_lits]
        return merged_vars, merged_events, lit_pairs

    def _refresh_full_c_preview(self, scroll_to_active: bool = False) -> None:
        """Render live Full C Function Preview and highlight the active block or [Locals]."""
        if self._selected is None:
            self.txt_full_c.clear()
            return

        used_vars, used_events, lit_pairs = self._auto_detect_used_symbols()
        only_vars = used_vars if self.chk_selected_vars_only.isChecked() else None
        is_locals = self._active_list_row == self.LOCALS_ROW
        active_blk_idx = max(0, self._active_list_row - 1)

        eff_locals, eff_blocks, _ = self._compute_effective_c_structure()
        # Keep Row 0 [Locals] count updated live as user writes local variables in blocks
        if not is_locals:
            self._update_list_row_label(self.LOCALS_ROW, locals_text_override=eff_locals)

        full_text, start_ln, end_ln = build_full_c_function_with_active_span(
            self._selected,
            self.sys_vars,
            eff_blocks,
            active_idx=active_blk_idx,
            locals_code=eff_locals,
            highlight_locals=is_locals,
            only_vars=only_vars,
            selected_events=used_events,
            selected_literals=lit_pairs,
        )

        # Preserve scroll position during keystrokes; scroll to active block on block switch
        vbar = self.txt_full_c.verticalScrollBar()
        prev_scroll = vbar.value() if vbar is not None else 0

        self.txt_full_c.setPlainText(full_text)

        # Highlight active block / [Locals] lines (sky blue) + overlay any C syntax errors (red)
        selections: List[QTextEdit.ExtraSelection] = []
        doc = self.txt_full_c.document()
        hi_color = QColor("#dbeafe") if is_locals else QColor("#e0f2fe")
        for ln_no in range(start_ln, end_ln + 1):
            block = doc.findBlockByNumber(ln_no)
            if not block.isValid():
                continue
            sel = QTextEdit.ExtraSelection()
            sel.format.setBackground(hi_color)
            sel.format.setProperty(QTextFormat.FullWidthSelection, True)
            sel.cursor = QTextCursor(block)
            selections.append(sel)

        first_err_preview_ln = -1
        if self._c_error_diagnostics:
            err_bg = QColor("#fee2e2")
            err_fg = QColor("#991b1b")
            for d in self._c_error_diagnostics:
                if d.severity != "error" or d.line < 1:
                    continue
                pv_ln = map_c_user_line_to_full_preview_line(
                    full_text, self._selected.c_marker_name, d.line
                )
                if pv_ln < 0:
                    continue
                if first_err_preview_ln < 0:
                    first_err_preview_ln = pv_ln
                eblk = doc.findBlockByNumber(pv_ln)
                if not eblk.isValid():
                    continue
                esel = QTextEdit.ExtraSelection()
                esel.format.setBackground(err_bg)
                esel.format.setForeground(err_fg)
                esel.format.setProperty(QTextFormat.FullWidthSelection, True)
                esel.cursor = QTextCursor(eblk)
                selections.append(esel)

        self.txt_full_c.setExtraSelections(selections)

        if first_err_preview_ln >= 0:
            err_blk = doc.findBlockByNumber(first_err_preview_ln)
            if err_blk.isValid():
                self.txt_full_c.setTextCursor(QTextCursor(err_blk))
                self.txt_full_c.centerCursor()
        elif scroll_to_active:
            target_blk = doc.findBlockByNumber(start_ln)
            if target_blk.isValid():
                cur = QTextCursor(target_blk)
                self.txt_full_c.setTextCursor(cur)
                self.txt_full_c.centerCursor()
        elif vbar is not None:
            vbar.setValue(min(prev_scroll, vbar.maximum()))

    # ------------------------------------------------------------------
    # Block Outline Actions + Auto-Collect / Hoist Local Variables
    # ------------------------------------------------------------------
    def _on_add_c_block(self) -> None:
        self._sync_active_editor_into_model()
        new_num = len(self._c_blocks) + 1
        self._c_blocks.append(CodeBlock(title=f"Step {new_num}", note="", code=""))
        self._c_dirty = True
        new_row = len(self._c_blocks)
        self._refresh_c_blocks_ui(select_row=new_row)
        item = self.lst_c_blocks.item(new_row)
        if item is not None:
            self.lst_c_blocks.editItem(item)
        self.lbl_status.setText(f"Added Block {new_num}. Type block name directly on the list.")

    def apply_c_block_preset(self, preset_name: str) -> None:
        spec = BLOCK_OUTLINE_PRESETS.get(preset_name)
        if not spec:
            return
        self._sync_active_editor_into_model()
        existing_code = compose_c_user_structure("", self._c_blocks).strip()
        new_blocks = [CodeBlock(title=t, note=n, code="") for t, n in spec]
        if existing_code and len(self._c_blocks) == 1 and self._c_blocks[0].is_filled:
            new_blocks[0].code = self._c_blocks[0].code
        elif existing_code and len(new_blocks) == 1:
            new_blocks[0].code = existing_code
        self._c_blocks = new_blocks
        self._c_dirty = True
        self._refresh_c_blocks_ui(select_row=1)
        self.lbl_status.setText(f"Applied block outline preset: {preset_name}")

    def _move_c_block(self, delta: int) -> None:
        if self._active_list_row == self.LOCALS_ROW:
            return
        self._sync_active_editor_into_model()
        idx = self._active_list_row - 1
        new_idx = idx + delta
        if not (0 <= new_idx < len(self._c_blocks)):
            return
        self._c_blocks[idx], self._c_blocks[new_idx] = self._c_blocks[new_idx], self._c_blocks[idx]
        self._c_dirty = True
        self._refresh_c_blocks_ui(select_row=new_idx + 1)

    def _on_remove_c_block(self) -> None:
        self._sync_active_editor_into_model()
        if self._active_list_row == self.LOCALS_ROW:
            self._c_locals = ""
            self._refresh_c_blocks_ui(select_row=self.LOCALS_ROW)
            self.lbl_status.setText(self.tr("Cleared [Locals] declarations."))
            return
        if len(self._c_blocks) <= 1:
            self._c_blocks = [CodeBlock(title="Main", note="", code="")]
            self._refresh_c_blocks_ui(select_row=1)
            self.lbl_status.setText(self.tr("Reset to a single empty 'Main' block."))
            return
        idx = self._active_list_row - 1
        removed = self._c_blocks.pop(idx)
        self._refresh_c_blocks_ui(select_row=min(idx, len(self._c_blocks) - 1) + 1)
        self.lbl_status.setText(f"Removed block '{removed.title}'.")

    def sync_c_local_declarations(
        self,
        select_locals_if_added: bool = True,
        *,
        sync_from_editor: bool = True,
    ) -> List[str]:
        """Inspect all blocks and place additional local variable declarations in top [Locals]."""
        if sync_from_editor:
            self._sync_active_editor_into_model()
        layer = self._selected.effective_layer if self._selected else ""
        new_locals, new_blocks, added = collect_and_hoist_c_locals(
            self._c_locals,
            self._c_blocks,
            sys_vars=self.sys_vars,
            event_names=self._all_layer_events(),
            literal_names=list(self._literal_value_map().keys()),
            layer=layer,
        )
        self._c_locals = new_locals
        self._c_blocks = new_blocks

        target_row = self.LOCALS_ROW if (added and select_locals_if_added) else self._active_list_row
        self._refresh_c_blocks_ui(select_row=target_row)
        if added:
            self.lbl_status.setText(
                f"Collected {len(added)} local variable(s) into top [Locals]: {', '.join(added)}"
            )
        else:
            self.lbl_status.setText(self.tr("All local variables are already declared in [Locals]."))
        return added

    def _on_ai_fill_active_block(self) -> None:
        if self._selected is None or self._active_list_row == self.LOCALS_ROW:
            return
        self._sync_active_editor_into_model()
        idx = max(0, min(self._active_list_row - 1, len(self._c_blocks) - 1))
        blk = self._c_blocks[idx]
        outline_lines = [
            f"  {i + 1}. {'[CURRENT] ' if i == idx else ''}{b.title}"
            + (f" ({b.note})" if b.note else "")
            for i, b in enumerate(self._c_blocks)
        ]
        goal_lines = [f"Implement ONLY Block {idx + 1}: '{blk.title}'."]
        if blk.note:
            goal_lines.append(f"Block intent: {blk.note}")
        if len(self._c_blocks) > 1:
            goal_lines.append("Full function block outline (output C statements for CURRENT block only):")
            goal_lines.extend(outline_lines)

        sm = self._find_layer_sm(self._selected.effective_layer)

        def _apply_to_block(code: str) -> None:
            self._c_blocks[idx].code = code
            self._c_dirty = True
            self._refresh_c_blocks_ui(select_row=idx + 1)
            self.lbl_status.setText(
                f"AI C code applied to Block {idx + 1} ('{blk.title}'). Review Full Function Preview and Save."
            )

        dlg = AiPromptAssistantDialog(
            sm=sm,
            gd=self.global_defs,
            role_record=self._selected,
            initial_mode="role_c",
            initial_goal="\n".join(goal_lines),
            extra_code=self._current_composed_c_body(),
            on_apply_c=_apply_to_block,
            parent=self,
        )
        dlg.exec()

    def _on_toggle_strip_void(self) -> None:
        self._render_c_structure()

    def _on_copy_full_c(self) -> None:
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(self.txt_full_c.toPlainText())
            self.lbl_status.setText(self.tr("Copied full C function to clipboard."))

    # ------------------------------------------------------------------
    # PowerSimBuilder -> StaTable Reflection (Python Ref -> C Workbench)
    # ------------------------------------------------------------------
    def draft_c_from_powersim_python(self) -> bool:
        if self._selected is None or not (self._selected.py_body or "").strip():
            self.lbl_status.setText(
                self.tr("No PowerSimBuilder Python implementation available for this role function.")
            )
            return False

        c_code, ref_vars, warns = convert_python_to_c_snippet(
            self._selected.py_body, self.sys_vars
        )
        # Put converted C into active block (or Block 1 if currently on [Locals])
        if self._active_list_row == self.LOCALS_ROW:
            self._active_list_row = 1
        blk_idx = max(0, min(self._active_list_row - 1, len(self._c_blocks) - 1))
        self._c_blocks[blk_idx].code = c_code
        self._c_dirty = True
        # Hoist any newly created local variables cleanly to top [Locals]
        self.sync_c_local_declarations(select_locals_if_added=False, sync_from_editor=False)
        self._refresh_c_blocks_ui(select_row=blk_idx + 1)
        self.editor_tabs.setCurrentIndex(0)
        warn_suffix = f" ({len(warns)} review note(s))" if warns else ""
        self.lbl_status.setText(
            f"Drafted C from PowerSimBuilder Python ({len(ref_vars)} var(s) linked){warn_suffix}."
        )
        return True

    def _on_port_python_to_c_ai(self) -> None:
        if self._selected is None:
            return
        self._open_ai_prompt(
            "role_c",
            initial_goal=(
                "Port the verified PowerSimBuilder Python reference implementation into clean, "
                "MISRA C:2012-friendly StaTable C user code using the generated local pointers (*var) and ret = 0."
            ),
        )

    # ------------------------------------------------------------------
    # Right-Click Symbol Context Menu (C Editor)
    # ------------------------------------------------------------------
    def _cleanup_void_in_c_editor(self, var_name: str) -> None:
        cur_text = self.txt_c_body.toPlainText()
        cleaned, removed = remove_void_suppression(cur_text, var_name)
        if removed:
            cursor = self.txt_c_body.textCursor()
            pos = cursor.position()
            self.txt_c_body.setPlainText(cleaned)
            cursor = self.txt_c_body.textCursor()
            cursor.setPosition(min(pos, len(cleaned)))
            self.txt_c_body.setTextCursor(cursor)

    def _insert_text_in_c_editor(self, text: str, *, var_name: str = "") -> None:
        if var_name:
            self._cleanup_void_in_c_editor(var_name)
        self.txt_c_body.insertPlainText(text)
        self.txt_c_body.setFocus()
        self.lbl_status.setText(f"Inserted: {text.strip()}")

    def build_editor_context_menu(
        self,
        editor: QPlainTextEdit,
        *,
        include_standard: bool = True,
    ) -> QMenu:
        """Build right-click / toolbar symbol insertion menu for the C editor."""
        menu = editor.createStandardContextMenu() if include_standard else QMenu(self)
        first_action = menu.actions()[0] if menu.actions() else None

        def _insert_submenu(sub: QMenu) -> None:
            if first_action is not None:
                menu.insertMenu(first_action, sub)
            else:
                menu.addMenu(sub)

        def _insert_sep() -> None:
            if first_action is not None:
                menu.insertSeparator(first_action)
            else:
                menu.addSeparator()

        layer = self._selected.effective_layer if self._selected else ""
        used_set = set(self._selected.used_global_vars) if self._selected else set()
        lit_map = self._literal_value_map()

        # Sort SystemVariables so currently used ones appear first
        ordered_vars = sorted(
            self.sys_vars,
            key=lambda v: (0 if v.name in used_set else 1, v.name.lower()),
        )

        # 1. SystemVariables (*var)
        var_menu = QMenu(self.tr("Insert SystemVariable (*var)"), menu)
        for vm in ordered_vars:
            expr = vm.c_insert_expr()
            tag = "[used] " if vm.name in used_set else ""
            var_menu.addAction(
                f"{tag}{expr}   -- {vm.summary_line()}",
                lambda _c=False, e=expr, vn=vm.name: self._insert_text_in_c_editor(e, var_name=vn),
            )
        if not ordered_vars:
            act_none = var_menu.addAction(self.tr("(No SystemVariables defined)"))
            act_none.setEnabled(False)
        _insert_submenu(var_menu)

        # 2. Events (EVENT_<Layer>_<UPPER_SNAKE>)
        all_events = self._all_layer_events()
        ev_menu = QMenu(self.tr("Insert Event (EVENT_...)"), menu)
        for ev in all_events:
            tok = c_event_enum_name(layer, ev)
            ev_menu.addAction(
                f"{tok}   ({ev})",
                lambda _c=False, t=tok: self._insert_text_in_c_editor(t),
            )
        if not all_events:
            act_none = ev_menu.addAction(self.tr("(No events in this layer)"))
            act_none.setEnabled(False)
        _insert_submenu(ev_menu)

        # 4. Literals
        lit_menu = QMenu(self.tr("Insert Literal"), menu)
        for ln, val in lit_map.items():
            label = f"{ln} = {val}" if val else ln
            lit_menu.addAction(
                label,
                lambda _c=False, t=ln: self._insert_text_in_c_editor(t),
            )
        if not lit_map:
            act_none = lit_menu.addAction(self.tr("(No literals defined)"))
            act_none.setEnabled(False)
        _insert_submenu(lit_menu)

        # 5. Built-in Context / Return tokens
        ctx_menu = QMenu(self.tr("Insert Context / Return"), menu)
        for tok in ("from_state", "event", "transition_id", "ret = 0;\n", "ret = -1;\n"):
            ctx_menu.addAction(
                tok.strip(),
                lambda _c=False, t=tok: self._insert_text_in_c_editor(t),
            )
        _insert_submenu(ctx_menu)

        if include_standard:
            _insert_sep()

        return menu

    def _on_c_context_menu(self, pos: QPoint) -> None:
        menu = self.build_editor_context_menu(self.txt_c_body, include_standard=True)
        menu.exec(self.txt_c_body.mapToGlobal(pos))

    def _on_click_insert_meta_c(self) -> None:
        menu = self.build_editor_context_menu(self.txt_c_body, include_standard=False)
        menu.exec(self.btn_insert_meta_c.mapToGlobal(QPoint(0, self.btn_insert_meta_c.height())))

    # ------------------------------------------------------------------
    # Actions: Add / Delete / Save Metadata / Validate & Save C
    # ------------------------------------------------------------------
    def _mark_modified(self) -> None:
        self._modified = True
        if self._on_modified is not None:
            try:
                self._on_modified()
            except Exception:
                pass

    def _on_add_role(self) -> None:
        default_ns = ""
        cur_f = self.cmb_layer_filter.currentText()
        if cur_f and cur_f != "(All Layers)":
            default_ns = cur_f
        elif self.layers:
            default_ns = getattr(self.layers[0][1], "layer_name", "") or self.layers[0][0]

        base = "NewRoleFunc"
        existing = {r.name for r in self.records}
        cand = base
        idx = 1
        while cand in existing:
            cand = f"{base}_{idx}"
            idx += 1

        new_rf = ModelRoleFunction(
            name=cand,
            namespace=default_ns,
            title=f"Role function: {default_ns}.{cand}" if default_ns else f"Role function: {cand}",
            description="",
        )
        sync_role_function_to_project(self.layers, self.role_function_library, new_rf)
        self._mark_modified()
        self.refresh_all(select_qualified=new_rf.qualified_name)
        self.editor_tabs.setCurrentIndex(0)
        self.ed_name.selectAll()
        self.ed_name.setFocus()
        self.lbl_status.setText(f"Added role function '{new_rf.qualified_name}'.")

    def _on_delete_role(self) -> None:
        if self._selected is None:
            return
        qn = self._selected.qualified_name
        ret = QMessageBox.question(
            self,
            self.tr("Delete Role Function"),
            f"Delete role function '{qn}' from the project?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if ret != QMessageBox.Yes:
            return
        ok, msg = delete_role_function_from_project(
            self.layers,
            self.role_function_library,
            self._selected.name,
            self._selected.effective_layer,
        )
        if ok:
            self._mark_modified()
            self.refresh_all()
        self.lbl_status.setText(msg)

    def _persist_metadata_only(self) -> Tuple[bool, str]:
        if self._selected is None:
            return False, "No role function selected."
        name = self.ed_name.text().strip()
        if not name:
            return False, "Function name cannot be empty."
        ns = self.cmb_ns.currentText().strip()
        desc = self.ed_desc.text().strip()
        title = self._selected.title or (f"Role function: {ns}.{name}" if ns else f"Role function: {name}")
        used_vars, used_events, lit_pairs = self._auto_detect_used_symbols()

        updated = ModelRoleFunction(
            name=name,
            namespace=ns,
            description=desc,
            title=title,
            return_type=self._selected.return_type,
            arg1_type=self._selected.arg1_type,
            arg1_name=self._selected.arg1_name,
            arg2_type=self._selected.arg2_type,
            arg2_name=self._selected.arg2_name,
            used_global_vars=used_vars,
            used_events=used_events,
            used_literals=[nm for nm, _ in lit_pairs],
        )
        return sync_role_function_to_project(
            self.layers,
            self.role_function_library,
            updated,
            old_name=self._selected.name,
            old_namespace=self._selected.effective_layer,
        )

    def _on_save_metadata(self) -> None:
        ok, msg = self._persist_metadata_only()
        if not ok:
            QMessageBox.warning(self, self.tr("Warning"), msg)
            return
        self._mark_modified()
        ns = self.cmb_ns.currentText().strip()
        nm = self.ed_name.text().strip()
        qn = f"{ns}.{nm}" if ns else nm
        self.refresh_all(select_qualified=qn)
        self.lbl_status.setText(msg)

    def run_c_syntax_check(self, *, allow_empty: bool = False) -> CBuildCheckResult:
        """Run full C build syntax check (gcc/clang -fsyntax-only + static checks) on current C body."""
        if self._selected is None:
            return CBuildCheckResult(ok=True, compiler="static")
        body = self._current_composed_c_body(auto_hoist=True)
        lit_map = self._literal_value_map()
        return check_c_build_syntax(
            self._selected,
            body,
            self.sys_vars,
            state_names=self._all_layer_states(),
            event_names=self._all_layer_events(),
            literal_pairs=list(lit_map.items()),
            allow_empty=allow_empty,
        )

    def check_before_close(self, *, interactive: bool = True) -> bool:
        """Verify C build syntax before closing the dialog; returns True if safe to close."""
        if self._selected is None:
            return True

        # Commit any pending auto-hoisted locals cleanly before checking
        self.sync_c_local_declarations(select_locals_if_added=False)
        body = self._current_composed_c_body(auto_hoist=True)
        res = self.run_c_syntax_check(allow_empty=True)
        self.apply_c_diagnostics(res, jump_to_first=not res.ok)

        if not res.ok:
            if not interactive:
                return False
            details = "\n\n".join(res.errors[:6])
            if len(res.errors) > 6:
                details += f"\n... (+{len(res.errors) - 6} more error(s))"
            msg_box = QMessageBox(self)
            msg_box.setIcon(QMessageBox.Warning)
            msg_box.setWindowTitle(self.tr("C Syntax Check Failed"))
            msg_box.setText(
                f"C build syntax check ({res.compiler}) found {len(res.errors)} error(s) in '{self._selected.c_func_name}':"
            )
            msg_box.setInformativeText(details)
            btn_fix = msg_box.addButton(self.tr("Stay && Fix"), QMessageBox.AcceptRole)
            btn_force = msg_box.addButton(self.tr("Close Anyway"), QMessageBox.DestructiveRole)
            msg_box.setDefaultButton(btn_fix)
            msg_box.exec()
            return msg_box.clickedButton() == btn_force

        if self._c_dirty and self._selected.c_file and body.strip():
            if not interactive:
                return True
            msg_box = QMessageBox(self)
            msg_box.setIcon(QMessageBox.Question)
            msg_box.setWindowTitle(self.tr("Save Verified C Code?"))
            msg_box.setText(
                f"C syntax check passed ({res.compiler}).\n"
                f"Save changes to {Path(self._selected.c_file).name} before closing?"
            )
            btn_save = msg_box.addButton(self.tr("Save && Close"), QMessageBox.AcceptRole)
            btn_discard = msg_box.addButton(self.tr("Discard && Close"), QMessageBox.DestructiveRole)
            btn_cancel = msg_box.addButton(QMessageBox.Cancel)
            msg_box.setDefaultButton(btn_save)
            msg_box.exec()
            clicked = msg_box.clickedButton()
            if clicked == btn_cancel:
                return False
            if clicked == btn_save:
                return self._on_save_c_body()
            return clicked == btn_discard

        return True

    def _on_validate_c(self) -> bool:
        self.sync_c_local_declarations(select_locals_if_added=False)
        res = self.run_c_syntax_check(allow_empty=False)
        self.apply_c_diagnostics(res, jump_to_first=not res.ok)
        return res.ok

    def _on_save_c_body(self) -> bool:
        if self._selected is None or not self._selected.c_file:
            QMessageBox.warning(
                self,
                self.tr("No C File"),
                self.tr("No generated C file linked for this role function. Locate C folder first."),
            )
            return False
        # Automatically inspect blocks and collect/hoist any additional locals into [Locals]
        added_locals = self.sync_c_local_declarations(select_locals_if_added=False)
        new_body = self._current_composed_c_body(auto_hoist=True)

        # Verify build syntax before writing to .c file
        res = self.run_c_syntax_check(allow_empty=False)
        self.apply_c_diagnostics(res, jump_to_first=not res.ok)
        if not res.ok:
            details = "\n\n".join(res.errors[:6])
            QMessageBox.warning(
                self,
                self.tr("C Build Syntax Error"),
                f"Cannot save invalid C code ({res.compiler}):\n\n{details}",
            )
            return False

        ok, msg = write_c_role_body(self._selected.c_file, self._selected.c_marker_name, new_body)
        if not ok:
            self.lbl_status.setText(msg)
            QMessageBox.warning(self, self.tr("C Validation Error"), msg)
            return False

        # Keep auto-detected used_* metadata in sync on project model too
        self._persist_metadata_only()
        self._raw_c_body_cache = new_body
        self._c_dirty = False
        self.refresh_all(select_qualified=self._selected.qualified_name)
        if added_locals:
            self.lbl_status.setText(
                f"{msg} [{res.compiler} OK | Auto-declared locals: {', '.join(added_locals)}]"
            )
        else:
            self.lbl_status.setText(f"{msg} [{res.compiler} OK]")
        return True

    # ------------------------------------------------------------------
    # Source Locators, AI Prompt Integration, and .psbrole.json Packs
    # ------------------------------------------------------------------
    def _on_locate_c_dir(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self,
            self.tr("Select Generated C Output Directory"),
            self.c_output_dir or "",
        )
        if chosen:
            self.c_output_dir = chosen
            self.refresh_all()

    def _on_locate_psb_source(self) -> None:
        start_dir = str(Path(self.py_controller_file).parent) if self.py_controller_file else ""
        chosen, _ = QFileDialog.getOpenFileName(
            self,
            self.tr("Link PowerSimBuilder Source (*_powersim.py or .psbrole.json)"),
            start_dir,
            "PowerSimBuilder Role Sources (*_powersim.py *.psbrole.json *.py *.json);;All Files (*)",
        )
        if chosen:
            self.py_controller_file = chosen
            self._save_psb_path(chosen)
            self.refresh_all()
            self.lbl_status.setText(f"Linked PowerSimBuilder source: {Path(chosen).name}")

    def _open_ai_prompt(self, mode: str, initial_goal: str = "") -> None:
        if self._selected is None:
            QMessageBox.information(self, self.tr("Info"), self.tr("Select a role function first."))
            return
        sm = self._find_layer_sm(self._selected.effective_layer)
        extra = self._current_composed_c_body()

        def _apply_c(code: str) -> None:
            self.chk_strip_void.blockSignals(True)
            self.chk_strip_void.setChecked(False)
            self.chk_strip_void.blockSignals(False)
            self._c_locals, self._c_blocks = parse_c_user_structure(code)
            self._c_dirty = True
            self.sync_c_local_declarations(select_locals_if_added=False, sync_from_editor=False)
            self._refresh_c_blocks_ui(select_row=1)
            self.editor_tabs.setCurrentIndex(0)
            self.lbl_status.setText(self.tr("AI C code applied. Review Full Function Preview and click 'Save C Body'."))

        dlg = AiPromptAssistantDialog(
            sm=sm,
            gd=self.global_defs,
            role_record=self._selected,
            initial_mode=mode,
            initial_goal=initial_goal,
            extra_code=extra,
            on_apply_c=_apply_c,
            parent=self,
        )
        dlg.exec()

    def _on_export_pack(self) -> None:
        pack = export_psbrole_pack(self.records)
        if pack["exported_count"] == 0:
            QMessageBox.information(
                self,
                self.tr("Export Role Pack"),
                self.tr("No implemented C or PowerSimBuilder role functions found to export."),
            )
            return
        fp, _ = QFileDialog.getSaveFileName(
            self,
            self.tr("Export Role Pack (.psbrole.json)"),
            "role_functions.psbrole.json",
            "Role Pack (*.psbrole.json);;JSON (*.json)",
        )
        if not fp:
            return
        Path(fp).write_text(json.dumps(pack, indent=2, ensure_ascii=False), encoding="utf-8")
        self.lbl_status.setText(
            f"Exported {pack['exported_count']} role function(s) to {Path(fp).name}."
        )

    def _on_import_pack(self) -> None:
        fp, _ = QFileDialog.getOpenFileName(
            self,
            self.tr("Import Role Pack (.psbrole.json)"),
            "",
            "Role Pack (*.psbrole.json);;JSON (*.json)",
        )
        if not fp:
            return
        ok, msg, funcs = load_psbrole_pack(fp)
        if not ok:
            QMessageBox.warning(self, self.tr("Import Role Pack"), msg)
            return

        self.py_controller_file = fp
        self._save_psb_path(fp)

        applied_c = 0
        skipped = 0
        rec_by_key = {(r.effective_layer, r.py_func_name): r for r in self.records}
        rec_by_name = {(r.effective_layer, r.name): r for r in self.records}

        for entry in funcs:
            layer = str(entry.get("layer", "") or "")
            fn = str(entry.get("func", "") or "")
            nm = str(entry.get("name", "") or "")
            rec = rec_by_key.get((layer, fn)) or rec_by_name.get((layer, nm))
            if rec is None:
                skipped += 1
                continue
            c_body = str(entry.get("c_body", "") or "").strip()
            if c_body and rec.c_file and rec.c_status != "c_implemented":
                ok_c, _ = write_c_role_body(rec.c_file, rec.c_marker_name, c_body)
                if ok_c:
                    applied_c += 1
                    continue
            skipped += 1

        self.refresh_all()
        summary = (
            f"Linked {Path(fp).name} as PowerSimBuilder reference "
            f"(C bodies applied: {applied_c}, Protected/Ref-only: {skipped})."
        )
        self.lbl_status.setText(summary)
        QMessageBox.information(self, self.tr("Import Complete"), summary)
