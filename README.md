# 人因工程个人助手

一个证据驱动的人因研究工作台。目前已贯通从问题界定到可审核人因建议的完整闭环：

1. 创建人因研究项目；
2. Agent 识别信息缺口并提出 3–5 个澄清问题；
3. 根据回答生成结构化问题界定；
4. 用户可以编辑、反馈重生成或批准；
5. 所有版本、审批记录和 LangGraph 暂停状态都可持久恢复。
6. 从已批准的问题界定生成可编辑的文献检索策略；
7. 通过 Crossref 公共接口检索并去重候选文献；
8. 人工纳入或排除候选文献，并强制记录筛选理由。
9. 为已纳入文献上传带可选择文字的 PDF；
10. 按页提取全文并生成结构化 `EvidenceItem`；
11. 人工修订证据字段、核对原文页码并批准为可用证据。
12. 对每条已批准证据生成可编辑的研究质量评价草案；
13. 人工审核设计、样本、测量、分析、偏倚风险和直接性；
14. 仅使用已批准证据与评价生成跨文献矩阵；
15. 记录一致发现、冲突、证据缺口、可迁移性和使用警示，并由人工批准。
16. 仅从已批准的证据综合生成结构化实验方案；
17. 人工修订假设、设计类型、变量操作化、被试、流程、分析计划和伦理要求；
18. 记录功效分析输入但不让模型猜测样本量，并在人工批准前执行确定性完整性校验；
19. 使用 Statsmodels / SciPy 确定性计算所需样本量、脱落调整和敏感性场景；
20. 支持独立样本 t、配对样本 t、平衡单因素 ANOVA 和相关分析；
21. 从已批准实验方案生成可编辑的数据契约，覆盖字段类型、编码、主键、敏感性与校验规则；
22. 人工批准数据契约后下载 UTF-8 CSV 采集模板；实验方案变化时，旧功效分析与数据契约自动过期；
23. 上传 UTF-8 CSV，并将原始文件按哈希和版本号不可变保存；
24. 确定性检查字段、类型、分类编码、数值范围、必填值和联合主键；
25. 汇总错误、警告、CSV 行号、缺失率、无效值与不同值数量；
26. 人工批准零错误版本为“分析就绪”数据集；
27. 数据契约内容变化时，旧数据集自动过期但仍可下载追溯；
28. 从已批准实验方案、功效分析与分析就绪数据集生成可编辑的统计分析计划；
29. 确定性执行 Welch t、配对 t、单因素 ANOVA 或 Pearson 相关；
30. 输出参与者级描述统计、效应量、置信区间、正态性、方差结构和配对/独立性诊断；
31. 分析计划和结果分别人工审批，并绑定实验、契约、数据集、代码及 SciPy/NumPy 版本；
32. 仅从已批准证据综合、实验方案和统计结果生成人因结论与建议；
33. 每条结论和建议绑定真实证据条目及当前统计结果，统计依据不可手工篡改；
34. 输出风险优先级、实施步骤、验证指标、约束、适用范围和持续监测方案；
35. 人工编辑并批准最终建议；任何上游产物变化都会使旧报告自动过期；
36. 在首页浏览历史项目、查看当前进度并恢复完整研究工作区；
37. 仅在全链路产物均已批准且仍有效时导出决策包；
38. 同时提供适合继续编辑的 DOCX、适合交付的 PDF 和适合机器审计的 JSON；
39. 决策包包含问题、证据、实验、数据质量、统计结果、人因建议与版本审计清单；
40. 支持本地账户、密码摘要、可撤销会话和按所有者隔离的项目访问权限；
41. 使用工作区 ETag 与 `If-Match` 阻止旧窗口静默覆盖最新研究与审批结果。

## 技术结构

```text
frontend/  Next.js 研究工作台
backend/   FastAPI、领域模型、LangGraph 工作流和 SQLite 适配器
docs/      架构说明
```

默认使用本地规则适配器，不需要模型密钥。配置 `HFA_LLM_API_KEY` 后，后端会启用
OpenAI Responses 结构化输出，并记录模型、提示版本和生成时间。

