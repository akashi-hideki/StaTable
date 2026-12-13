# code/tests/test_v3_7_0_doc_screenshots.py
"""
Tests for v3.7.0 automated documentation screenshot capture and
portable binary ZIP package layout (aligned with StaTable-CookingHeater-Package-v3.4.3).
"""
from __future__ import annotations

import os
import sys
import zipfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("STATABLE_DISABLE_MERMAID", "1")

CODE_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = CODE_DIR.parent
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

from tools.build_release_package import build_cooking_heater_package
from tools.capture_doc_screenshots import (
    build_demo_gif,
    capture_all_doc_screenshots,
)

EXPECTED_SCREENSHOTS = [
    "01_main_window.png",
    "02_role_workbench.png",
    "03_role_syntax_error.png",
    "04_role_python_ref.png",
    "05_ai_prompt_freeplan.png",
    "06_ai_goal_editor.png",
    "07_global_definitions.png",
    "08_validation_dialog.png",
    "09_code_generation.png",
    "10_new_project_wizard.png",
    "11_transition_editor.png",
    "12_state_actions.png",
    "13_comm_monitor_gui.png",
]
MANUAL_SCREENSHOTS = [
    "01_main_window.png",
    "02_role_workbench.png",
    "03_role_syntax_error.png",
    "04_role_python_ref.png",
    "05_ai_prompt_freeplan.png",
    "06_ai_goal_editor.png",
    "07_global_definitions.png",
    "08_validation_dialog.png",
    "09_code_generation.png",
    "13_comm_monitor_gui.png",
]


def test_capture_all_doc_screenshots_headless(tmp_path: Path):
    captured = capture_all_doc_screenshots(out_dir=tmp_path, disable_mermaid=True)
    assert len(captured) == len(EXPECTED_SCREENSHOTS)
    for fname in EXPECTED_SCREENSHOTS:
        p = tmp_path / fname
        assert p.is_file(), f"Missing captured screenshot: {fname}"
        data = p.read_bytes()
        assert data.startswith(b"\x89PNG\r\n\x1a\n"), f"Not a valid PNG: {fname}"
        assert len(data) > 1000, f"Screenshot unexpectedly tiny: {fname} ({len(data)} bytes)"

    gif_path = build_demo_gif(images_dir=tmp_path, out_gif=tmp_path / "demo.gif")
    assert gif_path.is_file()
    gif_bytes = gif_path.read_bytes()
    assert gif_bytes.startswith((b"GIF87a", b"GIF89a"))
    assert len(gif_bytes) > 10_000


def test_committed_github_images_and_doc_links():
    img_dir = CODE_DIR / "docs" / "images"
    for fname in EXPECTED_SCREENSHOTS:
        p = img_dir / fname
        assert p.is_file(), f"Missing committed GitHub doc image: {p}"
        assert p.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    demo_gif = img_dir / "demo.gif"
    assert demo_gif.is_file() and demo_gif.read_bytes().startswith((b"GIF87a", b"GIF89a"))

    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    readme_zh = (REPO_ROOT / "README_zh-CN.md").read_text(encoding="utf-8")
    for fname in ("01_main_window.png", "02_role_workbench.png", "03_role_syntax_error.png", "05_ai_prompt_freeplan.png"):
        assert f"code/docs/images/{fname}" in readme
        assert f"code/docs/images/{fname}" in readme_zh

    for lang in ("en", "zh"):
        manual = (CODE_DIR / "docs" / f"USERS_MANUAL_{lang}.md").read_text(encoding="utf-8")
        assert "images/demo.gif" in manual
        for fname in MANUAL_SCREENSHOTS:
            assert f"images/{fname}" in manual
        guide = (CODE_DIR / "docs" / f"USER_CODE_GUIDE_{lang}.md").read_text(encoding="utf-8")
        assert "images/02_role_workbench.png" in guide
        assert "images/03_role_syntax_error.png" in guide
        assert "images/04_role_python_ref.png" in guide
        assert "&#x20;" not in guide
        tut = (CODE_DIR / "docs" / "tutorial" / f"TUTORIAL_{lang}.md").read_text(encoding="utf-8")
        assert "../images/demo.gif" in tut
        assert "../images/10_new_project_wizard.png" in tut
        assert "../images/11_transition_editor.png" in tut
        assert "../images/12_state_actions.png" in tut
        assert "../images/13_comm_monitor_gui.png" in tut
        assert "comm_monitor" in tut

    # Japanese manual is kept local until release push; verify whenever present
    ja_manual = CODE_DIR / "docs" / "USERS_MANUAL_ja.md"
    if ja_manual.is_file():
        manual_ja = ja_manual.read_text(encoding="utf-8")
        assert "images/demo.gif" in manual_ja
        for fname in MANUAL_SCREENSHOTS:
            assert f"images/{fname}" in manual_ja


