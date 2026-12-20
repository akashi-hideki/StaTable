# StaTable User Code Guide (GUI Visual Edition)

- **Target Version**: StaTable v3.7.0
- **Audience**: Embedded C engineers implementing Role Functions and custom firmware logic
- **Languages**: [English](USER_CODE_GUIDE_en.md) | [日本語](USER_CODE_GUIDE_ja.md) | [简体中文](USER_CODE_GUIDE_zh.md)

---

## 1. How StaTable Protects Your C Code

Whenever you modify your state machine and regenerate C code, StaTable automatically preserves everything written inside **marker blocks**:

| Marker | Where | What You Put Inside |
|---|---|---|
| `/* [[STABLE_USER_CODE_START:<Layer>_<Func>]] */ .. END` | Inside each Role Function | Your Role Function logic (edited comfortably via **Role Function Workbench**) |
| `/* [[STABLE_USER_CODE_START]] */ .. END` | Top of generated `.c` file | Extra `#include` headers and file-scope defines |
| `/* [[STABLE_USER_CODE_TAIL_START]] */ .. END` | Bottom of generated `.c` file | `static` helper functions and lookup tables |

Every Role Function has a **fixed C99 / MISRA-friendly signature**:
```c
int RoleFunc_<Layer>_<PascalName>(
    const TransitionContext_<Layer>_t *transition,
    SystemContext_t *ctx
)
```
Inside your user code, these variables are **already declared above the marker**:
- `from_state`, `event`, `transition_id` (NULL-guarded for ISR calls)
- Local pointers `T *const <var> = &ctx->data.<var>;` for your Global Definitions (read/write scalars via `*<var>`, arrays via `<var>[i]`)
- `int ret = 0;` (`0` = OK/true, non-zero such as `-1` = error/false)

---

## 2. Editing C Code in the Role Function Workbench (`Ctrl+Shift+R`)

Open **Role functions (`Ctrl+Shift+R`)** from the StaTable toolbar—no need to hunt for markers in external editors:

![Role Function Workbench](images/02_role_workbench.png)

### Recommended Block-First Workflow
1. **Select a Role Function (Left Pane)**:
   - Search by name/description, filter by layer or `Stubs only`.
   - Click **Float List** to detach the list into a floating window whenever you want maximum screen width for the Full C Function preview (**Dock List** re-docks it).
2. **Outline Your Steps (`1. Block Outline`)**:
   - Start with a single `Main` block for simple functions (emits clean C with zero extra block comments), or break complex logic into steps with **`+ Add Block`** / **`Preset...`** (`Guard -> Logic -> Output`, `Read -> Process -> Write`).
   - **Double-click or press `F2`** directly on any block in the list to rename it.
3. **Write C Code in the Selected Block (Bottom-Left Editor)**:
   - **Right-click** inside the editor (or click **`Insert Symbol...`**) to insert `*var`, `EVENT_<Layer>_...`, project Literals, or `from_state`/`event`/`ret = 0;` at the cursor.
   - As you type, the **Large Live Full C Function Preview (Right Pane)** updates immediately and highlights the active block in blue.

---

## 3. Automatic Local Variable Collection (`0. [Locals]`)

To keep generated functions compliant with **C89 / MISRA C:2012** (declarations cleanly grouped at the top of the function), StaTable automatically inspects every block as you write:

- Inline declarations (e.g. `int32_t err = *oven_target_temp - *oven_current_temp;`) are hoisted to **`0. [Locals]`** as `int32_t err = 0;`, leaving `err = ...;` in the block.
- Undeclared local variable assignments (e.g. `duty_cmd = 50;`) are automatically declared in **`0. [Locals]`** (`int32_t duty_cmd = 0;`)—**no button press required**.
- `static` and compile-time `const` locals stay initialized once in `0. [Locals]`.
- Click row **`0. [Locals]`** at any time to edit types or initial values (for example, changing `int32_t duty_cmd = 0;` to `uint8_t duty_cmd = 0U;`).

---

## 4. Build Syntax Verification Before Closing (`gcc` / `clang`)

Click **`Validate C`**, **`Save C Body`**, or **`Check & Close`** (or close the window) to verify that your C code compiles cleanly:

![C Build Syntax Error Pinpointing](images/03_role_syntax_error.png)

- When `gcc` or `clang` is installed on `PATH`, StaTable runs `-std=c99 -fsyntax-only -Wall` against a self-contained translation unit containing all your project's `SystemVariables`, `States`, `Events`, and `Literals` (with static syntax fallback when no compiler is installed).
- On error (such as typing `:` instead of `;`), StaTable:
  1. Shows a **red error banner** above the Full C Function preview with the exact block name, line, column, source line, and `^` caret pointer.
  2. Marks the offending block **`[ERR]`** in red on the Block Outline.
  3. **Auto-jumps** to that block and highlights the exact error line in red in **both** editors.
- Before closing, **`Check & Close`** stops you with **`Stay & Fix`** if errors remain, or prompts **`Save & Close`** when syntax passes and edits are unsaved.

---

## 5. Reflecting PowerSimBuilder Python Logic into C

If you simulate your controller in **PowerSimBuilder** first, switch to Tab 2 (**Python Reference (PowerSimBuilder)**):

![PowerSimBuilder Python Reference](images/04_role_python_ref.png)

1. Click **`Link PowerSimBuilder...`** to link your `*_powersim.py` or `.psbrole.json` file (remembered automatically).
2. Review the verified Python logic (read-only), then click:
   - **`Draft C from Python (Offline)`** — converts `self.globals["var"]` to `*var`, `return` to `ret = ...;`, and hoists locals to `[Locals]` offline.
   - **`Port Python -> C with AI...`** — generates a compressed Free-Plan AI prompt to port the Python logic cleanly to MISRA C:2012.

---

## 6. AI-Assisted C Implementation (Free Plan)

Click **`AI Fill Block...`** (for one block) or **`AI Prompt (Full)...`** (for the whole function) to launch the Free-Plan AI Prompt Assistant:

![AI Prompt Assistant Free Plan](images/05_ai_prompt_freeplan.png)

- Generates compact prompts offline for **any AI chat tool** (including domestic/local AI services such as Qwen or DeepSeek, as well as web-based free plans; no API key required), and also supports `GEMINI_API_KEY` Free Tier where available.
- Paste the AI's full reply into **`2a. Raw AI Reply`**; StaTable strips prose/Markdown and validates the clean C code in **`2b. Extracted Valid Output`** before you click **Apply C Role Code**.

---

## 7. Regenerating Code Without Losing Your Work

When you update the state machine and click **Code generation**:

![Code Generation Dialog](images/09_code_generation.png)

- Ensure **Merge: Enabled** is active before clicking **Save**.
- All Role Function user code (`[Locals]` + blocks), top-of-file `#include` additions, and bottom-of-file `TAIL` helper functions are automatically merged and preserved.

### Quick MISRA C:2012 Best Practices
- Use fixed-width integer types (`uint8_t`, `uint16_t`, `int32_t`) and unsigned suffixes (`0U`, `250U`).
- Avoid dynamic memory allocation (`malloc`/`free`) and unbounded loops inside Role Functions.
- Keep `ret = 0;` for normal completion and return non-zero (`ret = -1;`) for fault/false guard conditions.
