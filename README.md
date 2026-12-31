# 💬 NL2SQLAgent · 自然语言驱动的企业数据分析Agent

> **一句话查全公司数据** —— 业务人员无需懂SQL即可查询企业数据库、数仓与Excel。

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)
[![GitHub stars](https://img.shields.io/github/stars/changrichu/NL2SQLAgent.svg)](https://github.com/changrichu/NL2SQLAgent/stargazers)

## ✨ 核心特性

- 🔌 **多LLM可插拔**:OpenAI / DeepSeek / Qwen / **豆包** / 智谱GLM,1行切换
- 🧠 **Schema检索**:中文分词(jieba)+ 元数据过滤开箱可用;BGE-M3 Embedding为可选extras(`.[embeddings]`),评测黄金集上schema_recall@5 = 97.5%(offline管线模式,见「评测」)
- 🔐 **SQL安全沙箱**:关键字白名单 + 危险函数/系统表拦截 + LIMIT上限 + 只读事务 + statement_timeout
- 🔄 **ReAct自检循环**:SQL执行失败时LLM自动改写重试;效果用评测黄金集量化(`make eval`),不口头报数字
- 📋 **审计日志**:每次查询落盘JSONL(问题/SQL/耗时/行数/状态/模型),`GET /audit` 可查
- 📊 **自动图表 + 中文洞察**:无需懂BI,问完一句话直接出图 + 1-2句关键结论
- 📦 **3大行业模板**:电商(18) / SaaS(19) / 教育(15) 共52个核心指标开箱即用

[English](./README_EN.md) | **简体中文**

---

## ✨ 为什么需要NL2SQLAgent?

| 痛点 | 豆包 / 通用ChatGPT | **NL2SQLAgent** |
|---|---|---|
| 连不上企业数据库 | ❌ 只能回答通用问题 | ✅ 通过连接器直接对接PG/MySQL/ClickHouse |
| "复购率"等口径不统一 | ❌ 每次问得不一样 | ✅ 业务指标中台(YAML)+ SQL模板 |
| SQL注入 / 数据越权 | ⚠️ 取决于人 | ✅ 白名单 + 强制LIMIT + 只读事务 + 审计日志 |
| 切换模型被厂商绑定 | ⚠️ 改Prompt重写 | ✅ LLM Provider抽象,1行切换 |
| 业务人员不会SQL | ❌ 用不上 | ✅ 自然语言对话 |

---

## 🚀 快速开始

### 1. 安装依赖

```bash
git clone https://github.com/changrichu/NL2SQLAgent.git
cd NL2SQLAgent
pip install -e ".[api,postgres,ui]"   # src 布局,editable 安装
```

### 2. 配置环境变量

```bash
cp .env.example .env
# 编辑 .env,填入 LLM API Key 和数据库连接
```

`.env` 关键字段:

```bash
LLM_PROVIDER=deepseek          # openai | deepseek | qwen | doubao | zhipu
DEEPSEEK_API_KEY=sk-xxx        # 跟 provider 对应的 key
POSTGRES_HOST=localhost
POSTGRES_DB=askdata_demo
POSTGRES_USER=postgres
POSTGRES_PASSWORD=postgres
```

### 3. 启动API

```bash
make api
# 访问 http://localhost:8000/docs 看 OpenAPI 文档
```

### 4. 启动Web UI

```bash
make ui
# 访问 http://localhost:8501
```

### 5. 一键启动所有服务(含Postgres)

```bash
docker compose up -d
```

---

## 💡 使用示例

### REST API

```bash
curl -X POST http://localhost:8000/query \
  -H "Content-Type: application/json" \
  -d '{"query": "Q3 华东区大客户复购率多少?", "datasource": "postgres"}'
```

返回:

```json
{
  "sql": "SELECT ... LIMIT 10000",
  "results": [{"repurchase_rate": 0.34}],
  "row_count": 1,
  "explanation": "Q3 华东区大客户的复购率为 34%,环比上月略有上升。"
}
```

### Python调用

```python
from askdata.agent.nl2sql_agent import NL2SQLAgent
from askdata.llm_client import LLMClient

agent = NL2SQLAgent(llm=LLMClient(), datasource="postgres")
result = agent.run("最近 7 天每天的订单数")
print(result["sql"])
print(result["results"])
print(result["explanation"])
```

---

## 🏗️ 架构

```
┌──────────────┐    ┌──────────────┐    ┌──────────────┐
│  Streamlit   │    │   FastAPI    │    │  Python SDK  │
│   Web UI     │    │   REST API   │    │              │
└──────┬───────┘    └──────┬───────┘    └──────┬───────┘
       └──────────────────┬┴──────────────────┘
                          ▼
              ┌──────────────────────┐
              │     NL2SQL Agent     │
              │ (ReAct 风格多步推理) │
              └──────────┬───────────┘
                         ▼
        ┌────────────────┼─────────────────┐
        ▼                ▼                 ▼
  ┌──────────┐    ┌──────────────┐   ┌──────────┐
  │  Schema  │    │   Metrics    │   │   LLM    │
  │  Index   │    │  Registry    │   │ Provider │
  └────┬─────┘    └──────┬───────┘   │ 抽象层   │
       │                 │           └────┬─────┘
       │                 │                ▼
       │                 │     OpenAI / DeepSeek / Qwen /
       │                 │       豆包 / 智谱 GLM
       │                 │
       ▼                 ▼
  ┌────────────────────────────┐
  │     SQL Safety Guard       │
  │ (白名单+LIMIT+只读事务)  │
  └────────────┬───────────────┘
               ▼
  ┌────────────────────────────┐
  │   Pluggable Connectors     │
  │  PostgreSQL · MySQL ·      │
  │  ClickHouse · Excel · API  │
  └────────────────────────────┘
```

---

## 🧩 核心模块

| 模块 | 作用 |
|---|---|
| `llm_client.py` | LLM Provider抽象,支持OpenAI/DeepSeek/Qwen/**豆包**/智谱 一键切换 |
| `agent/nl2sql_agent.py` | 主Agent:检索Schema → 检索指标 → 生成SQL → 安全检查 → 执行 → 解释 |
| `metadata/schema_index.py` | 表/字段元数据索引,基于关键字检索相关表 |
| `metadata/metrics.py` | 业务指标中台,YAML维护,产品经理也能改 |
| `sql/safety.py` | SQL安全沙箱:关键字白名单 + 危险模式匹配 + 自动加LIMIT |
| `connectors/postgres.py` | PostgreSQL连接器(只读 + 安全guard) |
| `connectors/{mysql,clickhouse,excel,api}.py` | 占位实现,按需扩展 |
| `web_ui/streamlit_app.py` | Streamlit对话式UI,自动出表 + 自动画图 |
| `main.py` | FastAPI入口,暴露 `/query` `/health` `/history` |

---

## 🔐 SQL安全设计

四道防线:

1. **关键字白名单**:只允许 `SELECT`/`WITH` 开头,禁止 `INSERT/UPDATE/DELETE/DROP/ALTER/...`,含 `SELECT ... INTO` 建表写
2. **危险模式匹配**:拦截 `--` 注释、`;` 堆叠语句、`OR 1=1` 注入、`FOR UPDATE` 行锁、`pg_sleep` 等危险函数、`information_schema`/`pg_catalog` 系统表
3. **强制LIMIT**:没有LIMIT自动补,已有超大LIMIT压回上限(`.env` 调 `SQL_MAX_ROWS`,默认10000)
4. **数据库层兜底**:Postgres只读事务(`default_transaction_read_only=on`)+ `statement_timeout`(`SANDBOX_TIMEOUT`,默认30s)
5. **审计日志**:每次查询落盘JSONL(`AUDIT_LOG_PATH`,默认 `logs/audit.jsonl`),记录问题/SQL/状态/行数/耗时/模型,不存结果数据;`GET /audit` 分页查询
6. **API鉴权(可选)**:`.env` 设置 `API_KEY` 后,`/query` `/history` `/audit` 需带 `X-API-Key` 头

字段脱敏(planned):在 `connectors/` 里加入 `sensitive_columns` 配置,自动mask。

---

## 📊 业务指标中台

把"复购率"这种每个部门都算得不一样的指标,集中到 `config/metrics.yaml`:

```yaml
metrics:
  复购率:
    description: 30 天内再次购买的客户比例
    sql_template: |
      SELECT
        COUNT(DISTINCT CASE WHEN order_count >= 2 THEN user_id END)::float
        / NULLIF(COUNT(DISTINCT user_id), 0) AS repurchase_rate
      FROM (...)
```

业务人员改YAML就能调口径,不用动代码。Agent在生成SQL时会优先复用这些已定义好的模板。

---

## 🧪 测试

```bash
make test
```

测试覆盖(共69个用例):
- `tests/test_safety.py` — SQL安全guard(含SELECT INTO/pg_sleep/系统表/LIMIT上限)
- `tests/test_schema_index.py` — Schema检索
- `tests/test_metrics.py` — 指标注册中心
- `tests/test_query_history.py` — 会话历史
- `tests/test_nl2sql_agent.py` — ReAct自检循环
- `tests/test_chart_recommender.py` — 图表推荐
- `tests/test_skills.py` — 行业skill注册表
- `tests/test_audit.py` — 审计日志JSONL
- `tests/test_eval.py` — 评测黄金集管线

不需要真实的LLM或数据库即可全部跑通(LLM和DB走fake/stub)。

---

## 📏 评测黄金集

24条用例(20条正常查询 + 4条安全拦截),基于电商demo schema:

```bash
make eval                                # offline:mock LLM,验证管线
python scripts/run_eval.py --mode llm    # 真实模型评测(需 LLM key)
```

指标:`schema_recall@5` / `executable_rate` / `result_accuracy` /
`safety_block_rate` / `success_rate`。offline模式只证明管线通畅,
不代表模型效果;效果数字以 `--mode llm` 的真实运行为准。详见 `eval/README.md`。

---

## 📁 项目结构

```
NL2SQLAgent/
├── pyproject.toml               # 打包配置(src 布局)+ pytest/ruff
├── CHANGELOG.md
├── eval/                        # 评测黄金集(cases + schema)
├── src/askdata/
│   ├── __init__.py
│   ├── main.py                  # FastAPI 入口
│   ├── config.py                # 配置(LLM Provider、数据库)
│   ├── llm_client.py            # ⭐ LLM 统一接口
│   ├── audit.py                 # 审计日志 JSONL
│   ├── eval/                    # 评测 runner
│   ├── agent/
│   │   ├── __init__.py
│   │   ├── verifier.py          # SQL 改写修复
│   │   └── nl2sql_agent.py      # Text-to-SQL 主体
│   ├── connectors/              # ⭐ 数据源连接器
│   │   ├── base.py
│   │   ├── postgres.py
│   │   ├── mysql.py
│   │   ├── clickhouse.py
│   │   ├── excel.py
│   │   └── api.py
│   ├── metadata/                # ⭐ 元数据层
│   │   ├── schema_index.py
│   │   ├── field_descriptions.py
│   │   ├── tokenize.py          # 中文分词(jieba/二元组回退)
│   │   └── metrics.py
│   ├── sql/                     # ⭐ SQL 安全
│   │   └── safety.py
│   ├── memory/
│   │   └── query_history.py
│   ├── web_ui/
│   │   └── streamlit_app.py
│   └── prompts/
│       └── templates.py
├── config/
│   ├── datasources.yaml
│   └── metrics.yaml
├── examples/
│   └── ecommerce_demo.py
├── tests/
├── Dockerfile
├── docker-compose.yml
├── Makefile
├── requirements.txt
├── .env.example
├── .gitignore
├── LICENSE
└── README.md
```

---

## 🛣️ 路线图

- [x] v0.1.0 — MVP:PG连接器 + 多LLM + 安全guard + Streamlit UI + REST API
- [x] v0.2.0 — 可运行性修复 + 沙箱加固 + 审计日志落盘 + 评测黄金集 + CI
- [ ] v0.3.0 — 字段脱敏 + BGE-M3真接线(可选)+ MySQL/ClickHouse连接器
- [ ] v0.4.0 — Excel/CSV上传 + 业务用户权限(基于角色的Schema过滤)
- [ ] v0.5.0 — 多轮对话记忆 + Query改写(Rewriter)

---

## 🤝 跟MemoryAgent的关系

| | MemoryAgent | NL2SQLAgent |
|---|---|---|
| 任务 | 对话(回答问题) | 数据查询(执行SQL) |
| 触发 | 用户提问 → 检索知识 | 用户提问 → 跑SQL |
| 记忆 | 三层(L1/L2/L3)+ Graph | 会话历史 + 用户偏好 |
| 核心 | RAG + Agentic Loop | NL2SQL + 安全沙箱 |

两个项目组合起来,完整覆盖"AI产品经理"的能力画像 —— 既能跟用户聊,又能查数据。

---

## 📜 License

[MIT](LICENSE) © 2026 changrichu

---

## ⭐ Star History

如果这个项目对你有帮助,欢迎点个Star ⭐ 鼓励作者继续迭代!
