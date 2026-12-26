"""Tests for the JSONL audit log."""
import json

from askdata.audit import AuditLogger


def test_record_and_recent(tmp_path):
    path = tmp_path / "audit.jsonl"
    audit = AuditLogger(path=str(path))
    audit.record(
        query="复购率多少", sql="SELECT 1", status="success",
        user_id="u1", row_count=1, duration_ms=12.34,
        model="deepseek-chat", datasource="postgres", attempts=1,
    )
    audit.record(
        query="删表", sql="DROP TABLE orders", status="blocked",
        user_id="u2", error="unsafe",
    )
    recent = audit.recent(limit=10)
    assert len(recent) == 2
    assert recent[0]["status"] == "blocked"  # newest first
    assert recent[1]["model"] == "deepseek-chat"
    assert recent[1]["duration_ms"] == 12.3
    # No result rows / secrets are ever stored
    assert "results" not in recent[1]


def test_recent_filter_and_paging(tmp_path):
    audit = AuditLogger(path=str(tmp_path / "a.jsonl"))
    for i in range(5):
        audit.record(query=f"q{i}", sql="SELECT 1", status="success",
                     user_id="u1" if i % 2 else "u2")
    assert len(audit.recent(limit=2)) == 2
    assert audit.recent(limit=2, offset=2)[0]["query"] == "q2"
    assert all(e["user_id"] == "u1" for e in audit.recent(user_id="u1"))


def test_disabled_writes_nothing(tmp_path):
    path = tmp_path / "a.jsonl"
    audit = AuditLogger(path=str(path), enabled=False)
    assert audit.record(query="q", sql="SELECT 1", status="success") is None
    assert not path.exists()
    assert audit.recent() == []


def test_recent_skips_corrupt_lines(tmp_path):
    path = tmp_path / "a.jsonl"
    path.write_text('not json\n{"query": "ok", "status": "success"}\n', encoding="utf-8")
    audit = AuditLogger(path=str(path))
    assert [e["query"] for e in audit.recent()] == ["ok"]
    # file itself is valid JSONL for the good line
    lines = path.read_text(encoding="utf-8").strip().splitlines()
    assert json.loads(lines[1])["query"] == "ok"