## 本地运行

### 一键启动（Windows 推荐）

在仓库根目录运行：

```powershell
.\dev.ps1
```

脚本会检查后端健康接口和前端首页，只启动尚未运行的服务；后端与前端分别保留一个可见的
PowerShell 窗口，方便查看日志和使用 `Ctrl+C` 停止。两个服务就绪后会打开
`http://localhost:3000`。只检查状态而不启动可执行：

```powershell
.\dev.ps1 -StatusOnly
```

登录页也会显示当前 API 地址和“正在检查后端 / 后端已连接 / 后端不可达”状态。默认同时允许
从 `http://localhost:3000` 和 `http://127.0.0.1:3000` 访问本地后端。

### 后端

```powershell
cd backend
Copy-Item .env.example .env
uv sync --extra dev
uv run uvicorn app.main:app --reload --port 8000
```

后端启动时会通过 Alembic 自动把领域数据库升级到最新结构。也可以手动检查和执行迁移：

```powershell
uv run alembic current
uv run alembic upgrade head
```

默认使用 `HFA_DATABASE_PATH` 指向的 SQLite 文件。若要把领域数据切换到 PostgreSQL，在
`backend/.env` 中配置：

```dotenv
HFA_DATABASE_URL=postgresql://username:password@localhost:5432/human_factors
```

仓库提供了本地开发用 PostgreSQL，可以从仓库根目录启动：

```powershell
docker compose -f compose.postgres.yml up -d
```

对应的本地开发连接为：

```dotenv
HFA_DATABASE_URL=postgresql://human_factors:human_factors_dev@localhost:5432/human_factors
```

本地开发密码不能用于生产环境。停止容器但保留数据可执行：

```powershell
docker compose -f compose.postgres.yml down
```

配置后，项目、证据、实验、数据、统计结果、建议、账户和会话都会使用 PostgreSQL；
`HFA_DATABASE_PATH` 被忽略。Alembic 命令也会自动读取相同配置。该设置只切换存储位置，
不会自动把已有 SQLite 记录复制到 PostgreSQL。

### 将现有 SQLite 领域数据导入 PostgreSQL

先停止旧后端并备份 `human_factors.db`，然后在 `backend/.env` 中同时保留源文件路径并配置
目标 PostgreSQL URL。首次 dry-run 前先初始化目标 schema：

```powershell
cd backend
uv run alembic upgrade head
uv run python -m app.cli.migrate_sqlite_to_postgres --source human_factors.db
```

dry-run 只比较两端并输出 JSON 报告，不写入 PostgreSQL。确认没有冲突后执行：

```powershell
uv run python -m app.cli.migrate_sqlite_to_postgres `
  --source human_factors.db `
  --apply `
  --report migration-report.json
```

导入在一个事务中完成。同主键同内容会安全跳过；同主键不同内容或唯一邮箱冲突会让整批
保持零写入，并只在报告中记录不可逆推出原值的键指纹。命令返回码为：`0` 成功、`2` 存在
冲突、`1` 执行错误。目标数据库密码不会写入报告。

该命令迁移账户、会话、项目所有权和所有结构化研究产物，但不复制 PDF、CSV 原始文件或
LangGraph 检查点。源 SQLite 文件始终以只读方式打开，也不会删除。

### 创建完整迁移快照包

完整迁移包通过 SQLite backup 生成一致的领域数据库和 LangGraph 检查点快照，同时复制本地
PDF、CSV，并为每个文件记录大小和 SHA-256：

```powershell
cd backend
uv run python -m app.cli.create_migration_bundle `
  --output ../human-factors-migration.zip
```

生成后可以独立验证 ZIP 内容、校验和、SQLite 完整性和表行数：

```powershell
uv run python -m app.cli.create_migration_bundle `
  --verify ../human-factors-migration.zip
