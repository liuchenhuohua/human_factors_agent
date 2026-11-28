# 软件架构

## 核心原则

- 研究产物是系统事实来源，对话历史不是；
- Agent 负责模糊推理，确定性代码负责校验、统计和持久化；
- 高影响状态转换必须经过人工审批；
- 模型输出必须先通过领域模型验证，再进入项目记录；
- 每次生成和人工修改都创建新版本，不覆盖历史版本。

## 问题界定工作流

```text
创建项目
   |
   v
identify_gaps ── RuleBasedProblemFramer / OpenAIProblemFramer
   |
   v
collect_clarifications ── interrupt: 等待用户回答
   |
   v
frame_problem
   |
   v
review_problem_frame ── interrupt: 等待人工判断
   |              |
   | approve      | revise
   v              v
完成         revise_problem_frame ──┐
                                    └── 返回 review
```

LangGraph 状态由 `CheckpointRuntime` 选择 `SqliteSaver` 或 `PostgresSaver` 保存，项目领域产物
由独立的领域存储适配器保存。两类数据保持分离，因此更换工作流框架不会破坏研究产物。

## 关键模块

### `ProjectWorkflow`

外部接口只有启动、提交澄清、编辑、请求重生成、批准和查询。调用方不需要理解图节点、
检查点或 `Command(resume=...)`。

### `ProblemFramer`

当前有两个适配器：

- `RuleBasedProblemFramer`：无密钥、本地可运行、适合回归测试；
- `OpenAIProblemFramer`：通过 Responses 结构化输出生成严格领域模型。

模型供应商的 HTTP 细节被限制在 `OpenAIResponsesGenerator` 内，领域与工作流不依赖
供应商响应格式。

### `Project`

保存澄清问题与回答、当前问题界定、完整版本历史和审批历史。人工编辑也会生成带有
`generator=human` 元数据的新版本。

## 数据存储

```text
PersistenceFactory
   |── 无 HFA_DATABASE_URL ──> SQLite adapters ──> human_factors.db
   └── PostgreSQL URL ───────> Postgres adapters ─> PostgreSQL

CheckpointRuntime
   |── SQLite 模式 ─────> SqliteSaver ───> workflow_checkpoints.sqlite
   └── PostgreSQL 模式 ─> PostgresSaver ─> PostgreSQL checkpoint tables
```

`DatabaseMigrationManager` 是领域数据库结构版本的统一 seam。所有 SQLite 存储适配器只请求
“确保数据库为最新版本”，不再各自执行建表语句。Alembic 的首个迁移会保留已有表和记录、
补齐缺失结构并写入版本号，因此升级前创建的本地数据库无需清空。迁移既可以在后端启动时
自动执行，也可以通过 `uv run alembic current` 和 `uv run alembic upgrade head` 手动检查。

`PersistenceFactory` 是存储选择 seam。默认装配现有 SQLite 适配器；设置
`HFA_DATABASE_URL=postgresql://...` 后装配共享 SQLAlchemy Engine 的 PostgreSQL 适配器。
项目、证据、实验、执行准备、数据集、分析和建议使用同一个 JSON 产物存储实现，身份、
会话与项目所有权使用专门的事务实现。首个账户的管理员判定在 PostgreSQL 中使用表级锁，
项目认领使用冲突安全的插入，因此不依赖 Python 进程锁。

数据库 URL 在 `Settings` 中以 `SecretStr` 保存，持久化 bundle 的普通表示不会暴露密码。
`postgres://` 和 `postgresql://` 都会规范化到 psycopg 3 驱动。Alembic 命令与应用启动读取
同一个数据库配置。当前不会自动复制旧 SQLite 数据，迁移生产数据需要单独的导入流程。

`CheckpointRuntime` 与领域持久化读取同一个数据库选择。SQLite 模式保持独立检查点文件；
PostgreSQL 模式使用 `PostgresSaver.from_conn_string`，启动时执行幂等 `setup()`，关闭时释放连接。
严格 MessagePack 反序列化限制仍由 `LANGGRAPH_STRICT_MSGPACK=true` 启用。领域 Alembic 历史与
LangGraph 自身的 checkpoint migrations 相互独立。

### SQLite 领域数据导入

