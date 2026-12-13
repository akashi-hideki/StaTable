# StaTable Technical White Paper

**Version**: 2.0
**Date**: 2026-12-13
**Author**: Hideki Akashi
**Status**: Confidential — For Evaluation Purposes Only

---

## 1. Executive Summary

StaTable is a MISRA C:2012-aware state machine design and C code
generation tool for embedded systems. It enables embedded engineers
to design multi-layer state machines visually, author and compile-check
embedded C role functions aligned with **PowerSimBuilder** simulation
models, generate MISRA-compliant C99 code automatically, and monitor
live target variables over UART.

**Key Value Propositions:**
- **Zero-dependency core** — no third-party runtime libraries
- **MISRA C:2012 compliant** — validated by cppcheck with official addon
- **PowerSimBuilder interoperability (v3.7.0)** — side-by-side read-only Python reference (`*_powersim.py` / `.psbrole.json`) and Block-First C Role Function Workbench with real `gcc`/`clang` syntax verification
- **Free-Plan Hybrid AI Prompt Assistant (v3.7.0)** — no API key required; context-compressed prompts for ChatGPT / Gemini / Claude Free Plan + optional Gemini API fallback
- **UART Communication Monitor (v3.6.0)** — embedded `comm_monitor` protocol layer, `statable-monitor` Python SDK, PC monitor GUI, and `.psblog` trace logging
- **Eclipse integration** — standalone installer for Eclipse 4.41 + ARM Cross GCC
- **QEMU-verified** — ARM Cortex-M4 real-machine link proven
- **Global & Asia-ready distribution** — offline 4-language Windows x64 installer (English / 简体中文 / 繁體中文 / 한국어, no admin rights required), portable ZIP, and PyPI
- **Apache-2.0 licensed** — commercially usable

**Target Market:** Embedded engineers and appliance/industrial equipment
manufacturers in China, Asia-Pacific, Japan, and global markets—particularly
in automotive, medical, industrial, and smart home appliance sectors.

**Current Status:** v3.7.0 released (2026-12-13) on PyPI and GitHub Releases.
- 64 test suites / 2065+ PASS / 0 FAIL (including 7-layer C + Role Function compile-and-run E2E)
- mypy: 0 errors across core and codegen modules
- CI: 11 jobs green (Python 3.10–3.13, GCC strict, ARM Cortex-M4 link, MISRA)

---

## 2. Technical Overview

### 2.1 Architecture

StaTable employs a seven-layer state machine architecture (demonstrated
with the bundled CookingHeater reference project):

1. **Application** — top-level system logic
2. **MwMicrowave** — microwave control middleware
3. **MwOven** — oven control middleware
4. **MwGrill** — grill control middleware
5. **MwSteam** — steam control middleware
6. **DriverInput** — sensor / RX / door safety inputs
7. **DriverOutput** — heater / fan / TX outputs

The layered design allows independent development and testing of
each subsystem, with clear interfaces between layers.

### 2.2 Code Generation & Role Function Workbench (v3.7.0)

StaTable generates C99 code from a state × event matrix:

- **Table-driven dispatch** — optimized for embedded MCUs
- **State actions** — UML Entry / Exit / Do semantics
- **User code preservation** — marker-based merger protects
  hand-written code across regenerations (`[[STABLE_USER_CODE_START]]` /
  `[[STABLE_USER_CODE_END]]`)
- **Block-First Role Function Workbench (`Ctrl+Shift+R`)** — built
  specifically for **PowerSimBuilder interoperability**:
  - Outlines processing blocks with inline renaming (`F2` / double-click),
    automatically hoists local variable declarations into an editable top
    `0. [Locals]` section, and displays a live full C function preview with
    auto-detected `*var` local pointers
  - Runs real `gcc` / `clang -std=c99 -fsyntax-only -Wall` build syntax checks
    (plus static fallback) on validate, save, and close—pinpointing errors by
    block, line, column, and `^` caret
  - Links PowerSimBuilder Python role files (`*_powersim.py` / `.psbrole.json`)
    read-only side-by-side, with offline AST-to-C drafting and AI-assisted porting

### 2.3 Free-Plan Hybrid AI Prompt Assistant (v3.7.0)

- **No API key required** — targets ChatGPT, Gemini, and Claude Web Free Plans
  with automatic context compression (`Compact` / `Medium` / `Large` + token budget)
- **Optional Gemini API Free Tier fallback** via stdlib (`urllib.request`)
- **2-pane extraction preview (`2a` Raw AI Reply -> `2b` Verified Clean Code/JSON)**
  with explicit apply bar and UI-language synchronization (`en` / `zh` / `ja`)

