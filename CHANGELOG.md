# Changelog

## v0.2.0 — 2026-12-26

### Fixed (P0 可运行性)
- 新增 `pyproject.toml`(src 布局打包 + pytest `pythonpath` + ruff 配置),
  `pip install -e ".[api,postgres,ui]"` 后 `askdata` 可正常导入;
  Makefile/Dockerfile/docker-compose/Streamlit/`scripts/list_skills.py`
  启动路径全部对齐 src 布局,Docker 镜像补拷 `askdata_skills/`。
- 修 Postgres schema 查询被 `add_limit` 拼成 `...;\nLIMIT n` 的语法错误
  (尾部分号/空白处理),已有超大 `LIMIT`/`LIMIT ALL` 压回 `SQL_MAX_ROWS`。
- 修指标匹配方向写反:指标名/别名出现在问题中即命中,描述按分词打分
  ("Q3 华东区大客户复购率多少?" 现在能匹配到「复购率」)。
- 中文 Schema 检索接上 jieba 分词(无 jieba 时二元组回退)+ 内置中英
  字段提示词 + 按表去重召回;此前中文整句按空格切词召回基本为 0。

### Security (SQL 沙箱加固)
- 拦截 `SELECT ... INTO`、`pg_sleep` 等危险函数、
  `information_schema`/`pg_catalog` 系统表(连接器自身拉 schema 除外)、
  `FOR UPDATE` 行锁;字符串字面量里的关键字不再误杀。
- `SANDBOX_TIMEOUT` 真正生效:Postgres 只读事务 +
  `statement_timeout` + 连接超时。
- API 可选鉴权:设置 `API_KEY` 后 `/query` `/history` `/audit`
  需带 `X-API-Key`;`/history` 支持分页/按 user 过滤/开关
  (`HISTORY_ENABLED`),`/query` 改同步端点走线程池并返回 `chart`。

### Added
- **评测黄金集** `eval/`:24 条用例(20 正常 + 4 安全),offline mock
  管线模式与真实 LLM 模式,输出 schema_recall@5 / 可执行率 /
  结果准确率 / 安全拦截率 / 成功率(`make eval`)。
  offline 模式不代表模型效果,报告中已如实标注。
- **审计日志/Trace**:每次查询落盘 JSONL(问题/SQL/状态/行数/耗时/
  模型/重试次数,不存结果数据与密钥),`AUDIT_ENABLED`/`AUDIT_LOG_PATH`
  可配置,`GET /audit` 分页查询。
- CI:GitHub Actions(Python 3.10/3.11/3.12,ruff + pytest + offline eval)。
- 依赖瘦身:未使用的 langchain/sentence-transformers 等移入可选 extras,
  开发依赖单独分组(`requirements-dev.txt` / `.[dev]`)。

### Changed
- README 效果宣称改为可复现评测说明;删除重复语言链接,更新测试清单、
  项目结构与路线图。`datetime.utcnow()` 改为带时区时间。

## v0.1.0
- MVP:PG 连接器 + 多 LLM + 安全 guard + Streamlit UI + REST API。