```text
SQLite（只读）
   |
   v
DomainDataImporter ── 主键 / 唯一约束 / 行内容 / SHA-256 预检
   |                                      |
   | 无冲突                               | 有冲突
   v                                      v
PostgreSQL 单事务插入                 零写入 + 键指纹报告
```

`DomainDataImporter` 只复制领域 schema 中显式登记的表，不解释或重新生成 JSON 产物。dry-run
比较源与目标并生成表级行数和校验和；apply 模式在 PostgreSQL 中先锁定全部领域表，再在一个
事务中插入缺失记录。相同记录幂等跳过，主键或唯一约束指向不同内容时拒绝整批导入。审计报告
只包含行数、SHA-256 和冲突键指纹，数据库密码由 SQLAlchemy URL 脱敏。PDF、CSV 和 LangGraph
检查点具有不同的存储与版本语义，不混入这一导入事务。

### 完整迁移快照

`MigrationBundleBuilder` 使用 SQLite Online Backup API，而不是直接复制可能仍有 WAL 的数据库
文件。快照被规范化为单文件 journal 模式，再与本地或 S3 对象存储中的 PDF、CSV 一起写入
原子替换的 ZIP。
`manifest.json` 保存格式版本、每个文件的相对路径、类别、大小、SHA-256，以及两个 SQLite
快照的表级行数。已存在的输出默认拒绝覆盖，符号链接也被拒绝，避免无意打包存储根之外内容。

`MigrationBundleVerifier` 不信任 ZIP 路径或 manifest：它拒绝绝对路径、`..`、反斜杠、重复路径
和符号链接，逐文件重新计算哈希，并把数据库解压到临时目录执行 `PRAGMA integrity_check` 和
表行数核对。迁移包因此既是后续恢复输入，也是生成时点的可审计证据；它仍可能包含敏感数据，
必须由操作人员单独保护。

### 后台任务与进度

```text
管理员 HTTP 请求
      |
      v
MigrationJobWorkflow ──> BackgroundJobManager ──> 每进程有界线程池
      |                          |            |
      |                          |            └─ 注册 kind 对应的可重试操作
      |                          └─ BackgroundJobStore
      |                               ├─ SQLite：BEGIN IMMEDIATE 原子领取
      |                               └─ PostgreSQL：FOR UPDATE SKIP LOCKED
      |                                  + 租约 / 心跳 / fencing token
      |                          └─ BackgroundJobEventStream
      |                               └─ 去重快照 / 保活 / 定时重连
      v
MigrationBundleBuilder ──> SQLite + ObjectStorage ──> 私有 ZIP
```

`BackgroundJobManager` 是耗时操作共享的深模块，调用方注册任务 kind 对应的可重试操作，然后只需
提交、列出、查询和关闭。线程调度、原子领取、心跳、过期接管、状态迁移、时间戳、错误收敛、结果
复制以及进度不可倒退的约束都留在模块内部。操作通过 `JobContext` 报告 1–99 的进度并读取当前
`attempt`；管理器统一产生排队、开始、重试、完成或失败事件。调用方不会接触 Future、租约 SQL 或锁。

`MigrationJobWorkflow` 是首个调用者。它在创建时注册 `migration_bundle` 操作，只允许管理员提交，
以任务 UUID 与执行代次生成服务器控制的文件名，并复用 `MigrationBundleBuilder` 的阶段回调报告
数据库快照、文献、数据集、manifest 和归档进度。
HTTP 层返回 202，客户端从 SSE 事件流接收状态，成功后从独立结果端点下载。应用关闭时先等待任务池，
再关闭对象存储和数据库，避免后台工作使用已释放依赖。由于当前快照实现基于 SQLite Online
Backup，PostgreSQL 模式会在提交任务前返回冲突响应，绝不读取可能残留的本地 SQLite 文件。

`BackgroundJobStore` 是任务持久化 seam，SQLite 和 SQLAlchemy/PostgreSQL 两个适配器都把完整
任务模型作为 JSON 保存，同时用独立列索引 kind、所有者、状态、创建时间、租约所有者、到期时间、
心跳和递增令牌。SQLite 通过 `BEGIN IMMEDIATE` 串行化领取；PostgreSQL 通过
`FOR UPDATE SKIP LOCKED` 让多个进程跳过已领取行。进度、完成和失败写入必须同时匹配 worker 与令牌；
一旦过期任务被重新领取，旧执行器的所有后续写入都会失败，这个 fencing 规则避免迟到结果覆盖。

