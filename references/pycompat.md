# pycompat：Python 语义在 JDK 上的坑，一个地方解决

`pycompat` 包只放“Python 语言内置或第三方库里、Java 没有同等物”的东西。业务代码里凡是碰到下面这些语义，
一律走对应的类，不得直接用 JDK 的写法——每一条“禁用”背后都有一次对账不一致。每个类第一行注释写明对应
Python 的什么、为什么没有对应的 Python 文件。建 pycompat 是第一批的工作，之后每批只追加。

## 为什么要单独一个包

两套标准打架时做减法：浮点怎么写只有 `PyFloat.repr` 一个答案，字符串怎么比只有 `PyStr` 一个答案。
散落在业务代码里的 `String.format("%.2f")`、`Double.toString`、`compareTo`、`Math.round`、`new String(bytes, UTF_8)`
每处都是一个潜在的不一致，评审也查不过来。集中之后，裁判只需要把这些类各自做大样本对账，业务代码的评审
就只剩“有没有绕过 pycompat”。

## 清单（按建好的先后）

| 类 | 复现 Python 的什么 | 绕过它会怎样 |
| --- | --- | --- |
| `PyFloat` | `repr`、`format`：最短往返表示，`1e16` / `1e-5` 切换科学计数，写作 `1e+16`、`1e-05`；`round()` 的五成双；`round(x, n)` 对二进制浮点的真实行为 | `Double.toString` 给 `1.0E7`、`4.9E-7` 一类写法，位数也不同；`Math.round` 是四舍五入且 `-2.5` 得 `-2` 但 `2.5` 得 `3` |
| `PyStr` | 全部 `str` 方法：按码点的 `len`、比较、`strip`（空白含 U+00A0、U+3000，不含 U+200B）、`split`（不带参数丢首尾空串；带参数保留）、大小写、`startswith/endswith` 元组参数、`center/zfill/expandtabs`；内嵌 JDK 8（Unicode 6.2）到 Python 3.12（Unicode 15.0）的差量表 | `trim()` 不去全角空格；`split` 默认丢末尾空串；`length()` 把 😀 算 2；`compareTo` 把 😀 排到 U+E000 之前 |
| `PyRepr`、`PyBuiltins` | `repr()`、`str()`、`bool()`、`int()`、`float()`、`len()`、`sorted` 的稳定性与键函数 | `toString()` 输出 `类名@哈希`；Python 的 `str(dataclass)` 是 `x=1 y=0`、`repr` 是 `类名(x=1)` |
| `PyFormat` | `str.format`、`format()`、`%` 运算：说明符、逗号千分位、百分号、嵌套与下标 | `String.format` 的浮点与 Python 不同；`%` 运算的映射规则不同（已用 34 万固定样本加 342 万随机样本对账） |
| `PyJson` | `json.dumps` / `json.loads`：`ensure_ascii`、`indent`、`separators`、`sort_keys`、`allow_nan`、`default=`；读入接受 `NaN`/`Infinity`、重复键取后一个、大整数不丢精度；全部报错文案和位置（`JSONDecodeError`） | Jackson 浮点用 `Double.toString`，拒绝 `NaN`，重复键策略不同，报错文案完全不同 |
| `PyBytes` | `bytes` 与 `bytearray` 的方法、解码失败的位置与文案（gb18030 一类非 UTF-8 编码） | `new String(bytes)` 对非法序列的处理不同 |
| `PyDecimal` | `Decimal` 的 28 位有效数字、五成双舍入、`Decimal("1.500")` 保留末尾零 | `BigDecimal` 不限位数，`toString` 可能带科学计数 |
| `PyTime` | 可注入时钟、`datetime.now(timezone.utc)`、`strftime`、`fromtimestamp` 的平台范围（Windows UCRT `gmtime_s` 的 `[-43200, 32536850399]`、glibc/macOS 的 EOVERFLOW、`time_t` 范围外的 `OverflowError`）、`localtime(负数)` 在 Windows 的 `[Errno 22]` | `java.time` 对越界抛的是 `DateTimeException`，文案和类型都不同；裁判需要固定时钟 |
| `Speedate` | pydantic 解析日期时间文本用的 speedate 库：`YYYY-MM-DD`、分隔符 `T`/`t`/`_`/空格、秒可省略、小数位超 6 位截断、时区 `Z` 或 `±HH[:MM]`、纯数字按时间戳，以及全部报错文案 | `OffsetDateTime.parse` 接受与拒绝的集合都不同 |
| `PyIo` | `open()` 的文本读写语义（Windows 文本模式 `\r\n`）、文件系统异常到 `OSError` 子类的对应（`[Errno N]` 英文文案 vs `[WinError N]` 系统文案）、`os.mkdir`/`unlink`/`stat`、`Path.mkdir` 的递归、结尾分隔符的报错 | `Files.*` 抛 `IOException` 子类，文案与 Python 不同；JDK 会先去掉路径结尾的分隔符 |
| `PyPathlib` | pathlib 里纯字符串的部分：`str(Path(p))`、`/`、`parent`、`stem`、`expanduser`、`comparePaths`；POSIX 与 Windows 两套规则按当前系统选 | 自己拼 `File.separator` 会把 `a//b`、`./a` 一类归一化做错 |
| `PyOs` | `os.environ`（Windows 上键一律大写、查找不分大小写）、`os.urandom`、`ON_WINDOWS` | `System.getenv()` 是哈希序，Windows 上大小写处理不同 |
| `PyDotEnv` | python-dotenv 的解析与 `${VAR}` 插值（先把 `os.environ` 拷进普通字典再查，这一步区分大小写） | 现成库的引号、转义、多行规则不同 |
| `PyToml` | 逐句移植 tomllib：值、合法性、报错文案和行列号 | tomlj 按 TOML 1.1 草案接受尾随逗号、内联表内换行，对 `1e400`、整数超 64 位处理不同 |
| `PyLogging` | 标准库 `logging` 里项目走得到的路径：级别、`LogRecord`、`Filter`、`Handler`、`handleError` | SLF4J / Logback 的渲染规则完全不同 |
| `PydanticModel`、`Pydantic`、`PyDataclass`、`PyStrEnum` | pydantic 2.x 的校验、`model_dump`/`model_dump_json`（ryu 浮点规则）、`model_fields_set`、相等与文本；dataclass 的 `repr`/`str`/`equals` | 没有对应物；`@Data`/`@ToString` 的文本进日志就不一致 |
| `PydanticSettings` | pydantic-settings 的来源逻辑（环境变量、`.env`、初始化参数按键合并）与 `SettingsError` | 没有对应物 |
| `PyHttpx` | httpx 的超时分类、失败分类（`ConnectTimeout`/`ReadTimeout`/`ConnectError`/`HTTPStatusError`）、请求体编码字节、代理读取规则 | Apache HttpClient 的异常类型与文案都不同 |
| `Starlette` | FastAPI 的响应（`JSONResponse.render`）、`app.state`、`ServerErrorMiddleware` 的最外层 500 兜底 | Spring 的默认错误体、错误页都会追加到已发出的响应后面 |
| `PyError` 及内置异常类 | `ValueError`、`TypeError`、`KeyError`、`OSError`（含 errno 与 strerror 文案）、`OverflowError`、`AttributeError`…，`toString` 与 Python 的 `str(异常)` 一致 | 接口的 `exception_type` 字段与日志里都是 Python 类名和文案 |
| （正则，无单独类） | 按 `rulebook-template.md` 第 5 节的转换表在调用点逐条翻译：`(?P<` → `(?<`、`$` → `\Z`、`\Z` → `\z`、全局标志 → 编译标志加 `UNICODE_CASE` / `UNICODE_CHARACTER_CLASS`、替换串用 `quoteReplacement` | 每条正则合并前必须过差分测试（在语料上比较两个引擎的匹配区间） |
| `ContextVarsModule.ContextVars` | `contextvars`：`ThreadLocal` 加快照，提交线程池任务前 `copyContext()` | 丢失 trace 上下文，日志里的 trace_id 对不上 |
| `SyncBridge`、`Retry` | asyncio 的 `wait_for`/`wait`/`shield` 语义映射到带超时的 `Future.get`；tenacity 的重试写法 | 现成重试库的等待序列与 tenacity 不同 |