### 2.4 UART Communication Monitor (v3.6.0)

- **Embedded `comm_monitor` layer** (UART ASCII: `PING`, `LIST`, `GET`, `HELP`)
- **Python SDK (`statable-monitor`)** with `psblog/v1` trace logger compatible with PowerSimBuilder
- **Standalone PC Monitor GUI (`StaTableMonitorGUI`)** with simulator mode and real COM support

### 2.5 Validation

- **35 validation rules** across 11 categories
- **MISRA C:2012 compliance** — cppcheck with official MISRA addon
- **ARM Cortex-M4 link verification** — proven on real hardware (`firmware.bin` 39,696 bytes with `comm_monitor` enabled)
- **QEMU execution** — netduinoplus2 emulation for CI

### 2.6 Interfaces

- **GUI** — PySide6-based, English / 简体中文 / 日本語 UI
- **CLI** — `statable-cli generate` / `validate` / `version`
- **Python SDK** — public API (`statable`, `codegen`, `statable_monitor`)
- **Eclipse Installer** — standalone tool (`v0.1.2`) for Eclipse 4.41 integration

---

## 3. Market Background

### 3.1 Global Embedded Tools Market

- 2025 market size: ~USD 5.9 billion
- Projected 2030: ~USD 10.4 billion (CAGR 12%)
- Drivers: MISRA C:2025 updates, UNECE R155/R156 cybersecurity,
  AI-assisted embedded engineering, shift from in-house to commercial toolchains

### 3.2 China & Asia-Pacific Market

- Growth rate: 1.5× global average
- Key sectors: automotive, medical, industrial, smart home appliances
- Demand: MISRA C compliance, offline installers compatible with corporate firewalls,
  local-language illustrated documentation, Eclipse/GCC integration

### 3.3 Regulatory Drivers

- **MISRA C:2025** — updated compliance requirements
- **UNECE R155/R156** — automotive cybersecurity
- **China GB standards** — local functional safety requirements

---

## 4. Technical Advantages

| Feature | StaTable v3.7.0 | Typical Competitor |
|---------|-----------------|-------------------|
| Runtime dependencies | Zero | Multiple |
| MISRA C:2012 | Native | Add-on |
| Role Function C Workbench | Block-first + live `gcc`/`clang` check | Plain text / External IDE |
| Simulation interoperability | PowerSimBuilder Python ref + `.psblog` | Vendor lock-in |
| AI assistance | Built-in Free-Plan hybrid (zero API key) | Paid subscription add-on |
| Target UART monitoring | Built-in `comm_monitor` + GUI | Separate paid tool |
| User code preservation | Marker-based | Manual |
| Eclipse integration | Native installer | Manual setup |
| Installer & UI localization | 4-lang offline EXE (EN/zh-CN/zh-TW/ko) + 3-lang UI | 1–2 languages |
| License | Apache-2.0 | Proprietary |

### 4.1 Quality Metrics

- **64 test suites / 2065+ PASS / 0 FAIL**
- **mypy: 0 errors** across core and codegen modules
- **CI: 11 jobs green** (Python 3.10–3.13, ARM link, gcc strict, MISRA)
- **Installer E2E**: silent per-user install -> `StaTable.exe --smoke-test --smoke-level=3` (19/19 PASS) -> clean uninstall
- **Eclipse Installer deep suite**: 80 PASS

### 4.2 Development Velocity

- Continuous evolution from v3.0 to v3.7.0 (473+ commits, 27 release tags)
- Demonstrates rapid, test-driven iteration across GUI, codegen, embedded protocols, and packaging

---

## 5. Intellectual Property

### 5.1 Development Timeline Proof

Release tags `v3.3.0` through `v3.5.3` have been timestamped using
RFC 3161 (FreeTSA), providing legally verifiable proof of existence.
Tags `v3.6.0` and `v3.7.0` are recorded with exact commit hashes in
`docs/ip/tag_timestamp_mapping.md` (timestamping pending).

**Location:** Repository root, `*.tsr` files
**Verification:** `openssl ts -verify` — existing `.tsr` files return `Verification: OK`

### 5.2 OSS License Compliance

**Core runtime dependencies: ZERO.**

Verified by:
```
$ pip show statable
Requires:           # empty
```

**GUI extra (PySide6):** LGPL-3.0, dynamically linked.
No source disclosure obligation for StaTable code.

**Build / Packaging tools:** PyInstaller (GPLv2 + Bootloader Exception),
Inno Setup 6 (Modified BSD-style license permitting commercial distribution).

**No GPL/AGPL contamination in runtime dependencies.**

