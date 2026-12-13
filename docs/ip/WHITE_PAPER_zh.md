# StaTable 技术白皮书

**版本**: 2.0
**日期**: 2026-12-13
**作者**: Hideki Akashi
**状态**: 机密 — 仅供评估使用

---

## 1. 摘要

StaTable 是一款面向嵌入式系统的 MISRA C:2012 状态机设计与 C 代码生成工具。
它支持可视化多层状态机设计、面向 **PowerSimBuilder** 联动的 Role 函数分块 C 编辑与实时编译语法检查、MISRA 合规 C99 代码自动生成，以及基于 UART 的目标机变量实时监视。

**核心价值:**
- **零依赖核心** — 无第三方运行时库
- **MISRA C:2012 合规** — 通过 cppcheck 官方插件验证
- **PowerSimBuilder 联动（v3.7.0）** — 内置只读 Python 角色函数对照（`*_powersim.py` / `.psbrole.json`）与 Block-First C 工作台（含 `gcc`/`clang` 真实编译语法检查）
- **混合式免费版 AI 提示词助手（v3.7.0）** — 无需 API Key，自动压缩上下文适配 ChatGPT / Gemini / Claude 免费网页版，兼支持 Gemini API 免费额度回退
- **UART 通信监视器（v3.6.0）** — 嵌入式 `comm_monitor` 协议层、`statable-monitor` Python SDK、PC 端监视 GUI 及 `.psblog` 曲线日志
- **Eclipse 集成** — 独立安装器（v0.1.2）无缝接入 Eclipse 4.41 + ARM Cross GCC
- **QEMU 验证** — ARM Cortex-M4 实机链接已验证
- **全球与亚洲市场友好分发** — 全离线 4 语言 Windows 安装程序（English / 简体中文 / 繁體中文 / 한국어，无需管理员权限）、便携版 ZIP 与 PyPI
- **Apache-2.0 许可** — 可商业使用

**目标市场**: 中国、亚太、日本及全球嵌入式工程师与设备制造商，特别是汽车、医疗、工业控制与智能家电领域。

**当前状态**: v3.7.0 已于 2026-12-13 在 PyPI 和 GitHub Releases 发布。
- 64 个测试套件 / 2065+ PASS / 0 FAIL（含 7 层 C 代码 + Role 函数编译运行端到端测试）
- mypy: 核心与代码生成模块 0 错误
- CI: 11 个作业全部通过（Python 3.10–3.13、GCC 严格模式、ARM Cortex-M4 链接、MISRA）

---

## 2. 技术概述

### 2.1 架构

StaTable 采用七层状态机架构（以内置复合烹饪器具示例展示）:

1. **Application** — 顶层系统逻辑
2. **MwMicrowave** — 微波控制中间层
3. **MwOven** — 烤箱控制中间层
4. **MwGrill** — 烧烤控制中间层
5. **MwSteam** — 蒸汽控制中间层
6. **DriverInput** — 传感器 / RX / 门安全输入
7. **DriverOutput** — 加热器 / 风扇 / TX 输出

分层设计允许各子系统独立开发和测试，层间接口清晰。

### 2.2 代码生成与 Role 函数工作台（v3.7.0）

StaTable 从状态 × 事件矩阵生成 C99 代码:

- **表驱动分派** — 针对嵌入式 MCU 优化
- **状态动作** — 完整支持 UML Entry / Exit / Do 语义
- **用户代码保护** — 基于 `[[STABLE_USER_CODE_START]]` / `[[STABLE_USER_CODE_END]]` 标记在重新生成时保留手写代码
- **Block-First Role 函数工作台（`Ctrl+Shift+R`）** — 专为 **PowerSimBuilder 联动**打造:
  - 支持处理块大纲规划、列表内直接改名（双击 / `F2`）、局部变量自动收集置顶至 `0. [Locals]`、以及右侧大型实时完整 C 函数预览
  - 在校验、保存及关闭前调用 `gcc` / `clang -std=c99 -fsyntax-only -Wall`（含静态兜底）进行真实编译语法检查，精确高亮出错块与行列号（含 `^` 定位）
  - 并排只读参照 PowerSimBuilder 的 Python 角色实现（`*_powersim.py` / `.psbrole.json`），支持离线 AST 转 C 草稿与 AI 移植

### 2.3 混合式免费版 AI 提示词助手（v3.7.0）

- **无需 API Key** — 面向 ChatGPT / Gemini / Claude 免费网页版自动压缩上下文（`Compact` / `Medium` / `Large` 与 Token 估算）
- **可选 Gemini API 免费额度直连**（纯 Python 标准库 `urllib.request`，无第三方 AI SDK 依赖）
- **双栏提取预览（2a 原始回复 → 2b 校验后的干净代码/JSON）**与显式应用栏，界面语言自动联动（`en` / `zh` / `ja`）