`Starlette` 是 pycompat 里唯一依赖 Spring 和 Servlet API 的类，因为它复现的就是 Web 框架的行为。

## 建法

1. 每个类先写差分探针（`migration/probes/<名字>/run.py`）：固定种子生成大样本，在 Python 上录结果，Java 跑同一份，逐条比。
   字符串、浮点、格式化、JSON、pathlib、tomllib 都是这么对到 0 的；数字写进规则书作为“已实测”的依据。
2. 差异表（Unicode 版本、系统报错文案）内嵌为数据，按当前系统或目标版本选用；业务代码不写“如果是 Windows”。
3. pycompat 的任何改动都触发整棵树重编和全量回归——它是所有批次的地基。

## JDK 8 特有的坑

- 字符数据是 Unicode 6.2（Python 3.12 是 15.0）：`Character.isAlphabetic`、`toLowerCase`、`Normalizer` 都会漏新字符，
  `PyStr` 靠内嵌差量表补齐。
- 没有 `String.strip`、`List.of`、`Map.of`、`InputStream.readAllBytes`、`java.net.http`；规则书第 1 节有完整禁用清单。
- `Double.toString` 在 JDK 19 才改成最短往返表示；JDK 8 上与 Python 不同的值很多。
- 根证书库是 2018 年的；https 出站要先实测握手（http 的网关不受影响）。
