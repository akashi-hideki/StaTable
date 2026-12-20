# StaTable Portable Package — CookingHeater 7-Layer Sample (v3.7.0)

**MISRA C:2012-aware state machine design, C99 code generation, Block-First Role Function Workbench, Free-Plan AI Prompt Assistant, and UART Communication Monitor for embedded systems.**

![StaTable v3.7.0 Demo](docs/images/demo.gif)

---

## Package Contents

This portable package is **ready to run on Windows 10/11 (x64) with no Python installation required**:

```text
StaTable-CookingHeater-Package-v3.7.0/
├── README_en.md                 <- This file (English)
├── README_zh.md                 <- Package overview (Simplified Chinese)
├── INSTALL_GUIDE_en.md          <- Installation & troubleshooting (English)
├── INSTALL_GUIDE_zh.md          <- Installation & troubleshooting (Chinese)
├── StaTable/
│   ├── StaTable.exe             <- Double-click to launch StaTable GUI
│   └── _internal/               <- Bundled runtime libraries (keep with StaTable.exe)
├── samples/
│   ├── cooking_heater_controller.xml  <- 7-layer multi-function oven controller sample
│   ├── controller_box.py              <- PowerSimBuilder Python simulation reference
│   └── vending_machine.xml            <- 3-layer vending machine sample
├── output/                      <- Freshly generated 7-layer MISRA C:2012 C99 source files
└── docs/
    ├── USERS_MANUAL_en.md       <- Illustrated User's Manual (English)
    ├── USERS_MANUAL_zh.md       <- Illustrated User's Manual (Chinese)
    ├── TUTORIAL_en.md           <- Step-by-step GUI Tutorial + UART Comm Monitor (English)
    ├── TUTORIAL_zh.md           <- Step-by-step GUI Tutorial + UART Comm Monitor (Chinese)
    ├── USER_CODE_GUIDE_en.md    <- C User Code & Role Workbench Guide (English)
    ├── USER_CODE_GUIDE_zh.md    <- C User Code & Role Workbench Guide (Chinese)
    ├── SPEC_STATE_ACTIONS_v1_en.md / _zh.md
    ├── LAYER_DESIGN_zh.md / ROLE_FUNCTIONS_zh.md / ECLIPSE_INTEGRATION_zh.md
    └── images/                  <- All manual & tutorial screenshots + demo.gif
```

---

## Quick Start (5 Minutes)

1. **Extract** `StaTable-CookingHeater-Package-v3.7.0.zip` to a **pure ASCII path** (e.g., `C:\StaTable\`).
2. **Launch**: Double-click `StaTable\StaTable.exe` (keep `_internal\` in the same folder).
3. **Open the 7-Layer Sample**:
   - Click **File → Open Project...** and select `samples\cooking_heater_controller.xml`.
   - Switch UI language anytime via **Language / 语言** in the menu bar (`English` / `简体中文`).
4. **Edit Role Function C Code (`Ctrl+Shift+R`)**:
   - Open **Role functions** to edit `output\` C code using the Block-First outline, automatic top `[Locals]` declarations, live Full C Function Preview, and built-in C syntax verification (`gcc` / `clang` or static fallback) before closing.
   - Link `samples\controller_box.py` on Tab 2 to inspect PowerSimBuilder Python reference logic.
5. **AI Prompt Assistant (`Ctrl+Shift+A`)**:
   - Generate compact prompts offline for **any AI chat tool** (including domestic/local AI services such as Qwen or DeepSeek, as well as web-based free plans; no API key required) or run `GEMINI_API_KEY` Free Tier directly where available, with 2-pane (`2a` Raw Reply → `2b` Verified Output) extraction.
6. **Generate & Regenerate Safely**:
   - Click **Code generation** with **Merge: Enabled** to regenerate C code while preserving all user code inside `/* [[STABLE_USER_CODE_START:...]] */ .. /* [[STABLE_USER_CODE_END:...]] */`.
   - Enable **Generate comm_monitor code (ASCII GET protocol)** to monitor live MCU variables over UART and log `.psblog` traces for PowerSimBuilder.

---

## Documentation Map

| Goal | English | Simplified Chinese |
|---|---|---|
| Install & first launch | `INSTALL_GUIDE_en.md` | `INSTALL_GUIDE_zh.md` |
| Hands-on GUI Tutorial (+ UART Monitor) | `docs/TUTORIAL_en.md` | `docs/TUTORIAL_zh.md` |
| Complete User's Manual (with screenshots) | `docs/USERS_MANUAL_en.md` | `docs/USERS_MANUAL_zh.md` |
| Role Function C User Code Guide | `docs/USER_CODE_GUIDE_en.md` | `docs/USER_CODE_GUIDE_zh.md` |
| State Actions Specification | `docs/SPEC_STATE_ACTIONS_v1_en.md` | `docs/SPEC_STATE_ACTIONS_v1_zh.md` |

---

## Important Notes

- **Do not move `StaTable.exe` away from `_internal\`**: Both must remain in `StaTable\`.
- **Use ASCII-only directory paths** (e.g., `C:\projects\cooking\`) for best compatibility with embedded GCC / ARM toolchains.
- **Keep custom C code inside `STABLE_USER_CODE_START..END` markers** (the Role Function Workbench handles this automatically).

---

- **GitHub Repository**: `https://github.com/akashi-hideki/StaTable`
- **License**: Apache-2.0
