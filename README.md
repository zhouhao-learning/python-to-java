# python-to-java

> **把现有的 Python 项目迁移成 Java 项目：功能、接口、输入输出保持不变。**
> 它做的是"翻译"——Python 出什么结果，Java 就出什么结果；**不是**用 Java 把功能重新写一遍。

一个 Claude Code / Codex 通用的 Agent Skill。安装后，你只需回答一轮必要的问题（目标与范围、验收标准、提交策略），
skill 自己完成：调研环境依赖、建裁判、按依赖图分批逐句翻译、对抗评审、全量回归、跨平台对账、真实模型端到端验收、收口交接。
每个阶段末尾有一道"门"需要你拍板，其余时间它在自己跑。

[English](#english)

## 迁移，不是重写

这是本 skill 存在的理由，也是它和其他"Python 转 Java"工具的根本区别：

| | 迁移（本 skill） | 重写（常见做法） |
| --- | --- | --- |
| 规格 | Python 基线是唯一规格 | 按新设计实现 |
| 行为 | Python 出什么结果，Java 出什么结果，连日志文案、提示词、错误信息、浮点写法、JSON 键序都逐字节一致 | 行为"大体一致"，顺手改进 |
| 旧 bug | 照搬，登记，不在迁移期间修 | 顺手修掉 |
| 代码结构 | 模块路径一一对应，不重构、不改名 | 按目标语言的习惯重新组织 |
| 依赖 | skill 自己盘点 Python 依赖、调研 Java 等价库并验证，**经你确认后才开工，确认后不换** | 边写边选 |
| "做完了"的定义 | 裁判报出 0 不一致 | 能跑、测试通过 |
| 代码生成器 | 不是。每一条翻译规则都要经差分探针和逐条对账 | 一次性生成 |

为什么做不到"重写"还保证不变？因为行为藏在细节里：`round(2.5)` 在 Python 里是 2，`"😀"` 的长度是 1，
`format(2.675, ".2f")` 是 2.67，`json.dumps` 的浮点写法和 Java 完全不同，Windows 上 `datetime.fromtimestamp`
能接受的年份范围和 Linux 不一样。重写会把这一切悄悄改掉，而且没人发现。本 skill 用裁判把这些全部抓出来。

## 它怎么保证"不变"：三层裁判 + 八道门

- **模块层**：为每个模块生成大样本语料，在 Python 版上录基线，Java 版跑同一份，逐条比对。
- **接口层**：对真实 HTTP 服务按用例录制回放，屏蔽每次必然不同的字段（时间、耗时、会话号）后逐字节比对。
- **回环服务**：用本机假服务顶替外部依赖（模型网关、向量库），让两版被同一组固定响应驱动。
- **跨平台检查包**：打成自包含 zip，拿到另一台机器（例如 Windows 开发机）解压即跑，对照 Python 版在那个系统上的行为。
- **真实模型端到端**：录制代理把 Python 那遍的模型响应录下来，Java 回放同一份响应比对——回放全部命中是决定性证据。

八道门：章程确认 → 可行性与**环境依赖清单确认** → 裁判可信（原版全过 + 故意弄坏能抓到）→ 规则书审阅 →
每批验收后提交 → 跨平台全绿 → 端到端一致 → 收口交付。任何一道门不过，不进下一阶段。

## 使用者要做什么

1. 回答一轮问题（两到三轮，每轮不超过四个，都带推荐默认值）。
2. 确认 skill 调研出来的环境与依赖清单（JDK、框架、每个库的版本）；你有公司规定或想换某个库，改了就用你的版本。
3. 在八道门上拍板；每个批次验收后说"提交"。

其余的——盘点依赖、调研等价库、写裁判、翻译、评审、回归、打检查包、写报告——由 skill 完成。

## 安装

要求：Python 3.10+（skill 自带的三个脚本只用标准库）；目标 JDK 与 Maven 能在本机安装并能连镜像；
被迁移的 Python 项目能在本机跑起来（录基线要用）。

**Claude Code**

```bash
git clone https://github.com/zhouhao-learning/python-to-java ~/.claude/skills/python-to-java
```

**Codex**

```bash
git clone https://github.com/zhouhao-learning/python-to-java ~/.agents/skills/python-to-java
```

也可以 clone 到任意位置再软链接；两边共用同一份 `SKILL.md`。

## 开始

在 Python 项目的根目录打开 Claude Code 或 Codex，说一句：

```text
用 python-to-java 把这个项目迁移到 Java
```

skill 会先读代码、问你必要的问题，然后按上面的流程走。中途换一天再来，它按 `migration/` 目录下已有的产物从断点接着做。

## 自带脚本

| 脚本 | 作用 |
| --- | --- |
| `scripts/depmap.py` | 从入口沿 import 画出模块依赖图，分层、找环、区分可达与不可达，给出分批顺序 |
| `scripts/pyimports.py` | 盘点可达代码用到的每个 Python 第三方库与标准库模块（调用点、文件数、锁定版本） |
| `scripts/javacheck.py` | 读 jar 里的 class 版本号，判断一个 Java 库能不能在选定的 JDK 上跑 |

## 产物

全部放在源仓库的 `migration/` 下：章程、可行性报告、依赖盘点与映射表、模块依赖图、规则书、登记簿（旧 bug / 待答复 / 待办 / 已知差异）、
裁判脚本与语料、探针、检查包。Python 基线代码在整个过程中一行不改；Java 工程按章程指定的位置新建。

## 请先读：边界与诚实的说明

- **只在一个项目上完整验证过**：一个约 4 万行、一百多个文件的 FastAPI 服务（pydantic、httpx、pdfplumber、python-docx、tenacity 等），
  30 组 17 万余条对账 0 不一致、Windows 真机七轮全绿、真实模型回放全部命中。流程是通用的，但其他类型的项目
  （Django/Flask、重 NumPy/Pandas 的数据科学、Celery、gRPC、桌面程序）没有跑过。
- **不是零交互**：一轮问题加八道门。这是设计选择——环境依赖、规则书、每批提交都要人签字，因为中途换依赖可能让已迁移的代码重写。
- **不是所有库都有 Java 等价物**：封装了 C/Rust 的库、算法就是行为本身的库（PDF 表格识别、分词器）只能逐句移植，代价可能很大。
  可行性阶段给出"暂不迁移"也是合法结论。
- **成本**：案例迁移是多个会话的工作量，小项目会少很多，但不是几分钟的事。
- **执行的是模型**：弱一些的模型未必严格照流程走。
- **Codex 未实测**：格式按官方规范对齐，但没在 Codex 里实际跑完全程。

## 引用与二次开发（必读）

本仓库以 [MIT 许可证](LICENSE) 开源。**任何在本 skill 上的二次开发——修改、再分发、集成进其他 skill 或产品、
基于它做衍生作品——都必须附带引用说明**，这是 MIT 许可证"保留版权与许可声明"条款的具体要求：

1. 保留本仓库的 `LICENSE` 文件（版权与许可声明）。
2. 在你的 README、文档或产品说明中注明来源，例如：

   > 基于 [python-to-java](https://github.com/zhouhao-learning/python-to-java)（作者 zhouhao-learning，MIT 许可）二次开发。

3. 修改过的版本请说明改了什么，不要让读者误以为是原版。

---

## English

**python-to-java** is an Agent Skill for Claude Code and Codex that **migrates** an existing Python project to Java
while keeping its functionality, interfaces, inputs and outputs unchanged. It is a translation, not a rewrite:
the Python baseline is the only specification, and the Java version must produce the same bytes — down to log
messages, prompts, error text, float formatting and JSON key order.

How it enforces that: a three-layer judge (per-module corpus replay, byte-level HTTP record/replay, local loopback
services for external dependencies), a cross-platform check package (run the same corpus on Windows or Linux
against the Python behaviour *on that system*), and a real-model end-to-end replay. Eight gates require human
sign-off: charter → feasibility **and environment/dependency sign-off** → judge validation → rulebook → per-batch
commits → cross-platform green → end-to-end → handover. Nothing proceeds past a gate without it.

The skill inventories Python dependencies from the code, researches Java equivalents, verifies them, and asks you
to confirm or change the list before any Java is written; after confirmation the dependency list is frozen
(changing it later can force rework). Old bugs are reproduced, not fixed. "Refactoring along the way" is forbidden.

Install (Claude Code): `git clone https://github.com/zhouhao-learning/python-to-java ~/.claude/skills/python-to-java`
Install (Codex): `git clone https://github.com/zhouhao-learning/python-to-java ~/.agents/skills/python-to-java`
Then, in your Python project: "Use python-to-java to migrate this project to Java."

Honest limits: validated end-to-end on one project (a ~40k-line FastAPI service); not zero-interaction;
libraries without Java equivalents must be ported line by line and "don't migrate" is a valid feasibility result;
Codex is format-compliant but untested.

**License and attribution:** MIT. Any derivative work (modified copies, redistributions, integrations into other
skills or products) **must** keep the copyright and license notice and credit this repository, e.g.
"Based on [python-to-java](https://github.com/zhouhao-learning/python-to-java) by zhouhao-learning (MIT)".
State what you changed.