```

命令默认拒绝覆盖已有文件；只有显式增加 `--overwrite` 才会替换。快照会把 WAL 中已提交数据
合并为独立 SQLite 文件，不依赖 `.wal/.shm`。迁移包包含账户记录、会话摘要、研究数据和上传
文件，属于敏感资料，不应上传到公开仓库或不受控网盘。

后端运行时，管理员也可以通过后台任务创建迁移包，不会阻塞普通请求：

```text
POST /api/jobs/migration-bundles   创建任务，返回 202 和任务 ID
GET  /api/jobs                     列出当前账户可见的任务
GET  /api/jobs/events              通过 SSE 持续接收任务快照
GET  /api/jobs/{job_id}            查询状态、百分比和完整进度事件
GET  /api/jobs/{job_id}/result     成功后下载 ZIP
```

默认同时执行两个后台任务，迁移文件保存在 `backend/data/migrations`。可以通过
`HFA_BACKGROUND_JOB_WORKERS`、`HFA_BACKGROUND_JOB_LEASE_SECONDS`、
`HFA_BACKGROUND_JOB_POLL_SECONDS` 和 `HFA_MIGRATION_EXPORT_PATH` 调整。只有管理员可以创建迁移任务；
任务查询受所有者限制，管理员可协助查看。应用关闭时会先等待正在运行的任务完成，再关闭数据库
和对象存储连接。当前创建器生成 SQLite 一致性快照；应用已切换到 PostgreSQL 时会明确拒绝创建，
避免误把遗留的本地 SQLite 文件当作当前数据。

任务状态、全部进度事件、失败原因、结果摘要和执行租约会持久化到当前领域数据库，SQLite 与
PostgreSQL 均使用相同接口。每个后端进程只执行自己原子领取的任务，并定期续租；进程失联且租约
过期后，其他进程会以新的执行代次重新运行。旧执行器的租约令牌会失效，无法覆盖新进度或结果。
每个代次使用独立迁移文件名，因此迟到的旧执行器也不会破坏新代次的归档。

任务中心通过带访问令牌的 SSE 连接接收实时快照，不再由浏览器反复请求任务列表。后端只在任务内容
变化时发送 `jobs` 事件，空闲连接每 15 秒发送保活注释；每条连接最多保持 5 分钟，随后由浏览器自动
重新认证并连接，避免一个已经过期的登录会话无限期保持数据流。

迁移结果目录使用保守的自动清理策略：正在运行的当前代次始终保留，成功结果默认保留 30 天，
没有任务引用的旧代次 ZIP 等待 1 小时后回收。可以通过 `HFA_MIGRATION_RESULT_RETENTION_DAYS` 和
`HFA_MIGRATION_ORPHAN_GRACE_HOURS` 调整。清理只识别应用生成的严格文件名，在应用装配、提交备份
和备份完成时运行；普通 ZIP、目录与符号链接不会被删除。

### 从完整迁移包恢复 PostgreSQL

目标 PostgreSQL 已有领域表和 LangGraph 检查点表时，可以先执行只读演练：

```powershell
cd backend
uv run python -m app.cli.restore_migration_bundle `
  ../human-factors-migration.zip
```

新数据库可先用 PostgreSQL 配置启动一次后端，以初始化两套表结构。确认演练报告没有冲突后，
执行恢复并保存审计报告：

```powershell
uv run python -m app.cli.restore_migration_bundle `
  ../human-factors-migration.zip `
  --apply `
  --report restore-report.json
```

恢复命令会先验证 ZIP 路径、SHA-256、SQLite 完整性和表行数，再统一预检领域记录、完整
LangGraph 父子检查点与 pending writes，以及本地 PDF/CSV。相同内容会跳过；任何同键或同路径
异内容都会使本轮保持零业务数据写入。`--apply` 会在预检通过后依次恢复各部分；各部分均可
重复执行，因此进程中断后可以安全重跑。写入结束后还会重新读取目标，逐表确认所有源记录均
为相同内容，并核对检查点、pending writes 和文件数量；对账不通过时命令返回失败。源迁移包
不会被修改或删除。

真实 PostgreSQL 恢复测试默认跳过，避免测试过程擅自启动容器或下载镜像。已经自行启动本地
PostgreSQL 后，可以显式运行：

```powershell
cd backend
$env:HFA_TEST_POSTGRES_URL = `
  "postgresql://human_factors:human_factors_dev@localhost:5432/human_factors"
uv run pytest tests/integration/test_postgres_migration_restore.py -m postgres
Remove-Item Env:HFA_TEST_POSTGRES_URL
```

