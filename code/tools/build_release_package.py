#!/usr/bin/env python3
# code/tools/build_release_package.py
"""Assemble the portable binary ZIP package matching StaTable-CookingHeater-Package layout.

Package structure (aligned with StaTable-CookingHeater-Package-v3.4.3):
    StaTable-CookingHeater-Package-v<VERSION>/
      README_zh.md
      INSTALL_GUIDE_zh.md
      docs/
        ECLIPSE_INTEGRATION_zh.md
        LAYER_DESIGN_zh.md
        ROLE_FUNCTIONS_zh.md
        SPEC_STATE_ACTIONS_v1_en.md
        SPEC_STATE_ACTIONS_v1_zh.md
        USER_CODE_GUIDE_en.md
        USER_CODE_GUIDE_ja.md
        USER_CODE_GUIDE_zh.md
        TUTORIAL_en.md
        TUTORIAL_ja.md
        TUTORIAL_zh.md
        images/
          *.png
      samples/
        cooking_heater_controller.xml
        vending_machine.xml
        controller_box.py           (if present)
      output/
        <freshly generated 7-layer C code from cooking_heater_controller.xml>
      StaTable/
        StaTable.exe
        _internal/

Usage:
    # Full build (runs PyInstaller + C codegen + ZIP):
    python tools/build_release_package.py --version 3.7.0

    # Reuse existing code/dist/StaTable/ binary without re-running PyInstaller:
    python tools/build_release_package.py --version 3.7.0 --skip-pyinstaller

    # Dry-run / CI layout test with mock binary:
    python tools/build_release_package.py --version 3.7.0 --mock-binary --out-dir /tmp/pkg
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Dict, List, Optional

CODE_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = CODE_DIR.parent
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))


def read_project_version() -> str:
    """Read [project].version from code/pyproject.toml."""
    toml_path = CODE_DIR / "pyproject.toml"
    if toml_path.is_file():
        m = re.search(
            r'^version\s*=\s*"([^"]+)"',
            toml_path.read_text(encoding="utf-8"),
            flags=re.MULTILINE,
        )
        if m:
            return m.group(1)
    return "3.7.0"


def generate_cooking_heater_output(xml_path: Path, output_dir: Path) -> List[Path]:
    """Generate fresh 7-layer C code from cooking_heater_controller.xml."""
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
        items = (
            project_settings.items()
            if isinstance(project_settings, dict)
            else vars(project_settings).items()
        )
        for k, v in items:
            if hasattr(cfg, k):
                try:
                    setattr(cfg, k, v)
                except Exception:
                    pass

    # Match StaTable-CookingHeater-Package-v3.4.3 per-layer output layout
    cfg.folder_structure = "by_layer"
    output_dir.mkdir(parents=True, exist_ok=True)
    gen = CCodeGenerator(config=cfg)
    files = gen.generate_all_layers(layers, gd, role_lib)
    saved = gen.save_generated_code(files, str(output_dir))
    return [Path(p) for p in saved]


def _copy_doc_rewriting_image_links(src: Path, dst: Path) -> None:
    """Copy a Markdown doc into package/docs/, normalizing ../images/ -> images/."""
    text = src.read_text(encoding="utf-8", errors="replace")
    text = text.replace("](../images/", "](images/")
    text = text.replace("](code/docs/images/", "](images/")
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(text, encoding="utf-8")


def _run_pyinstaller(dist_dir: Path, work_dir: Path) -> Path:
    """Build portable Windows onedir binary using code/StaTable.spec."""
    spec_path = CODE_DIR / "StaTable.spec"
    if not spec_path.is_file():
        raise FileNotFoundError(f"PyInstaller spec not found: {spec_path}")
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--distpath",
        str(dist_dir),
        "--workpath",
        str(work_dir),
        str(spec_path),
    ]
    proc = subprocess.run(cmd, cwd=str(CODE_DIR))
    if proc.returncode != 0:
        raise RuntimeError(f"PyInstaller failed with exit code {proc.returncode}")
    binary_dir = dist_dir / "StaTable"
    if not binary_dir.is_dir():
        raise FileNotFoundError(f"Expected PyInstaller output directory missing: {binary_dir}")
    return binary_dir


def find_inno_setup_compiler() -> Optional[Path]:
    """Locate Inno Setup 6 ISCC.exe on Windows, or None if not installed."""
    for cand in (
        Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"),
        Path(r"C:\Program Files\Inno Setup 6\ISCC.exe"),
    ):
        if cand.is_file():
            return cand
    found = shutil.which("ISCC") or shutil.which("iscc")
    return Path(found) if found else None


def build_windows_installer(
    *,
    version: str,
    package_dir: Path,
    out_dir: Path,
    iscc_path: Optional[Path] = None,
) -> Path:
    """Compile StaTable-Setup-v<version>-x64.exe via Inno Setup 6."""
    iscc = iscc_path or find_inno_setup_compiler()
    if iscc is None or not iscc.is_file():
        raise FileNotFoundError(
            "Inno Setup 6 (ISCC.exe) not found. Install Inno Setup 6 to build Windows installer."
        )
    iss_path = CODE_DIR / "tools" / "StaTable_setup.iss"
    if not iss_path.is_file():
        raise FileNotFoundError(f"Inno Setup script not found: {iss_path}")
    license_path = REPO_ROOT / "LICENSE"

    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        str(iscc),
        f"/DAppVersion={version}",
        f"/DSourceDir={package_dir.resolve()}",
        f"/DOutputDir={out_dir.resolve()}",
        f"/DLicenseFile={license_path.resolve()}",
        str(iss_path),
    ]
    proc = subprocess.run(cmd, cwd=str(iss_path.parent))
    if proc.returncode != 0:
        raise RuntimeError(f"Inno Setup compiler failed with exit code {proc.returncode}")

    exe_path = out_dir / f"StaTable-Setup-v{version}-x64.exe"
    if not exe_path.is_file():
        raise FileNotFoundError(f"Expected installer EXE not found: {exe_path}")
    return exe_path


def build_cooking_heater_package(
    *,
    version: Optional[str] = None,
    out_root: Optional[Path] = None,
    binary_dir: Optional[Path] = None,
    skip_pyinstaller: bool = False,
    mock_binary: bool = False,
    create_zip: bool = True,
    create_installer: bool = False,
) -> Dict[str, Path]:
    """Assemble StaTable-CookingHeater-Package-v<version>/ and its .zip archive.

    Returns dict with keys 'package_dir' and (if create_zip) 'zip_path'.
    """
    ver = version or read_project_version()
    pkg_name = f"StaTable-CookingHeater-Package-v{ver}"
    target_root = Path(out_root) if out_root is not None else (REPO_ROOT / "dist_package")
    target_root.mkdir(parents=True, exist_ok=True)

    pkg_dir = target_root / pkg_name
    if pkg_dir.exists():
        shutil.rmtree(pkg_dir)
    pkg_dir.mkdir(parents=True, exist_ok=True)

    samples_src = CODE_DIR / "docs" / "samples"
    docs_src = CODE_DIR / "docs"

    # 1. Top-level guides (English + Simplified Chinese; no Japanese in distributable ZIP)
    for top_doc in ("README_en.md", "README_zh.md", "INSTALL_GUIDE_en.md", "INSTALL_GUIDE_zh.md"):
        src = samples_src / top_doc
        if src.is_file():
            text = src.read_text(encoding="utf-8", errors="replace")
            # Refresh version references in top-level guide copy
            text = re.sub(
                r"StaTable-CookingHeater-Package-v\d+\.\d+\.\d+",
                pkg_name,
                text,
            )
            (pkg_dir / top_doc).write_text(text, encoding="utf-8")

    # 2. docs/ (all v3.4.3 docs + v3.7.0 manuals/tutorials + screenshots in docs/images/)
    pkg_docs = pkg_dir / "docs"
    pkg_docs.mkdir(parents=True, exist_ok=True)

    doc_sources = [
        samples_src / "ECLIPSE_INTEGRATION_zh.md",
        samples_src / "LAYER_DESIGN_zh.md",
        samples_src / "ROLE_FUNCTIONS_zh.md",
        docs_src / "SPEC_STATE_ACTIONS_v1_en.md",
        docs_src / "SPEC_STATE_ACTIONS_v1_zh.md",
        docs_src / "USERS_MANUAL_en.md",
        docs_src / "USERS_MANUAL_zh.md",
        docs_src / "USER_CODE_GUIDE_en.md",
        docs_src / "USER_CODE_GUIDE_zh.md",
        docs_src / "tutorial" / "TUTORIAL_en.md",
        docs_src / "tutorial" / "TUTORIAL_zh.md",
    ]
    for src in doc_sources:
        if src.is_file():
            _copy_doc_rewriting_image_links(src, pkg_docs / src.name)

    images_src = docs_src / "images"
    if images_src.is_dir():
        pkg_images = pkg_docs / "images"
        pkg_images.mkdir(parents=True, exist_ok=True)
        for img in sorted(images_src.iterdir()):
            if img.is_file() and img.suffix.lower() in (".png", ".gif", ".jpg", ".svg"):
                shutil.copy2(img, pkg_images / img.name)

    # 3. samples/ (cooking_heater_controller.xml + vending_machine.xml + controller_box.py)
    pkg_samples = pkg_dir / "samples"
    pkg_samples.mkdir(parents=True, exist_ok=True)
    xml_sample = samples_src / "cooking_heater_controller.xml"
    if not xml_sample.is_file():
        raise FileNotFoundError(f"Required sample XML missing: {xml_sample}")
    shutil.copy2(xml_sample, pkg_samples / xml_sample.name)

    for extra_sample in (
        samples_src / "controller_box.py",
        docs_src / "tutorial" / "vending_machine.xml",
    ):
        if extra_sample.is_file():
            shutil.copy2(extra_sample, pkg_samples / extra_sample.name)

    # 4. output/ (freshly generated 7-layer C code)
    generate_cooking_heater_output(xml_sample, pkg_dir / "output")

    # 5. StaTable/ (portable PyInstaller onedir binary)
    pkg_bin = pkg_dir / "StaTable"
    if mock_binary:
        (pkg_bin / "_internal").mkdir(parents=True, exist_ok=True)
        (pkg_bin / "StaTable.exe").write_bytes(b"MOCK_STATABLE_EXE")
    else:
        if binary_dir is not None:
            src_bin = Path(binary_dir)
        elif skip_pyinstaller:
            src_bin = CODE_DIR / "dist" / "StaTable"
        else:
            src_bin = _run_pyinstaller(CODE_DIR / "dist", CODE_DIR / "build")
        if not src_bin.is_dir():
            raise FileNotFoundError(
                f"StaTable binary directory not found: {src_bin}. "
                "Run without --skip-pyinstaller or pass --binary-dir."
            )
        shutil.copytree(src_bin, pkg_bin)

    result: Dict[str, Path] = {"package_dir": pkg_dir}

    # 6. ZIP archive (single clean top-level StaTable-CookingHeater-Package-v<ver>/ folder)
    if create_zip:
        zip_path = target_root / f"{pkg_name}.zip"
        if zip_path.exists():
            zip_path.unlink()
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            for fp in sorted(pkg_dir.rglob("*")):
                if fp.is_file():
                    arcname = f"{pkg_name}/{fp.relative_to(pkg_dir).as_posix()}"
                    zf.write(fp, arcname)
        result["zip_path"] = zip_path

    # 7. Optional Windows Installer EXE via Inno Setup 6
    if create_installer:
        result["installer_path"] = build_windows_installer(
            version=ver,
            package_dir=pkg_dir,
            out_dir=target_root,
        )

    return result


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--version", default=None, help="Package version (default: pyproject.toml version)")
    ap.add_argument("--out-dir", default=None, help="Destination root directory (default: <repo>/dist_package)")
    ap.add_argument("--binary-dir", default=None, help="Existing PyInstaller StaTable/ directory to bundle")
    ap.add_argument("--skip-pyinstaller", action="store_true", help="Reuse code/dist/StaTable without building")
    ap.add_argument("--mock-binary", action="store_true", help="Create mock StaTable.exe for CI/layout tests")
    ap.add_argument("--no-zip", action="store_true", help="Only stage directory; skip .zip creation")
    ap.add_argument("--installer", action="store_true", help="Also build Windows Installer EXE via Inno Setup 6")
    args = ap.parse_args()

    res = build_cooking_heater_package(
        version=args.version,
        out_root=Path(args.out_dir) if args.out_dir else None,
        binary_dir=Path(args.binary_dir) if args.binary_dir else None,
        skip_pyinstaller=args.skip_pyinstaller,
        mock_binary=args.mock_binary,
        create_zip=not args.no_zip,
        create_installer=args.installer,
    )
    print(f"[OK] Package folder: {res['package_dir']}")
    if "zip_path" in res:
        mb = res["zip_path"].stat().st_size / (1024.0 * 1024.0)
        print(f"[OK] Package ZIP   : {res['zip_path']} ({mb:.2f} MB)")
    if "installer_path" in res:
        mb = res["installer_path"].stat().st_size / (1024.0 * 1024.0)
        print(f"[OK] Windows Setup : {res['installer_path']} ({mb:.2f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
