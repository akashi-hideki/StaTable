# StaTable 动手教程（GUI 图文指南）

- **适用版本**: StaTable v3.7.0
- **目标**: 全程通过 StaTable 图形界面完成多层状态机设计、MISRA C:2012 代码生成、Role 函数 C 编写与编译语法检查、以及 UART 通信实时监视——**无需手写任何 XML**。
- **语言**: [English](TUTORIAL_en.md) | [日本語](TUTORIAL_ja.md) | [简体中文](TUTORIAL_zh.md)

![StaTable v3.7.0 动画演示](../images/demo.gif)

---

## 整体流程

1. **创建或打开项目**（新建项目向导 `Ctrl+N` 或示例项目）
2. **定义全局变量与标志**（`Global definitions`）
3. **在矩阵中可视化编辑迁移** 与 **状态动作（Entry/Exit/Do）**
4. **运行设计验证** 并按需使用 **免费版 AI 提示词助手**
5. **生成 MISRA C:2012 代码**（勾选启用 **UART 通信监视器**）
6. **在 Role 函数工作台中分块编写 C 代码** 并完成编译语法验证
7. **使用通信监视器 GUI（`StaTableMonitorGUI`）** 实时查看 MCU 变量并记录 `.psblog` 波形日志

---

## 第 1 步：创建或打开项目

按 **`Ctrl+N`**（或 **File → New Project...**）打开 **新建项目向导（New Project Wizard）**：

![新建项目向导](../images/10_new_project_wizard.png)

- 嵌入式标准项目推荐选择 **3-Layer (Driver / Middleware / Application)**；单层快速试用可选择 **Basic**。
- 如想直接体验完整项目，可通过 **File → Open** 打开内置的 7 层复合烹饪器具示例 **`code/docs/samples/cooking_heater_controller.xml`**：

![StaTable 主界面](../images/01_main_window.png)

**主界面布局说明：**
- **层标签页（顶部）**：每个标签代表一个状态机层（如 `DriverInput`、`DriverOutput`、`MwOven`、`Application`），优先级数值越小越先执行。
- **状态迁移矩阵（左上）**：行 = 事件（`[Q]` 表示队列事件），列 = 状态。
- **实时 Mermaid 状态图（左下）**：修改状态或迁移后自动重绘。
- **右侧面板**：快速管理当前层的 **State list** 与 **Role function** 列表。

---

## 第 2 步：定义全局变量与事件标志

点击工具栏 **Global definitions** 注册跨层共享数据（`SystemContext_t`）：

![全局定义对话框](../images/07_global_definitions.png)

1. 填写 **Title**、**Name**（如 `oven_target_temp`、`heater_top_duty`、`thermistor_top`）、**Type**（`uint8_t`、`uint16_t`、`int32_t`、`float` 等）、**Unit** 与 **Initial value**。
2. 在此注册的每个变量都会在生成的 C Role 函数中自动提供局部指针（`*oven_target_temp`、`*heater_top_duty`），同时也会自动加入第 8 步 **UART 通信监视器** 的可读取列表。

---

## 第 3 步：在矩阵中可视化编辑状态迁移

双击状态迁移矩阵中的任意单元格（事件 × 状态），即可打开 **迁移编辑器**：

![迁移编辑器](../images/11_transition_editor.png)

1. 点击 **Add row** 添加一条迁移。
2. 设置 **Title**、**Condition**（可选触发条件）、**Action**（要执行的 Role 函数）、**Target**（目标状态）与 **Mode**（`Commit` 或 `Tentative`）。
3. 点击 **OK**，矩阵单元格与左下角的 **Mermaid 状态图** 会立即同步更新。

---

## 第 4 步：配置状态动作（`Entry` / `Exit` / `Do`）

在右侧 **State list** 中选中某个状态（例如 `PidHeating`）并打开 **State Actions** 对话框：

![状态动作对话框](../images/12_state_actions.png)

- 切换 **Entry**、**Exit**、**Do** 选项卡分别配置进入/退出/持续动作。
- 点击 **`+ Add`**，选择 **Type**（`role` 或 `fire_event`），并直接从下拉框选择 **Target**，彻底杜绝拼写错误。
- 也可通过底部按钮直接新建或编辑 Role 函数与事件。

