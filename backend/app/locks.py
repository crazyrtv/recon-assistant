"""One writer at a time per workspace, shared by the API and the scheduler.

SQLite (WAL mode, busy timeout) already serialises writes safely; this lock also keeps a
scheduled run and a reviewer's decision from interleaving inside one request.
"""
from __future__ import annotations

import threading
from contextlib import contextmanager

from . import db

_locks: dict[str, threading.RLock] = {}
_guard = threading.Lock()


def lock_for(ws: str) -> threading.RLock:
    with _guard:
        return _locks.setdefault(ws, threading.RLock())


@contextmanager
def open_ws(ws: str):
    with lock_for(ws):
        conn = db.connect(ws)
        try:
            yield conn
        finally:
            conn.close()
