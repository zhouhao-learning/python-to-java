# 裁判体系：先有裁判，再翻译

原则：没有对账手段之前不写业务代码。“做完了吗”必须有一个机械的回答，而不是一种感觉。
裁判分三层互相补足，再加一个能拿到别的机器上跑的检查包。裁判脚本放在 `migration/judge/`，
语料和录制结果放 `data/judge/`（不入库）。

## 0. 运行约定（任何裁判脚本都遵守）

- 起服务、跑探针：`LOG_DIR`、`OUTPUT_DIR` 显式指到临时目录（`tempfile.mkdtemp()`），用完删。
  服务启动会扫描并改写 `data/output` 下的任务记录，碰到用户的真实目录就是事故。
- 本机服务必须设 `NO_PROXY=no_proxy=127.0.0.1,localhost`。系统代理会把连不上的端口变成 HTTP 502，
  错误码从“连接失败”变成“服务不可用”，看着像 Java 的 bug，其实是代理。
- 给子进程合成环境时只透传系统定位类变量：Windows 要 `SYSTEMROOT`、`WINDIR`、`SYSTEMDRIVE`、`COMSPEC`、
  `PATHEXT`、`TEMP`、`TMP`、`USERPROFILE`、`APPDATA`、`LOCALAPPDATA`，否则 Python 一导入 asyncio
  就 `WinError 10106`（Winsock 靠 `SystemRoot` 找服务提供程序）；代理和模型配置不透传。
- 时序断言只设宽松上限（例如 `0.3 <= 等待 < 30` 秒），机器忙时基线自己也会超时。
- 退出码不许被管道吞掉（不要 `| tail`）；汇总行数、编译产物的时间戳都要核对。

## 1. 模块层裁判（逐条对账）

**语料**：每组建一个 `data/judge/corpus/<组>.jsonl`，一行一条：

```json
{"id": "json_dumps.0", "target": "py_targets.json_dumps", "args": [" €][0'9"], "kwargs": {"ensure_ascii": false, "sort_keys": false, "allow_nan": true, "indent": 2}}
{"id": "pp.ref.0", "mode": "call", "target": "app.services.parsers.validate_reference", "args": ["a.b:fn"]}
```

- `target` 是 Python 侧可调用对象（或“模块.函数”），Java 侧按名字查注册表反射到对应方法。
  复杂的执行方式用 `mode` 区分：`call`（直接调）、`instance`（造出实例、按步骤调方法）、
  `error`（走全局异常处理器，比较状态码、响应头、响应体字节）、`retry`（比较每次重试后的等待秒数）、
  `enum`（枚举查找），加 `new`（实例方法）、`await`（原 `async def`）开关。
- Python 特有类型用带标签的 JSON 表示（`{"__tuple__": [...]}`、`{"__decimal__": "1.500"}`），两边各自还原。
- 生成器 `corpus_batchN.py` 固定随机种子；大样本（每组几千到几万条）加边界探针；每批新增一到两组。
- **自检**：同一语料在 Python 上录两遍必须完全一致，否则是语料或裁判有不确定性（时间、随机数、字典序、
  临时目录），先修语料再往下。

**流程**（`module_judge.py` 的子命令）：

| 子命令 | 做什么 | 产物 |
| --- | --- | --- |
| `record --cases 语料 --out py.jsonl --repeat 2` | 在 Python 版上录基线 | 结果行 `{"id", "ok": true, "out": …}` 或 `{"id", "ok": false, "error": {"type": "ValueError", "message": "…"}}`，异常用 Python 类名 |
| `selfcheck a b` | 比对两次录制 | 不一致的条数和样例 |
| `run-java --cases 语料 --out java.jsonl` | 增量编译后用同一份语料跑 `JudgeMain` | 同样格式的结果行 |
| `compare 基线 候选 --cases 语料 --out 报告` | 逐条比对 | 语料行标 `known` 的差异算已知差异（DIFF）单列，不算不一致 |
| `judge --cases 语料 --name 组名` | 录基线、自比对、跑 Java、对账一步到位 | **两行汇总：第一行 Python 自比对，第二行 Python 对 Java** |

- Java 侧适配器放 `src/test/java/<根包>/judge/`：`JudgeMain` 读语料、按 `target` 名查 `JudgeRegistry`、
  反射调用、把结果或异常写成同样的 JSON 行（`JudgeCodec` 负责带标签类型的序列化）；
  `java_classpath.sh` 负责增量编译并给出运行 classpath。改到共享的 pycompat 文件时整棵树重编。
- 少于两行汇总就是编译失败或中途出错；看到“N/N 通过”也要核对 class 文件的时间戳是不是这次的。

**规则**：

