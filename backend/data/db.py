"""Database access. SQLAlchemy keeps the Postgres seam: change DATABASE_URL, not code."""

import re
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

from sqlalchemy import Connection, Engine, create_engine, event, text

from backend.config import get_settings

SCHEMA = Path(__file__).with_name("schema.sql")


def load_vec(dbapi_conn) -> None:
    """sqlite-vec keeps the document vectors in the same SQLite file (pgvector on Postgres)."""
    import sqlite_vec
    dbapi_conn.enable_load_extension(True)
    sqlite_vec.load(dbapi_conn)
    dbapi_conn.enable_load_extension(False)


@lru_cache
def get_engine(url: str | None = None) -> Engine:
    url = url or get_settings().database_url
    engine = create_engine(url)
    if url.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def _pragmas(dbapi_conn, _):
            dbapi_conn.execute("PRAGMA journal_mode=WAL")
            dbapi_conn.execute("PRAGMA foreign_keys=ON")
            load_vec(dbapi_conn)
    return engine


@contextmanager
def connect(url: str | None = None) -> Iterator[Connection]:
    with get_engine(url).begin() as conn:
        yield conn


def create_schema(conn: Connection) -> None:
    sql = re.sub(r"--[^\n]*", "", SCHEMA.read_text())  # comments may contain ';'
    for stmt in sql.split(";"):
        if stmt.strip():
            conn.execute(text(stmt))


def query(conn: Connection, sql: str, **params) -> list[dict]:
    return [dict(r._mapping) for r in conn.execute(text(sql), params)]
