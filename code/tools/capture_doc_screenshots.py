#!/usr/bin/env python3
# code/tools/capture_doc_screenshots.py
"""Automated documentation & tutorial screenshot capture for StaTable (v3.7.0).

Uses Qt widget-level grabbing (`widget.grab()`) so it works reliably both
on-screen and headlessly (`QT_QPA_PLATFORM=offscreen`) inside pytest / CI,
producing clean, borderless, reproducible PNG screenshots for GitHub README,
User Code Guide, Tutorials, and release packages.

Usage:
    python tools/capture_doc_screenshots.py
    python tools/capture_doc_screenshots.py --out docs/images
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

CODE_DIR = Path(__file__).resolve().parent.parent
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

DEFAULT_OUT_DIR = CODE_DIR / "docs" / "images"

SAMPLE_PSB_PY = """\
GLOBAL_VARIABLES = {
    "oven_target_temp": 180,
    "oven_current_temp": 25,
    "thermistor_top": 25,
    "heater_top_duty": 0,
    "mw_target_power": 600,
}

class ControllerBox:
    def __init__(self):
        self.globals = dict(GLOBAL_VARIABLES)

    def F_StartOvenPid(self):
        # STABLE_USER_CODE_START:MwOven.F_StartOvenPid
        if self.globals["thermistor_top"] > 250:
            self.globals["heater_top_duty"] = 0
            return -1
        err = self.globals["oven_target_temp"] - self.globals["oven_current_temp"]
        duty = min(100, max(0, err * 2))
        self.globals["heater_top_duty"] = duty
        return 0
        # STABLE_USER_CODE_END:MwOven.F_StartOvenPid
"""

SAMPLE_AI_REPLY = """\
Here is the MISRA C:2012-friendly implementation for `RoleFunc_MwOven_StartOvenPid`:

```c
/* --- [Locals] User local variables --- */
int32_t err = 0;
int32_t duty_cmd = 0;

/* --- [Block 1] Overheat interlock --- */
if (*thermistor_top > 250U) {
    *heater_top_duty = 0U;
    ret = -1;
}

/* --- [Block 2] Compute PID duty --- */
if (ret == 0) {
    err = (int32_t)(*oven_target_temp) - (int32_t)(*oven_current_temp);
    duty_cmd = (err > 0) ? (err * 2) : 0;
    if (duty_cmd > 100) {
        duty_cmd = 100;
    }
}

/* --- [Block 3] Apply outputs --- */
if (ret == 0) {
    *heater_top_duty = (uint8_t)duty_cmd;
    ret = 0;
}
```