任务记录属于机器运行元数据，没有加入 `DOMAIN_TABLES`：SQLite→PostgreSQL 导入和完整迁移恢复
不会复制指向原机器文件的失效入口。多个进程可共享同一领域数据库协调任务，但每台机器仍需共享
迁移结果目录或配置会话黏性，才能从任意实例下载 ZIP。失去租约的旧代次使用独立文件名，不会破坏
获胜结果。

`MigrationResultCleaner` 封装结果目录的保留策略。它只匹配应用控制的
`human-factors-migration-<UUID>-attempt-<N>.zip`，从任务快照计算两组文件：当前运行代次与保留期内
成功结果属于 protected，超过保留期的成功结果属于 expired；其余匹配文件只有在孤立宽限期后才
删除。普通文件、目录和符号链接跳过，扫描或删除竞争被收集到报告而不扩大删除范围。工作流在装配、
提交任务和生成归档后调用清理；默认孤立宽限 1 小时、成功结果保留 30 天。

`BackgroundJobEventStream` 是 SSE 深模块。HTTP 层向它注入“读取当前用户可见任务”和“客户端是否
断开”两个函数；模块负责 JSON 编码、相同快照去重、15 秒代理保活和 5 分钟连接上限。每次定时断开
都会让浏览器重新携带 Bearer token 建连，从而周期性重新执行身份验证。它从共享数据库读取快照，
所以连接落在哪个后端进程都能观察其他进程写入的状态；当前实现是每连接一次轻量数据库查询，未来
连接规模扩大时可在这个 seam 后替换为 PostgreSQL LISTEN/NOTIFY 或共享消息总线。

前端 `TaskCenter` 是后台任务的展示模块，只需要后端地址和当前访问令牌。它用 `fetch` 读取 SSE，
自行解析事件、断线重连、状态与阶段中文化、错误收敛和受控 ZIP 下载；主工作区只负责在管理员登录
后挂载模块。任务中心不参与项目 ETag，因此实时进度不会干扰研究产物的乐观并发控制。

### 完整迁移包恢复

```text
迁移 ZIP ── 路径 / SHA-256 / SQLite 完整性验证
   |
   v
统一预检 ── DomainDataImporter ──────> PostgreSQL 领域表
   |      ├─ CheckpointDataImporter ─> PostgresSaver
   |      └─ BundleStorageRestorer ──> ObjectStorage ─> 本地 / S3 兼容存储
   |
   ├─ 任一冲突：零业务数据写入 + 审计报告
   └─ 无冲突且 --apply：依次执行，可重复安全重跑
```

`MigrationBundleRestorer` 是恢复编排 seam，先把经过二次校验的声明文件安全展开到临时目录，
再让三类专用导入器各自解释存储语义。领域记录继续使用表级事务和冲突指纹；文件通过哈希区分
相同内容与同路径冲突，并以不覆盖目标的方式发布。SQLite 只读连接显式关闭，避免 Windows
在恢复结束时仍锁定临时快照。

`CheckpointDataImporter` 不使用会丢失 `task_path` 的通用 `pending_writes` 视图，而是从受验证
的 SQLite 快照读取 checkpoint、parent checkpoint、task path、task id、写入序号和序列化值，
再通过目标 saver 的 `put` / `put_writes` 接口重建历史。MessagePack 使用显式安全类型白名单。
目标已存在同 ID 检查点时，会同时比较状态、元数据、父节点和 pending writes；差异会停止整批。

领域事务、PostgresSaver 与文件系统无法组成一个全局 ACID 事务。编排器因此先做全量预检，
再按可幂等重跑的阶段执行：已恢复的相同内容下次自动跳过，差异不会被覆盖。报告明确区分
planned、restored、identical 和 conflicts，源 ZIP 始终保持只读。

