"""Query history — in-memory ring buffer for the current session."""
from collections import deque
from datetime import datetime, timezone
from typing import Any, Deque, Dict, List, Optional


class QueryHistory:
    """Keeps the last N query/result pairs in memory.

    Production deployments should persist to Redis or a SQL table.
    """

    def __init__(self, max_size: int = 100):
        self._buffer: Deque[Dict[str, Any]] = deque(maxlen=max_size)

    def add(self, query: str, result: Dict[str, Any], user_id: str = "anonymous") -> None:
        self._buffer.append(
            {
                "ts": datetime.now(timezone.utc).isoformat(),
                "user_id": user_id,
                "query": query,
                "sql": result.get("sql"),
                "row_count": result.get("row_count"),
                "error": result.get("error"),
            }
        )

    def recent(
        self, n: int = 10, offset: int = 0, user_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        items = list(self._buffer)
        if user_id:
            items = [i for i in items if i.get("user_id") == user_id]
        items.reverse()  # newest first when paging; plain recent() keeps order below
        if offset == 0 and user_id is None:
            return list(self._buffer)[-n:]
        return items[offset : offset + n]

    def clear(self) -> None:
        self._buffer.clear()
