# StaTable 用户代码编写指南（GUI 图文版）

- **适用版本**: StaTable v3.7.0
- **目标读者**: 编写 Role 函数及自定义固件逻辑的嵌入式 C 工程师
- **语言**: [English](USER_CODE_GUIDE_en.md) | [日本語](USER_CODE_GUIDE_ja.md) | [简体中文](USER_CODE_GUIDE_zh.md)

---

## 1. StaTable 如何保护你的 C 用户代码

每次修改状态机并重新生成 C 代码时，StaTable 会自动合并并保留所有写在 **标记区域** 内的代码：

| 标记 | 位置 | 编写内容 |
|---|---|---|
| `/* [[STABLE_USER_CODE_START:<Layer>_<Func>]] */ .. END` | 各 Role 函数体内 | Role 函数实现逻辑（推荐直接在 **Role 函数工作台** 中编辑） |
| `/* [[STABLE_USER_CODE_START]] */ .. END` | 生成 `.c` 文件顶部 | 额外 `#include` 与文件级 `#define` |
| `/* [[STABLE_USER_CODE_TAIL_START]] */ .. END` | 生成 `.c` 文件底部 | `static` 辅助函数与查表常量 |

每个 Role 函数均采用**固定 C99 / MISRA 友好签名**：
```c
int RoleFunc_<Layer>_<PascalName>(
    const TransitionContext_<Layer>_t *transition,
    SystemContext_t *ctx
)
```
标记上方已自动声明以下可用变量：
- `from_state`、`event`、`transition_id`（内置 NULL 防护，支持中断上下文）
- 全局变量局部指针 `T *const <var> = &ctx->data.<var>;`（标量用 `*<var>` 读写，数组用 `<var>[i]`）
- `int ret = 0;`（正常/真为 `0`，异常/假为非零如 `-1`）

---

## 2. 在 Role 函数工作台（`Ctrl+Shift+R`）中编写 C 代码

点击工具栏 **Role functions（`Ctrl+Shift+R`）**，无需在外部编辑器中手动查找标记，即可在查看完整函数的同时安全编辑：

![Role 函数工作台](images/02_role_workbench.png)

### 推荐分块式编写流程
1. **左栏选择函数**：
   - 支持按名称/说明搜索、按层筛选、`Stubs only` 筛选未实现函数。
   - 点击 **Float List** 将函数列表分离为浮动窗口，最大化右侧完整函数预览宽度（点击 **Dock List** 恢复）。
2. **规划处理块（`1. Block Outline`）**：
   - 简单函数保持单个 `Main` 块即可（输出纯净 C 代码，不产生多余块注释）。
   - 复杂逻辑可通过 **`+ Add Block`** 或 **`Preset...`**（`Guard -> Logic -> Output`、`Read -> Process -> Write`）拆分为清晰步骤。
   - 在块列表上 **双击或按 `F2`** 可原地修改块名称。
3. **编辑选中块代码（左下编辑器）**：
   - 在编辑器内 **右键**（或点击 **`Insert Symbol...`**）即可插入 `*var`、`EVENT_<Layer>_...`、常量或 `from_state`/`event`/`ret = 0;`。
   - 右侧**大型实时完整 C 函数预览**会随输入即时刷新，并用浅蓝色高亮当前编辑块。

---

## 3. 顶部局部变量自动收集（`0. [Locals]`）

为满足 **C89 / MISRA C:2012** 将局部变量集中声明在函数顶部的规范，StaTable 会在编辑时自动分析所有处理块：

- 块内的行内声明（如 `int32_t err = *oven_target_temp - *oven_current_temp;`）会自动提升到顶部 **`0. [Locals]`**（`int32_t err = 0;`），块内保留赋值 `err = ...;`。
- 未声明局部变量的直接赋值（如 `duty_cmd = 50;`）会**无需按键自动检测**并在 **`0. [Locals]`** 中补全声明（`int32_t duty_cmd = 0;`）。
- `static` 与编译期常量 `const` 变量会连同初始值一并保留在 `0. [Locals]`。
- 随时点击第 0 行 **`0. [Locals]`** 即可微调类型和初始值（例如将 `int32_t duty_cmd = 0;` 改为 `uint8_t duty_cmd = 0U;`）。