apply 的最后阶段不是仅信任前面各写入调用的返回值，而是重新从三个目标 seam 读取并对账。
领域数据要求迁移包中的每一行都被分类为 identical；检查点要求每个 checkpoint 连同父节点和
pending writes 完全匹配；文件要求每个 manifest 条目都具有相同 SHA-256。审计报告的
`verification` 同时给出逐表行数、检查点数、pending writes 数和文件数。对账失败会把本次
命令判定为失败，已完成的幂等阶段保留，修复外部故障后可重新运行。

真实 PostgreSQL 测试位于 `tests/integration/test_postgres_migration_restore.py`。它只在显式设置
`HFA_TEST_POSTGRES_URL` 时运行，以调用者提供的实例创建随机临时数据库，贯通 Alembic、
PostgresSaver、文件恢复、恢复后对账与第二次幂等恢复，然后删除临时数据库。默认测试不管理
Docker 生命周期，也不会触发镜像下载。

## 文献证据工作流

```text
已批准的问题界定
   |
   v
EvidencePlanner ── RuleBasedEvidencePlanner / OpenAIEvidencePlanner
   |
   v
review_search_plan ── interrupt: 人工编辑与确认
   |
   v
CrossrefLiteratureSearch
   |
   v
去重并保存 LiteratureCandidate
   |
   v
await_screening ── interrupt: 人工纳入或排除
```

`EvidenceWorkflow` 与 `ProjectWorkflow` 使用不同的 LangGraph thread id，并共享同一个
持久化 checkpointer。文献源位于 `LiteratureSearch` 接口后，目前的适配器是 Crossref。
筛选决定直接写入独立的 `evidence_reviews` 表，不修改已批准的问题界定。

## 全文证据提取

```text
已纳入 LiteratureCandidate
   |
   v
校验 PDF ── 大小 / 类型 / 文件头
   |
   v
PdfTextExtractor ── PypdfTextExtractor
   |
   v
DocumentStorage ── ObjectDocumentStorage
                         |
                         v
                   ObjectStorage
                    |          |
                    v          v
             Local adapter   S3 adapter
   |
   v
EvidenceExtractor ── RuleBasedEvidenceExtractor / OpenAIEvidenceExtractor
   |
   v
EvidenceItem（字段 + 页码原文）
   |
   v
人工编辑与批准
```

上传、解析、存储和结构化提取位于三个独立接口后。`ObjectDocumentStorage` 把文献领域语义
映射到通用不可变对象 seam；工作流无需知道对象来自本地目录还是 S3。未来把 `pypdf` 替换为
带 OCR 的解析器同样不需要改变 HTTP 或领域层。

`EvidenceItem` 保存研究问题、设计、参与者、样本量、任务场景、变量、量表、统计方法、
结果、效应量和局限。`source_excerpts` 必须包含页码；模型适配器还会验证原文片段确实
出现在对应页。未经过人工审批的条目保持 `pending_review`，不能作为后续实验设计的正式输入。

## 证据评价与跨文献综合

```text
已批准 EvidenceItem
   |
   v
EvidenceAppraiser ── RuleBased / OpenAI
   |
   v
人工审核 EvidenceAppraisal
   |
   v
EvidenceSynthesizer ── 只读取已批准的证据与评价
   |
   +── 确定性 EvidenceMatrixRow
   |
   └── 一致发现 / 冲突 / 缺口 / 可迁移性 / 警示
           |
           v
       人工审核 EvidenceSynthesis
```

单篇质量评价覆盖设计适切性、样本充分性、测量有效性、分析适切性、偏倚风险和对当前问题
的直接性。这是通用的人因研究辅助评价，不宣称替代 GRADE、RoB 2 或其他特定方法。

矩阵行由确定性代码生成，模型只参与待审核的叙述性综合。领域模型要求矩阵恰好包含每条
已批准证据一次；跨研究结论至少引用两条已批准证据。任何 EvidenceItem 或 Appraisal 被
修改后，旧评价或综合自动失效，从而避免后续实验设计读取过期结论。

## 实验设计工作流

```text
已批准 EvidenceSynthesis
   |
   v
ExperimentDesigner ── RuleBasedExperimentDesigner / OpenAIExperimentDesigner
   |
   v
ExperimentPlan
   |── 假设与证据引用
   |── 设计类型、条件与变量操作化
   |── 被试与招募
   |── 功效分析输入（不包含模型猜测的样本量）
   |── 流程、随机化、顺序平衡
   |── 统计计划、伦理与安全
   v
人工编辑与批准
```

