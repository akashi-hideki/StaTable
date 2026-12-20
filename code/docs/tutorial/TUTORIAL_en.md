# StaTable Hands-On Tutorial (GUI Visual Guide)

- **Target Version**: StaTable v3.7.0
- **Goal**: Design a multi-layer embedded state machine in the StaTable GUI, generate MISRA C:2012 code, implement Role Functions safely, and monitor live firmware variables over UART—**no manual XML editing required**.
- **Languages**: [English](TUTORIAL_en.md) | [日本語](TUTORIAL_ja.md) | [简体中文](TUTORIAL_zh.md)

![StaTable v3.7.0 Animated Demo](../images/demo.gif)

---

## Workflow Overview

1. **Create / Open a Project** using the New Project Wizard (`Ctrl+N`) or sample project
2. **Define Shared Variables** in Global Definitions
3. **Fill the State Transition Matrix** & **State Actions** visually
4. **Validate Design** & optionally use the **Free-Plan AI Prompt Assistant**
5. **Generate MISRA C:2012 Code** (with **UART Communication Monitor** enabled)
6. **Implement Role Functions** in the Block-First C Workbench & verify build syntax
7. **Monitor Live Variables over UART** with `StaTableMonitorGUI` & export `.psblog` traces

---

## Step 1: Create or Open a Project

Press **`Ctrl+N`** (or **File → New Project...**) to open the **New Project Wizard**:

![New Project Wizard](../images/10_new_project_wizard.png)

- Choose **3-Layer (Driver / Middleware / Application)** for embedded firmware (or **Basic** for a single-layer test).
- Or open the included 7-layer sample project **`code/docs/samples/cooking_heater_controller.xml`** via **File → Open** to explore a complete real-world controller right away:

![StaTable Main Window](../images/01_main_window.png)

**What you see on the Main Window:**
- **Layer Tabs**: Each tab is an independent state machine layer (e.g., `DriverInput`, `DriverOutput`, `MwOven`, `Application`). Lower priority numbers run first.
- **State Transition Matrix (Upper Left)**: Rows = Events (`[Q]` indicates queued events), Columns = States.
- **Live Mermaid Diagram (Lower Left)**: Automatically redraws whenever you add states or transitions.
- **Right Panel**: Quick access to the current layer's **State list** and **Role function** list.

---

## Step 2: Define Global Variables & Flags

Click **Global definitions** on the toolbar to register shared firmware data (`SystemContext_t`):

![Global Definitions Dialog](../images/07_global_definitions.png)

1. Enter variable **Title**, **Name** (e.g. `oven_target_temp`, `heater_top_duty`, `thermistor_top`), **Type** (`uint8_t`, `uint16_t`, `int32_t`, `float`, etc.), **Unit**, and **Initial value**.
2. Every variable registered here automatically becomes a local pointer (`*oven_target_temp`, `*heater_top_duty`) inside generated C Role Functions—and can also be read live over UART via the **Communication Monitor** (Step 8).

---

## Step 3: Edit State Transitions in the Matrix

Double-click any cell `(Event, State)` in the State Transition Matrix to open the **Transition Editor**:

![Transition Editor Dialog](../images/11_transition_editor.png)

1. Click **Add row** to create a transition.
2. Fill in **Title**, **Condition** (optional guard expression), **Action** (Role Function to execute), **Target** state, and **Mode** (`Commit` or `Tentative`).
3. Click **OK**—the Matrix cell and the **Mermaid state diagram** update immediately.

---

## Step 4: Configure State Actions (`Entry` / `Exit` / `Do`)

In the right-hand **State list**, select a state (such as `PidHeating`) and open its **State Actions** dialog:

![State Actions Dialog](../images/12_state_actions.png)

- Switch between the **Entry**, **Exit**, and **Do** tabs.
- Click **`+ Add`**, choose **Type** (`role` or `fire_event`), pick the **Target** from the drop-down combo box (no manual typing errors), and optionally attach a **Condition**.
- You can also create or edit Role Functions and Events directly via the bottom buttons.

---

## Step 5: Validate Design & Use Free-Plan AI Assistance

Click **Validation / AI diagnosis** on the toolbar to run 35 built-in design checks across 11 categories (unreachable states, unused events, missing initial states, orphan role functions, etc.):

![Validation Dialog](../images/08_validation_dialog.png)

Need help fixing warnings or drafting logic? Click **`Open AI Prompt Assistant (Free Plan)...`** (or press **`Ctrl+Shift+A`** anywhere):

![AI Prompt Assistant Free Plan](../images/05_ai_prompt_freeplan.png)

1. **No API key required**: StaTable compresses the relevant context offline (`Compact` / `Medium` / `Large` token indicator) for **any AI chat tool** (including domestic/local AI services such as Qwen or DeepSeek, as well as web-based free plans), or runs `GEMINI_API_KEY` Free Tier directly if set where available.
2. **Goal input**: Keep a short 1-line summary in **Goal**, or double-click it / click **`Edit...`** to open the multi-line Goal editor (**`Ctrl+Enter`** to save):

![Multi-Line Goal Editor](../images/06_ai_goal_editor.png)

3. **2-Pane Safe Extraction (`2a` → `2b`)**: Copy the prompt into your web AI, paste the entire reply into **`2a. Raw AI Reply`** (click **`Paste Clipboard & Extract`**), verify the clean extracted output in **`2b`**, and click **Step 3 Apply**.

---

## Step 6: Generate MISRA C:2012 Code (with Communication Monitor)

Click **Code generation** on the toolbar to preview and emit C99 / MISRA C:2012 files:

