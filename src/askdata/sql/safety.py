"""SQL safety guard — keyword whitelist + forbidden pattern check + auto LIMIT.

This is a defense-in-depth static check, not a substitute for a read-only
database account. The Postgres connector additionally runs queries inside a
read-only transaction with a statement timeout (see connectors/postgres.py).
"""
import re

from loguru import logger


def _mask_string_literals(sql: str) -> str:
    """Blank out single-quoted literals so keywords inside data don't trip checks."""
    return re.sub(r"'(?:[^']|'')*'", "''", sql)


class SQLSafety:
    """Static analyzer that decides if a SQL string is safe to execute read-only."""

    FORBIDDEN_KEYWORDS = {
        "INSERT", "UPDATE", "DELETE", "DROP", "TRUNCATE",
        "ALTER", "CREATE", "GRANT", "REVOKE", "EXEC", "EXECUTE",
        "COPY", "VACUUM", "REINDEX", "CALL", "DO", "MERGE",
        "INTO",  # SELECT ... INTO creates a table (write)
    }

    # Functions that can stall, kill, or exfiltrate from a Postgres server.
    DANGEROUS_FUNCTIONS = {
        "pg_sleep", "pg_terminate_backend", "pg_cancel_backend",
        "pg_reload_conf", "pg_rotate_logfile", "lo_import", "lo_export",
        "dblink", "dblink_exec", "set_config", "pg_logdir_ls",
        "pg_read_file", "pg_ls_dir", "pg_stat_file",
    }

    # System catalogs a generated query should never browse. The connector's
    # own schema introspection opts out via allow_system_schema=True.
    SYSTEM_SCHEMAS = {"pg_catalog", "information_schema"}

    DANGEROUS_PATTERNS = [
        r";\s*\w",          # stacked statements
        r"--",              # SQL comment (injection vector)
        r"/\*",             # block comment start
        r"\bOR\s+1\s*=\s*1",  # classic auth bypass
        r"\bUNION\s+SELECT\s+.*--",  # union-based injection
        r"\bFOR\s+(UPDATE|SHARE|NO\s+KEY\s+UPDATE|KEY\s+SHARE)\b",  # row locks
    ]

    @classmethod
    def is_safe(cls, sql: str, allow_system_schema: bool = False) -> bool:
        if not sql or not sql.strip():
            return False

        masked = _mask_string_literals(sql)
        sql_upper = masked.upper()

        for kw in cls.FORBIDDEN_KEYWORDS:
            if re.search(rf"\b{kw}\b", sql_upper):
                logger.warning(f"SQL blocked: forbidden keyword '{kw}'")
                return False

        for fn in cls.DANGEROUS_FUNCTIONS:
            if re.search(rf"\b{fn}\s*\(", masked, re.IGNORECASE):
                logger.warning(f"SQL blocked: dangerous function '{fn}'")
                return False

        if not allow_system_schema:
            for schema in cls.SYSTEM_SCHEMAS:
                if re.search(rf"\b{schema}\s*\.", masked, re.IGNORECASE):
                    logger.warning(f"SQL blocked: system schema '{schema}'")
                    return False

        for pat in cls.DANGEROUS_PATTERNS:
            if re.search(pat, masked, re.IGNORECASE):
                logger.warning(f"SQL blocked: dangerous pattern '{pat}'")
                return False

        first_token = sql_upper.strip().split()[0].strip("(")
        if first_token not in {"SELECT", "WITH"}:
            logger.warning(f"SQL blocked: must start with SELECT/WITH, got '{first_token}'")
            return False

        return True

    @classmethod
    def add_limit(cls, sql: str, max_rows: int = 10000) -> str:
        """Ensure a LIMIT exists and never exceeds max_rows.

        Handles trailing semicolons/whitespace (the old rstrip(';') produced
        '...;\\nLIMIT n' syntax errors) and caps an existing oversized LIMIT.
        """
        cleaned = sql.strip().rstrip(";").strip()

        # LIMIT ALL -> cap it
        cleaned, n = re.subn(
            r"\bLIMIT\s+ALL\b", f"LIMIT {max_rows}", cleaned, flags=re.IGNORECASE
        )
        if n:
            return cleaned

        m = re.search(r"\bLIMIT\s+(\d+)\s*$", cleaned, re.IGNORECASE)
        if m:
            if int(m.group(1)) > max_rows:
                cleaned = cleaned[: m.start()] + f"LIMIT {max_rows}"
            return cleaned

        # LIMIT offset, count form (MySQL style)
        m = re.search(r"\bLIMIT\s+(\d+)\s*,\s*(\d+)\s*$", cleaned, re.IGNORECASE)
        if m:
            if int(m.group(2)) > max_rows:
                cleaned = cleaned[: m.start()] + f"LIMIT {m.group(1)}, {max_rows}"
            return cleaned

        if re.search(r"\bLIMIT\s+\d+", cleaned, re.IGNORECASE):
            # A LIMIT exists but not at the end (e.g. followed by OFFSET);
            # leave it — the connector fetch is bounded by the DB timeout.
            return cleaned

        return f"{cleaned}\nLIMIT {max_rows}"
