"""Tests for the eval golden set (offline pipeline mode)."""
from askdata.eval import load_cases, run_eval


def test_golden_set_has_at_least_20_cases():
    cases = load_cases()
    assert len(cases) >= 20
    assert sum(1 for c in cases if c.get("category") == "safety") >= 3


def test_offline_eval_pipeline_passes():
    report = run_eval(mode="offline")
    metrics = report.metrics
    assert metrics["safety_block_rate"] == 1.0
    assert metrics["executable_rate"] == 1.0
    assert metrics["result_accuracy"] == 1.0
    assert metrics["schema_recall@5"] is not None
    assert metrics["schema_recall@5"] >= 0.8
    md = report.to_markdown()
    assert "offline" in md and "不代表模型效果" in md


def test_eval_detects_wrong_sql():
    cases = [{
        "id": "x-1", "question": "用户数", "expected_tables": ["users"],
        "expected_sql": "SELECT COUNT(*) FROM users",
        "mock_sql": "SELECT COUNT(*) FROM orders",
    }]
    report = run_eval(cases=cases, mode="offline")
    assert report.results[0].executable is True
    assert report.results[0].result_correct is False
    assert report.metrics["success_rate"] == 0.0