测试会临时创建一个独立数据库，验证 Alembic、领域数据、PostgresSaver、父子检查点、任务路径、
PDF/CSV、恢复后对账和重复执行，结束时删除该临时数据库。配置的测试账户必须拥有创建数据库
权限；该环境变量不能指向生产数据库。

SQLite 模式使用独立的 `SqliteSaver` 检查点文件；PostgreSQL 模式会自动切换到
`PostgresSaver` 并执行其官方表结构初始化。切换数据库不会自动复制已有检查点。

如需启用模型，在 `backend/.env` 中填写：

```dotenv
HFA_LLM_API_KEY=your-key
HFA_LLM_MODEL=gpt-6-luna
```

`.env` 已被 Git 忽略，不要把密钥写入 `.env.example`。

Crossref 无需密钥即可使用。若希望进入官方 polite pool，可以配置自己的联系邮箱：

```dotenv
HFA_CROSSREF_MAILTO=your-email@example.com
```

PDF 默认保存在 `backend/data/uploads`，单个文件上限为 25 MB、250 页。可以通过
`HFA_DOCUMENT_STORAGE_PATH`、`HFA_MAX_PDF_UPLOAD_MB` 和 `HFA_MAX_PDF_PAGES`
调整。上传目录已被 Git 忽略。

CSV 原始数据默认保存在 `backend/data/datasets`，单个文件上限为 20 MB。可以通过
`HFA_DATASET_STORAGE_PATH` 和 `HFA_MAX_CSV_UPLOAD_MB` 调整；该目录同样不会进入 Git。

PDF、CSV 和迁移恢复现在共用不可变 `ObjectStorage` 接口。默认的 `LocalObjectStorage` 保持
现有目录和 storage key 完全兼容，并统一处理路径逃逸、SHA-256、同键冲突、幂等写入和原子
发布。`S3ObjectStorage` 可接收 boto 风格的 S3 兼容客户端，使用 bucket/prefix、哈希 metadata
和 `If-None-Match: *` 条件写入；读取校验使用对象实际内容，不盲目信任 metadata。

对象存储同时提供 `iter_bytes/write_stream` 分块接口。迁移包从本地或 S3 导出对象、校验 ZIP、
解压和恢复对象时均以固定大小的数据块处理；S3 上传先在磁盘临时流中完成大小与 SHA-256 校验，
再以文件流发送，因此内存占用不随迁移对象大小线性增长。

当前默认安装没有增加云 SDK，也不会自动读取云凭据或联网。S3 adapter 已可在自定义装配或
测试中注入客户端。应用也内置了只覆盖所需四种对象操作的 SigV4 HTTP 客户端，因此无需安装
boto3 即可在运行时切换到 AWS S3 或兼容存储。

AWS S3 示例配置：

```dotenv
HFA_OBJECT_STORAGE_BACKEND=s3
HFA_S3_REGION=ap-southeast-1
HFA_S3_BUCKET=your-private-bucket
HFA_S3_PREFIX=human-factors
HFA_S3_ADDRESSING_STYLE=virtual
HFA_S3_ACCESS_KEY_ID=your-access-key
HFA_S3_SECRET_ACCESS_KEY=your-secret-key
HFA_S3_SESSION_TOKEN=
```

MinIO 等本地兼容服务通常使用 path style；只有在可信内网开发环境中才应开启明文 HTTP：

```dotenv
HFA_OBJECT_STORAGE_BACKEND=s3
HFA_S3_ENDPOINT_URL=http://127.0.0.1:9000
HFA_S3_REGION=us-east-1
HFA_S3_BUCKET=human-factors
HFA_S3_ADDRESSING_STYLE=path
HFA_S3_ALLOW_INSECURE_HTTP=true
```

