"""Scheduled and ad-hoc reconciliation.

Each workspace gets a default schedule: every day at 06:00 (Toronto time), import any files
waiting in its inbox folder, then reconcile. Teams can add their own schedules (daily at a
time on chosen weekdays, or every N hours) and run any of them on demand.

Inbox: data/inbox/<workspace>/  - drop exports here (by hand, OneDrive sync or Power Automate).
Imported files are moved to data/inbox/<workspace>/processed/ with a timestamp.
"""
from __future__ import annotations

import os
import hashlib
import shutil
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from . import db, importer, locks, logs

log = logs.get("scheduler")

from .config import settings

INBOX_ROOT = settings().inbox_root
TZ = ZoneInfo(settings().timezone)
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
DEFAULT = {"name": "Daily reconciliation", "kind": "daily", "at_time": "06:00", "every_hours": 24, "days": ",".join(DAYS),
           "enabled": 1, "import_inbox": 1}
_started = False


def inbox_dir(ws: str) -> Path:
    p = INBOX_ROOT / db.safe_ws(ws)
    (p / "processed").mkdir(parents=True, exist_ok=True)
    return p


def unique_path(folder: Path, name: str) -> Path:
    """'Sources.xlsx' -> 'Sources (2).xlsx', 'Sources (3).xlsx'... so a file is never overwritten by one with the same name."""
    stem, suf = Path(name).stem, Path(name).suffix
    cand, n = folder / name, 1
    while cand.exists():
        n += 1
        cand = folder / f"{stem} ({n}){suf}"
    return cand


def save_to_inbox(ws: str, name: str, data: bytes) -> dict:
    """Two files can share a name (e.g. 'Sources.xlsx' from two systems): keep both. An identical copy is skipped."""
    d = inbox_dir(ws)
    for f in d.iterdir():
        if f.is_file() and f.stat().st_size == len(data) and f.read_bytes() == data:
            return {"name": f.name, "skipped": "identical file already waiting"}
    dest = unique_path(d, name)
    dest.write_bytes(data)
    return {"name": dest.name, "renamed_from": name if dest.name != name else None}


def inbox_files(ws: str) -> list[dict]:
    d = inbox_dir(ws)
    return [{"name": f.name, "size": f.stat().st_size, "modified": datetime.fromtimestamp(f.stat().st_mtime, timezone.utc).isoformat()}
            for f in sorted(d.iterdir(), key=lambda f: f.stat().st_mtime) if f.is_file() and f.suffix.lower() in (".xlsx", ".csv")]


def next_run(s: dict, after: datetime | None = None) -> str:
    after = (after or datetime.now(timezone.utc)).astimezone(TZ)
    if s["kind"] == "interval":
        nxt = after + timedelta(hours=max(0.25, float(s.get("every_hours") or 24)))
        return nxt.astimezone(timezone.utc).replace(microsecond=0).isoformat()
    hh, mm = (int(x) for x in (s.get("at_time") or "06:00").split(":"))
    days = {d.strip() for d in (s.get("days") or ",".join(DAYS)).split(",") if d.strip()} or set(DAYS)
    cand = after.replace(hour=hh, minute=mm, second=0, microsecond=0)
    for _ in range(9):
        if cand > after and DAYS[cand.weekday()] in days:
            return cand.astimezone(timezone.utc).isoformat()
        cand = (cand + timedelta(days=1)).replace(hour=hh, minute=mm)
    return (after + timedelta(days=1)).astimezone(timezone.utc).isoformat()


def describe(s: dict) -> str:
    if s["kind"] == "interval":
        h = float(s["every_hours"])
        return f"Every {int(h) if h.is_integer() else h} hour{'s' if h != 1 else ''}"
    days = [d for d in (s.get("days") or "").split(",") if d]
    when = "every day" if len(days) in (0, 7) else ("weekdays" if days == DAYS[:5] else ", ".join(days))
    return f"{when.capitalize()} at {s['at_time']} (Toronto time)"


def ensure_default(conn) -> None:
    if not conn.execute("SELECT 1 FROM schedule LIMIT 1").fetchone():
        conn.execute("""INSERT INTO schedule(name, kind, every_hours, at_time, days, enabled, import_inbox, created_by, created_at, next_run_at)
                        VALUES (?,?,?,?,?,?,?,?,?,?)""",
                     (DEFAULT["name"], DEFAULT["kind"], DEFAULT["every_hours"], DEFAULT["at_time"], DEFAULT["days"], 1, 1, "system",
                      db.now(), next_run(DEFAULT)))
        conn.commit()


