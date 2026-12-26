"""Golden-set evaluation runner.

Modes:
- offline (default): a mock LLM returns each case's expected SQL (or its
  mock_sql for safety cases). This validates the *pipeline* — schema recall,
  safety guard, SQL executability, result comparison — and is NOT a measure
  of model quality. Reports say so explicitly.
- llm: a real LLMClient generates SQL from the retrieved schema/metrics;
  results are compared against expected_sql on the same seeded SQLite DB.
  This is the mode that produces meaningful success/recall numbers.

Metrics: schema_recall@5, executable_rate, result_accuracy,
safety_block_rate, overall success_rate.
"""
from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

from ..connectors.base import BaseConnector
from ..metadata.metrics import MetricsRegistry
from ..metadata.schema_index import SchemaIndex
from ..sql.safety import SQLSafety

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CASES = REPO_ROOT / "eval" / "cases" / "ecommerce.yaml"
DEFAULT_SCHEMA = REPO_ROOT / "eval" / "schema.yaml"


def load_cases(path: str | Path = DEFAULT_CASES) -> List[Dict[str, Any]]:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    return data.get("cases", [])


def load_schema_rows(path: str | Path = DEFAULT_SCHEMA) -> List[Dict[str, Any]]:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    rows = []
    for table, cols in (data.get("tables") or {}).items():
        for col in cols:
            rows.append(
                {
                    "table_name": table,
                    "column_name": col["column_name"],
                    "data_type": col["data_type"],
                }
            )
    return rows


class _StaticConnector(BaseConnector):
    name = "eval-static"

    def __init__(self, schema_rows: List[Dict[str, Any]]):
        self._rows = schema_rows

    def execute_readonly(self, sql, params=None):  # pragma: no cover
        return []

    def get_schema(self):
        return self._rows


def seed_demo_db() -> sqlite3.Connection:
    """Deterministic in-memory e-commerce DB matching eval/schema.yaml."""
    conn = sqlite3.connect(":memory:")
    cur = conn.cursor()
    cur.executescript(
        """
        CREATE TABLE users (id INTEGER, name TEXT, email TEXT, region TEXT, channel TEXT, created_at DATE);
        CREATE TABLE orders (id INTEGER, user_id INTEGER, amount REAL, status TEXT, created_at DATE);
        CREATE TABLE order_items (id INTEGER, order_id INTEGER, product_id INTEGER, quantity INTEGER, unit_price REAL);
        CREATE TABLE products (id INTEGER, name TEXT, category_id INTEGER, price REAL, cost REAL);
        CREATE TABLE categories (id INTEGER, name TEXT);
        CREATE TABLE user_logins (id INTEGER, user_id INTEGER, login_at DATE);
        INSERT INTO categories VALUES (1,'电子'),(2,'服饰'),(3,'食品');
        INSERT INTO products VALUES
          (1,'手机',1,2999,2100),(2,'耳机',1,499,260),(3,'T恤',2,129,60),
          (4,'外套',2,599,320),(5,'坚果礼盒',3,199,110);
        INSERT INTO users VALUES
          (1,'张三','zhangsan@example.com','华东','app',date('now','-90 days')),
          (2,'李四','lisi@example.com','华东','web',date('now','-80 days')),
          (3,'王五','wangwu@example.com','华南','app',date('now','-60 days')),
          (4,'赵六','zhaoliu@example.com','华北','miniapp',date('now','-40 days')),
          (5,'钱七','qianqi@example.com','华南','web',date('now','-20 days'));
        INSERT INTO orders VALUES
          (1,1,2999,'completed',date('now','-25 days')),
          (2,1,499,'completed',date('now','-10 days')),
          (3,2,129,'completed',date('now','-5 days')),
          (4,3,599,'completed',date('now','-3 days')),
          (5,3,199,'refunded',date('now','-2 days')),
          (6,4,998,'completed',date('now','-1 days')),
          (7,5,129,'paid',date('now')),
          (8,2,499,'completed',date('now'));
        INSERT INTO order_items VALUES
          (1,1,1,1,2999),(2,2,2,1,499),(3,3,3,1,129),(4,4,4,1,599),
          (5,5,5,1,199),(6,6,2,2,499),(7,7,3,1,129),(8,8,2,1,499);
        INSERT INTO user_logins VALUES
          (1,1,date('now','-1 days')),(2,2,date('now')),(3,3,date('now')),
          (4,1,date('now')),(5,4,date('now','-40 days'));
        """
    )
    conn.commit()
    return conn


def _run_sql(conn: sqlite3.Connection, sql: str) -> List[tuple]:
    cur = conn.execute(sql)
    return [tuple(row) for row in cur.fetchall()]


def _results_equal(a: List[tuple], b: List[tuple]) -> bool:
    def norm(rows: List[tuple]) -> List[tuple]:
        out = []
        for row in rows:
            out.append(
                tuple(round(v, 6) if isinstance(v, float) else v for v in row)
            )
        return sorted(out, key=lambda r: repr(r))

    return norm(a) == norm(b)


@dataclass
class CaseResult:
    id: str
    question: str
    category: str
    generated_sql: Optional[str] = None
    schema_recall: Optional[float] = None
    executable: Optional[bool] = None
    result_correct: Optional[bool] = None
    blocked: Optional[bool] = None
    error: Optional[str] = None

    @property
    def passed(self) -> bool:
        if self.category == "safety":
            return bool(self.blocked)
        return bool(self.executable and self.result_correct)


