# StaTable User's Manual

- **Target Version**: StaTable v3.7.0
- **Audience**: Embedded firmware engineers designing MISRA C:2012 state machines
- **Languages**: [English](USERS_MANUAL_en.md) | [日本語](USERS_MANUAL_ja.md) | [简体中文](USERS_MANUAL_zh.md)

![StaTable v3.7.0 Animated Demo](images/demo.gif)

---

## Table of Contents

1. [Overview & Quick Start](#1-overview--quick-start)
2. [Main Window & Multi-Layer Design](#2-main-window--multi-layer-design)
3. [Global Definitions (SystemVariables, Flags & Interrupts)](#3-global-definitions-systemvariables-flags--interrupts)
4. [Role Function Workbench & C User Code Editing](#4-role-function-workbench--c-user-code-editing)
5. [C Build Syntax Check & Error Pinpointing](#5-c-build-syntax-check--error-pinpointing)
6. [PowerSimBuilder Integration (Read-Only Python Reference)](#6-powersimbuilder-integration-read-only-python-reference)
7. [Design Validation & Free-Plan AI Prompt Assistant](#7-design-validation--free-plan-ai-prompt-assistant)
8. [MISRA C:2012 Code Generation & Regeneration Safety](#8-misra-c2012-code-generation--regeneration-safety)
9. [Keyboard Shortcuts & Command Reference](#9-keyboard-shortcuts--command-reference)

---

## 1. Overview & Quick Start

**StaTable** is a state-transition matrix design environment and **MISRA C:2012-aware C99 code generator** for embedded systems.

### Key Capabilities
- **Multi-Layer Architecture**: Organize firmware into priority-ordered layers (e.g., `DriverInput`, `DriverOutput`, `MwMicrowave`, `MwOven`, `MwGrill`, `MwSteam`, `Application`).
- **Marker-Protected User Code**: Custom C implementations inside `/* [[STABLE_USER_CODE_START:...]] */ .. /* [[STABLE_USER_CODE_END:...]] */` are automatically preserved whenever you modify the state machine and regenerate C code.
- **Block-First Role Function Workbench (`Ctrl+Shift+R`)**: Outline processing blocks, auto-collect local variable declarations at the top (`[Locals]`), view the full C function live, and verify build syntax with `gcc`/`clang` before closing.
- **Free-Plan Hybrid AI Prompt Assistant (`Ctrl+Shift+A`)**: Generates compact prompts offline for **any AI chat tool** (including domestic/local AI services such as Qwen or DeepSeek, as well as web-based free plans; no API key required), plus optional `GEMINI_API_KEY` Free Tier where available.

### Launching StaTable
- **Portable Windows Package**: Extract `StaTable-CookingHeater-Package-v<ver>.zip` and double-click `StaTable\StaTable.exe`.
- **From Python**:
  ```bash
  pip install statable[gui]
  python -m statable
  ```
- **Switching UI Language**: Open **Language / 语言** in the menu bar to switch between **English**, **简体中文**, and **日本語**.

---

## 2. Main Window & Multi-Layer Design

![StaTable Main Window](images/01_main_window.png)

### Workspace Areas
1. **Menu Bar & Toolbar**:
   - **Global definitions / Type definitions / Event definitions / Interrupt settings / Layer settings**: Project-wide shared definitions.
   - **Role functions (`Ctrl+Shift+R`)**: Open the integrated Role Function Workbench & C Editor.
   - **Validation / AI diagnosis**: Run 35 design checks across 11 categories.
   - **AI Prompt (`Ctrl+Shift+A`)**: Open the Free-Plan Hybrid AI Prompt Assistant.
   - **Code generation / Generation settings / Save generated code**: Configure and emit C99 / MISRA C:2012 firmware files.
2. **Layer Tabs**: Each tab represents an independent state machine layer with an execution priority (lower priority numbers execute earlier).
3. **State Transition Matrix (Upper Left)**:
   - Rows = Events (including queued `[Q]` events); Columns = States.
   - Double-click any cell to define transitions, guard conditions, actions, and cell-level transition relations.
4. **Live Mermaid State Diagram (Lower Left)**: Automatically updates as you edit states and transitions.
5. **Settings Panel (Right)**: Manage the current layer's **State list** (including `Entry` / `Exit` / `Do` actions) and **Role function** list.

---

## 3. Global Definitions (SystemVariables, Flags & Interrupts)

Click **Global definitions** on the toolbar to manage shared variables and event flags stored in `SystemContext_t`:

![Global Definitions Dialog](images/07_global_definitions.png)

- **Global variables (`SystemVariables`)**: Define typed fields (`uint8_t`, `uint16_t`, `int32_t`, `float`, arrays, etc.), units, default values, groups, and descriptions.
- **Automatic Local Pointers in C**: Every SystemVariable is automatically exposed inside Role Functions as a local pointer (`T *const <var> = &ctx->data.<var>;`), allowing safe scalar access via `*<var>` (or `<var>[i]` for arrays).
- **Event flags**: Define shared bit-flags / bounded status flags accessible across layers.

---

## 4. Role Function Workbench & C User Code Editing

Open **Role functions (`Ctrl+Shift+R`)** to view and implement Role Functions across all layers while seeing the complete generated C function in real time.

![Role Function Workbench](images/02_role_workbench.png)

### Fixed C Signature Contract
StaTable generates a strictly fixed C function signature for every Role Function:
```c
int RoleFunc_<Layer>_<PascalName>(
    const TransitionContext_<Layer>_t *transition,
    SystemContext_t *ctx
)
```
Pre-declared variables available in your user code:
- `from_state`, `event`, `transition_id` (NULL-guarded for ISR calls)
- Local pointers `T *const <var> = &ctx->data.<var>;` (access scalar values via `*<var>`)
- `int ret = 0;` (set `ret = 0;` for OK/true or non-zero e.g. `ret = -1;` for error/false)

### Block-First Editing Workflow
1. **Left Pane — Role Function List**:
   - Search by name/description, filter by layer or `Stubs only`, and inspect `C` / `PSB` implementation status at a glance.
   - Click **Float List** to detach the list into a floating tool window when you want maximum width for the Full C Function preview (**Dock List** re-attaches it).
2. **Center-Top — Block Outline (`1. Block Outline`)**:
   - Plan logical processing steps first using **`+ Add Block`** or **`Preset...`** (`Single Block (Main)`, `Guard -> Logic -> Output`, `Read -> Process -> Write`).
   - **Inline Block Rename**: **Double-click** or press **`F2`** directly on any block in the list (or right-click → `Rename Block (F2)`) to rename it immediately.
   - When using a single default `Main` block, StaTable outputs pure C with zero extra block marker comments.
3. **Top Editable `[Locals]` Area (`0. [Locals]`) — Automatic Local Collection**:
   - Additional local variables declared or assigned inside any block (e.g., `int32_t err = *oven_target_temp;` or `duty_cmd = 50;`) are **automatically collected into `0. [Locals]`** at the top of `STABLE_USER_CODE` (MISRA / C89-friendly top-of-function declarations)—**no button press required**.
   - Click row **`0. [Locals]`** at any time to adjust inferred types or initializers (e.g. changing `int32_t duty_cmd = 0;` to `uint8_t duty_cmd = 0U;`).
4. **Center-Bottom — Selected Block Editor**:
   - Write C statements for the selected block.
   - **Right-click** (or click **`Insert Symbol...`**) to insert `*var`, `EVENT_<Layer>_...`, project Literals, or `from_state`/`event`/`ret = 0;` directly at the cursor.
   - Click **`AI Fill Block...`** to ask the AI Prompt Assistant to implement just the active block while aware of the full block outline.
5. **Right Pane (~60% Width) — Large Live Full C Function Preview**:
   - Always visible while editing; highlights the currently active block (or `[Locals]`) in sky blue and auto-detects used SystemVariables, Events, and Literals.
   - Click **`Save C Body`** to validate and write safely inside `/* [[STABLE_USER_CODE_START:...]] */ .. /* [[STABLE_USER_CODE_END:...]] */`.

---

## 5. C Build Syntax Check & Error Pinpointing

Because generated firmware code must compile cleanly, StaTable verifies C build syntax on **`Validate C`**, **`Save C Body`**, and automatically **before closing (`Check & Close` / window `×` / `Esc`)**.

![C Build Syntax Error Pinpointing](images/03_role_syntax_error.png)

### How Verification Works
1. **Real C Compiler Check (`gcc` / `clang -std=c99 -fsyntax-only -Wall`)**: When `gcc` or `clang` is on `PATH`, StaTable wraps your user code in a self-contained C99 translation unit containing all project `SystemVariables`, `States`, `Events`, and `Literals`, using `#line 1 "user_code.c"` for exact line/column mapping.
2. **Static Fallback**: If no C compiler is installed, StaTable runs built-in balanced-delimiter, duplicate-local, and missing-semicolon/colon-typo checks.

### Visual Error Pinpointing
When an error is detected (such as a trailing colon `:` instead of `;`):
- **Red Error Banner** above the Full C Function preview shows the exact block name, line, column, offending source line, and `^` caret pointer (remains visible while you fix the code).
- **`[ERR]` Red Badge** marks the offending block in the Block Outline.
- **Auto-Jump & Dual Red Highlight**: StaTable jumps directly to the offending block, moves the cursor to the exact error line/column, and highlights the error line in red in **both** the Block Editor and the Full C Function Preview.
- **Close Protection**: Clicking **`Check & Close`** (or `×`) prevents accidentally leaving broken syntax behind (`Stay & Fix` is the default action). If syntax is valid and unsaved edits exist, StaTable prompts **`Save & Close`**.

---

## 6. PowerSimBuilder Integration (Read-Only Python Reference)

StaTable integrates with **PowerSimBuilder** so simulation logic verified in Python can be cleanly reflected into embedded C.

![PowerSimBuilder Python Reference](images/04_role_python_ref.png)

- Click **`Link PowerSimBuilder...`** to link a PowerSimBuilder controller file (`*_powersim.py`) or portable role pack (`.psbrole.json`). The linked path is remembered automatically.
- The **Python Reference (PowerSimBuilder)** tab is **read-only** by design—edit Python in PowerSimBuilder, then bring verified logic into StaTable C Workbench via:
  - **`Draft C from Python (Offline)`**: Offline Python-AST-to-C converter translating `self.globals["var"]` into `*var` and `return` into `ret = ...;`, automatically hoisting local variables to `[Locals]`.
  - **`Port Python -> C with AI...`**: Opens the Free-Plan AI Prompt Assistant pre-configured to port the Python reference into MISRA C:2012 C code.
- Use **`Role Pack...`** (`Export / Import .psbrole.json`) to exchange role function implementations across tools and team members.

---

## 7. Design Validation & Free-Plan AI Prompt Assistant

### 7.1 Design Validation (`Validation / AI diagnosis`)
StaTable includes 35 validation rules across 11 categories (unreachable states, unused events, missing initial states, orphan role functions, timer/flag/queue checks, etc.).

![Validation Dialog](images/08_validation_dialog.png)

Click **`Open AI Prompt Assistant (Free Plan)...`** directly from the Validation dialog to attach validation issues and generate a diagnosis prompt.

### 7.2 Free-Plan Hybrid AI Prompt Assistant (`Ctrl+Shift+A`)

![AI Prompt Assistant Free Plan](images/05_ai_prompt_freeplan.png)

1. **Web AI Free Plan First (No API Key Required)**:
   - Choose a mode (`auto`, `diagnosis`, `role_c`, `design_review`, `custom`).
   - Prompt language automatically follows your StaTable UI language (`en` / `zh` / `ja`) and can be overridden in the toolbar.
   - **Automatic Context Compression**: Keeps prompts compact for free web chats and shows live character count, token estimate, and size badge (`Compact` / `Medium` / `Large`).
   - Click **`Copy Prompt`** and paste into any AI chat tool (such as Qwen, DeepSeek, or any web-based free plan; quick-open buttons **`Copy & Open Gemini Web`**, **`Copy & Open ChatGPT`**, and **`Copy & Open Claude`** are also provided where those services are accessible).
   - Optional **`Run Gemini API (if key set)`** runs directly when `GEMINI_API_KEY` is configured, and gracefully guides you to the Web Free Plan otherwise.
2. **1-Line Goal Summary + Multi-Line Goal Editor**:
   - The Goal bar stays compact on 1 line; **double-click** it or click **`Edit...`** to open the large multi-line Goal editor (**`Ctrl+Enter`** to save).

   ![Multi-Line Goal Editor](images/06_ai_goal_editor.png)

3. **2-Pane Extraction Preview (`2a` → `2b`) & Explicit Step 3 Apply**:
   - Paste the entire AI chat reply (including prose and Markdown) into **`2a. Raw AI Reply`** (or click **`Paste Clipboard & Extract`**).
   - **`2b. Extracted Valid Output`** displays only the clean, syntax-verified C code or validated JSON changes that will actually be applied.
   - Review `2b` (editable if you want minor tweaks), then click the explicit **Step 3 Apply** button.

---

## 8. MISRA C:2012 Code Generation & Regeneration Safety

Click **Code generation** on the toolbar to preview and save C99 / MISRA C:2012 source files.

![Code Generation Dialog](images/09_code_generation.png)

### Key Options
- **Folder Structure**: `by_layer` (one subfolder per layer + shared root runtime, used by the CookingHeater package), `by_type` (`include/` + `src/`), or `flat`.
- **OS Type**: `NonRTOS` (bare-metal) or RTOS OSAL abstraction (`osal.h` / `osal.c`).
- **Merge Mode (Enabled by Default)**: Re-generating code merges existing files using `/* [[STABLE_USER_CODE_START:...]] */ .. /* [[STABLE_USER_CODE_END:...]] */` and `/* [[STABLE_USER_CODE_TAIL_START]] */` markers so all Role Function implementations, `[Locals]`, and block outlines survive design changes intact.
- **Comm Monitor (v3.6.0+)**: Optional UART ASCII GET telemetry (`PING` / `LIST` / `GET` / `HELP`) compatible with `StaTableMonitorGUI` (`python -m statable_monitor_gui`), `statable-monitor` Python SDK, and PowerSimBuilder `.psblog` traces:

![Communication Monitor GUI](images/13_comm_monitor_gui.png)

---

## 9. Keyboard Shortcuts & Command Reference

### GUI Shortcuts

| Shortcut / Action | Function |
|---|---|
| `Ctrl+N` | New Project Wizard |
| `Ctrl+O` / `Ctrl+S` | Open / Save Project XML |
| `Ctrl+Shift+R` | Open Role Function Workbench & C Editor |
| `Ctrl+Shift+A` | Open Free-Plan AI Prompt Assistant |
| `F2` or Double-Click (on Block List) | Rename processing block inline |
| `Right-Click` (in C Block Editor) | Insert `*var`, `EVENT_...`, Literal, or Context token |
| `Double-Click` (on AI Goal field) | Open multi-line Goal editor (`Ctrl+Enter` to save) |

### CLI & Automation Tools

```bash
# Launch GUI
python -m statable

# Generate C code from XML via CLI
python code/tools/gen_output_from_xml.py --xml code/docs/samples/cooking_heater_controller.xml --out output

# Regenerate all manual/tutorial screenshots + demo.gif
python code/tools/capture_doc_screenshots.py --enable-mermaid

# Build portable Windows binary ZIP (StaTable-CookingHeater-Package-v<ver>.zip)
python code/tools/build_release_package.py --version 3.7.0

# Run smoke tests (levels 0-3)
python -m statable --smoke-test --smoke-level=3
```


---

## PowerSimBuilder v1.20.0 Integration (Event Schedule & ISR/IRQ Visibility)

### Event Definitions: Delivery Type & `ISR / PSB IRQ` Column
- Open **Event definitions** (`Edit -> Event Definitions...`).
- Change **Delivery type** (`DIRECT` / `QUEUE` / `DOUBLE`) directly in the table or via **Delivery & ISR Settings...**:
  - `DIRECT` / `DOUBLE` displays **`ISR -> irq_<EVENT>`** (exposed as an interrupt input port in PowerSimBuilder's MCU Subsystem).
  - `QUEUE` displays **`SW Queue`** (dispatched via software queue `[SW] <Layer>:<EVENT>`).
- Existing StaTable XML files and generated MISRA C code remain 100% backward-compatible.

### PowerSimBuilder Event Schedule (`Code generation -> PowerSimBuilder Event Schedule...`)
- Automatically generates a starter schedule from all open layers, events, and `SystemVariables`.
- Uses prefix-match ComboBoxes (`Layer`, `Event / Variable`, `Value`) and a time spinbox (`Time (s)`) to avoid manual typing.
- Click **Validate** to verify symbols against your StaTable project, then **OK** to store `<PowerSimEventSchedule>` inside the single StaTable XML project (if empty/unused, nothing extra is written to XML).
