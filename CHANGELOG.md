## [Unreleased]

### Added
- **PowerSimBuilder v1.20.0 Event Schedule JSON Export / Import (`statable/psb_event_schedule.py`, `statable_gui/psb_event_schedule_dialog.py`)**:
  - Accessible via **Code generation -> PowerSimBuilder Event Schedule...** with zero-typing prefix-match ComboBoxes (`Layer`, `Event / Variable`, `Value`) and `QDoubleSpinBox` (`Time (s)`), exporting BOM-free UTF-8 JSON compatible with `PSB_EVENT_SCHEDULE_FILE` / `EventScheduleForm` and validating imported schedules against open layers, events, and `SystemVariables`.
- **Event Delivery & PowerSimBuilder `irq_*` Visualization (`statable_gui/event_definition_dialog.py`)**:
  - Expanded `EventDefinitionDialog` to 9 columns (`Delivery type` inline `QComboBox`, `ISR / PSB IRQ` showing `ISR -> irq_<NAME>` vs `SW Queue`, `Trigger`, and `Delivery & ISR Settings...` button) plus dynamic PowerSimBuilder port hints in `EventEditDialog`.
  - Added Simplified Chinese translations (`statable_zh_CN.ts` / `.qm`).
- **PowerSimBuilder `IRQ Log` Transition Coverage (`statable/psb_trace_coverage.py`, `PsbIrqLogCoverageDialog`)**:
  - Paste or load `LivePlotMonitorForm` `IRQ Log` output (`[IRQ]` / `[STATE] Layer: A -> B`) via **IRQ Log Coverage...** inside `PsbEventScheduleDialog` to inspect covered/uncovered transitions and fired/unfired events.
- **Cross-Repo Contract & Legacy XML Compatibility Tests (`test_v3_8_0_cross_repo_contract.py`)**:
  - Verifies XML (`delivery_type`, `SystemVariables`), `Event Schedule` JSON against `LiveEventDispatcher`, and clean loading of legacy v2.x/v3.5 XMLs.
- **Backward Compatibility**: XML schema (`xml_io.py`) and C code generation (`codegen/`) remain unchanged; existing projects and generated C code are 100% preserved.

## [3.7.0] — 2026-12-13

### Added
- **Role Function Workbench & Block-First C Editor (`Ctrl+Shift+R`) — PowerSimBuilder Interoperability**:
  - Designed to streamline end-to-end integration with **PowerSimBuilder**: inspect PowerSimBuilder's simulation-verified Python role definitions (`*_powersim.py` / `.psbrole.json`) read-only alongside embedded C role code, and port via `Draft C from Python (Offline)` or `Port Python -> C with AI...`.
  - Block-First C editing with inline block rename (double-click / `F2`), automatic top editable `0. [Locals]` collection/hoisting, right-click symbol insertion (`*var`, `EVENT_...`, `Literals`, `Context / Return`), non-collapsible function list with `Float List` / `Dock List`, and live full C function preview with active-block highlighting.
  - Real C compiler build syntax verification (`gcc` / `clang -std=c99 -fsyntax-only -Wall` + static fallback) on `Validate C`, `Save C Body`, and before closing (`Check & Close`), with red error banner (`[Block N] line, col` + `^` caret), `[ERR]` block badge, dual-editor red highlight, and auto-jump.
- **Free-Plan Hybrid AI Prompt Assistant (`Ctrl+Shift+A`)**:
  - Web AI Free Plan first (ChatGPT / Gemini / Claude; no API key required) + optional `GEMINI_API_KEY` Free Tier fallback.
  - UI-language auto-linked (`en` / `zh` / `ja`), Free-Plan context compression (`Compact` / `Medium` / `Large` + token estimate), 1-line Goal summary + multi-line modal (`Ctrl+Enter`), and 2-pane extraction preview (`2a` Raw AI Reply -> `2b` Verified Clean Code/JSON) with explicit Step 3 Apply bar.
- **Automated Documentation Screenshot & Demo GIF Capture (`code/tools/capture_doc_screenshots.py`)**:
  - Captures 13 high-DPI GUI screenshots (including live Mermaid diagram and UART Communication Monitor GUI) and a 7-slide animated `code/docs/images/demo.gif`.
  - New illustrated User's Manuals (`USERS_MANUAL_{en,zh}.md`) and GUI screenshot-first Tutorials & User Code Guides (`TUTORIAL_{en,zh}.md` including Step 8 UART Communication Monitor, `USER_CODE_GUIDE_{en,zh}.md`).