---

## 4. 关闭前 C 编译语法检查（`gcc` / `clang`）

点击 **`Validate C`**、**`Save C Body`**，或在关闭对话框时（**`Check & Close`** / `×` / `Esc`），都会自动检查代码可编译性：

![C 语法错误高亮定位](images/03_role_syntax_error.png)

- 当系统 `PATH` 中安装有 `gcc` 或 `clang` 时，StaTable 会使用项目全部 `SystemVariables`、`States`、`Events`、`Literals` 构造自包含编译单元执行 `-std=c99 -fsyntax-only -Wall` 检查（未安装编译器时自动回退到静态语法检查）。
- 发现语法错误（例如行尾将 `;` 误写成 `:`）时：
  1. 完整函数预览上方显示**红色错误横幅**（含块名、行列号、出错行与 `^` 指示）。
  2. 块列表中标红 **`[ERR]`**。
  3. **自动跳转**至出错块，并在左右两侧编辑器中同时红底高亮错误行。
- 关闭时若存在错误，默认选择 **`Stay & Fix`** 返回修正；语法通过且有未保存修改时提示 **`Save & Close`**。

---

## 5. 从 PowerSimBuilder 参照 Python 逻辑迁移到 C

如已在 **PowerSimBuilder** 中完成仿真验证，可切换到选项卡 2（**Python Reference (PowerSimBuilder)**）：

![PowerSimBuilder Python 参照](images/04_role_python_ref.png)

1. 点击 **`Link PowerSimBuilder...`** 关联 `*_powersim.py` 或 `.psbrole.json`（路径自动保存）。
2. 查看只读 Python 实现后，可任选以下方式迁移至 C 工作台：
   - **`Draft C from Python (Offline)`** — 离线 AST 转换 `self.globals["var"]` → `*var`、`return` → `ret = ...;`，并自动将局部变量归集到 `[Locals]`。
   - **`Port Python -> C with AI...`** — 自动生成面向免费版 AI 的移植提示词，输出 MISRA C:2012 风格代码。

---

## 6. 免费版 AI 辅助编写 C 代码

点击 **`AI Fill Block...`**（仅补全当前块）或 **`AI Prompt (Full)...`**（生成整个函数）即可打开免费版 AI 提示词助手：

![AI 提示词助手](images/05_ai_prompt_freeplan.png)

- 无需 API Key，离线生成紧凑提示词，可复制到**任意 AI 对话工具**（包括 Qwen、DeepSeek 等国内可用的 AI 服务及各类免费网页版 AI）中使用（在支持的环境中也支持 `GEMINI_API_KEY` 免费额度直连）。
- 将 AI 完整回复粘贴到 **`2a. Raw AI Reply`**，右侧 **`2b. Extracted Valid Output`** 仅提取并校验干净 C 代码，确认后点击 **`Apply C Role Code`** 安全应用。

---

## 7. 修改设计后安全重新生成

修改状态机并点击 **Code generation** 时：

![代码生成对话框](images/09_code_generation.png)

- 确认 **Merge: Enabled** 处于开启状态后再点击 **Save**。
- 所有 Role 函数用户代码（`[Locals]` + 处理块）、文件顶部 `#include` 及底部 `TAIL` 辅助函数都会自动合并保留。

### MISRA C:2012 编写要点
- 优先使用固定宽度整数类型（`uint8_t`、`uint16_t`、`int32_t`）及无符号后缀（`0U`、`250U`）。
- Role 函数内避免动态内存分配（`malloc`/`free`）和无界循环。
- 正常完成设 `ret = 0;`，异常或守卫条件不满足时设非零值（如 `ret = -1;`）。
