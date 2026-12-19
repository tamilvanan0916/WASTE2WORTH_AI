"""MySQL database connectivity, query helpers, and automatic initialization."""

from __future__ import annotations

import os
from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterator

import mysql.connector
from dotenv import load_dotenv
from mysql.connector import Error as MySQLError
from mysql.connector import pooling

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = PROJECT_ROOT / ".env"
if ENV_PATH.exists():
    load_dotenv(ENV_PATH)
else:
    load_dotenv()

_POOL: pooling.MySQLConnectionPool | None = None


def get_db_config(include_database: bool = True) -> dict[str, Any]:
    """Build MySQL configuration dictionary from environment variables."""
    cfg: dict[str, Any] = {
        "host": os.getenv("DB_HOST", "127.0.0.1"),
        "port": int(os.getenv("DB_PORT", "3306")),
        "user": os.getenv("DB_USER", "root"),
        "password": os.getenv("DB_PASSWORD", ""),
        "charset": "utf8mb4",
        "use_unicode": True,
        "autocommit": False,
    }
    if include_database:
        cfg["database"] = os.getenv("DB_NAME", "waste2worth_db")
    return cfg


def reset_pool() -> None:
    """Reset the connection pool (useful after DB initialization or in tests)."""
    global _POOL
    _POOL = None


def _get_pool() -> pooling.MySQLConnectionPool:
    global _POOL
    if _POOL is None:
        cfg = get_db_config(include_database=True)
        _POOL = pooling.MySQLConnectionPool(
            pool_name="waste2worth_pool",
            pool_size=int(os.getenv("DB_POOL_SIZE", "8")),
            pool_reset_session=True,
            **cfg,
        )
    return _POOL


@contextmanager
def get_db_connection(include_database: bool = True) -> Iterator[Any]:
    """Yield a MySQL connection and safely close it afterward."""
    if not include_database:
        conn = mysql.connector.connect(**get_db_config(include_database=False))
        try:
            yield conn
        finally:
            conn.close()
        return

    try:
        conn = _get_pool().get_connection()
    except pooling.PoolError:
        conn = mysql.connector.connect(**get_db_config(include_database=True))
    try:
        yield conn
    finally:
        conn.close()


def serialize_value(val: Any) -> Any:
    """Convert MySQL driver types (Decimal, datetime) into JSON-safe values."""
    if isinstance(val, Decimal):
        return float(val)
    if isinstance(val, (datetime, date)):
        return val.isoformat()
    if isinstance(val, bytes):
        return val.decode("utf-8", errors="replace")
    return val


def serialize_row(row: dict[str, Any] | None) -> dict[str, Any] | None:
    """Convert a dictionary row into a JSON-serializable dict."""
    if row is None:
        return None
    return {k: serialize_value(v) for k, v in row.items()}


def serialize_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Convert a list of dictionary rows into JSON-serializable dicts."""
    return [serialize_row(r) for r in rows if r is not None]


def fetch_all(sql: str, params: tuple[Any, ...] | list[Any] | None = None) -> list[dict[str, Any]]:
    """Execute a parameterized SELECT query and return all rows as dicts."""
    with get_db_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute(sql, params or ())
            rows = cursor.fetchall()
            return serialize_rows(rows)
        finally:
            cursor.close()


def fetch_one(sql: str, params: tuple[Any, ...] | list[Any] | None = None) -> dict[str, Any] | None:
    """Execute a parameterized SELECT query and return a single row dict or None."""
    with get_db_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute(sql, params or ())
            row = cursor.fetchone()
            return serialize_row(row)
        finally:
            cursor.close()


def execute_write(
    sql: str,
    params: tuple[Any, ...] | list[Any] | None = None,
    return_lastrowid: bool = True,
) -> int:
    """Execute a parameterized INSERT/UPDATE/DELETE statement safely."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        try:
            cursor.execute(sql, params or ())
            conn.commit()
            return int(cursor.lastrowid if return_lastrowid and cursor.lastrowid else cursor.rowcount)
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()