- **Release Packaging & Multilingual Offline Windows Installer**:
  - `code/tools/build_release_package.py` + `code/tools/StaTable_setup.iss` (Inno Setup 6).
  - Builds portable ZIP (`StaTable-CookingHeater-Package-v3.7.0.zip`) and offline 64-bit Windows installer (`StaTable-Setup-v3.7.0-x64.exe`, English / 简体中文 / 繁體中文 / 한국어, per-user or all-user without requiring admin privileges, `.statable` association).

### Test coverage
- Added 3 v3.7.0 suites (`test_v3_7_0_role_function_editor.py`, `test_v3_7_0_ai_prompt_freeplan.py`, `test_v3_7_0_doc_screenshots.py` — 21/21 PASS including full 7-layer generated C + Role Function compile-and-run E2E with `gcc -std=c99 -Wall -Wextra`).
- Total registered CI suites: 64 (`test_ci_registration.py` 64/64 PASS, `test_readme_consistency.py` 36/36 PASS, `mypy` 0 errors, `find_all_japanese.py` 0 lines).

---

## [3.6.0] — 2026-11-15

### Added
- **comm_monitor protocol layer** (ASCII mode): PING / LIST / GET / HELP.
  Generated: `statable_comm_monitor.c/h`, `statable_comm_config.h`,
  `statable_comm_registry.c/h`, `statable_comm_ring.c/h`,
  `statable_types.h` aggregator (by_layer mode).
- **`statable-monitor` Python SDK** (`code/statable_monitor/`):
  `StaTableMonitor`, `PStaBlogLogger` (psblog/v1 writer), `xml_mapper`
  (`frame_to_xml`, `data_line_to_xml`), `simulator`.
- **`statable_monitor_gui` reference GUI** (`code/statable_monitor_gui/`):
  simulator (triangle wave) + real COM (pyserial), live values,
  psblog logging with one batched Data line per sample.
  PyInstaller EXE: `code/tools/build_monitor_gui.ps1`.
- **GUI integration** (`statable_gui`):
  "Communication monitor" checkbox in code generation settings and
  in the code generation dialog, JSON persistence (p5, p9-p11c).

### Fixed
- `NameError: 'state_machine'` in `generate_all_layers` /
  `_generate_all_by_layer` when `comm_monitor.enabled=True` (p6).
- `statable_types.h` aggregator missing in by_layer mode (p7).
- `-Wdiscarded-qualifiers` in `comm_registry_read` under `-Werror` (p8).
- `_sbrk` undefined reference during ARM link with `snprintf` (p13).
- STX reentry in `RX_BODY` / `RX_CR` broke hot-plug recovery (p10c).
- Lenient GET id parsing (`GET 1x`, `GET 0,`, `GET 0,,1`) (p10b).

### Changed
- `PStaTable` → `StaTable` in logger/spec/tests (12 occurrences).
- `psblog_logger.write_many()` (spec §8 batched Data line).
- `@var` description always quoted (`""`) per spec §10.3.
- `CodeGenerationConfig.comm_monitor` persisted in to_dict/from_dict.

### Test coverage
- 85 comm_monitor + 23 psblog = 108 passed, 2 xfailed.
- ARM link: `firmware.bin` 39,696 bytes (30 .c files).

### Known limitations
- `statable_comm_commands.c` deferred to v3.6.1.
- `COMM_MONITOR_IDLE_MS` auto-clear deferred to v3.6.1.

---

# Changelog

All notable changes to StaTable will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [3.3.0] - 2026-10-04

### Added

- **File-level user code markers** — all generated `.c` files now
  emit an empty `[[STABLE_USER_CODE_START]]` / `[[STABLE_USER_CODE_END]]`
  block immediately after the include section. Users can hand-write
  `#include "..."` lines that are visible to every function in the
  file, and the marker-based merger preserves them on regeneration.
- `tools/test_user_code_roundtrip.py` — end-to-end test:
  inject → merge → gcc compile → ARM link.

### Fixed

- **CI test registration** — `test_v3_2_s1_wizard.py` and
  `test_v3_2_s2_signals.py` were present but never executed in CI.
  Now registered in `check.yml` Job 3.
- Add `test_ci_registration.py` meta test that fails if any
  `code/tests/test_*.py` is missing from `check.yml`.

### Changed

- Add `.gitattributes` to normalize line endings to LF.
- Add `--smoke-test` mode to `python -m statable` and
  `tools/smoke_frozen.py` for PyInstaller frozen EXE verification.
