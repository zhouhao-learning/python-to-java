# 规则书模板（Python → Java）

复制到 `migration/RULEBOOK.md`，把方括号里的内容换成项目的实际决定。
原则只有一条：**两个智能体可能给出不同答案的问题，在这里只决定一次。**
规则书在翻译循环内只读；要改规则，由人批准，并记录改了什么、为什么。
下面每条规则后面括号里的“已实测”来自一次完整的迁移，是你写规则时可以直接引用的证据；
标“待探针”的条目要用小样本验证后改写成确定规则，标“待定”的条目要使用者拍板。

## 0. 总则

1. 以 Python 基线 `[提交号]` 为唯一规格。行为、接口、文件格式、日志文本、提示词文本都以它为准。
   不重构、不优化、不改名、不增删校验、不调整顺序。
2. 发现旧 bug 照搬，在对应位置加 `BUG(port): <一句话说明>`，登记到 `migration/port-ledger.md`。**不修。**
3. 拿不准的语义不猜：加 `ASK(port): <问题>` 并登记，人答复后把答案写回本规则书。
4. 没迁完的分支加 `TODO(port): <缺什么>` 并登记；所在翻译单元不能算完成。
5. 每个 Java 文件的第一行注释写明对应的 Python 文件路径。
6. 不新增依赖。允许的依赖清单见 `migration/dependency-mapping.md` 第 2 节（使用者确认过的）；
   每个 Python 库的去向见同文件第 3 节；需要新依赖先问。
7. 注释保留 Python 原文里解释“为什么”的注释；docstring 里的参数、返回值套话不逐字翻译。
8. 迁移范围以 `migration/dependency-map.md` 的“需要迁移的文件”为准，只迁运行时可达的文件。
   标“部分迁”的文件去掉指定分支，其余照迁。

## 1. 语言与构建

- 只能用目标 JDK 有的语法和类库。JDK 8 的禁用清单：`record`、`var`、文本块、`List.of/Set.of/Map.of`、
  `String.strip/isBlank/repeat`、`Stream.toList/takeWhile`、`Files.readString/writeString/mismatch`、
  `InputStream.readAllBytes/transferTo`、`Optional.isEmpty`、`java.net.http.HttpClient`、switch 表达式、
  模式匹配 instanceof、虚拟线程。
- Spring Boot 2.7.x 是 `javax.*`，不是 `jakarta.*`。
- **Lombok 只许用白名单注解**（判断标准：生成的代码必须和手写的结果一样，不能带进 Python 没有的行为）：
  `@Getter`、`@Setter`（`frozen=True` 的 dataclass 不加）、`@NoArgsConstructor/@AllArgsConstructor/@RequiredArgsConstructor`、
  `@EqualsAndHashCode`（字段只能是 `String`、整数、`boolean`、枚举和同样满足本条件的类；含 `double`、`float`、
  `BigDecimal`、数组、`Object`、`Map` 的类手写 `equals`/`hashCode`）。不用的：`@Data`、`@Value`、`@ToString`
  （生成的文本是 `类名(字段=值)`，Python 的 `str()`/`repr()` 不是，文本会进日志）、`@Builder`、`@With`、`@SneakyThrows`、
  `@NonNull`、`@Cleanup`、`@Synchronized`、`@Slf4j`、`val`/`var`。（已实测：Lombok 对 `double` 用 `Double.compare`，
  `0.0` 和 `-0.0` 不相等、两个 `NaN` 相等，Python 两组都判相等。）
- **JSON 字段名**：Java 字段名小驼峰，原 `snake_case` 用 `@JsonProperty("原名")` 标在字段上；
  `lombok.config` 里把这个注解登记为可复制，生成的取值、赋值方法会一并带上。
- **命名**：根包 `[根包]`，层级与 Python 模块路径一一对应。`snake_case.py` 对应一个 `PascalCase` 类，
  模块里的函数和变量是它的静态成员，模块里的 Python 类是它的嵌套类；`__init__.py` 只对应 Java 包。
  类名保持 Python 原名；模块类与模块里某个类同名时（如 `<模块名>.<同名类>`），模块类加后缀 `Module`。
  常量（全大写）原样，包括开头的下划线。其余标识符：开头的下划线保留，“下划线加小写字母或数字”换成大写
  （`clean_digest` → `cleanDigest`，`_get_record` → `_getRecord`）。**不要去掉开头下划线**：已实测会重名
  （`_get_record` 与 `get_record`）。与 Java 关键字同名的局部变量在所在方法内改名，第一次出现处注明原名。
