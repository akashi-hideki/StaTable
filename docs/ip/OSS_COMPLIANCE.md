# OSS License Compliance Statement

**Product**: StaTable v3.7.0
**Date**: 2026-12-13
**Author**: Hideki Akashi

## Summary

StaTable v3.7.0 is fully compliant with all OSS licenses of its dependencies
and is safe for commercial distribution, including sale to third parties.

## Runtime Dependencies

### Core (`pip install statable`)

**Zero dependencies.** Confirmed by:

```
$ pip show statable
Requires:           # empty

$ pipdeptree --packages statable
statable==3.7.0     # no children
```

No third-party libraries are bundled with or required by StaTable core.
- The **Role Function Workbench** backend (`statable/role_function_code.py`) uses Python stdlib only (and invokes the user's local `gcc` / `clang` as an external subprocess when available).
- The **Free-Plan Hybrid AI Prompt Assistant** (`codegen/validate/ai_prompt_engine.py`) uses Python stdlib only (`urllib.request` for optional Gemini API Free Tier fallback; Web AI Free Plan requires zero network calls or API keys).

### GUI Extra (`pip install statable[gui]`)

**PySide6** - `LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only`
- Distributed under **LGPL-3.0** terms.
- **Dynamically linked** (DLL) -> no source disclosure obligation for StaTable source code.
- License text included in the distribution.
- LGPL requirement met: users can replace PySide6 with a compatible version.

### Optional Communication Monitor Serial Support (`statable_monitor`)

**pyserial** (optional for real COM ports) - `BSD-3-Clause`
- Permissive BSD license; simulator mode works with zero third-party dependencies.

## Build & Packaging Tools (not distributed as runtime source dependencies)

**PyInstaller** - GPLv2 with **Bootloader Exception**.
- The exception explicitly permits distribution of proprietary
  or permissively licensed applications built with PyInstaller.
- Reference: https://github.com/pyinstaller/pyinstaller/blob/develop/COPYING.txt

**Inno Setup 6** - Modified BSD-style License (Inno Setup License).
- Explicitly permits free commercial and non-commercial distribution of
  installer executables (`StaTable-Setup-v3.7.0-x64.exe`).
- Reference: https://jrsoftware.org/files/is/license.txt

## Development & Documentation Dependencies (not distributed)

`pytest`, `pycparser`, `mypy`, `coverage`, `tomli`, `Pillow` (MIT-CMU, used only
for automated `demo.gif` capture in `code/tools/capture_doc_screenshots.py`) -
used only for testing, documentation, and development. Not required by StaTable runtime.

## No GPL/AGPL Contamination

Packages detected in the developer's global environment (see `licenses_gpl_check.txt`)
such as PyMuPDF (AGPL-3.0), PyQt5 / PyQt6 (GPL-3.0), Unidecode (GPLv2+),
Win32Security (GPLv3), django-autoslug (LGPL), psycopg2-binary (LGPL), and
opentimestamps (LGPLv3+) are **NOT** dependencies of StaTable.

## Verification Commands

```
pip show statable           # Requires: empty
pip-licenses --packages statable
pipdeptree --packages statable
```

## Compliance Checklist

- [x] No GPL/AGPL in runtime dependencies
- [x] Zero third-party AI SDK dependencies (stdlib only)
- [x] PySide6 (LGPL) dynamically linked
- [x] PySide6 license text included in distribution
- [x] PyInstaller Bootloader Exception documented
- [x] Inno Setup 6 commercial distribution license documented
- [x] Dev and doc-capture dependencies excluded from runtime requirements
- [x] Updated license inventory stored in `docs/ip/` (2026-12-13)

## Conclusion

StaTable v3.7.0 can be commercially distributed and sold without
any OSS license restrictions on its own source code.