### 2.4 UART 通信监视器（v3.6.0）

- **嵌入式 `comm_monitor` 协议层**（UART ASCII：`PING` / `LIST` / `GET` / `HELP`）
- **`statable-monitor` Python SDK** 与 `.psblog` 追踪日志（可直接导入 PowerSimBuilder 绘图）
- **独立 PC 端监视 GUI（`StaTableMonitorGUI`）**（支持仿真模式与真实 COM 端口）

### 2.5 验证

- **35 条验证规则**，涵盖 11 个类别
- **MISRA C:2012 合规** — cppcheck 官方 MISRA 插件
- **ARM Cortex-M4 链接验证** — 在真实硬件目标上验证通过（启用 `comm_monitor` 后 `firmware.bin` 为 39,696 字节）
- **QEMU 执行** — 使用 netduinoplus2 仿真进行 CI

### 2.6 接口

- **GUI** — 基于 PySide6，English / 简体中文 / 日本語 界面
- **CLI** — `statable-cli generate` / `validate` / `version`
- **Python SDK** — 公开 API（`statable`、`codegen`、`statable_monitor`）
- **Eclipse 安装器** — 独立工具（v0.1.2），用于 Eclipse 4.41 集成

---

## 3. 市场背景

### 3.1 全球嵌入式工具市场

- 2025 年市场规模: 约 59 亿美元
- 2030 年预计: 约 104 亿美元（年复合增长率 12%）
- 驱动力: MISRA C:2025 更新、UNECE R155/R156 网络安全、AI 辅助嵌入式开发、从自研向商业工具链转变

### 3.2 中国与亚太市场

- 增长率: 全球平均的 1.5 倍
- 关键领域: 汽车、医疗、工业控制、智能家电
- 需求: MISRA C 合规、适配企业内网的离线安装程序、本地化图文文档、Eclipse/GCC 集成

### 3.3 法规驱动

- **MISRA C:2025** — 更新的合规要求
- **UNECE R155/R156** — 汽车网络安全
- **中国 GB 标准** — 本地功能安全要求

---

## 4. 技术优势

| 特性 | StaTable v3.7.0 | 典型竞品 |
|---------|----------|-------------------|
| 运行时依赖 | 零 | 多个 |
| MISRA C:2012 | 原生 | 附加插件 |
| Role 函数 C 工作台 | 分块编辑 + 实时 `gcc`/`clang` 语法检查 | 普通文本 / 外部 IDE |
| 仿真联动 | PowerSimBuilder Python 对照 + `.psblog` | 厂商锁定 |
| AI 辅助 | 内置免费版混合助手（无需 API Key） | 付费订阅插件 |
| 目标机 UART 监视 | 内置 `comm_monitor` + GUI | 独立付费工具 |
| 用户代码保护 | 基于标记 | 手动 |
| Eclipse 集成 | 原生安装器 | 手动配置 |
| 安装与多语言 | 4 语言离线 EXE（EN/简中/繁中/韩）+ 3 语言 UI | 1–2 种语言 |
| 许可 | Apache-2.0 | 专有 |

### 4.1 质量指标

- **64 个测试套件 / 2065+ PASS / 0 FAIL**
- **mypy: 核心与代码生成模块 0 错误**
- **CI: 11 个作业全部通过**（Python 3.10–3.13、ARM 链接、gcc 严格模式、MISRA）
- **安装程序端到端验证**: 静默安装 → `StaTable.exe --smoke-test --smoke-level=3`（19/19 PASS）→ 干净卸载
- **Eclipse 安装器深度测试**: 80 项通过

### 4.2 开发速度

- 从 v3.0 持续迭代至 v3.7.0（累计 473+ 次提交、27 个发布标签）
- 展示了跨 GUI、代码生成、嵌入式通信协议与安装包工程的高速测试驱动迭代能力

---

## 5. 知识产权

### 5.1 开发时间线证明

`v3.3.0` 至 `v3.5.3` 发布标签均已使用 RFC 3161（FreeTSA）加盖时间戳，提供法律上可验证的存在性证明；`v3.6.0` 与 `v3.7.0` 的提交哈希已记录于 `docs/ip/tag_timestamp_mapping.md`（时间戳待补签）。

**位置**: 仓库根目录，`*.tsr` 文件
**验证**: `openssl ts -verify` — 已有 `.tsr` 文件全部返回 `Verification: OK`

### 5.2 OSS 许可合规

**核心运行时依赖: 零。**

验证方式:
```
$ pip show statable
Requires:           # 空
```

**GUI 附加 (PySide6):** LGPL-3.0，动态链接。StaTable 代码无源码公开义务。

