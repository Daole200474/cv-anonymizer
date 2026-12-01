"""Small SQLite/PostgreSQL connection layer for the recruiter UI.

SQLite remains the zero-setup local default. Setting ``DATABASE_URL`` enables
PostgreSQL while keeping the app's existing DB-API query style during the
incremental migration.
"""

from __future__ import annotations

import re
import sqlite3
import os
from pathlib import Path
from typing import Any


class HybridRow:
    """A row that supports both SQLite-style numeric and named indexing."""

    def __init__(self, names: tuple[str, ...], values: tuple[Any, ...]) -> None:
        self._names = names
        self._values = values
        self._by_name = dict(zip(names, values))

    def __getitem__(self, key: str | int) -> Any:
        return self._by_name[key] if isinstance(key, str) else self._values[key]

    def keys(self) -> tuple[str, ...]:
        return self._names

    def __iter__(self):
        return iter(self._values)

    def __len__(self) -> int:
        return len(self._values)


def _hybrid_row_factory(cursor):
    if cursor.description is None:
        return lambda values: values
    names = tuple(column.name for column in cursor.description)
    return lambda values: HybridRow(names, values)


def _postgres_sql(query: str) -> str:
    """Translate the few SQLite-specific constructs used by this application."""
    if query.strip().casefold() == "begin immediate":
        return "BEGIN"
    pragma = re.fullmatch(r"\s*pragma\s+table_info\((\w+)\)\s*", query, re.IGNORECASE)
    if pragma:
        table = pragma.group(1).lower()
        return (
            "select ordinal_position - 1 as cid, column_name as name "
            "from information_schema.columns "
            "where table_schema = current_schema() and table_name = '"
            + table
            + "' order by ordinal_position"
        )

    ignore_insert = re.match(r"\s*insert\s+or\s+ignore\s+into\s+", query, re.IGNORECASE)
    if ignore_insert:
        query = re.sub(r"\binsert\s+or\s+ignore\s+into\b", "insert into", query, count=1, flags=re.IGNORECASE)
        if not re.search(r"\bon\s+conflict\b", query, re.IGNORECASE):
            query = query.rstrip().rstrip(";") + " ON CONFLICT DO NOTHING"

    query = re.sub(
        r"\b(alter\s+table\s+\w+\s+add\s+column)(\s+)(?!if\s+not\s+exists\b)",
        r"\1 IF NOT EXISTS\2",
        query,
        flags=re.IGNORECASE,
    )
    query = re.sub(
        r"\b(alter\s+table\s+\w+\s+drop\s+column)(\s+)(?!if\s+exists\b)",
        r"\1 IF EXISTS\2",
        query,
        flags=re.IGNORECASE,
    )

    # SQL in this project uses question marks only as positional placeholders.
    # Psycopg also treats percent signs as interpolation markers, so preserve
    # literal SQL percentages (for example LIKE 's3://%') before restoring
    # the positional placeholders that this adapter owns.
    parameter_marker = "__CV_ANONYMIZER_POSITIONAL_PARAMETER__"
    query = query.replace("?", parameter_marker)
    query = query.replace("%", "%%")
    return query.replace(parameter_marker, "%s")


class PostgresConnection:
    """Expose the subset of sqlite3.Connection used by app.py and the worker."""

    def __init__(self, url: str | None = None, **connection_options: str) -> None:
        try:
            import psycopg
        except ImportError as exc:  # pragma: no cover - depends on deployment extras
            raise RuntimeError("PostgreSQL requires the psycopg[binary] package") from exc
        if url:
            self._conn = psycopg.connect(url, row_factory=_hybrid_row_factory)
        else:
            self._conn = psycopg.connect(**connection_options, row_factory=_hybrid_row_factory)

    @property
    def row_factory(self):
        return None

    @row_factory.setter
    def row_factory(self, _factory) -> None:
        # psycopg uses _hybrid_row_factory at connection creation.
        return None

    def execute(self, query: str, parameters=()):
        return self._conn.execute(_postgres_sql(query), parameters)

    def lock_job(self, job_id: str) -> None:
        """Serialize submissions for one job while checking its quota."""
        self._conn.execute("SELECT id FROM jobs WHERE id = %s FOR UPDATE", (job_id,))

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def close(self) -> None:
        self._conn.close()


def connect(database_url: str | None = None, sqlite_path: str | Path | None = None):
    """Connect to PostgreSQL when configured, otherwise to the local SQLite DB."""
    if database_url:
        if not database_url.startswith(("postgres://", "postgresql://")):
            raise ValueError("DATABASE_URL must use postgres:// or postgresql://")
        return PostgresConnection(database_url)
    if os.environ.get("PGHOST"):
        return PostgresConnection(
            host=os.environ["PGHOST"],
            port=os.environ.get("PGPORT", "5432"),
            dbname=os.environ.get("PGDATABASE", "cv_anonymizer"),
            user=os.environ.get("PGUSER", "cv_anonymizer"),
            password=os.environ.get("PGPASSWORD", ""),
        )
    if sqlite_path is None:
        raise ValueError("sqlite_path is required when DATABASE_URL is not set")
    path = Path(sqlite_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=30000")
    return conn