![Code Generation Dialog](../images/09_code_generation.png)

1. Choose **Output directory** and verify **Merge: Enabled** (so future regenerations preserve all your C user code automatically).
2. Check **`Generate comm_monitor code (ASCII GET protocol)`** to include the built-in UART variable telemetry module in your generated firmware.
3. Click **Code generation** to preview the generated `.c` / `.h` files, then click **Save**.

---

## Step 7: Implement Role Function C Code & Verify Build Syntax

Press **`Ctrl+Shift+R`** (or click **Role functions** on the toolbar) to open the **Role Function Workbench**:

![Role Function Workbench](../images/02_role_workbench.png)

1. **Locate your generated C folder** (`Locate C Folder...`) if not already linked.
2. **Plan your code in blocks** (`1. Block Outline`):
   - Use `+ Add Block` or `Preset...` (`Guard -> Logic -> Output`, etc.), or stick with a single `Main` block for short functions.
   - **Double-click or press `F2`** directly on any block in the list to rename it.
3. **Write C statements in the active block**:
   - **Right-click** inside the editor (or click `Insert Symbol...`) to insert `*var`, `EVENT_...`, Literals, or `ret = 0;`.
   - Additional local variables you write in blocks (e.g. `err`, `duty_cmd`) are **automatically collected into `0. [Locals]`** at the top of the function—click `0. [Locals]` anytime to adjust types or initializers.
   - The **Large Live Full C Function Preview** on the right always shows the complete generated C function and highlights your active block.
4. **Build Syntax Verification Before Closing**:
   - Click **`Validate C`**, **`Save C Body`**, or **`Check & Close`**. StaTable runs `gcc` / `clang -std=c99 -fsyntax-only` (with static fallback) to make sure your code compiles cleanly.
   - If there is a syntax error (such as a trailing `:` instead of `;`), StaTable shows a **red error banner** with exact block/line/column and `^` pointer, marks `[ERR]` on the block list, highlights the error line in red in both editors, and jumps straight to it:

![C Build Syntax Error Pinpointing](../images/03_role_syntax_error.png)

5. **Optional PowerSimBuilder Sync (Tab 2)**:
   - Open the **Python Reference (PowerSimBuilder)** tab and click **`Link PowerSimBuilder...`** to view verified simulation Python (`*_powersim.py` or `.psbrole.json`) read-only, then click **`Draft C from Python (Offline)`** or **`Port Python -> C with AI...`** to port it to C:

![PowerSimBuilder Python Reference](../images/04_role_python_ref.png)

---

## Step 8: Monitor Live Firmware Variables over UART (`comm_monitor`)

When **`Generate comm_monitor code (ASCII GET protocol)`** is enabled in Step 6, StaTable automatically generates a lightweight, read-only UART telemetry layer exposing every Global Variable from Step 2.

### 8.1 Protocol Summary (ASCII GET-Only)
- **Frame format**: `STX (0x02)` + ASCII command + `CR (0x0D)` + `ETX (0x03)` (no binary framing, no CRC overhead, read-only for safety).
- **Supported commands**:
  - `PING` — verify MCU connectivity (`PONG`)
  - `LIST` — enumerate all registered `SystemVariables` (ID, name, C type)
  - `GET <id>` — read the live value of a variable from `SystemContext_t`
  - `HELP` — list available commands
- **Polling**: PC-controlled (minimum 100 ms, default 200 ms) so MCU CPU load stays bounded.

### 8.2 Using the PC Reference GUI (`StaTableMonitorGUI`)
Launch the standalone monitor GUI (no hardware required to try Simulator mode!):

```bash
python -m statable_monitor_gui
```
*(Or run the standalone Windows executable `StaTableMonitorGUI.exe`.)*

![Communication Monitor GUI](../images/13_comm_monitor_gui.png)

1. **Try Simulator Mode first**: Leave **`Simulator`** checked and click **`Connect`** (`Connected: SIM@115200`).
2. **Or connect to a real MCU**: Uncheck `Simulator`, click **`R`** to scan COM ports, select your board's COM port & baud rate (default `115200`), and click **`Connect`**.
3. **Select variables**: Click **`Refresh LIST`** / **`Select all`** on the left—live values appear immediately in the **`Live values`** table on the right.
4. **Record `.psblog` traces for PowerSimBuilder**:
   - Set **Period (ms)** (e.g. `200`) and **Max samples**, then click **`Start Log...`** to save a `.psblog` file.
   - Open the saved `.psblog` directly in **PowerSimBuilder** to plot real-hardware waveforms alongside simulation curves!

### 8.3 Scripting with the Python SDK (`statable_monitor`)
You can also automate hardware verification tests in Python:

```python
from statable_monitor import StaTableMonitor

with StaTableMonitor.connect("COM3", baudrate=115200) as mon:
    print(mon.ping())
    print(mon.list_variables())
    vals = mon.get_many(["oven_current_temp", "heater_top_duty"])
    print(vals)
```

---

## Step 9: Iterate Safely

Whenever your requirements change:
1. Edit states, transitions, or variables in the StaTable GUI.
2. Click **Code generation → Save** (with **Merge: Enabled**).
3. All your Role Function C implementations (`[Locals]` + blocks) inside `STABLE_USER_CODE_START..END` are preserved automatically, and `comm_monitor` updates its variable table in sync.

For detailed C coding rules and regeneration marker details, see the [User Code Guide](../USER_CODE_GUIDE_en.md) and the [User's Manual](../USERS_MANUAL_en.md).
