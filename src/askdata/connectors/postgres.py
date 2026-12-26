"""PostgreSQL connector — read-only transaction + statement timeout + safety guard."""
from contextlib import contextmanager
from typing import Any, Dict, List, Optional

import psycopg2
import psycopg2.extras

from ..config import settings
from ..sql.safety import SQLSafety
from .base import BaseConnector


class PostgresConnector(BaseConnector):
    name = "postgres"

    def __init__(
        self,
        host: Optional[str] = None,
        port: Optional[int] = None,
        db: Optional[str] = None,
        user: Optional[str] = None,
        password: Optional[str] = None,
        timeout_seconds: Optional[int] = None,
    ):
        self.timeout_seconds = (
            timeout_seconds if timeout_seconds is not None else settings.sandbox_timeout
        )
        self.conn_params = {
            "host": host or settings.postgres_host,
            "port": port or settings.postgres_port,
            "dbname": db or settings.postgres_db,
            "user": user or settings.postgres_user,
            "password": password or settings.postgres_password,
            "connect_timeout": max(1, min(10, self.timeout_seconds)),
            # Server-side guardrails, applied to every session:
            # read-only transactions + statement timeout (SANDBOX_TIMEOUT).
            "options": (
                f"-c default_transaction_read_only=on "
                f"-c statement_timeout={int(self.timeout_seconds) * 1000}"
            ),
        }

    @contextmanager
    def _connect(self):
        conn = psycopg2.connect(**self.conn_params)
        try:
            conn.set_session(readonly=True, autocommit=False)
            yield conn
        finally:
            try:
                conn.rollback()
            except Exception:
                pass
            conn.close()

    def execute_readonly(
        self,
        sql: str,
        params: Optional[List[Any]] = None,
        _allow_system_schema: bool = False,
    ) -> List[Dict[str, Any]]:
        # Guard runs before touching the database. Only the connector's own
        # schema introspection may read information_schema.
        if not SQLSafety.is_safe(sql, allow_system_schema=_allow_system_schema):
            raise ValueError("❌ Refusing to execute unsafe SQL.")

        sql = SQLSafety.add_limit(sql, max_rows=settings.sql_max_rows)

        with self._connect() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(
                    "SET LOCAL statement_timeout = %s",
                    (int(self.timeout_seconds) * 1000,),
                )
                cur.execute(sql, params or [])
                if cur.description is None:
                    return []
                return [dict(row) for row in cur.fetchall()]

    def get_schema(self) -> List[Dict[str, Any]]:
        sql = """
        SELECT table_name, column_name, data_type, is_nullable
        FROM information_schema.columns
        WHERE table_schema = 'public'
        ORDER BY table_name, ordinal_position
        """
        return self.execute_readonly(sql, _allow_system_schema=True)