- Add `tools/test_user_code_compile.py` for user code injection
  compilation tests.

## [3.2.2] - 2026-10-03


### Fixed

- **GUI hang from toolbar Open button** — the toolbar "Open" QAction
  passed `triggered(bool)` to `open_project(filepath)`, causing the
  same hang as the v3.2.0 menu bug (fixed in v3.2.1 for the menu only).
  Now wrapped with `lambda: self.open_project()`.

### Added

- **Qt signal-slot safety regression tests** (`test_v3_2_s2_signals.py`,
  8 tests): verifies `open_project(bool)` normalization, lambda wrapper
  enforcement, and `isinstance(filepath, bool)` guard.

## [3.2.1] - 2026-10-03

### Fixed

- **GUI hang on Open Project** — `open_project()` was receiving the
  Qt `triggered(bool)` signal argument as `filepath`, resulting in
  `project_from_xml(False)` and a hang on `open(False, "rb")`.
  Both `open_project` (bool normalization) and `open_action`
  (lambda wrap) are now fixed.

### Added

- **Tab drag-and-drop reordering** — `QTabWidget.setMovable(True)`
  lets users reorder state-machine tabs by dragging.

## [3.2.0] - 2026-10-03

### Added

- **New Project Wizard** — 4-page wizard accessible from
  `File -> New Project...` (Ctrl+N):
  1. Project info (name, output folder)
  2. Template selection (3 templates)
  3. Customize names (rename States / Role Functions / Events /
     Interrupts / Variables / Flags / Queues)
  4. Preview before generation
- **3 project templates**:
  - `3-Layer (Driver / Middleware / Application) [Recommended]`
  - `Basic (Single Layer)`
  - `Empty Project`
- **Placeholder generation per layer** (5 states / 5 events /
  5 role functions) and globally (5 interrupts / 5 variables /
  5 flags / 5 event queues).
- **+58 unit tests** in `tests/test_v3_2_s1_wizard.py` covering
  templates, generation, rename, and file menu.

### Changed

- **File menu simplified** — single `New Project...` entry
  (previously `New Project (Empty)...` + `New Project (Wizard)...`).
- **Complete Chinese i18n for the New Project Wizard** —
  all page titles, labels, buttons, table headers, category values,
  template names, and template descriptions translated to
  Simplified Chinese.
- **README** — added "What's New in v3.2.0" section and
  "v3.2.0" roadmap entry; updated test count to 1537.
- **Test suite** — updated version expectations to 3.2.0 in
  `test_v3_0_s1_packaging.py`, `test_v3_0_s2_public_api.py`,
  `test_v3_0_s3_cli.py`.

### Fixed

- (none)

## [3.1.1] - 2026-10-03

### Changed

- **README updated for PyPI release** - added PyPI badges,
  `pip install statable` instructions, CLI usage section, and
  updated roadmap to reflect v3.0 / v3.1.0 as released.
- **License declaration migrated to SPDX format** in `pyproject.toml`
  (`license = "Apache-2.0"` instead of TOML table). The deprecated
  `License :: OSI Approved :: Apache Software License` classifier
  has been removed. This aligns with [PEP 639](https://peps.python.org/pep-0639/)
  and avoids the setuptools deprecation warning (deadline: 2027-02-18).
- **.gitignore hardened** - block `github-recovery*.txt` patterns
  to prevent accidental commit of GitHub 2FA recovery codes.

### Fixed

- (none)

## [3.1.0] - 2026-10-03

### Added

- **PyPI release** - `pip install statable` is now available at
  https://pypi.org/project/statable/
- **GitHub Release v3.1.0** with wheel + sdist attached.
- **CLI** - `statable-cli generate / validate / version`
- **Python API** - `import statable` with 21 public symbols.

### Chinese Language Support

- **Simplified Chinese GUI** - 97.4% translated (485 / 498 strings).
- **Language menu** - switch between English and Chinese.
- **Auto restart** on language change.

## [3.0.0] - 2026-10-02

### Added

- SDK foundation: CLI, Python SDK, Apache-2.0 license with
  commercial / OEM options.

[3.1.1]: https://github.com/akashi-hideki/StaTable/releases/tag/v3.1.1
[3.1.0]: https://github.com/akashi-hideki/StaTable/releases/tag/v3.1.0
[3.0.0]: https://github.com/akashi-hideki/StaTable/releases/tag/v3.0