凭据字段使用 `SecretStr`，不会出现在普通配置表示中。HTTP 客户端签名请求体、host、所有
`x-amz-*` headers 和条件写入 header，并拒绝带用户信息或非 HTTPS 的 endpoint（除非显式允许）。
文献与数据集分别保存在 `<prefix>/documents` 和 `<prefix>/datasets`。迁移包的创建与恢复均可使用
本地目录或 S3：创建时分页列出对象、重新读取实际内容并核对大小和 SHA-256；如果对象在导出期间
发生变化，命令会失败而不是生成不一致快照。

### 前端

```powershell
cd frontend
pnpm install
pnpm dev
```

浏览器打开 `http://localhost:3000`。前端默认连接 `http://localhost:8000`，可用
`NEXT_PUBLIC_API_BASE_URL` 修改。

首次打开时选择“创建本地账户”。第一个账户会成为本机管理员，并自动接管升级前尚未归属
的历史项目；之后创建的账户只能访问自己创建的项目。会话默认保持 168 小时，可通过
`HFA_SESSION_HOURS` 调整。密码只保存为带随机盐的 scrypt 摘要，退出后当前会话立即失效。

忘记密码时，数据库无法还原原密码。数据库管理员可以在后端目录执行安全重置命令：

```powershell
uv run python -m app.cli reset-password your-email@example.com
```

命令会隐藏读取并再次确认新密码，使用当前 `.env` 指向的 SQLite 或 PostgreSQL 数据库，
然后在同一事务中替换密码摘要并撤销该账户的全部现有会话。密码不会出现在命令参数、终端
历史或日志中。

管理员登录后，首页会显示“备份与任务中心”。可以直接创建完整迁移备份，查看排队、数据库
快照、文献、数据集、校验清单和归档等阶段进度，展开时间线检查事件，并在成功后下载 ZIP。
运行中的任务约每 1.2 秒刷新，空闲时降低为约每 5 秒；普通研究账户不会看到管理员工具。

首页的“继续历史项目”区域会列出本地 SQLite 中已有的研究项目。打开已完成项目后，
可在“可审计交付物”区域下载 DOCX、PDF 或 JSON 决策包。任一上游产物已过期、未批准，
或当前数据集未达到“分析就绪”状态时，后端会拒绝导出并说明缺失条件。

每次打开项目时，前端会取得完整工作区的 ETag。所有编辑、审批、上传和分析执行都会携带
`If-Match`；如果另一个窗口已经更新项目，旧窗口不会覆盖新结果，而会要求重新打开项目。

## 验证

```powershell
cd backend
uv run pytest

cd ../frontend
pnpm lint
pnpm build
```

后端测试包括：规则实现、完整 HTTP 流程、编辑与重生成、跨进程检查点恢复、
OpenAI 严格 JSON Schema、Crossref 元数据解析与去重、PDF 证据提取、质量评价、
跨文献矩阵、综合审批、证据驱动实验方案、确定性功效分析、数据契约，以及数据上传、
质量报告、版本审批、失效检测、统计计划、假设检验、效应量、诊断、人因结论与行动建议，
以及历史项目聚合恢复、导出门槛、DOCX/PDF/JSON 决策包、账户会话、密码安全重置、跨账户项目隔离，
ETag 乐观并发冲突检测、Alembic 新旧数据库迁移、SQLite/PostgreSQL 持久化选择、
PostgresSaver 生命周期、PostgreSQL 跨进程项目写锁，以及可审计的 SQLite 领域数据导入。
迁移测试还覆盖迁移包校验、完整检查点父子关系与任务路径、从本地或 S3 对象存储创建迁移包、
后台任务状态与单调进度事件、管理员权限和 ZIP 下载、通过对象存储恢复 PDF/CSV、恢复后数量
对账、冲突零写入和重复恢复幂等性；真实 PostgreSQL 端到端用例通过显式环境变量启用。
前端验证还包括 ESLint、严格 TypeScript 类型检查和 Next.js 生产构建。