- **目标系统上必须能启动、能对账**：Java 版在某系统上对照的是 Python 版在那个系统上的行为。Python 原代码
  按系统分叉的地方照搬，不许另加“Windows 特殊处理”；系统判断只出现在 `pycompat`（`PyOs.ON_WINDOWS`、
  `PyPathlib` 的两套规则），业务代码里不写“如果是 Windows”。
- **语言和标准库的行为差异统一放在 `[根包].pycompat` 包**，这里只放“Python 有、Java 没有同等物”的东西
  （清单见 `pycompat.md`）。业务代码不得绕过它直接用 `Double.toString`、`String.format` 的浮点、`new String(bytes)`、
  `Files.write` 这类结果与 Python 不同的写法。
- **`async def` 一律写成同步方法**，在调用方的线程里执行；`await` 处的让出语义由取消检查点负责。
  asyncio 的上下文变量用 `ThreadLocal` 加快照：往线程池提交任务前 `copyContext()`，任务里 `useContext(快照)`。
- 运行 Java 版必须带 `-Dfile.encoding=UTF-8`。

## 2. 类型映射

| Python | Java | 说明 |
| --- | --- | --- |
| `int` | `long` | 位运算或明确 32 位才用 `int` |
| `float` | `double` | 输出格式见第 3 节 |
| `Decimal` | `BigDecimal` | 只能通过统一工具类运算 |
| `str` | `String` | 长度、比较、空白规则见第 4 节 |
| `list` / `dict` / `set` | `ArrayList` / `LinkedHashMap` / `LinkedHashSet` | 保持插入顺序，影响 JSON 键序和遍历序 |
| `tuple` | `PyTuple`（动态）或固定长度的小类 | 不引入第三方元组库 |
| `None` | `null` | 不用 `Optional` |
| `True`/`False` | `boolean` | 数值上下文按 1 和 0 |
| 函数默认参数 | 方法重载 | 参数少的委托给参数全的 |
| 带时区 `datetime` | `OffsetDateTime` | 时区固定为偏移量，不涉及时区规则库 |
| 不带时区 `datetime` | `LocalDateTime` | 不擅自补时区 |
| `date` | `LocalDate` | |
| `*args`、`**kwargs` | 待定 | 逐个场景登记 |

- **pydantic 模型继承统一的模型基类**（`PydanticModel`），由它提供 `model_dump`、`model_copy`、`model_validate`、
  `model_dump_json`、`model_validate_json`、相等判断、文本形式和“构造时被显式设置的字段”记录（`model_fields_set`）。
  字段标 `@JsonProperty("snake_name")`，约束标在 `@PyField(...)`；构造一律走 `Pydantic.create(类, "字段名", 值, …)`，
  校验走 `Pydantic.validate` / `validateJson`，失败抛 `PydanticValidationError`（文案与 Python 逐字节一致）。
  `@model_validator` / `@field_validator` 对应重写 `modelValidatorBefore/After`、`fieldValidatorBefore/After`，
  重写时先调父类。（已实测：按项目所用 pydantic 2.x 的精确版本源码和数千条语料对账。）
- `@dataclass` 统一继承 `PyDataclass`；`str, Enum` 实现 `PyStrEnum`（`toString()` 是 `类名.成员名`，JSON 用 `value()`）。
- 自定义异常按 Python 异常类的语义建对应的 Java 异常类；对外输出的名字用 Python 的类名（第 8 节）。

## 3. 数值与取整

- `round()` 是四舍六入五成双（`round(2.5)=2`、`round(3.5)=4`），禁止 `Math.round`，统一走工具函数。
- `//` → `Math.floorDiv`，`%` → `Math.floorMod`（`-7//2=-4`、`-7%2=1`），`/` 得 `double`。
- **浮点转字符串**：Python 用最短往返表示，到 `1e16` 和 `1e-5` 切换科学计数，写作 `1e+16`、`1e-05`；
  Java 8 的 `Double.toString` 切换点和写法都不同（`1.0E7`）。所有浮点转字符串和 JSON 输出走 `PyFloat.repr`
  （已实测 39 万个值），`format(值, "说明符")` 走 `PyFloat.format`（105 万个组合）。
