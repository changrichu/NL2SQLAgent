"""Query audit log / trace — structured JSONL, one record per query.

Records: timestamp, user_id, question, generated SQL, status
(success/error/blocked), row_count, duration_ms, model, datasource,
attempts, and a truncated error message. Result rows and credentials are
never written.
"""
from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


class AuditLogger:
    def __init__(self, path: str = "logs/audit.jsonl", enabled: bool = True):
        self.path = Path(path)
        self.enabled = enabled
        self._lock = threading.Lock()

    @classmethod
    def from_settings(cls) -> "AuditLogger":
        from .config import settings

        return cls(path=settings.audit_log_path, enabled=settings.audit_enabled)

    def record(
        self,
        *,
        query: str,
        sql: Optional[str],
        status: str,
        user_id: str = "anonymous",
        row_count: Optional[int] = None,
        duration_ms: Optional[float] = None,
        model: Optional[str] = None,
        datasource: Optional[str] = None,
        attempts: Optional[int] = None,
        error: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        if not self.enabled:
            return None
        entry: Dict[str, Any] = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "user_id": user_id,
            "query": query,
            "sql": sql,
            "status": status,
            "row_count": row_count,
            "duration_ms": round(duration_ms, 1) if duration_ms is not None else None,
            "model": model,
            "datasource": datasource,
            "attempts": attempts,
            "error": (error[:500] if error else None),
        }
        try:
            with self._lock:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with open(self.path, "a", encoding="utf-8") as f:
                    f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError:
            # Auditing must never break the query path.
            return None
        return entry

    def recent(
        self, limit: int = 20, offset: int = 0, user_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        if not self.path.exists():
            return []
        entries: List[Dict[str, Any]] = []
        with open(self.path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    entry = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if user_id and entry.get("user_id") != user_id:
                    continue
                entries.append(entry)
        entries.reverse()  # newest first
        return entries[offset : offset + limit]