---

## 第 5 步：设计验证与免费版 AI 提示词助手

点击工具栏 **Validation / AI diagnosis** 运行 11 大类、35 条静态规则检查（不可达状态、未使用事件、缺少初始状态、孤立 Role 函数等）：

![设计验证对话框](../images/08_validation_dialog.png)

如需借助 AI 诊断问题或生成代码，点击底部 **`Open AI Prompt Assistant (Free Plan)...`**（或按 **`Ctrl+Shift+A`**）：

![AI 提示词助手](../images/05_ai_prompt_freeplan.png)

1. **无需 API Key**：离线自动压缩上下文（实时显示 `Compact` / `Medium` / `Large` 与估算 Token），生成紧凑提示词，可复制到**任意 AI 对话工具**（包括 Qwen、DeepSeek 等国内可用的 AI 服务及各类免费网页版 AI）中使用（在支持的环境中若配置 `GEMINI_API_KEY` 也可直接调用）。
2. **Goal 目标输入**：默认以单行摘要显示；**双击** 或点击 **`Edit...`** 可打开大尺寸多行编辑器（**`Ctrl+Enter`** 保存）：

![多行 Goal 编辑器](../images/06_ai_goal_editor.png)

3. **安全双栏提取（`2a` → `2b`）**：将网页 AI 的完整回复（含文字说明和 Markdown）粘贴至 **`2a. Raw AI Reply`**（点击 **`Paste Clipboard & Extract`**），右侧 **`2b`** 仅保留语法验证通过的干净代码或 JSON 变更，确认后点击 **第 3 步应用按钮** 即可安全写入。

---

## 第 6 步：生成 MISRA C:2012 代码（启用通信监视器）

点击工具栏 **Code generation** 预览并生成 C99 / MISRA C:2012 固件代码：

![代码生成对话框](../images/09_code_generation.png)

1. 指定 **Output directory**，并确认 **Merge: Enabled**（确保后续重新生成时自动保留用户代码）。
2. 勾选 **`Generate comm_monitor code (ASCII GET protocol)`**，即可一并生成内置的 UART 变量监视通信层代码。
3. 点击 **Code generation** 预览生成的 `.c` / `.h` 文件，确认后点击 **Save** 保存。

---

## 第 7 步：在 Role 函数工作台中编写 C 代码并验证编译语法

按 **`Ctrl+Shift+R`**（或点击工具栏 **Role functions**）打开 **Role 函数工作台**：

![Role 函数工作台](../images/02_role_workbench.png)

1. 如尚未关联输出目录，点击 **`Locate C Folder...`** 选择第 6 步生成的 C 代码目录。
2. **先规划处理块（`1. Block Outline`）**：
   - 使用 `+ Add Block` 或 `Preset...`（如 `Guard -> Logic -> Output`）划分步骤；简单函数保持单个 `Main` 块即可。
   - 在块列表上 **双击或按 `F2`** 可直接修改块名称。
3. **在选中块中编写 C 语句**：
   - 在编辑器中 **右键**（或点击 `Insert Symbol...`）直接插入 `*var`、`EVENT_...`、常量或 `ret = 0;`。
   - 块内使用的追加局部变量（如 `err`、`duty_cmd`）会**无需按键自动收集到顶部 `0. [Locals]`**，点击 `0. [Locals]` 随时可微调类型和初始值。
   - 右侧**大型实时完整 C 函数预览**始终显示完整函数并高亮当前编辑块。
4. **关闭前自动编译语法检查**：
   - 在 **`Validate C`**、**`Save C Body`** 以及 **`Check & Close`** 时，自动调用 `gcc` / `clang -std=c99 -fsyntax-only`（无编译器时回退至静态检查）验证可编译性。
   - 若出现语法错误（例如行尾将 `;` 误写成 `:`），顶部显示**红色错误横幅**（含块名、行列号和 `^` 指示），块列表标红 **`[ERR]`**，双编辑器红底高亮并自动跳转至错误行：