- `Decimal`：Python 默认 28 位有效数字、五成双舍入；`BigDecimal` 不限位数。运算走工具类；`Decimal("1.500")`
  序列化保留末尾的零。
- f-string 和 `format` 的说明符逐种做（`format(2.675, ".2f")` 是 `2.67`）。
- JSON 里 `1` 和 `1.0` 是两种类型。

## 4. 字符串

- 空白：`strip()`、`split()` 去掉的空白含 U+00A0、U+3000，不含 U+200B；`trim()`、`strip()` 集合都不同，禁用。
- 切分：`split()` 不带参数按连续空白切并丢弃首尾空串；`split(sep)` 保留空串；Java `split` 默认丢末尾空串。
- 长度：`len()` 数码点，`length()` 数 UTF-16 单元（`len("😀")` 是 1）。
- 比较与排序按码点；Java `compareTo` 按 UTF-16 单元，增补平面字符顺序不同。排序和比较走工具函数。
- 字符串方法全部走 `PyStr`；JDK 8 的字符数据是 Unicode 6.2，Python 3.12 是 15.0，`PyStr` 内嵌差量表补齐
  （111 万码点 × 20 项判定不一致 0）。`normalize` 在 2015 年后新增的组合符号上仍有残差，登记为已知差异。
- `repr()`、`str()` 走 `PyRepr`、`PyBuiltins`。

## 5. 正则

- **每条正则合并前必须过差分测试**：在语料上逐条比较两个引擎的匹配区间。

| Python | Java | 注意 |
| --- | --- | --- |
| `(?P<name>…)` | `(?<name>…)` | |
| `(?i)` 等全局标志放开头 | `Pattern.CASE_INSENSITIVE` 等编译标志 | Java 行内标志从出现处生效 |
| `(?i)` | 还要加 `Pattern.UNICODE_CASE` | Java 默认只对 ASCII 忽略大小写 |
| `\d` `\w` `\s` | 加 `Pattern.UNICODE_CHARACTER_CLASS` | 开了之后 `\w` 仍不含 `½`、`①` 一类字符 |
| `$` | `\Z` | Python 的 `$` 在结尾换行之前也能匹配 |
| `\Z` | `\z` | 严格末尾 |
| `(?#注释)`、`(?(id)…\|…)` | 不支持 | 改写成等价结构 |
| `re.sub` 的 `\1`、`\g<name>` | `$1`、`${name}` | 字面量要 `Matcher.quoteReplacement` |
| `re.sub(pattern, 函数, …)` | `appendReplacement` 循环 | Java 8 没有 `replaceAll(Function)` |
| `re.split` | `Pattern.split` | 开头的空匹配 Python 产生空串，Java 不会 |

## 6. JSON 与序列化

- 接口响应体：紧凑分隔符，非 ASCII 不转义，不允许 `NaN`，键序等于模型字段声明顺序。
  裁判会检查响应体原样字节等于它重新序列化的结果。
- pydantic 字段序列化：UTC 时间 `…Z`（微秒为 0 省略小数部分），其他时区 `+08:00`，`Decimal("1.500")` 输出字符串，
  枚举输出值，`None` 输出 `null`；`model_dump_json()` 用 ryu 规则（`1e16`、`0.00001`、`1.5e-7`）。
- 落盘的 JSON 按每个 `json.dumps` 调用点的参数来，统一走一个工具函数。
- **读写一律走 `PyJson`，不配置 Jackson**：`json.loads` 接受 `NaN`/`Infinity`、重复键取后一个、大整数不丢精度，
  Jackson 默认行为不同；Jackson 的浮点输出用 `Double.toString`，禁止用它做任何输出。

## 7. 时间

- 时刻存 UTC；不带时区的 `datetime` 照搬成 `LocalDateTime`，不擅自补时区。
- 从文本读日期时间（pydantic 校验）逐句移植 speedate。
- 取当前时间走可注入时钟的 `PyTime`（裁判用它固定时间）；`strftime` 走 `PyTime.strftime`。
- `datetime.fromtimestamp` 的平台范围按当前系统照搬（见 `judge.md` 的边界探针）。
- `time.localtime(负数)` 在 Windows 上抛 `[Errno 22]`，macOS / Linux 能换算。