def import_inbox(conn, ws: str, actor: str) -> list[dict]:
    out = []
    for f in inbox_files(ws):
        src = inbox_dir(ws) / f["name"]
        try:
            out.append(importer.import_file(conn, src, actor))
            dest = unique_path(inbox_dir(ws) / "processed", f"{datetime.now(TZ).strftime('%Y%m%d-%H%M%S')}_{f['name']}")
            shutil.move(str(src), dest)
        except Exception as e:  # leave the file in the inbox so a person can see it failed
            db.audit(conn, actor, "inbox.failed", f["name"], {"error": str(e)})
            out.append({"file": f["name"], "error": str(e)})
    conn.commit()
    return out


# ------------------------------------------------------------------ watched folder (e.g. the OneDrive folder synced to this computer)

def onedrive_candidates() -> list[str]:
    """Folders the OneDrive app syncs to on this computer (Mac / Windows), if any."""
    home = Path.home()
    found = []
    for base in (home / "Library" / "CloudStorage", home):
        if base.exists():
            found += [str(p) for p in sorted(base.iterdir()) if p.is_dir() and p.name.lower().startswith("onedrive")]
    return found


def watch_folder(conn) -> Path | None:
    f = db.get_setting(conn, "watch_folder")
    return Path(f) if f else None


def watched_files(conn) -> list[dict]:
    folder = watch_folder(conn)
    if not folder or not folder.is_dir():
        return []
    seen = {r["file_sha256"] for r in db.rows(conn, "SELECT DISTINCT file_sha256 FROM import_batch")}
    out = []
    for f in sorted(folder.iterdir(), key=lambda x: x.name.lower()):
        if f.is_file() and f.suffix.lower() in (".xlsx", ".csv") and not f.name.startswith(("~$", ".")):
            sha = hashlib.sha256(f.read_bytes()).hexdigest()
            out.append({"name": f.name, "size": f.stat().st_size, "modified": datetime.fromtimestamp(f.stat().st_mtime, timezone.utc).isoformat(),
                        "imported": sha in seen, "sha": sha})
    return out


def import_watched(conn, actor: str) -> list[dict]:
    """Import new files from the watched folder. Files are read, never moved or changed; an already-imported file is skipped."""
    folder = watch_folder(conn)
    out = []
    for f in watched_files(conn):
        if f["imported"]:
            continue
        try:
            out.append(importer.import_file(conn, folder / f["name"], actor))
        except Exception as e:
            db.audit(conn, actor, "inbox.failed", f["name"], {"error": str(e)})
            out.append({"file": f["name"], "error": str(e)})
    conn.commit()
    return out


def execute(ws: str, actor: str, trigger: str, do_import: bool, schedule_id: int | None = None) -> dict:
    from . import service  # late import: service imports the engine
    log.info("starting %s run (import inbox: %s)", trigger, do_import, extra={})
    with logs.context(ws=ws, trigger=trigger), locks.open_ws(ws) as conn:
        imported = (import_inbox(conn, ws, actor) + import_watched(conn, actor)) if do_import else []
        res = service.run(conn, actor, trigger)
        res["imported"] = imported
        if schedule_id:
            s = db.one(conn, "SELECT * FROM schedule WHERE id=?", (schedule_id,))
            conn.execute("UPDATE schedule SET last_run_at=?, last_status=?, next_run_at=? WHERE id=?",
                         (db.now(), f"run #{res['run_id']} · {res['digest']['new_exceptions']} new · {res['digest']['resolved']} resolved",
                          next_run(s), schedule_id))
        db.audit(conn, actor, "schedule.ran" if schedule_id else "run.adhoc", ws,
                 {"trigger": trigger, "run": res["run_id"], "files": [i.get("file") for i in imported]})
        conn.commit()
        return res


def tick() -> None:
    now = datetime.now(timezone.utc).isoformat()
    for ws in db.list_workspaces():
        try:
            with locks.open_ws(ws) as conn:
                ensure_default(conn)
                due = db.rows(conn, "SELECT * FROM schedule WHERE enabled=1 AND next_run_at <= ?", (now,))
            for s in due:
                log.info("schedule '%s' is due in workspace %s", s["name"], ws)
                execute(ws, f"scheduler ({s['name']})", f"schedule:{s['name']}", bool(s["import_inbox"]), s["id"])
        except Exception:
            log.exception("scheduled run failed in workspace %s", ws)


def start() -> None:
    global _started
    if _started or not settings().scheduler_enabled:
        return
    _started = True

    def loop():
        while True:
            tick()
            time.sleep(30)
    threading.Thread(target=loop, name="recon-scheduler", daemon=True).start()
    log.info("scheduler started (checks every 30 s, timezone %s)", TZ)