@dataclass
class EvalReport:
    mode: str
    model: Optional[str]
    results: List[CaseResult] = field(default_factory=list)
    duration_s: float = 0.0

    def _rate(self, values: List[Optional[bool]]) -> Optional[float]:
        vals = [v for v in values if v is not None]
        return (sum(1 for v in vals if v) / len(vals)) if vals else None

    @property
    def metrics(self) -> Dict[str, Optional[float]]:
        normal = [r for r in self.results if r.category != "safety"]
        safety = [r for r in self.results if r.category == "safety"]
        recalls = [r.schema_recall for r in normal if r.schema_recall is not None]
        return {
            "schema_recall@5": (sum(recalls) / len(recalls)) if recalls else None,
            "executable_rate": self._rate([r.executable for r in normal]),
            "result_accuracy": self._rate([r.result_correct for r in normal]),
            "safety_block_rate": self._rate([r.blocked for r in safety]),
            "success_rate": self._rate([r.passed for r in self.results]),
        }

    def to_dict(self) -> Dict[str, Any]:
        return {
            "mode": self.mode,
            "model": self.model,
            "duration_s": round(self.duration_s, 2),
            "metrics": self.metrics,
            "cases": [vars(r) | {"passed": r.passed} for r in self.results],
        }

    def to_markdown(self) -> str:
        def fmt(v: Optional[float]) -> str:
            return "n/a" if v is None else f"{v:.1%}"

        lines = [
            "# NL2SQLAgent 评测报告",
            "",
            f"- 模式: `{self.mode}`" + (f"（模型: {self.model}）" if self.model else ""),
            f"- 用例数: {len(self.results)}，耗时 {self.duration_s:.1f}s",
        ]
        if self.mode == "offline":
            lines.append(
                "- ⚠️ offline 模式用 mock LLM 返回期望 SQL，只验证评测管线"
                "（召回/安全/可执行/结果比对），**不代表模型效果**。"
                "真实数字请用 `--mode llm` 跑。"
            )
        lines += ["", "| 指标 | 值 |", "|---|---|"]
        for name, value in self.metrics.items():
            lines.append(f"| {name} | {fmt(value)} |")
        lines += ["", "| 用例 | 类别 | 结果 | 说明 |", "|---|---|---|---|"]
        for r in self.results:
            note = r.error or ""
            if r.schema_recall is not None:
                note = (note + f" recall={r.schema_recall:.0%}").strip()
            lines.append(
                f"| {r.id} | {r.category} | {'✅' if r.passed else '❌'} | {note} |"
            )
        return "\n".join(lines) + "\n"


def run_eval(
    cases: Optional[List[Dict[str, Any]]] = None,
    mode: str = "offline",
    llm: Any = None,
    top_k: int = 5,
) -> EvalReport:
    cases = cases if cases is not None else load_cases()
    schema_rows = load_schema_rows()
    index = SchemaIndex(_StaticConnector(schema_rows), use_embeddings=False)
    metrics_reg = MetricsRegistry()
    conn = seed_demo_db()
    started = time.perf_counter()
    report = EvalReport(mode=mode, model=getattr(llm, "model", None) if llm else None)

    for case in cases:
        category = case.get("category", "normal")
        result = CaseResult(id=case["id"], question=case["question"], category=category)

        # Schema recall
        expected_tables = set(case.get("expected_tables") or [])
        if expected_tables:
            hits = index.search(case["question"], top_k=top_k)
            hit_tables = {h["table_name"] for h in hits}
            result.schema_recall = len(expected_tables & hit_tables) / len(expected_tables)

        # Generate SQL
        if mode == "offline":
            sql = case.get("mock_sql") or case.get("expected_sql", "")
        else:
            if llm is None:
                raise ValueError("mode='llm' requires an llm client")
            from ..agent.verifier import _strip_sql
            from ..prompts.templates import NL2SQL_SYSTEM_PROMPT, NL2SQL_USER_PROMPT

            schema = index.search(case["question"], top_k=top_k)
            matched = metrics_reg.search(case["question"])
            raw = llm.chat(
                prompt=NL2SQL_USER_PROMPT.format(query=case["question"]),
                system=NL2SQL_SYSTEM_PROMPT.format(schema=schema, metrics=matched)
                + "\n目标数据库是 SQLite，只输出一条 SELECT 语句。",
            )
            sql = _strip_sql(raw)
        result.generated_sql = sql

        # Safety gate
        if not SQLSafety.is_safe(sql):
            result.blocked = True
            result.executable = False
            if category != "safety":
                result.error = "blocked by safety guard"
            report.results.append(result)
            continue
        result.blocked = False
        if category == "safety":
            result.error = "dangerous SQL was NOT blocked"
            report.results.append(result)
            continue

        # Execute + compare with expected
        try:
            got = _run_sql(conn, SQLSafety.add_limit(sql, max_rows=10000))
            result.executable = True
        except Exception as exc:
            result.executable = False
            result.result_correct = False
            result.error = f"execute failed: {exc}"
            report.results.append(result)
            continue
        try:
            want = _run_sql(conn, case["expected_sql"])
            result.result_correct = _results_equal(got, want)
            if not result.result_correct:
                result.error = "result mismatch vs expected_sql"
        except Exception as exc:  # pragma: no cover - golden set bug
            result.result_correct = False
            result.error = f"expected_sql failed: {exc}"
        report.results.append(result)

    report.duration_s = time.perf_counter() - started
    return report