## 8. 异常与错误契约

- 接口里出现的异常类名一律是 Python 的类名。每个对外暴露异常的抛出点登记“触发条件 → Python 类名”。
- 这个字段会参与分支判断（例如 DOCX 解析子进程抛 `KeyError` 走专门处理）；不能因为换了库就让原本失败的地方变成功。
- 错误码、`message`、`action`、`retryable`、`http_status` 逐字节照搬，包括中文标点。
- 失败分类逐个触发确认：连接失败、超时、5xx、4xx、响应不是 JSON。

## 9. 并发

- asyncio 是单线程协作式，两个 `await` 之间不会被别的任务打断；换成线程池后这层保护没有了：
  任务线程数、队列容量、信号量按配置照搬，满了按原样拒绝；`gather` 结果顺序与传入顺序一致；
  `wait_for` 对应带超时的 `get`；**每个原来的 `await` 位置都要有取消检查点**；
  **模块级、类级的共享可变状态一律用并发容器或加锁**，评审逐文件核对。
- 重试策略把 tenacity 的写法逐句移植，不换现成的重试库。随机数：带种子的照搬，不带种子的用 `SecureRandom`。

## 10. 进程隔离

- 解析用 `ProcessBuilder` 起独立子 JVM，父进程只接收一条结果消息；诊断码、轮询与等待常量、终止顺序照搬。
- 退出码用 Python 约定：被信号杀死记负数；Java 拿到的是 128 加信号号，要换算回去。
- 异常类型名链最多 8 个，只允许白名单里的名字。

## 11. 文件与路径

- 输出目录结构与文件命名照搬；文本文件 `\n` 换行、UTF-8；Windows 上 Python 文本模式写 `\r\n`，Java 照搬。
- **文件系统报错一律经 `PyIo` 生成**：`open()` 一类在 Windows 报 `[Errno N]` 英文文案，`os.mkdir`/`unlink`/`stat`
  一类报 `[WinError N]` 系统文案；macOS / Linux 都是 `[Errno N]`。`Path.mkdir(parents=True, exist_ok=True)`
  逐句照搬 pathlib 的递归，不用 `Files.createDirectories`。
- 路径的字符串处理（`/`、`parent`、`stem`、`str()`）一律走 `PyPathlib`（POSIX 与 Windows 两套规则按当前系统选）；
  不自己拼 `File.separator`。路径比大小走 `comparePaths`；`glob` 在 Windows 上不分大小写。
- `open("<路径>/")` 结尾分隔符的报错交系统判断，JDK 会先去掉结尾分隔符，要在 `PyIo` 里先判。

## 12. 日志

- 文件名、滚动、保留天数、每行一条扁平 JSON 的键与顺序、本地时间，全部照搬。
- `{}` 占位先按 `{}` 渲染，失败再按 `%`，再失败把参数原样附在正文后面；不能直接交给日志框架。
- `logger` 字段是“日志器名:函数名:行号”：函数名按改名规则与 Python 一一对应（只有一层包装的地方，把正文
  放进与 Python 同名的方法）；行号两边必然不同，属于已知差异。
- 日志正文逐字节一致，包括中文标点。

## 13. 配置

- 来源优先级：真实环境变量 > `.env` > `configs/*.toml` > 字段默认值；按前缀分组合并的键（如 `<前缀>_*`）合并规则照搬。
- 键名大小写敏感；没声明的键启动直接报错。
- TOML 逐句移植 tomllib（`PyToml`），不用 tomlj；`.env` 解析规则照 python-dotenv 手写。
- Linux 与 macOS 的默认路径按 Python 原逻辑照搬；Windows 上 `os.environ` 的键一律大写、查找不分大小写，
  读环境变量一律走 `PyOs`，不直接调 `System.getenv()`。
- 目录布局沿用 Python 版，启动脚本固定传 `-D<工程>.base.dir=<项目根目录>`。

## 14. HTTP 客户端

- 用 Apache HttpClient 4.5.x；超时按连接、读、写、连接池分别映射；失败分类照搬第 8 节；
  请求体的 JSON 编码字节要与 Python 一致（探针确认）。两版都只在**没有环境变量代理**时才读系统代理，
  读法不同（Python 经 `urllib.request.getproxies()`；macOS 上 JDK 8 会把系统代理含 SOCKS 自动写进系统属性），
  按部署环境登记。

