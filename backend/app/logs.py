"""Logging: readable lines by default, JSON lines with RECON_LOG_JSON=1 (for log collectors).

Every record can carry context (workspace, run id, user) via `context(...)`, so a whole
reconciliation run can be followed in the server log.
"""
from __future__ import annotations

import contextvars
import json
import logging
import logging.handlers
import sys
import time
from contextlib import contextmanager
from pathlib import Path

from .config import settings

_ctx: contextvars.ContextVar[dict] = contextvars.ContextVar("recon_ctx", default={})
_configured = False


class _ContextFilter(logging.Filter):
    def filter(self, record):
        record.ctx = _ctx.get()
        return True


class _Text(logging.Formatter):
    def format(self, r):
        ctx = " ".join(f"{k}={v}" for k, v in r.ctx.items()) if getattr(r, "ctx", None) else ""
        base = f"{self.formatTime(r, '%Y-%m-%d %H:%M:%S')} {r.levelname:<5} {r.name:<18} {ctx + ' | ' if ctx else ''}{r.getMessage()}"
        return base + ("\n" + self.formatException(r.exc_info) if r.exc_info else "")


class _Json(logging.Formatter):
    def format(self, r):
        d = {"ts": self.formatTime(r, "%Y-%m-%dT%H:%M:%S"), "level": r.levelname, "logger": r.name, "msg": r.getMessage(), **getattr(r, "ctx", {})}
        if getattr(r, "data", None):
            d["data"] = r.data
        if r.exc_info:
            d["exc"] = self.formatException(r.exc_info)
        return json.dumps(d, default=str)


def setup() -> None:
    global _configured
    if _configured:
        return
    s = settings()
    root = logging.getLogger("recon")
    root.setLevel(s.log_level)
    root.propagate = False
    fmt = _Json() if s.log_json else _Text()
    handlers = [logging.StreamHandler(sys.stdout)]
    if s.log_file:
        Path(s.log_file).parent.mkdir(parents=True, exist_ok=True)
        handlers.append(logging.handlers.RotatingFileHandler(s.log_file, maxBytes=10_000_000, backupCount=5))
    for h in handlers:
        h.setFormatter(fmt)
        h.addFilter(_ContextFilter())
        root.addHandler(h)
    _configured = True


def get(name: str) -> logging.Logger:
    setup()
    return logging.getLogger(f"recon.{name}")


@contextmanager
def context(**kv):
    token = _ctx.set({**_ctx.get(), **{k: v for k, v in kv.items() if v is not None}})
    try:
        yield
    finally:
        _ctx.reset(token)


@contextmanager
def timed(log: logging.Logger, what: str, level=logging.INFO, **extra):
    t0 = time.perf_counter()
    yield
    log.log(level, "%s done in %.0f ms%s", what, (time.perf_counter() - t0) * 1000,
            "".join(f" {k}={v}" for k, v in extra.items()))