## 当前限制

- 完整迁移包已支持从本地或 S3 兼容存储创建，并恢复到 PostgreSQL、PostgresSaver 和统一对象
  存储，且对象导出与恢复已经分块流式处理；真实 PostgreSQL 用例尚未接入 CI；PDF/CSV 的 HTTP
  上传验证仍在 25/20 MB 上限内整文件缓冲，尚未改为临时文件与流式验证；
- 后台任务已支持共享数据库上的多进程租约、心跳和过期接管；每个进程内部仍使用有界线程池。
  多机器部署还必须让 `HFA_MIGRATION_EXPORT_PATH` 指向共享存储或使用会话黏性，否则接收下载请求
  的机器可能看不到另一台机器生成的 ZIP；清理策略在应用启动、任务提交和任务完成时触发，不是
  独立的定时调度器，长期完全空闲的进程会等到下次触发才清理刚刚超过保留期的文件；
- SSE 当前由每条连接每秒读取一次共享任务表并只推送变化；适合当前个人/小团队规模。大量并发连接
  时应在相同事件流接口后替换为 PostgreSQL LISTEN/NOTIFY 或共享消息总线；
- 历史任务索引不会随 SQLite→PostgreSQL 领域迁移复制，因为结果文件属于原机器；迁移 ZIP 本身
  仍需按组织的数据保留策略单独管理和清理；
- 已提供数据库管理员在本机执行的密码重置命令；尚未实现邮件自助找回、邮箱验证、MFA、
  登录限流和外部身份提供商；
- 尚未实现项目共享、角色分级、冲突内容合并和实时协同编辑；
- 当前 PDF 解析只支持包含可选择文字的全文，扫描件需要先进行 OCR；
- 无模型密钥时使用保守规则提取器，只预填可核验片段和明显样本量，其余字段需人工填写；
- 当前每条候选文献只允许关联一个 PDF，尚未提供替换或删除操作；
- 尚未实现检索策略版本历史、重新检索和批量筛选；
- 质量评价是通用的人因研究辅助框架，不替代针对特定研究设计的正式 GRADE、RoB 2、ROBINS-I 或其他专门工具；
- 当前综合为叙述性综合，不执行元分析，也不会合并不兼容的效应量；
- 当前只覆盖常用基础检验；重复测量 ANOVA、混合模型、聚类设计和非劣效性设计需要专门扩展；
- 单因素 ANOVA 当前假定各组等样本量；相关分析使用 Fisher z 正态近似，正式研究仍应由统计人员复核；
- 数据质量检查不会自动执行自由文本校验规则，也尚未实现匿名化检测和可视化异常值诊断；
- 当前只保留原始上传版本，尚未提供可复现的数据清洗变换流水线；
- 当前每次执行一个主要分析，尚未实现协变量模型、混合效应模型、重复测量 ANOVA、事后比较和多重插补；
- 统计诊断用于提示复核，不会仅凭正态性检验自动替换方法；相关分析要求数据契约中存在数值型预测字段；
- 规则建议生成器默认给出保守的试点、监测和可迁移性验证措施，不会自动声称具体干预已被证明有效；
- 当前决策包采用固定研究报告模板，尚未提供组织品牌模板、预注册附件或管理者简报模板；
- 尚未实现实验材料、预注册导出和伦理申请文档；
- 账户与会话可存入 PostgreSQL，但生产部署仍需集中式身份系统和安全密钥管理；
- SQLite 模式的项目写锁只覆盖单个后端进程；PostgreSQL 模式使用事务级 advisory lock
  在多个后端进程之间串行化同一项目的比较写入；
- PostgreSQL 适配器的自动测试覆盖装配、SQLAlchemy 存取和身份规则，但 CI 尚未启动真实
  PostgreSQL 容器执行集成测试；
- 自动化测试不会调用真实模型，真实调用需要单独的集成测试环境。