- 评审发现的每个缺陷都要变成回归用例，写进本批的语料生成器。
- 边界探针要覆盖平台差异，按平台各自对账。案例：`datetime.fromtimestamp(x, tz=utc)` 底层的 C `gmtime`
  在 Windows 的 UCRT `gmtime_s` 只接受 `[-43200, 32536850399]`（外面是 `[Errno 22] Invalid argument`），
  glibc 在年份放不进 int 时报 EOVERFLOW（errno 75），macOS 是 errno 84 且有一段静默溢出区；
  `time_t` 范围外 Python 抛 `OverflowError("timestamp out of range for platform time_t")`。
  这些都要做成用例（`year_1`、`year_9999_end`、`win_gmtime_lo_ok`、`win_gmtime_hi_bad`、`gmtime_hi_overflow`……）。
- 不一致先分类，再修：裁判自身（Python 自比对的不一致条数若与 Python 对 Java 的对得上，先查裁判）、
  Java 没照搬、JDK 做不到（登记 DIFF）、基线 bug（登记 BUG）。

## 2. 接口层裁判（录制回放，逐字节）

- 用例清单 `cases.json`：若干用例，每个用例若干步（method、path、body、上传文件、断言），覆盖每个挂载的路由。
- `record --base http://127.0.0.1:9000 --cases … --out 录制目录`：对真实服务按步骤打请求，
  记状态码、响应头、响应体字节、服务日志。
- `selfcheck A B --emit-masks`：同一服务录两遍，把每次必然不同的字段生成屏蔽清单 `masks.json`
  （时间、耗时、摘要、会话号、调用栈帧、临时目录的四种写法）。**屏蔽清单由 Python 自比对实测确定，
  并让人审阅**——放宽一个字段就可能放过一个真差异。
- `compare 基线 候选 --masks masks.json`：屏蔽清单之外逐字节一致。
- 响应体原样字节必须等于它自己重新序列化的结果，多一个空格、换一种转义都算差异。
- 容器自己加的响应头（`date`、`server`、`connection`）和头的先后顺序不比对。
- 跨系统对账（`interface_b1.py`）：两版在同一台机器上各起一份，同一份用例各录一遍再比。
  **每轮清空两边的任务存储目录**（`out/`），否则跨轮累积的任务会带出上一轮，两边残留又不同。
- Spring 自带的 404 / 405 / 415 / 400 响应要换成 FastAPI 的错误体，HEAD 回 405，尾斜杠 307 重定向，
  这些都是接口对账抓出来的。

## 3. 回环服务（外部依赖的替身）

- 用本机假服务顶替外部依赖，让两版被同一组固定响应驱动：HTTP 行为（错误码、超时、重试、流式）、
  向量库场景、模型调用（internal / openai 两种响应样式、用量字段、失败分类）。
- 全部接到一键脚本 `check_all.py`：环境信息、启动、全部语料组、自比对、接口、系统报错取样、打 zip。

## 4. 系统报错取样

- 各平台的文件系统报错文案不同（`[Errno 2] No such file or directory: 'x'` vs `[WinError 2] 系统找不到指定的文件。`），
  按系统取样对账，是 Windows 轮次最常见的差异来源。样本包含：普通文件名加结尾斜杠、不存在、是目录、
  权限不足、路径过长。

## 5. 检查包

- `make_check_package.py` 打自包含 zip：Python 源码、`requirements.txt`、裁判、语料、Java jar 和编译产物
  （**含资源文件**，例如 `logback-test.xml`）、`start.sh` / `start.bat`；**不含 `.env`**。
- 目录里已有上一个检查包时再打一个补丁包（只含新增和变了的文件，几十 MB 的完整包只用传一次）。
  补丁必须叠在上一版完整包上；单独用会缺文件，看起来像真差异。
- 接收方：解压 → `python -m venv .venv` → `.venv\Scripts\python.exe -m pip install -r requirements.txt`
  → `.venv\Scripts\python.exe migration\judge\check_all.py` → 回传结果 zip。
- **交付前从解压副本完整跑一遍。** 第一次打的包漏了 `logback-test.xml`，调试日志混进了结果，
  到另一台机器才发现。

## 6. 验证裁判（门 3）

1. **原版全过**：全部语料在 Python 基线上自比对 0 不一致；接口录两遍只有屏蔽字段不同。
2. **故意弄坏**：手工改坏几处（翻一个比较、去掉一个错误分支、换一种输出格式），裁判必须每处都报出来。
   抓不到破绽的裁判是接在空处的绿灯。

两个结果一起给使用者看，签字后裁判才算存在。门 3 之后裁判要一直跑到最后：每批、每轮、每次交付前都跑。