def _split_sql_statements(sql_text: str) -> list[str]:
    """Split an SQL script into executable statements, stripping line comments."""
    cleaned_lines: list[str] = []
    for line in sql_text.splitlines():
        stripped = line.strip()
        if stripped.startswith("--") or not stripped:
            continue
        cleaned_lines.append(line)
    full_sql = "\n".join(cleaned_lines)

    statements: list[str] = []
    current: list[str] = []
    in_single = False
    in_double = False
    escape = False

    for ch in full_sql:
        if escape:
            current.append(ch)
            escape = False
            continue
        if ch == "\\":
            current.append(ch)
            escape = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double

        if ch == ";" and not in_single and not in_double:
            stmt = "".join(current).strip()
            if stmt:
                statements.append(stmt)
            current = []
        else:
            current.append(ch)

    tail = "".join(current).strip()
    if tail:
        statements.append(tail)
    return statements


def run_sql_file(sql_path: Path, include_database: bool = False) -> None:
    """Execute all statements in a SQL file sequentially."""
    if not sql_path.exists():
        raise FileNotFoundError(f"SQL file not found: {sql_path}")
    sql_text = sql_path.read_text(encoding="utf-8")
    statements = _split_sql_statements(sql_text)
    with get_db_connection(include_database=include_database) as conn:
        cursor = conn.cursor()
        try:
            for stmt in statements:
                cursor.execute(stmt)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()


def initialize_database(force_reset: bool = False, seed_data: bool = True) -> dict[str, Any]:
    """Create schema if missing (or when forced) and optionally load demonstration seed data."""
    db_name = os.getenv("DB_NAME", "waste2worth_db")
    schema_file = PROJECT_ROOT / "database" / "schema.sql"
    seed_file = PROJECT_ROOT / "database" / "seed_data.sql"

    with get_db_connection(include_database=False) as conn:
        cursor = conn.cursor()
        try:
            cursor.execute(
                f"CREATE DATABASE IF NOT EXISTS `{db_name}` "
                "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
            cursor.execute(f"USE `{db_name}`")
            cursor.execute("SHOW TABLES LIKE 'users'")
            users_exists = cursor.fetchone() is not None
        finally:
            cursor.close()

    reset_pool()
    created_schema = False
    seeded = False

    if force_reset or not users_exists:
        run_sql_file(schema_file, include_database=False)
        reset_pool()
        created_schema = True

    if seed_data and seed_file.exists():
        count_row = fetch_one("SELECT COUNT(*) AS cnt FROM users")
        if force_reset or not count_row or int(count_row["cnt"]) == 0:
            run_sql_file(seed_file, include_database=True)
            seeded = True

    return {
        "database": db_name,
        "schema_applied": created_schema,
        "seed_applied": seeded,
    }


def check_database_health() -> dict[str, Any]:
    """Return live MySQL connection status and server version."""
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            try:
                cursor.execute("SELECT VERSION(), DATABASE()")
                row = cursor.fetchone()
                return {
                    "connected": True,
                    "server_version": row[0] if row else "unknown",
                    "database": row[1] if row else os.getenv("DB_NAME", "waste2worth_db"),
                }
            finally:
                cursor.close()
    except MySQLError as exc:
        return {
            "connected": False,
            "error": str(exc),
            "database": os.getenv("DB_NAME", "waste2worth_db"),
        }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="WASTE2WORTH AI Database Utility")
    parser.add_argument("--init", action="store_true", help="Initialize schema and seed data if empty")
    parser.add_argument("--reset", action="store_true", help="Force-drop and recreate schema + seed data")
    args = parser.parse_args()

    if args.init or args.reset:
        result = initialize_database(force_reset=args.reset, seed_data=True)
        print("Database initialization result:", result)
    else:
        print("Database health:", check_database_health())