![C 语法错误高亮定位](../images/03_role_syntax_error.png)

5. **可选 PowerSimBuilder 参照（选项卡 2）**：
   - 在 **Python Reference (PowerSimBuilder)** 选项卡点击 **`Link PowerSimBuilder...`** 关联 `*_powersim.py` 或 `.psbrole.json`（只读查看），点击 **`Draft C from Python (Offline)`** 或 **`Port Python -> C with AI...`** 即可快速迁移到 C 代码：

![PowerSimBuilder Python 参照](../images/04_role_python_ref.png)

---

## 第 8 步：使用 UART 通信监视功能（`comm_monitor`）实时查看变量

在第 6 步勾选 **`Generate comm_monitor code (ASCII GET protocol)`** 后，生成的固件会自动包含一个轻量级、只读的 UART 遥测协议层，公开第 2 步定义的全部全局变量。

### 8.1 通信协议简介（ASCII 只读 GET 模式）
- **帧格式**：`STX (0x02)` + ASCII 命令 + `CR (0x0D)` + `ETX (0x03)`（纯文本易于调试，无 CRC 负担；为保证嵌入式安全，仅提供只读 `GET`，不含写命令 `SET`）。
- **支持命令**：
  - `PING` — 检测 MCU 连接状态（回复 `PONG`）
  - `LIST` — 列出所有已注册全局变量（ID、变量名、C 类型）
  - `GET <id>` — 读取 `SystemContext_t` 中指定变量的当前值
  - `HELP` — 显示命令帮助
- **轮询周期**：由 PC 端控制（最小 100 ms，默认 200 ms），保证 MCU 侧 CPU 负载可控。

### 8.2 使用 PC 端监视器 GUI（`StaTableMonitorGUI`）
即使没有实物开发板，也可以立即通过内置 **Simulator（仿真器模式）** 体验：

```bash
python -m statable_monitor_gui
```
（*也可直接运行 Windows 独立程序 `StaTableMonitorGUI.exe`。*）

![通信监视器 GUI](../images/13_comm_monitor_gui.png)

1. **仿真器体验**：保持 **`Simulator`** 勾选并点击 **`Connect`**（显示 `Connected: SIM@115200`）。
2. **连接实物 MCU**：取消勾选 `Simulator`，点击 **`R`** 扫描串口，选择对应 COM 端口与波特率（默认 `115200`）后点击 **`Connect`**。
3. **实时查看变量**：点击左侧 **`Refresh LIST`** 与 **`Select all`**（或勾选关心变量），右侧 **`Live values`** 表格即刻刷新实时数值。
4. **记录 `.psblog` 日志并在 PowerSimBuilder 中绘曲线**：
   - 在底部 **psblog Logging** 设置 **Period (ms)**（如 `200`）与 **Max samples**，点击 **`Start Log...`** 保存 `.psblog` 文件。
   - 直接在 **PowerSimBuilder** 中打开该 `.psblog`，即可将硬件实测波形与仿真曲线叠图对比！

### 8.3 使用 Python SDK（`statable_monitor`）自动化采集
也可用几行 Python 代码将实机变量读取集成进自动化测试脚本：

```python
from statable_monitor import StaTableMonitor

with StaTableMonitor.connect("COM3", baudrate=115200) as mon:
    print(mon.ping())
    print(mon.list_variables())
    vals = mon.get_many(["oven_current_temp", "heater_top_duty"])
    print(vals)
```

---

## 第 9 步：安全迭代开发

需求变更时只需三步：
1. 在 StaTable 图形界面中调整状态、迁移或变量。
2. 点击 **Code generation → Save**（保持 **Merge: Enabled**）。
3. `STABLE_USER_CODE_START..END` 内的 Role 函数实现（含 `[Locals]` 与处理块）自动保留，`comm_monitor` 变量注册表也会同步更新。

更多 C 用户代码编写规范请参见 [用户代码编写指南](../USER_CODE_GUIDE_zh.md) 与 [用户手册](../USERS_MANUAL_zh.md)。