Notes:
- Uses generated local pointers (`*thermistor_top`, `*oven_target_temp`, `*heater_top_duty`).
- Sets `ret = -1` when top thermistor exceeds 250 degC.
"""


def _process_events(app, rounds: int = 8) -> None:
    for _ in range(rounds):
        app.processEvents()


def _grab_widget(widget, out_path: Path) -> Path:
    """Render a Qt widget cleanly to PNG using widget.grab()."""
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    widget.show()
    if app is not None:
        _process_events(app, rounds=10)
    pixmap = widget.grab()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    ok = pixmap.save(str(out_path), "PNG")
    if not ok or not out_path.is_file() or out_path.stat().st_size == 0:
        raise RuntimeError(f"Failed to save screenshot: {out_path}")
    return out_path


def _generate_sample_c_output(xml_path: Path, out_dir: Path) -> None:
    """Generate real C code from cooking_heater_controller.xml into a temp folder."""
    from codegen.c_code_generator import CCodeGenerator
    from codegen.config import ConfigManager
    from statable.xml_io import project_from_xml

    tabs, gd, role_lib, _cond_lib, _lit_lib, project_settings = project_from_xml(str(xml_path))
    if isinstance(tabs, dict):
        layers = list(tabs.values())
    else:
        layers = [item[1] if isinstance(item, tuple) else item for item in tabs]
    cm = ConfigManager()
    cfg = cm.get_config()
    if project_settings is not None:
        items = project_settings.items() if isinstance(project_settings, dict) else vars(project_settings).items()
        for k, v in items:
            if hasattr(cfg, k):
                try:
                    setattr(cfg, k, v)
                except Exception:
                    pass
    gen = CCodeGenerator(config=cfg)
    files = gen.generate_all_layers(layers, gd, role_lib)
    gen.save_generated_code(files, str(out_dir))


def capture_all_doc_screenshots(
    out_dir: Optional[Path] = None,
    *,
    disable_mermaid: bool = True,
) -> Dict[str, Path]:
    """Capture all documentation & tutorial screenshots and return {name: Path}."""
    if disable_mermaid:
        os.environ.setdefault("STATABLE_DISABLE_MERMAID", "1")

    target_dir = Path(out_dir) if out_dir is not None else DEFAULT_OUT_DIR
    target_dir.mkdir(parents=True, exist_ok=True)

    from PySide6.QtWidgets import QApplication
    from statable.xml_io import project_from_xml
    from statable_gui.ai_prompt_assistant_dialog import (
        AiPromptAssistantDialog,
        GoalEditorDialog,
    )
    from statable_gui.code_generation_dialog import CodeGenerationDialog
    from statable_gui.dialogs import TransitionListDialog
    from statable_gui.global_defs_dialog import GlobalDefinitionsDialog
    from statable_gui.main_window import MainWindow
    from statable_gui.new_project_wizard import NewProjectWizard
    from statable_gui.role_function_manager_dialog import RoleFunctionManagerDialog
    from statable_gui.state_actions_dialog import StateActionsDialog
    from statable_gui.validation_dialog import ValidationDialog

    app = QApplication.instance() or QApplication(sys.argv[:1])

    sample_xml = CODE_DIR / "docs" / "samples" / "cooking_heater_controller.xml"
    if not sample_xml.is_file():
        raise FileNotFoundError(f"Sample project XML not found: {sample_xml}")

    captured: Dict[str, Path] = {}

    with tempfile.TemporaryDirectory(prefix="statable_doc_shots_") as td:
        tmp = Path(td)
        c_out_dir = tmp / "generated_c"
        _generate_sample_c_output(sample_xml, c_out_dir)

        psb_file = tmp / "CookingHeater_powersim.py"
        psb_file.write_text(SAMPLE_PSB_PY, encoding="utf-8")

        # 1. Main Window with CookingHeaterController loaded
        win = MainWindow()
        win.resize(1360, 820)
        if not disable_mermaid:
            win.show()
            win.raise_()
            win.activateWindow()
            _process_events(app, rounds=10)
        win.open_project(filepath=str(sample_xml))
        if hasattr(win, "tab_widget") and win.tab_widget.count() > 0:
            # Show MwOven layer tab cleanly
            for idx in range(win.tab_widget.count()):
                if "MwOven" in win.tab_widget.tabText(idx):
                    win.tab_widget.setCurrentIndex(idx)
                    break
        if not disable_mermaid:
            from PySide6.QtCore import QEventLoop, QTimer

            # Run QEventLoop briefly so QtWebEngine finishes rendering the Mermaid SVG
            loop = QEventLoop()
            QTimer.singleShot(3000, loop.quit)
            loop.exec()
        captured["01_main_window"] = _grab_widget(win, target_dir / "01_main_window.png")

        # Load parsed project data for standalone dialog captures
        tabs, gd, rf_lib, _cond_lib, lit_lib, _ps = project_from_xml(str(sample_xml))
        layers: List[Tuple[str, object]] = []
        if isinstance(tabs, dict):
            for k, v in tabs.items():
                layers.append((str(k), v))
        else:
            for item in tabs:
                if isinstance(item, tuple) and len(item) >= 2:
                    layers.append((str(item[0]), item[1]))
                else:
                    ln = getattr(item, "layer_name", "Layer") or "Layer"
                    layers.append((ln, item))

        # 2. Role Function Workbench (Blocks + Auto [Locals] + Large Live Full Function Preview)
        role_dlg = RoleFunctionManagerDialog(
            layers=layers,
            global_defs=gd,
            role_function_library=rf_lib,
            literal_library=lit_lib,
            c_output_dir=str(c_out_dir),
            py_controller_file=str(psb_file),
            parent=None,
        )
        role_dlg.resize(1400, 820)
        # Filter or select a representative MwOven role function (StartOvenPid or first MwOven func)
        target_row = 0
        for row, rec in enumerate(role_dlg.filtered_records):
            if rec.name == "StartOvenPid":
                target_row = row
                break
            if rec.effective_layer == "MwOven" and target_row == 0:
                target_row = row
        role_dlg.table.selectRow(target_row)
        role_dlg._on_row_selected(target_row)

        role_dlg.apply_c_block_preset("Guard -> Logic -> Output (3 blocks)")
        role_dlg.rename_c_block(1, "Overheat interlock")
        role_dlg.rename_c_block(2, "Compute PID duty")
        role_dlg.rename_c_block(3, "Apply outputs")

        role_dlg.lst_c_blocks.setCurrentRow(1)
        role_dlg.txt_c_body.setPlainText(
            "if (*thermistor_top > 250U) {\n    *heater_top_duty = 0U;\n    ret = -1;\n}"
        )
        role_dlg.lst_c_blocks.setCurrentRow(2)
        role_dlg.txt_c_body.setPlainText(
            "int32_t err = (int32_t)(*oven_target_temp) - (int32_t)(*oven_current_temp);\n"
            "duty_cmd = (err > 0) ? (err * 2) : 0;\n"
            "if (duty_cmd > 100) { duty_cmd = 100; }"
        )
        role_dlg.lst_c_blocks.setCurrentRow(3)
        role_dlg.txt_c_body.setPlainText(
            "if (ret == 0) {\n    *heater_top_duty = (uint8_t)duty_cmd;\n    ret = 0;\n}"
        )
        # Switch back to Block 2 so auto-locals are committed & Block 2 is highlighted
        role_dlg.lst_c_blocks.setCurrentRow(2)
        role_dlg._on_validate_c()
        captured["02_role_workbench"] = _grab_widget(
            role_dlg, target_dir / "02_role_workbench.png"
        )

        # 3. Role Function Workbench: Build Syntax Error Highlighting + Red Banner + Auto-Jump
        role_dlg.lst_c_blocks.setCurrentRow(3)
        role_dlg.txt_c_body.setPlainText(
            "if (ret == 0) {\n    *heater_top_duty = (uint8_t)duty_cmd:\n    ret = 0;\n}"
        )
        role_dlg.lst_c_blocks.setCurrentRow(1)  # Jump away to verify auto-jump back to Block 3
        role_dlg._on_validate_c()
        captured["03_role_syntax_error"] = _grab_widget(
            role_dlg, target_dir / "03_role_syntax_error.png"
        )

        # Fix error cleanly before capturing Tab 2
        role_dlg.lst_c_blocks.setCurrentRow(3)
        role_dlg.txt_c_body.setPlainText(
            "if (ret == 0) {\n    *heater_top_duty = (uint8_t)duty_cmd;\n    ret = 0;\n}"
        )
        role_dlg._on_validate_c()

        # 4. Role Function Workbench Tab 2: PowerSimBuilder Python Reference (Read-Only)
        role_dlg.editor_tabs.setCurrentIndex(1)
        captured["04_role_python_ref"] = _grab_widget(
            role_dlg, target_dir / "04_role_python_ref.png"
        )

        # 5. Free-Plan Hybrid AI Prompt Assistant (2a Raw Reply -> 2b Clean Code + Step 3 Apply)
        selected_rec = role_dlg._selected
        mw_sm = role_dlg._find_layer_sm(selected_rec.effective_layer if selected_rec else "MwOven")
        ai_dlg = AiPromptAssistantDialog(
            sm=mw_sm,
            gd=gd,
            role_record=selected_rec,
            initial_mode="role_c",
            initial_goal=(
                "Implement MISRA C:2012 oven PID start logic with overheat interlock (> 250 degC) "
                "and clamped heater_top_duty output (0..100%)."
            ),
            extra_code=role_dlg._current_composed_c_body(),
            on_apply_c=lambda _code: None,
            parent=None,
        )
        ai_dlg.resize(1220, 780)
        ai_dlg.txt_reply.setPlainText(SAMPLE_AI_REPLY)
        ai_dlg.validate_reply()
        captured["05_ai_prompt_freeplan"] = _grab_widget(
            ai_dlg, target_dir / "05_ai_prompt_freeplan.png"
        )

        # 6. Multi-line Goal Editor Modal (Ctrl+Enter to save)
        goal_dlg = GoalEditorDialog(
            initial_text=(
                "Implement MISRA C:2012 oven PID start logic:\n"
                "1. Guard: if *thermistor_top > 250U, set *heater_top_duty = 0U and ret = -1.\n"
                "2. Logic: compute error = *oven_target_temp - *oven_current_temp, clamp duty to 0..100.\n"
                "3. Output: write *heater_top_duty and set ret = 0."
            ),
            parent=None,
        )
        goal_dlg.resize(740, 440)
        captured["06_ai_goal_editor"] = _grab_widget(
            goal_dlg, target_dir / "06_ai_goal_editor.png"
        )

        # 7. Global Definitions Dialog (SystemVariables, Flags, Interrupts)
        gd_dlg = GlobalDefinitionsDialog(gd, None)
        gd_dlg.resize(980, 620)
        captured["07_global_definitions"] = _grab_widget(
            gd_dlg, target_dir / "07_global_definitions.png"
        )

        # 8. Validation & AI Diagnosis Dialog
        val_dlg = ValidationDialog(mw_sm, gd, None)
        val_dlg.resize(1040, 680)
        captured["08_validation_dialog"] = _grab_widget(
            val_dlg, target_dir / "08_validation_dialog.png"
        )

        # 9. Code Generation Dialog (MISRA C:2012 C99 Output & Settings -- populate preview without modal popup)
        cg_dlg = CodeGenerationDialog(
            state_machine=mw_sm,
            global_defs=gd,
            parent=None,
            role_function_library=rf_lib,
            config_manager=win.config_manager,
        )
        cg_dlg.all_layers = layers
        cg_dlg._load_config_to_ui()
        cg_dlg.output_dir_edit.setText(str(c_out_dir))
        sample_previews: Dict[str, str] = {}
        for c_fp in sorted(c_out_dir.rglob("*.c"))[:8]:
            rel = c_fp.relative_to(c_out_dir).as_posix()
            sample_previews[rel] = c_fp.read_text(encoding="utf-8", errors="replace")
        cg_dlg.generated_files = sample_previews
        cg_dlg.preview_tabs.clear()
        for fn in sample_previews:
            cg_dlg.preview_tabs.addItem(fn)
        cg_dlg._update_preview()
        cg_dlg.resize(1040, 700)
        captured["09_code_generation"] = _grab_widget(
            cg_dlg, target_dir / "09_code_generation.png"
        )

        # 10. New Project Wizard (Template Selection page)
        wiz_dlg = NewProjectWizard(None)
        wiz_dlg.resize(820, 560)
        wiz_dlg.show()
        _process_events(app, rounds=5)
        wiz_dlg.next()
        captured["10_new_project_wizard"] = _grab_widget(
            wiz_dlg, target_dir / "10_new_project_wizard.png"
        )

        # 11. Matrix Cell / Transition List Editor Dialog
        mw_states = list((getattr(mw_sm, "states", None) or {}).keys()) if mw_sm else []
        mw_trs = [
            t for t in (getattr(mw_sm, "transitions", None) or [])
            if getattr(t, "source", "") == "OvIdle" and getattr(t, "event", "") == "OV_START"
        ]
        tr_dlg = TransitionListDialog(
            parent=None,
            state_names=mw_states,
            event_name="OV_START",
            existing_transitions=mw_trs,
            role_functions=list((getattr(mw_sm, "role_functions", None) or {}).values()) if mw_sm else [],
            global_defs=gd,
            state_machine=mw_sm,
        )
        tr_dlg.resize(980, 580)
        captured["11_transition_editor"] = _grab_widget(
            tr_dlg, target_dir / "11_transition_editor.png"
        )

        # 12. State Actions Dialog (Entry / Exit / Do)
        pid_state = (getattr(mw_sm, "states", None) or {}).get("PidHeating") if mw_sm else None
        if pid_state is None and mw_states and mw_sm is not None:
            pid_state = mw_sm.states[mw_states[0]]
        sa_dlg = StateActionsDialog(
            parent=None,
            state=pid_state,
            state_machine=mw_sm,
            role_function_library=rf_lib,
            literal_library=lit_lib,
            global_defs=gd,
        )
        sa_dlg.resize(920, 560)
        captured["12_state_actions"] = _grab_widget(
            sa_dlg, target_dir / "12_state_actions.png"
        )

        # 13. Communication Monitor GUI (Simulator connected + live GET values)
        from statable_monitor_gui.main_window import MainWindow as MonitorMainWindow

        mon_win = MonitorMainWindow()
        mon_win.resize(960, 620)
        try:
            mon_win.sim_check.setChecked(True)
            mon_win._on_connect()
            mon_win._select_all_vars()
            mon_win._on_tick()
            mon_win.timer.stop()
        except Exception:
            pass
        captured["13_comm_monitor_gui"] = _grab_widget(
            mon_win, target_dir / "13_comm_monitor_gui.png"
        )

        # Clean teardown without triggering interactive save-prompt closeEvents
        for d in (mon_win, sa_dlg, tr_dlg, wiz_dlg, cg_dlg, val_dlg, gd_dlg, goal_dlg, ai_dlg):
            if hasattr(d, "timer"):
                try:
                    d.timer.stop()
                except Exception:
                    pass
            d.close()
            d.deleteLater()
        role_dlg._closing_confirmed = True
        role_dlg.close()
        role_dlg.deleteLater()
        win.setWindowModified(False)
        win.close()
        win.deleteLater()
        _process_events(app, rounds=5)

    return captured


DEMO_GIF_SLIDES = [
    ("01_main_window.png", "1/7  StaTable v3.7.0  |  Multi-Layer Matrix + Live Mermaid Diagram", 2800),
    ("07_global_definitions.png", "2/7  Global SystemVariables, Event Flags & Interrupts", 2400),
    ("02_role_workbench.png", "3/7  Role Function Workbench  |  Block Outline + Auto [Locals] + Live Full C", 3400),
    ("03_role_syntax_error.png", "4/7  Build Syntax Check (gcc -fsyntax-only) & Red Error Pinpointing", 3200),
    ("04_role_python_ref.png", "5/7  PowerSimBuilder Python Reference (Read-Only) -> C Porting", 2800),
    ("05_ai_prompt_freeplan.png", "6/7  Free-Plan AI Prompt Assistant  |  2a Raw Reply -> 2b Clean Code", 3400),
    ("13_comm_monitor_gui.png", "7/7  UART Communication Monitor & PowerSimBuilder .psblog Logging", 2800),
]


def build_demo_gif(
    images_dir: Optional[Path] = None,
    out_gif: Optional[Path] = None,
    canvas_size: Tuple[int, int] = (1200, 740),
) -> Path:
    """Assemble an updated animated demo.gif from captured PNG screenshots using Pillow."""
    from PIL import Image, ImageDraw, ImageFont

    src_dir = Path(images_dir) if images_dir is not None else DEFAULT_OUT_DIR
    dst_gif = Path(out_gif) if out_gif is not None else (src_dir / "demo.gif")

    w, h = canvas_size
    banner_h = 46
    content_h = h - banner_h
    bg_rgb = (24, 28, 36)
    banner_rgb = (15, 23, 42)
    accent_rgb = (56, 189, 248)

    font = None
    for font_cand in (
        "C:/Windows/Fonts/segoeuib.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ):
        if Path(font_cand).is_file():
            try:
                font = ImageFont.truetype(font_cand, 20)
                break
            except Exception:
                pass
    if font is None:
        font = ImageFont.load_default()

    frames = []
    durations: List[int] = []

    for fname, caption, dur_ms in DEMO_GIF_SLIDES:
        img_path = src_dir / fname
        if not img_path.is_file():
            continue
        with Image.open(img_path) as raw:
            rgb = raw.convert("RGB")
            scale = min((w - 16) / max(1, rgb.width), (content_h - 16) / max(1, rgb.height))
            nw = max(1, int(rgb.width * scale))
            nh = max(1, int(rgb.height * scale))
            resized = rgb.resize((nw, nh), Image.Resampling.LANCZOS)

        canvas = Image.new("RGB", (w, h), bg_rgb)
        draw = ImageDraw.Draw(canvas)
        draw.rectangle([0, 0, w, banner_h], fill=banner_rgb)
        draw.rectangle([0, banner_h - 3, w, banner_h], fill=accent_rgb)
        draw.text((18, 11), caption, fill=(241, 245, 249), font=font)

        ox = (w - nw) // 2
        oy = banner_h + (content_h - nh) // 2
        canvas.paste(resized, (ox, oy))
        frames.append(canvas.convert("P", palette=Image.Palette.ADAPTIVE, colors=256))
        durations.append(dur_ms)

    if not frames:
        raise FileNotFoundError(f"No slide PNGs found in {src_dir} to build demo.gif")

    dst_gif.parent.mkdir(parents=True, exist_ok=True)
    frames[0].save(
        str(dst_gif),
        save_all=True,
        append_images=frames[1:],
        duration=durations,
        loop=0,
        optimize=True,
    )
    return dst_gif


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--out",
        default=str(DEFAULT_OUT_DIR),
        help=f"Output directory for PNG screenshots (default: {DEFAULT_OUT_DIR})",
    )
    ap.add_argument(
        "--enable-mermaid",
        action="store_true",
        help="Allow Mermaid WebEngine rendering when running onscreen",
    )
    ap.add_argument(
        "--gif-only",
        action="store_true",
        help="Skip GUI screenshot capture and rebuild demo.gif from existing PNGs",
    )
    ap.add_argument(
        "--no-gif",
        action="store_true",
        help="Skip demo.gif generation",
    )
    args = ap.parse_args()

    out_dir = Path(args.out)
    if not args.gif_only:
        if args.enable_mermaid:
            os.environ.setdefault(
                "QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu --disable-gpu-compositing"
            )
        captured = capture_all_doc_screenshots(
            out_dir=out_dir,
            disable_mermaid=not args.enable_mermaid,
        )
        for name, path in captured.items():
            kb = path.stat().st_size / 1024.0
            print(f"[OK] {name}: {path} ({kb:.1f} KB)")
        print(f"\nCaptured {len(captured)} documentation screenshots into {out_dir}")

    if not args.no_gif:
        gif_path = build_demo_gif(images_dir=out_dir, out_gif=out_dir / "demo.gif")
        kb = gif_path.stat().st_size / 1024.0
        print(f"[OK] demo.gif: {gif_path} ({kb:.1f} KB)")

    sys.stdout.flush()
    if args.enable_mermaid and not args.gif_only:
        os._exit(0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