`ExperimentWorkflow` 只接受已批准的综合，并校验所有假设、变量和关键设计决策引用的
`evidence_item_ids` 均来自该综合。批准前必须确定设计类型、效应量指标、预期效应量、
显著性水平和目标检验效能。最终样本量不由模型生成，而是在实验方案批准后交给确定性
统计适配器计算。

实验方案保存源综合的内容哈希。证据综合被修改、撤销或替换后，已有方案会被标记为
`stale`，必须根据最新证据重新生成，不能继续审批。

## 研究执行准备

```text
已批准 ExperimentPlan
   |
   +── StatsmodelsPowerCalculator
   |      |── 独立样本 t / 配对样本 t / 平衡单因素 ANOVA
   |      |── Fisher z 相关分析近似
   |      └── 脱落调整 + 敏感性场景 + 计算包版本
   |
   └── ExperimentDataContractBuilder
          |── 系统字段 + 实验变量字段
          |── 类型 / 编码 / 单位 / 时点 / 来源 / 敏感性 / 校验规则
          └── 人工审核后输出 UTF-8 CSV 模板
```

`PreparationWorkflow` 只接受已批准且未过期的实验方案。统计计算位于 `PowerCalculator`
接口后，当前适配器使用 Statsmodels，并用 SciPy 的正态分布函数实现相关分析的 Fisher z
近似；请求、结果、方法和依赖版本一同保存，使结果可以复核。计算失败会显式返回错误，
不会回退到模型估算。

数据契约由确定性构建器把实验变量映射为采集字段，同时加入参与者标识、条件、试次和
记录时间等系统字段。只有人工批准且仍与当前实验方案一致的数据契约才能导出 CSV 模板。
功效分析和数据契约都保存实验方案内容哈希；方案一旦变化，两者会标记为 `stale`。

## 数据接入与质量控制

```text
已批准 DataContract
   |
   v
DatasetWorkflow.upload
   |── 文件格式与大小校验
   |── CsvDatasetValidator：契约、逐行值、联合主键、质量摘要
   |── ObjectDatasetStorage：不可变原始 CSV
   |          └── ObjectStorage：Local / S3 adapter
   └── SQLiteDatasetStore：DatasetVersion + DataQualityReport
           |
           v
       人工质量复核
       |           |
       | approve   | revise
       v           v
 analysis_ready  needs_revision
```

`DatasetWorkflow` 的上传接口隐藏解析、验证、持久化和版本分配。每次成功上传都产生新的
`DatasetVersion`，保存原始文件 SHA-256、来源契约 ID 和契约内容哈希。CSV 验证器只执行
可确定复现的规则：字段集合、字段数量、必填值、数据类型、分类编码、数值上下界、联合
主键重复，以及字段级缺失率和不同值数量。质量问题保留出现次数和最多 20 个 CSV 行号。

有错误的数据集保持 `validation_failed`，不能批准进入分析；零错误版本仍需人工复核后
才成为 `analysis_ready`。数据契约内容变化或失效时，相关数据集被标记为 `stale`，活动
数据集引用同时清除，但不可变原始文件仍可下载用于审计。

## 不可变对象存储

`ObjectStorage` 是 PDF、CSV 与迁移工具共享的深模块接口。除兼容小对象调用的
`inspect/read/list/write/delete` 外，它公开 `iter_bytes/write_stream` 两个分块入口。接口约定 key
必须是规范化的 POSIX 相对路径；流式写入必须预先声明大小和 SHA-256，模块在发布前逐块核对；
同键同内容幂等返回，同键异内容明确冲突。调用方因此不再分别处理路径逃逸、临时文件、条件
写入、分块循环或哈希。

`LocalObjectStorage` 延迟到真正写入时才创建目录，保证 dry-run 不产生空目录；发布使用同目录
临时文件和不覆盖目标的原子操作；流式写入过程中同时累计大小和摘要，失败会清除临时文件。
`S3ObjectStorage` 接受注入的 boto 风格客户端，用 `IfNoneMatch="*"` 避免覆盖并写入 SHA-256
metadata。它把输入分块写入磁盘临时流，验证后以文件流上传；inspect 仍会流式读取实际对象重新
计算摘要，因此损坏或外部替换不会被陈旧 metadata 掩盖。

