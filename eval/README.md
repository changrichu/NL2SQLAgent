# NL2SQL 评测黄金集

24 条用例（20 条正常查询 + 4 条安全拦截），基于电商 demo schema
（`schema.yaml`，与 `askdata_skills/ecommerce` 的表结构假设一致）。

```bash
make eval                                   # offline: mock LLM,验证管线
python scripts/run_eval.py --mode llm       # 真实模型评测(需 .env 里有 LLM key)
python scripts/run_eval.py --mode offline --out report.md --json report.json
```

指标：`schema_recall@5`、`executable_rate`、`result_accuracy`、
`safety_block_rate`、`success_rate`。

注意：offline 模式的 mock LLM 直接返回期望 SQL，结果只证明
召回/安全/执行/比对管线通畅，**不代表模型效果**；
README 中的效果数字应以 `--mode llm` 的真实运行结果为准。
新增用例往 `cases/ecommerce.yaml` 里加即可（期望 SQL 用 SQLite 方言）。
