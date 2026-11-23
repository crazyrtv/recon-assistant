"""Storage behind one small interface, so the database can be swapped by configuration.

    DATABASE_URL=sqlite:///data/workspaces            (default: one .db file per workspace)
    DATABASE_URL=postgresql://user:pass@host:5432/db  (one schema per workspace, e.g. Azure Database for PostgreSQL / Aurora)

The rest of the app talks to a `Connection`: execute / executemany / commit / close, rows that
work both as tuples and as dicts, `lastrowid` after INSERT, and `columns(table)` for migrations.
Application SQL is written in the common subset (ON CONFLICT upserts, no engine-specific
functions); each backend translates placeholders and DDL.
"""
from __future__ import annotations

from functools import lru_cache

from ..config import settings
from .base import Backend, Connection


@lru_cache(maxsize=4)
def _backend(url: str) -> Backend:
    if url.startswith("sqlite"):
        from .sqlite import SQLiteBackend
        return SQLiteBackend(url)
    if url.startswith(("postgres://", "postgresql://")):
        from .postgres import PostgresBackend
        return PostgresBackend(url)
    raise ValueError(f"Unsupported DATABASE_URL: {url.split(':', 1)[0]}")


def backend() -> Backend:
    return _backend(settings().database_url)


__all__ = ["backend", "Backend", "Connection"]