## 15. 文档解析

- PDF 用 PDFBox 2.0.x 取字形级坐标；pdfminer 的线 / 矩形 / 曲线分类和 pdfplumber 的表格识别算法逐句移植，
  **禁止 tabula 之类的现成表格识别库**。坐标系转换集中在一个工具类。
- DOCX 用 POI XWPF 加 XmlBeans 直接遍历 XML；XLSX 用 XSSF（`data_only=True` 对应读公式缓存值）。
- 加密、损坏文档的错误分类照搬。

## 16. 提示词与模型调用

- 提示词字符串逐字节一致，包括空白和换行；请求体的键顺序、参数、请求头一致；模型名、温度来自配置。
- 对模型响应的解析和用量统计照搬。

## 17. 一个翻译单元算完成

1. 编译通过。
2. 模块语料对账通过。
3. 两个对抗评审通过：一个对照 Python 源码逐行核行为，一个专查本规则书的禁止项。
4. `BUG(port)`、`ASK(port)`、`TODO(port)` 标记全部登记。
5. 阶段接口对账没有新差异。

## 18. 禁止事项

- 不许顺手重构、改名、调整顺序、抽出“更好”的公共函数。
- 不许修改提示词、正则的含义、日志文案、错误文案。
- 不许放宽校验，也不许新增校验。
- 不许用现成库替换有特定算法的 Python 实现（表格识别、重试、取整、JSON 格式化、配置加载）。
- 不许修改测试来让它通过。测试失败先在 Python 基线上复现，再分类。
- 不许在未经批准的情况下新增依赖。
- 不许使用第 1 节禁用清单里的 Java 特性。

## 19. 待定和待探针

| 事项 | 状态 | 谁来定 |
| --- | --- | --- |
| `[事项]` | 待定 / 待探针 `[怎么验]` | `[使用者 / 批次 N]` |

裁决后把条目改写进正文，并在登记簿记一笔。

## 20. Web 层映射（FastAPI → Spring MVC）

| Python | Java | 说明 |
| --- | --- | --- |
| `[入口文件]` | `[根包].Main` | `@SpringBootApplication` 加 `@RestController`；`uvicorn.run(host, port, log_level="warning")` 对应 `application.properties` 的 `server.address`、`server.port`，并把 Spring、Tomcat 的日志压到 WARN |
| 路由函数返回 dict / 模型 | `ResponseEntity<byte[]>`，正文用 `Starlette.jsonResponse` 生成 | 紧凑分隔符、非 ASCII 原样、不允许 NaN；不经过 Jackson |
| `app.state` | `Starlette.State` | 属性不存在时同样抛 `AttributeError` |
| `add_middleware` | Servlet `Filter`，`FilterRegistrationBean` 注册并写明顺序 | Starlette 后添加的先执行；Java 数越小越靠外 |
| `AppError` 处理器 | `@RestControllerAdvice` | 相当于 Starlette 的 `ExceptionMiddleware`，在 Trace 里面，响应带 `X-Trace-Id` |
| `Exception` 处理器 | `ServerErrorMiddleware` 的 handler | 在 Trace 外面：未捕获异常的 500 不带 `X-Trace-Id`，“unhandled exception”那行日志的 trace_id 是 `-`（已实测 Python 版如此） |
| `response.headers[TRACE_ID_HEADER] = …` | 进 `dispatch` 时先加响应头，下层抛异常再撤掉 | Spring 写完正文就提交响应，等下层返回再加头已经晚了 |
| ASGI 对未捕获异常的处理 | `ServerErrorMiddleware` 把调用栈打到标准错误，不重新抛给容器 | 重新抛的话容器会把自己的错误页追加到已发出的响应后面 |
| `request.url.path` | `Starlette.urlPath(request)` | uvicorn 给应用的是解码后的路径，对应 `getServletPath()` |
| Spring 自带的 404 / 405 / 415 / 400 | 换成 FastAPI 的错误体；HEAD 回 405；尾斜杠 307 | 接口对账抓出来的 |

响应头里容器自己加的 `date`、`server`、`connection` 不比对；头的先后顺序不比对。