**构建与打包工具:** PyInstaller（GPLv2 + Bootloader Exception）、Inno Setup 6（类 BSD 商业友好许可）。

**运行时依赖中无 GPL/AGPL 污染。**

完整声明: `docs/ip/OSS_COMPLIANCE.md`

### 5.3 著作权

- **作者**: Hideki Akashi
- **许可**: Apache-2.0（允许商业使用、修改、分发和再许可）
- **仓库**: https://github.com/akashi-hideki/StaTable

### 5.4 潜在专利领域

以下领域可能值得考虑申请专利:
- 带分层架构的表驱动状态机分派
- 跨重新生成的基于标记的用户代码保护
- 带规则抑制优化的 MISRA 感知代码生成
- 带局部变量自动置顶与实时 C99 编译器错误精确定位的分块式 Role 函数工作台
- 衔接 PowerSimBuilder Python 仿真角色函数与嵌入式 C 代码及 `.psblog` 追踪的双向工作流
- 面向免费版 AI 的上下文压缩提示词管线与双栏语法校验提取机制

*在披露前建议咨询专利代理人。*

---

## 6. 中国与全球市场契合度

### 6.1 本地化

- **图形界面** — English、简体中文（97.4%+）、日本語
- **全离线 Windows 安装程序** — 4 语言（English / 简体中文 / 繁體中文 / 한국어），`StaTable-Setup-v3.7.0-x64.exe`，无需管理员权限，安装过程零外网访问
- **中英文图文文档**（以 GUI 截图为主，无需手写 XML）:
  - `USERS_MANUAL_zh.md` / `USERS_MANUAL_en.md`
  - `TUTORIAL_zh.md` / `TUTORIAL_en.md`（含 UART 通信监视器教程）
  - `USER_CODE_GUIDE_zh.md` / `USER_CODE_GUIDE_en.md`
  - 演示动画 `demo.gif`

### 6.2 集成

- **PowerSimBuilder** — Role 函数 Python 参照（`*_powersim.py` / `.psbrole.json`）+ `.psblog` 曲线绘制
- **Eclipse 4.41 ARM Cross GCC** — 完整测试
- **QEMU netduinoplus2** — 仿真器上验证
- **STM32 支持** — 推荐 G4，已测试 G0/F4/F7
- **GD32 兼容** — 国产替代 MCU

### 6.3 分发

- **PyPI** — `pip install statable`（v3.7.0 已上线）
- **GitHub Releases** — 离线 Windows 安装程序 EXE（约 143.5 MB）+ 便携版 ZIP（约 202.6 MB，无需 Python）

---

## 7. 商业模式选项

### 7.1 收购

所有知识产权、源代码和文档的完整转让。买方将获得:
- 完整的 StaTable 代码库（Apache-2.0 许可）
- 图文文档与自动截图生成管线
- 多语言离线 Windows 安装程序与 Eclipse 安装器
- 带 Git 记录与 RFC 3161 时间戳的开发历史

### 7.2 许可

- **OEM 许可** — 将 StaTable 嵌入商业工具链 / MCU SDK
- **企业许可** — 全站部署与优先技术支持
- **定制开发** — 针对特定 MCU、IDE 插件或认证材料的定制功能

### 7.3 合资

- 共同开发中国与亚太特定 IDE 集成与行业模板
- 在中国及亚太市场联合营销
- 收入分享模式

---

## 8. 路线图

### 8.1 已完成里程碑（v3.6.0 – v3.7.0）

- [x] UART 通信监视器（`comm_monitor` + `statable-monitor` SDK + `StaTableMonitorGUI` + `.psblog`）
- [x] 面向 PowerSimBuilder 联动的 Block-First Role 函数工作台与实时 C 语法检查
- [x] 混合式免费版 AI 提示词助手（无需 API Key）
- [x] 图文用户手册、教程与自动截图 / GIF 生成管线
- [x] 多语言离线 Windows 安装程序（EN / 简中 / 繁中 / 韩）

### 8.2 下一阶段（v3.8 – v4.0）

- 可扩展用户命令表（`statable_comm_commands.c`）与空闲超时接线
- 扩展 MCU 与家电/电源控制模板（STM32H7、GD32 等）
- 更深度的 PowerSimBuilder 双向联合仿真同步

### 8.3 长期

- 与主流中国及国际 IDE 集成
- 功能安全认证支持（IEC 61508、ISO 26262）
- 多厂商 MCU 支持

---

## 9. 联系方式

**作者**: Hideki Akashi
**仓库**: https://github.com/akashi-hideki/StaTable
**PyPI**: https://pypi.org/project/statable/
**邮箱**: (应要求提供)
**位置**: 日本

---

*本文件为机密文件，仅供评估使用。其披露不授予任何许可或权利。*
