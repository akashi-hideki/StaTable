# StaTable 用户手册

- **适用版本**: StaTable v3.7.0
- **目标读者**: 使用 MISRA C:2012 进行状态机设计与 C 代码生成的嵌入式固件工程师
- **语言**: [English](USERS_MANUAL_en.md) | [日本語](USERS_MANUAL_ja.md) | [简体中文](USERS_MANUAL_zh.md)

![StaTable v3.7.0 动画演示](images/demo.gif)

---

## 目录

1. [概述与快速开始](#1-概述与快速开始)
2. [主界面与多层状态机设计](#2-主界面与多层状态机设计)
3. [全局定义（SystemVariables、事件标志与中断）](#3-全局定义systemvariables事件标志与中断)
4. [Role 函数工作台与 C 用户代码编辑](#4-role-函数工作台与-c-用户代码编辑)
5. [C 编译语法检查与错误定位](#5-c-编译语法检查与错误定位)
6. [PowerSimBuilder 集成（只读 Python 参照）](#6-powersimbuilder-集成只读-python-参照)
7. [设计验证与免费版 AI 提示词助手](#7-设计验证与免费版-ai-提示词助手)
8. [MISRA C:2012 代码生成与重新生成保护](#8-misra-c2012-代码生成与重新生成保护)
9. [快捷键与命令行参考](#9-快捷键与命令行参考)

---

## 1. 概述与快速开始

**StaTable** 是一款面向嵌入式系统的 **状态迁移表（矩阵）设计工具** 与 **MISRA C:2012 兼容 C99 代码生成器**。

### 核心特性
- **多层状态机架构**：按优先级组织多个层（例如复合烹饪器具的 7 层架构：`DriverInput`、`DriverOutput`、`MwMicrowave`、`MwOven`、`MwGrill`、`MwSteam`、`Application`）。
- **基于标记的用户代码保护**：写入 `/* [[STABLE_USER_CODE_START:...]] */ .. /* [[STABLE_USER_CODE_END:...]] */` 内的自定义 C 代码在修改设计并重新生成代码时会自动保留。
- **分块式 Role 函数工作台（`Ctrl+Shift+R`）**：先规划处理块、在列表上直接修改块名、自动将追加局部变量收集至顶部 `[Locals]`、实时预览完整 C 函数，并在关闭前通过 `gcc`/`clang` 执行可编译性语法检查。
- **混合式免费版 AI 提示词助手（`Ctrl+Shift+A`）**：无需 API Key，离线生成紧凑提示词，可复制到**任意 AI 对话工具**中使用（包括 Qwen、DeepSeek 等国内可用的 AI 服务及各类免费网页版 AI）；在支持的环境中也可选用 `GEMINI_API_KEY` 免费额度直连。

### 启动方式
- **Windows 绿色便携包**：解压 `StaTable-CookingHeater-Package-v<ver>.zip`，双击 `StaTable\StaTable.exe`。
- **从 Python 启动**：
  ```bash
  pip install statable[gui]
  python -m statable
  ```
- **切换界面语言**：在菜单栏点击 **Language / 语言**，可在 **English**、**简体中文**、**日本語** 之间切换。

---

## 2. 主界面与多层状态机设计

![StaTable 主界面](images/01_main_window.png)

### 界面分区
1. **菜单栏与工具栏**：
   - **Global definitions / Type definitions / Event definitions / Interrupt settings / Layer settings**：配置项目级全局变量、类型、事件、中断与层优先级。
   - **Role functions（`Ctrl+Shift+R`）**：打开集成 Role 函数工作台与 C 编辑器。
   - **Validation / AI diagnosis**：运行涵盖 11 个类别、35 条规则的设计验证。
   - **AI Prompt（`Ctrl+Shift+A`）**：打开免费版混合 AI 提示词助手。
   - **Code generation / Generation settings / Save generated code**：配置并生成 C99 / MISRA C:2012 代码。
2. **层标签页（Layer Tabs）**：每个标签页代表一个独立状态机层（优先级数值越小越先执行）。
3. **状态迁移矩阵（左上）**：
   - 行 = 事件（队列事件标有 `[Q]`），列 = 状态。
   - 双击任意单元格以编辑目标状态、触发条件、动作以及单元格内迁移关系。
4. **实时 Mermaid 状态图（左下）**：随矩阵修改自动更新状态迁移图。
5. **右侧设置面板**：管理当前层的 **State list**（含 `Entry` / `Exit` / `Do` 动作）与 **Role function** 列表。

---

## 3. 全局定义（SystemVariables、事件标志与中断）

点击工具栏 **Global definitions** 管理存储在 `SystemContext_t` 中的跨层共享变量与事件标志：

![全局定义对话框](images/07_global_definitions.png)

- **全局变量（SystemVariables）**：定义 C 类型（`uint8_t`、`uint16_t`、`int32_t`、`float`、数组等）、单位、默认值、分组与说明。
- **C 函数内自动生成局部指针**：所有 SystemVariables 会自动在 Role 函数顶部声明为局部指针（`T *const <var> = &ctx->data.<var>;`），在用户代码中可通过 `*<var>`（数组用 `<var>[i]`）直接读写。
- **事件标志（Event flags）**：定义跨层共享的状态标志位与有界数值标志。

---

## 4. Role 函数工作台与 C 用户代码编辑

按 **`Ctrl+Shift+R`** 或点击工具栏 **Role functions**，即可跨层浏览并编写 Role 函数 C 代码，同时实时查看完整生成函数。

![Role 函数工作台](images/02_role_workbench.png)

### 固定 C 函数签名规范
StaTable 为每个 Role 函数生成严格固定的 C 签名：
```c
int RoleFunc_<Layer>_<PascalName>(
    const TransitionContext_<Layer>_t *transition,
    SystemContext_t *ctx
)
```
用户代码区已预置以下局部变量：
- `from_state`、`event`、`transition_id`（内置 NULL 防护，支持中断上下文调用）
- 局部指针 `T *const <var> = &ctx->data.<var>;`（标量通过 `*<var>` 访问）
- `int ret = 0;`（返回 `0` 表示成功/真，非零如 `-1` 表示错误/假）

### 分块式编写流程
1. **左栏：Role 函数列表**
   - 支持关键词搜索、按层筛选、`Stubs only` 筛选，并通过 `C` / `PSB` 列直观查看实现进度。
   - 点击 **Float List** 可将列表分离为独立浮动窗口，最大化右侧完整函数预览宽度（点击 **Dock List** 恢复停靠）。
2. **中上：处理块大纲（`1. Block Outline`）**
   - 先使用 **`+ Add Block`** 或 **`Preset...`**（`Single Block (Main)` / `Guard -> Logic -> Output` / `Read -> Process -> Write`）规划处理步骤。
   - **列表内直接改名**：在块列表上 **双击** 或按 **`F2`**（或右键 → `Rename Block (F2)`）即可原地修改块名称。
   - 仅使用单个默认 `Main` 块时，输出纯净 C 代码，不插入额外块注释。
3. **顶部可编辑 `[Locals]` 区域（`0. [Locals]`）— 自动收集局部变量**
   - 在任意块中声明或赋值的追加局部变量（例如 `int32_t err = *oven_target_temp;` 或 `duty_cmd = 50;`）会**无需按键自动收集并置顶到 `0. [Locals]`**（符合 C89 / MISRA 函数顶部声明规范）。
   - 随时点击第 0 行 **`0. [Locals]`** 即可直接微调变量类型或初始值（例如将 `int32_t duty_cmd = 0;` 改为 `uint8_t duty_cmd = 0U;`）。
4. **中下：选中块代码编辑器**
   - 专注编写当前选中块的 C 语句。
   - **右键菜单**（或点击 **`Insert Symbol...`**）可在光标处直接插入 `*var`、`EVENT_<Layer>_...`、常量或 `from_state`/`event`/`ret = 0;`。
   - 点击 **`AI Fill Block...`** 可携带完整块大纲，让 AI 仅补全当前选中块代码。
5. **右栏（约 60% 宽・全高）：大型实时完整 C 函数预览**
   - 编辑时始终显示完整函数并蓝底高亮当前活动块（或 `[Locals]`），同时自动检测使用到的变量、事件与常量。
   - 点击 **`Save C Body`** 在语法检查通过后安全写入 `/* [[STABLE_USER_CODE_START:...]] */ .. /* [[STABLE_USER_CODE_END:...]] */`。

---

## 5. C 编译语法检查与错误定位

由于生成代码以可直接编译为前提，StaTable 在 **`Validate C`**、**`Save C Body`** 以及 **关闭窗口前（`Check & Close` / 窗口 `×` / `Esc`）** 均会自动执行 C 语法检查。

![C 语法错误高亮定位](images/03_role_syntax_error.png)

### 检查机制
1. **真实 C 编译器验证（`gcc` / `clang -std=c99 -fsyntax-only -Wall`）**：当系统 `PATH` 中存在 `gcc` 或 `clang` 时，StaTable 会使用项目的全部 `SystemVariables`、`States`、`Events`、`Literals` 构造自包含 C99 编译单元，并通过 `#line 1 "user_code.c"` 精确映射行列号。
2. **静态语法回退**：即使未安装 C 编译器，也会执行括号配对、重复局部变量声明以及分号缺失 / 冒号 `:` 误写等静态检查。

### 错误可视化与自动跳转
当检测到语法错误（例如行尾将 `;` 误写为 `:`）时：
- **红色错误横幅**（位于完整函数预览上方）显示精确的块名、行列号、出错代码行及 `^` 位置指示（修改期间持续可见）。
- **块列表标红 `[ERR]`**，直观标明出错的处理块。
- **自动跳转与双编辑器红底高亮**：自动切换至出错块，将光标移至错误行列，并在左侧块编辑器与右侧完整函数预览中同时红底高亮错误行。
- **关闭前拦截**：点击 **`Check & Close`** 若存在语法错误，默认选项为 **`Stay & Fix`** 以返回修正；若语法通过且有未保存修改，则提示 **`Save & Close`**。

---

## 6. PowerSimBuilder 集成（只读 Python 参照）

StaTable 可与 **PowerSimBuilder** 协同工作，将仿真验证通过的 Python 逻辑平滑迁移至嵌入式 C 代码。

![PowerSimBuilder Python 参照](images/04_role_python_ref.png)

- 点击 **`Link PowerSimBuilder...`** 关联 PowerSimBuilder 控制器文件（`*_powersim.py`）或便携角色包（`.psbrole.json`），路径会自动记忆。
- **Python Reference (PowerSimBuilder)** 选项卡设计为**只读参照**——在 PowerSimBuilder 中修改 Python 后，在 StaTable 中通过以下方式反映到 C 工作台：
  - **`Draft C from Python (Offline)`**：离线 AST 转换器，自动将 `self.globals["var"]` 转为 `*var`、`return` 转为 `ret = ...;`，并自动将局部变量归集到 `[Locals]`。
  - **`Port Python -> C with AI...`**：一键生成移植提示词，将 Python 参照代码转换为 MISRA C:2012 风格的 C 实现。
- 通过 **`Role Pack...`**（导出 / 导入 `.psbrole.json`）便于跨工具和团队共享 Role 函数实现。

---

## 7. 设计验证与免费版 AI 提示词助手

### 7.1 设计验证（`Validation / AI diagnosis`）
内置 11 大类、35 条静态检查规则（不可达状态、未使用事件、初始状态缺失、孤立 Role 函数、定时器/标志/队列一致性等）。

![设计验证对话框](images/08_validation_dialog.png)

点击底部 **`Open AI Prompt Assistant (Free Plan)...`** 可将验证问题直接带入 AI 诊断提示词。

### 7.2 混合式免费版 AI 提示词助手（`Ctrl+Shift+A`）

![AI 提示词助手](images/05_ai_prompt_freeplan.png)

1. **免费网页版 AI 优先（无需 API Key）**：
   - 支持 `auto`、`diagnosis`、`role_c`、`design_review`、`custom` 多种模式。
   - 提示词与预设语言自动随 StaTable 界面语言（`en` / `zh` / `ja`）联动，也可手动切换。
   - **上下文自动压缩**：仅提取目标函数与相关变量/迁移上下文，实时显示字符数、估算 Token 数及体积标记（`Compact` / `Medium` / `Large`）。
   - 点击 **`Copy Prompt`** 即可复制并粘贴到任意 AI 对话工具（如 Qwen、DeepSeek 等国内可用 AI 服务或各类免费网页版 AI）；在可访问相应服务的地区也可使用 **`Copy & Open Gemini Web`**、**`Copy & Open ChatGPT`** 或 **`Copy & Open Claude`**，或在已配置 `GEMINI_API_KEY` 的环境中点击 **`Run Gemini API (if key set)`**。
2. **单行 Goal 摘要 + 多行目标编辑对话框**：
   - 平时以紧凑单行显示目标摘要；**双击**输入框或点击 **`Edit...`** 可打开大尺寸多行编辑器（按 **`Ctrl+Enter`** 保存）。

   ![多行 Goal 编辑器](images/06_ai_goal_editor.png)

3. **双栏提取预览（`2a` → `2b`）与显式第 3 步应用栏**：
   - 将 AI 的完整对话回复（含说明文字与 Markdown）粘贴到 **`2a. Raw AI Reply`**（或点击 **`Paste Clipboard & Extract`** 一键粘贴提取）。
   - **`2b. Extracted Valid Output`** 仅展示经过语法校验、即将实际应用的干净 C 代码或 JSON 变更（支持手动微调）。
   - 确认无误后点击底部的 **第 3 步应用按钮** 安全写入。

---

## 8. MISRA C:2012 代码生成与重新生成保护

点击工具栏 **Code generation** 预览并保存 C99 / MISRA C:2012 固件源码。

![代码生成对话框](images/09_code_generation.png)

### 主要配置项
- **目录结构（Folder Structure）**：`by_layer`（按层分目录 + 根目录公共运行时，CookingHeater 示例包标准结构）、`by_type`（`include/` 与 `src/` 分离）或 `flat`。
- **OS 类型（OS Type）**：`NonRTOS`（裸机）或 RTOS OSAL 抽象层（`osal.h` / `osal.c`）。
- **合并模式（默认开启）**：重新生成时自动按 `/* [[STABLE_USER_CODE_START:...]] */ .. /* [[STABLE_USER_CODE_END:...]] */` 与 `/* [[STABLE_USER_CODE_TAIL_START]] */` 标记合并，完整保留所有 Role 函数实现、`[Locals]` 及处理块结构。
- **通信监视器（Comm Monitor / v3.6.0+）**：可选生成 UART ASCII GET 监视协议（`PING` / `LIST` / `GET` / `HELP`），兼容 `StaTableMonitorGUI`（`python -m statable_monitor_gui`）、`statable-monitor` Python SDK 与 PowerSimBuilder `.psblog` 波形记录：

![通信监视器 GUI](images/13_comm_monitor_gui.png)

---

## 9. 快捷键与命令行参考

### GUI 快捷键

| 快捷键 / 操作 | 功能 |
|---|---|
| `Ctrl+N` | 新建项目向导 |
| `Ctrl+O` / `Ctrl+S` | 打开 / 保存项目 XML |
| `Ctrl+Shift+R` | 打开 Role 函数工作台与 C 编辑器 |
| `Ctrl+Shift+A` | 打开免费版 AI 提示词助手 |
| 块列表上按 `F2` 或双击 | 原地修改处理块名称 |
| C 编辑器内右键 | 插入 `*var`、`EVENT_...`、常量或上下文变量 |
| 双击 AI Goal 输入框 | 打开多行 Goal 编辑器（`Ctrl+Enter` 保存） |

### CLI 与自动化命令

```bash
# 启动 GUI
python -m statable

# 从 XML 通过命令行生成 C 代码
python code/tools/gen_output_from_xml.py --xml code/docs/samples/cooking_heater_controller.xml --out output

# 自动重新拍摄手册/教程截图并更新 demo.gif
python code/tools/capture_doc_screenshots.py --enable-mermaid

# 构建 Windows 绿色便携 ZIP 包（StaTable-CookingHeater-Package-v<ver>.zip）
python code/tools/build_release_package.py --version 3.7.0

# 运行冒烟测试（0~3 级）
python -m statable --smoke-test --smoke-level=3
```


---

## PowerSimBuilder v1.20.0 联动（事件计划与 ISR/IRQ 可视化）

### 事件定义：传递方式与 `ISR / PSB IRQ` 列
- 打开 **事件定义**（`Edit -> Event Definitions...`）。
- 可直接在表格内切换 **Delivery type**（`DIRECT` / `QUEUE` / `DOUBLE`），或点击 **Delivery & ISR Settings...**：
  - `DIRECT` / `DOUBLE` 会显示 **`ISR -> irq_<EVENT>`**（在 PowerSimBuilder MCU 子系统中生成对应的硬件中断输入端口）。
  - `QUEUE` 会显示 **`SW Queue`**（在 PowerSimBuilder 中作为软件队列事件 `[SW] <Layer>:<EVENT>` 触发）。
- 完全向后兼容旧版 StaTable XML 工程与既有生成的 C 代码。

### PowerSimBuilder 事件计划（`Code generation -> PowerSimBuilder Event Schedule...`）
- 自动根据当前打开的层、事件与 `SystemVariables` 生成初始事件计划。
- 使用前缀匹配下拉框（`Layer`、`Event / Variable`、`Value`）与时间数值框（`Time (s)`），无需手动输入符号名。
- 点击 **Validate** 验证事件与变量是否匹配当前工程，点击 **OK** 后将 `<PowerSimEventSchedule>` 直接保存在同一份 StaTable XML 工程中（未使用时不向 XML 写入额外标签，保持与旧版完全兼容）。
