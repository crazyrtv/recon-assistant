"""PostgreSQL: one database, one schema per workspace (ws_<name>).

Translates the app's portable SQL: `?` placeholders -> `%s`, LIKE -> ILIKE (SQLite's LIKE is
case-insensitive), `INSERT` returns the new id for tables with an `id` column, and the DDL's
`id INTEGER PRIMARY KEY` -> `BIGSERIAL`, `REAL` -> `DOUBLE PRECISION`. Works with Azure Database
for PostgreSQL, Amazon Aurora/RDS or a local server.
"""
from __future__ import annotations

import re
from typing import Iterable, Sequence

from .base import Backend

ID_TABLES = {"import_batch", "source_row", "donation", "processor_txn", "bank_txn", "gl_entry", "answer_key", "run", "recon_case",
             "case_link", "review", "link_memory", "proposal", "audit", "schedule", "period_close"}
_INSERT = re.compile(r"^\s*INSERT\s+INTO\s+(\w+)", re.I)


def translate(sql: str) -> str:
    out = sql.replace("%", "%%").replace("?", "%s")
    return re.sub(r"\bLIKE\b", "ILIKE", out)


def translate_ddl(sql: str) -> str:
    lines = []
    for line in sql.splitlines():
        if line.strip().upper().startswith("PRAGMA"):
            continue
        line = re.sub(r"\bid INTEGER PRIMARY KEY\b", "id BIGSERIAL PRIMARY KEY", line)
        line = re.sub(r"\bREAL\b", "DOUBLE PRECISION", line)
        lines.append(line)
    return "\n".join(lines)


class Row(tuple):
    """Tuple that also supports row['column'] and dict(row) - same shape as sqlite3.Row."""
    _keys: tuple = ()

    def __new__(cls, keys, values):
        r = super().__new__(cls, values)
        r._keys = keys
        return r

    def __getitem__(self, k):
        if isinstance(k, str):
            return tuple.__getitem__(self, self._keys.index(k))
        return tuple.__getitem__(self, k)

    def keys(self):
        return list(self._keys)


def _row_factory(cursor):
    keys = tuple(d.name for d in cursor.description) if cursor.description else ()
    return lambda values: Row(keys, values)


class _Cursor:
    def __init__(self, cur, lastrowid=None):
        self._cur, self.lastrowid = cur, lastrowid

    def fetchone(self):
        try:
            return self._cur.fetchone()
        except Exception:
            return None

    def fetchall(self):
        try:
            return self._cur.fetchall()
        except Exception:
            return []

    def __iter__(self):
        return iter(self.fetchall())


class _Conn:
    dialect = "postgres"

    def __init__(self, raw, workspace: str):
        self.raw, self.workspace = raw, workspace

    def execute(self, sql: str, params: Sequence | dict = ()):
        q = translate(sql) if params else re.sub(r"\bLIKE\b", "ILIKE", sql)
        m = _INSERT.match(sql)
        wants_id = bool(m) and m.group(1).lower() in ID_TABLES and "RETURNING" not in sql.upper()
        if wants_id:
            q += " RETURNING id"
        cur = self.raw.cursor(row_factory=_row_factory)
        cur.execute(q, (tuple(params) if not isinstance(params, dict) else params) if params else None)
        lastrowid = cur.fetchone()[0] if wants_id else None
        return _Cursor(cur, lastrowid)

    def executemany(self, sql: str, seq: Iterable[Sequence]):
        cur = self.raw.cursor()
        cur.executemany(translate(sql), [tuple(x) for x in seq])
        return cur

    def executescript(self, sql: str):
        with self.raw.cursor() as cur:
            for stmt in [s.strip() for s in translate_ddl(sql).split(";")]:
                if stmt:
                    cur.execute(stmt)

    def columns(self, table: str) -> set[str]:
        cur = self.raw.cursor()
        cur.execute("SELECT column_name FROM information_schema.columns WHERE table_schema = current_schema() AND table_name = %s", (table,))
        return {r[0] for r in cur.fetchall()}

    def commit(self):
        self.raw.commit()

    def rollback(self):
        self.raw.rollback()

    def close(self):
        self.raw.close()


class PostgresBackend(Backend):
    dialect = "postgres"

    def __init__(self, url: str):
        import psycopg  # optional dependency: pip install "psycopg[binary]"
        from psycopg.adapt import Loader

        class _FloatLoader(Loader):  # NUMERIC -> float, matching SQLite's behaviour for SUM/AVG
            def load(self, data):
                return float(bytes(data).decode())

        self.psycopg, self.url = psycopg, url
        self._loader = _FloatLoader

    def _raw(self):
        c = self.psycopg.connect(self.url)
        c.adapters.register_loader("numeric", self._loader)
        return c

    @staticmethod
    def schema(workspace: str) -> str:
        return "ws_" + Backend.check(workspace).replace("-", "_").lower()

    def exists(self, workspace: str) -> bool:
        with self._raw() as c:
            return bool(c.execute("SELECT 1 FROM information_schema.schemata WHERE schema_name = %s", (self.schema(workspace),)).fetchone())

    def list(self) -> list[str]:
        with self._raw() as c:
            rows = c.execute("SELECT schema_name, obj_description(oid) FROM information_schema.schemata s "
                             "JOIN pg_namespace n ON n.nspname = s.schema_name WHERE schema_name LIKE 'ws\\_%'").fetchall()
        return sorted((r[1] or r[0][3:]) for r in rows)

    def connect(self, workspace: str, create: bool = False):
        sch = self.schema(workspace)
        raw = self._raw()
        exists = raw.execute("SELECT 1 FROM information_schema.schemata WHERE schema_name = %s", (sch,)).fetchone()
        if not exists:
            if not create:
                raw.close()
                raise FileNotFoundError(workspace)
            raw.execute(f'CREATE SCHEMA "{sch}"')
            raw.execute(f"COMMENT ON SCHEMA \"{sch}\" IS '{workspace}'")  # name is validated: letters, digits, - and _
            raw.commit()
        raw.execute(f'SET search_path TO "{sch}"')
        raw.commit()
        return _Conn(raw, workspace)

    def describe(self) -> str:
        return "postgres (" + self.url.split("@")[-1].split("?")[0] + ")"