`ObjectStorageRuntime` 根据 `HFA_OBJECT_STORAGE_BACKEND` 统一装配 documents 与 datasets 两个
namespace，并负责共享 S3 HTTP 客户端的生命周期。内置 `HttpS3Client` 使用现有 httpx 实现
单块请求的 AWS Signature V4：规范化 URI、排序 headers、请求体 SHA-256、UTC credential scope
和可选 session token 都参与签名。默认拒绝明文 HTTP；path/virtual addressing style 可配置，
以同时覆盖 AWS S3 和 MinIO 类兼容 endpoint。凭据只从 `SecretStr` 取值，不进入审计报告。

应用工作流、迁移包创建和迁移恢复使用同一个 runtime。创建器通过 `list/iter_bytes` 枚举两个
namespace，不再依赖本地目录：S3 adapter 处理分页，Local adapter 安全遍历文件。每个对象在列出后
会分块复制并核对大小和 SHA-256；恢复器通过 `write_stream` 从已验证的归档载荷逐块发布。导出期间
发生变化时整个创建操作失败，避免产出不一致备份。

## 统计执行与结果审批

```text
已批准 ExperimentPlan + PowerAnalysis + DataContract
                        + analysis_ready DatasetVersion
   |
   v
生成 StatisticalAnalysisPlan
   |── 字段、组别、方向、α
   |── 参与者级聚合与完整案例策略
   └── 人工编辑和批准
           |
           v
ScipyAnalysisEngine
   |── 描述统计
   |── Welch t / paired t / one-way ANOVA / Pearson r
   |── Hedges' g / Cohen's dz / η² / Pearson's r
   |── 95% CI、Shapiro-Wilk、Brown-Forsythe、配对/独立性
   v
AnalysisResult ── 人工结果审批
```

`AnalysisWorkflow` 对调用方只暴露生成计划、审核计划、执行和审核结果。计划默认继承已批准
功效分析的检验类型、方向和 α，并把数据契约中的参与者、条件、数值型结局映射为字段。
聚合方式和缺失策略不是自由文本：首版只允许参与者级均值和完整案例分析，保证审核计划
描述与实际代码一致。

`ScipyAnalysisEngine` 在参与者层级执行统计，避免把重复试次误当独立样本。独立样本使用
Welch t，配对样本仅使用两个条件均完整的参与者，ANOVA 保留方差齐性诊断；诊断只提示
风险，不在观察数据后自动更换预先批准的方法。结果保存数据集 SHA-256、计划内容哈希、
分析代码版本和 NumPy/SciPy 版本。活动数据集、契约或实验方案变化时，计划与结果自动失效。

## 人因结论与建议

```text
approved EvidenceSynthesis
        + approved ExperimentPlan
        + approved AnalysisResult
   |
   v
RecommendationGenerator ── RuleBased / OpenAI
   |
   v
RecommendationReport
   |── 结论方向、置信度、实际意义与适用边界
   |── 风险、优先级、行动、步骤、指标与约束
   |── 不可编辑的确定性统计依据
   |── 证据条目与分析结果引用
   v
人工编辑与批准
```

`RecommendationWorkflow` 只接受仍然有效且已批准的证据综合、实验方案和统计结果。
`RecommendationGenerator` 是真实的生成 seam：无模型密钥时使用保守规则适配器，有密钥时
使用结构化 OpenAI 适配器。无论采用哪种适配器，工作流都会校验证据 ID 与分析结果 ID，
并用当前 `AnalysisResult` 重写标准化统计依据；人工审核不能修改其中的统计量、p 值、
效应量、置信区间和分析观测数。

规则适配器不会把统计显著直接解释为实际重要或普遍因果效应。默认建议由可回退试点、
人因与安全监测、适用边界验证三部分组成，并要求实际重要阈值、停止规则和分层指标。
报告保存证据综合、实验方案和统计结果的内容哈希；任何来源变化都会将报告标记为 `stale`。

## 项目恢复与决策包