def test_build_cooking_heater_package_layout_matches_v3_4_3(tmp_path: Path):
    res = build_cooking_heater_package(
        version="3.7.0",
        out_root=tmp_path,
        mock_binary=True,
        create_zip=True,
    )
    pkg_dir = res["package_dir"]
    zip_path = res["zip_path"]
    pkg_name = "StaTable-CookingHeater-Package-v3.7.0"

    assert pkg_dir.name == pkg_name
    assert zip_path.is_file()

    # Check top-level files & folders (EN + ZH guides, no Japanese docs in ZIP)
    assert (pkg_dir / "README_en.md").is_file()
    assert (pkg_dir / "README_zh.md").is_file()
    assert (pkg_dir / "INSTALL_GUIDE_en.md").is_file()
    assert (pkg_dir / "INSTALL_GUIDE_zh.md").is_file()
    assert (pkg_dir / "StaTable" / "StaTable.exe").is_file()
    assert (pkg_dir / "StaTable" / "_internal").is_dir()
    assert not (pkg_dir / pkg_name).exists(), "Must not contain nested duplicate package folder"
    assert not any(p.name.endswith("_ja.md") for p in pkg_dir.rglob("*.md")), "No Japanese docs in ZIP"

    # Check docs/ + screenshots + normalized image links
    for doc_name in (
        "ECLIPSE_INTEGRATION_zh.md",
        "LAYER_DESIGN_zh.md",
        "ROLE_FUNCTIONS_zh.md",
        "SPEC_STATE_ACTIONS_v1_en.md",
        "SPEC_STATE_ACTIONS_v1_zh.md",
        "USERS_MANUAL_en.md",
        "USERS_MANUAL_zh.md",
        "USER_CODE_GUIDE_en.md",
        "USER_CODE_GUIDE_zh.md",
        "TUTORIAL_en.md",
        "TUTORIAL_zh.md",
    ):
        assert (pkg_dir / "docs" / doc_name).is_file(), f"Missing packaged doc: {doc_name}"
    for fname in EXPECTED_SCREENSHOTS:
        assert (pkg_dir / "docs" / "images" / fname).is_file()
    pkg_tut_en = (pkg_dir / "docs" / "TUTORIAL_en.md").read_text(encoding="utf-8")
    assert "](images/01_main_window.png)" in pkg_tut_en
    assert "](../images/" not in pkg_tut_en

    # Check samples/
    assert (pkg_dir / "samples" / "cooking_heater_controller.xml").is_file()
    assert (pkg_dir / "samples" / "controller_box.py").is_file()

    # Check output/ (7 layers + common C runtime files)
    for layer in ("Application", "DriverInput", "DriverOutput", "MwGrill", "MwMicrowave", "MwOven", "MwSteam"):
        assert (pkg_dir / "output" / layer / f"statable_role_functions_{layer}.c").is_file()
    assert (pkg_dir / "output" / "statable_all.h").is_file()
    assert (pkg_dir / "output" / "osal.c").is_file()

    # Verify ZIP archive entries have clean single top-level folder prefix
    with zipfile.ZipFile(zip_path, "r") as zf:
        names = zf.namelist()
        assert names
        assert all(n.startswith(f"{pkg_name}/") for n in names)
        assert f"{pkg_name}/README_en.md" in names
        assert f"{pkg_name}/INSTALL_GUIDE_en.md" in names
        assert f"{pkg_name}/README_zh.md" in names
        assert f"{pkg_name}/INSTALL_GUIDE_zh.md" in names
        assert f"{pkg_name}/StaTable/StaTable.exe" in names
        assert f"{pkg_name}/samples/cooking_heater_controller.xml" in names
        assert f"{pkg_name}/output/MwOven/statable_role_functions_MwOven.c" in names
        assert f"{pkg_name}/docs/images/02_role_workbench.png" in names
