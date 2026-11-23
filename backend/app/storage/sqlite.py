"""SQLite: one file per workspace, WAL mode, generous busy timeout. Ideal for a pilot / one team."""
from __future__ import annotations

import sqlite3
from pathlib import Path

from .base import Backend


class _Conn(sqlite3.Connection):
    workspace: str = ""
    dialect = "sqlite"

    def columns(self, table: str) -> set[str]:
        return {r[1] for r in self.execute(f"PRAGMA table_info({table})")}


class SQLiteBackend(Backend):
    dialect = "sqlite"

    def __init__(self, url: str):
        path = url.split("sqlite:///", 1)[1] if "sqlite:///" in url else url.split("sqlite://", 1)[1]
        self.root = Path(path).expanduser()

    def path(self, workspace: str) -> Path:
        return self.root / f"{self.check(workspace)}.db"

    def exists(self, workspace: str) -> bool:
        return self.path(workspace).exists()

    def list(self) -> list[str]:
        self.root.mkdir(parents=True, exist_ok=True)
        return sorted(p.stem for p in self.root.glob("*.db"))

    def connect(self, workspace: str, create: bool = False):
        p = self.path(workspace)
        if not p.exists() and not create:
            raise FileNotFoundError(workspace)
        p.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(p, check_same_thread=False, timeout=30, factory=_Conn)
        conn.row_factory = sqlite3.Row
        conn.workspace = workspace
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=30000")  # other users / the scheduler may be writing
        return conn

    def describe(self) -> str:
        return f"sqlite ({self.root})"