```text
SQLite 领域存储
   |
   v
ProjectWorkspaceWorkflow
   |── 项目摘要列表
   └── 完整 ProjectWorkspaceSnapshot
              |
              v
      DecisionPackageExporter
       |── DOCX：可继续编辑
       |── PDF：固定版式交付
       └── JSON：机器可读审计
```

`ProjectWorkspaceWorkflow` 是恢复边界：它通过已有工作流读取并刷新各产物的失效状态，
再聚合项目、证据、实验、执行准备、数据集、分析和建议。前端不需要知道各 SQLite 表或
工作流的存储位置，只消费一个完整快照，因此恢复页面与持久化实现保持解耦。

`DecisionPackageExporter` 只接收聚合快照，不直接访问数据库。导出前会确定性检查问题界定、
证据综合、实验方案、功效分析、数据契约、活动数据集、统计计划、统计结果和建议报告均已
批准且仍有效。DOCX、PDF 与 JSON 共用同一事实快照和导出版本；报告末尾列出每项来源产物
的标识、哈希或版本及审批状态，使交付文件可以回溯到系统记录。

HTTP 层只负责返回工作区摘要、快照与带下载文件名的二进制响应。导出门槛失败返回 409，
不存在的项目返回 404；业务校验不会散落在前端按钮或路由中。

## 身份、会话与项目权限

```text
邮箱 + 密码
   |
   v
IdentityWorkflow
   |── scrypt 密码摘要
   |── 随机不透明 Token + SHA-256 会话摘要
   |── 会话过期与退出撤销
   └── 项目所有者策略
           |
           v
IdentityHttp ── Bearer 认证与统一项目访问检查
```

`IdentityWorkflow` 是身份与权限的深模块。调用方只需注册、登录、认证、退出、分配项目和
检查访问权，不需要理解密码算法、Token 存储或 SQLite 表。`IdentityStore` seam 当前由
`SQLiteIdentityStore` 实现；密码使用随机盐 scrypt，浏览器持有的随机 Token 不直接写入
数据库，存储层只保存 SHA-256 摘要和到期时间。

所有研究路由在进入具体工作流前统一执行访问检查，领域工作流不感知 HTTP 或用户身份。
创建项目时写入唯一所有者；项目列表和工作区摘要按所有者过滤。为了兼容升级前的本地数据，
第一个账户具有引导管理员标记，只能认领尚无所有者的历史项目，不能接管其他账户已拥有的项目。
健康检查保持公开，注册和登录之外的研究数据请求均要求有效 Bearer 会话。

## 乐观并发控制

```text
ProjectWorkspaceSnapshot
   |
   v
ProjectRevisionWorkflow ── 规范化快照 + SHA-256 ── ETag
   |                                           |
   | 当前 If-Match                             | 响应新 ETag
   v                                           v
允许修改                                  浏览器保存新修订号

旧 If-Match ──> 412 Precondition Failed ──> 重新打开项目
无 If-Match ──> 428 Precondition Required
```

`ProjectRevisionWorkflow` 把完整工作区视为一个并发一致性单元。它对排除读取时间后的规范化
`ProjectWorkspaceSnapshot` 计算 SHA-256，并返回不透明强 ETag。任何问题界定、证据、实验、
准备、数据、分析或建议发生变化都会产生新修订号，调用方不需要分别跟踪各产物版本。

身份访问检查先于修订检查执行，避免用 ETag 响应泄露无权访问的项目。所有项目写请求必须
提交 `If-Match`；缺失返回 428，落后返回 412 和当前 ETag。SQLite 使用进程内项目锁；
PostgreSQL 使用由项目 UUID 稳定映射的事务级 advisory lock。锁覆盖 ETag 比较与业务处理，
因此多个后端进程中同时携带相同 ETag 的请求也只能有一个成功。锁使用独立的无池连接，
不会占满领域存储连接池。流式响应中间件在成功处理后计算并附加新 ETag，不缓存下载正文。
前端使用同步 ref 保存修订号，因此一个操作内的连续请求也会携带刚返回的新值；冲突响应
不会自动采用服务器 ETag，防止未经重新查看就盲目重试。

## 下一模块

下一切片将把 PDF/CSV HTTP 上传改为临时文件与流式验证，避免请求体和解析内容同时驻留内存；随后
补充真实模型集成测试、组织模板、预注册与伦理材料导出。