Full statement: `docs/ip/OSS_COMPLIANCE.md`

### 5.3 Copyright

- **Author**: Hideki Akashi
- **License**: Apache-2.0 (allows commercial use, modification,
  distribution, and sublicensing)
- **Repository**: https://github.com/akashi-hideki/StaTable

### 5.4 Potential Patent Areas

The following areas may warrant patent consideration:
- Table-driven state machine dispatch with layered architecture
- Marker-based user code preservation across regenerations
- MISRA-aware code generation with rule suppression optimization
- Block-first embedded C role function workbench with automatic local-variable
  hoisting and live C99 compiler syntax-error pinpointing
- Bi-directional simulation-to-firmware workflow linking PowerSimBuilder Python
  role definitions and `.psblog` traces with generated embedded C code
- Context-compressed Free-Plan AI prompt pipeline with 2-pane syntax-verified extraction

*Consultation with a patent attorney is recommended before any public filing or disclosure.*

---

## 6. China & Global Market Fit

### 6.1 Localization

- **GUI UI** — English, 简体中文 (97.4%+), 日本語
- **Offline Windows Installer** — 4 languages: English, 简体中文, 繁體中文, 한국어 (`StaTable-Setup-v3.7.0-x64.exe`, no admin rights required, zero network access during install)
- **Illustrated Chinese & English documentation** (GUI screenshot-first, zero raw XML required):
  - `USERS_MANUAL_zh.md` / `USERS_MANUAL_en.md`
  - `TUTORIAL_zh.md` / `TUTORIAL_en.md` (including UART Communication Monitor)
  - `USER_CODE_GUIDE_zh.md` / `USER_CODE_GUIDE_en.md`
  - Animated walkthrough `demo.gif`

### 6.2 Integration

- **PowerSimBuilder** — Role Function Python reference (`*_powersim.py` / `.psbrole.json`) + `.psblog` trace plotting
- **Eclipse 4.41 ARM Cross GCC** — fully tested
- **QEMU netduinoplus2** — verified on emulator
- **STM32 support** — G4 recommended, G0/F4/F7 tested
- **GD32 compatible** — domestic Chinese MCU alternative

### 6.3 Distribution

- **PyPI** — `pip install statable` (v3.7.0 live)
- **GitHub Releases** — Offline Windows Installer EXE (~143.5 MB) + Portable ZIP (~202.6 MB, no Python required)

---

## 7. Business Model Options

### 7.1 Acquisition

Full transfer of all IP rights, source code, and documentation.
Buyer would gain:
- Complete StaTable codebase (Apache-2.0 licensed)
- Illustrated documentation & automated screenshot pipeline
- Multilingual offline Windows Installer & Eclipse Installer
- Development history with Git logs and RFC 3161 timestamps

### 7.2 Licensing

- **OEM License** — embed StaTable in commercial toolchains / MCU SDKs
- **Enterprise License** — site-wide deployment with priority support
- **Custom Development** — bespoke MCU targets, IDE plugins, or certification artifacts

### 7.3 Joint Venture

- Co-development of China/Asia-specific IDE integrations and templates
- Joint marketing in Chinese and Asia-Pacific embedded markets
- Revenue sharing model

---

## 8. Roadmap

### 8.1 Completed Milestones (v3.6.0 – v3.7.0)

- [x] UART Communication Monitor (`comm_monitor` + `statable-monitor` SDK + `StaTableMonitorGUI` + `.psblog`)
- [x] Block-First Role Function Workbench for PowerSimBuilder interoperability with real C syntax checking
- [x] Free-Plan Hybrid AI Prompt Assistant (zero API key required)
- [x] Illustrated User's Manual, GUI Tutorials & automated screenshot/GIF pipeline
- [x] Multilingual offline Windows Installer (`EN` / `zh-CN` / `zh-TW` / `ko`)

### 8.2 Next (v3.8 – v4.0)

- Extensible user command table (`statable_comm_commands.c`) and idle timeout wiring
- Expanded MCU & appliance templates (STM32H7, GD32, motor/power-electronics control)
- Deeper bi-directional PowerSimBuilder co-simulation sync

### 8.3 Long-term

- Integration with mainstream Chinese & global IDEs
- Functional safety qualification kits (IEC 61508, ISO 26262)
- Multi-vendor MCU support

---

## 9. Contact

**Author**: Hideki Akashi
**Repository**: https://github.com/akashi-hideki/StaTable
**PyPI**: https://pypi.org/project/statable/
**Email**: (available upon request)
**Location**: Japan

---

*This document is confidential and for evaluation purposes only. Its disclosure grants no license or rights.*
