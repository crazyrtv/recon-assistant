"""HTTP API + static web app.

Run:  .venv/bin/uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
The server binds to localhost by default; see docs/SETUP.md for hosting behind
Microsoft Entra ID single sign-on.
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import time as _time

from fastapi import Request

from . import closing, db, importer, locks, logs, report, risk, scheduler, service, storage, synth
from .config import settings

log = logs.get("api")
from .engine import learner, reconcile
from .engine.evaluate import cases_from_run, evaluate
from .engine.statuses import STATUSES

@asynccontextmanager
async def lifespan(_app):
    log.info("starting Donation Reconciliation Assistant | %s | storage %s", settings().safe(), storage.backend().describe())
    scheduler.start()   # daily / custom schedules run in the background
    yield


app = FastAPI(title="Donation Reconciliation Assistant", version="1.1", lifespan=lifespan)
SAMPLE = db.ROOT / "data" / "sample" / "A1 Sample Data.xlsx"
open_ws = locks.open_ws


@app.middleware("http")
async def access_log(request: Request, call_next):
    t0 = _time.perf_counter()
    ws = request.headers.get("x-workspace") or request.query_params.get("ws")
    with logs.context(ws=ws):
        response = await call_next(request)
    if request.url.path.startswith("/api/") and request.url.path != "/api/presence":
        ms = (_time.perf_counter() - t0) * 1000
        (log.warning if response.status_code >= 400 else log.info)("%s %s -> %d (%.0f ms) ws=%s", request.method, request.url.path,
                                                                    response.status_code, ms, ws)
    return response


def workspace(x_workspace: Optional[str] = Header(None), ws: Optional[str] = Query(None)) -> str:
    name = ws or x_workspace or "sample"
    try:
        db.safe_ws(name)
    except ValueError:
        raise HTTPException(400, "invalid workspace name")
    if not db.exists(name):
        if name == "sample" and SAMPLE.exists():
            create_workspace(WorkspaceIn(name="sample", seed="sample"))
        else:
            raise HTTPException(404, f"workspace '{name}' not found")
    return name


def handle(fn):
    try:
        return fn()
    except KeyError as e:
        raise HTTPException(404, f"not found: {e}")
    except PermissionError as e:
        raise HTTPException(403, str(e))
    except service.ConflictError as e:
        raise HTTPException(409, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))


# ------------------------------------------------------------------ workspaces

class WorkspaceIn(BaseModel):
    name: str
    seed: str = "empty"         # empty | sample | synthetic
    size: int = 3000
    random_seed: int = 7


@app.get("/api/workspaces")
def workspaces():
    out = []
    for n in db.list_workspaces():
        conn = db.connect(n)
        r = reconcile.latest_run(conn)
        gifts = conn.execute("SELECT COUNT(*) FROM donation").fetchone()[0]
        out.append({"name": n, "gifts": gifts, "last_run": r["started_at"] if r else None,
                    "period": [r["period_start"], r["period_end"]] if r else None})
        conn.close()
    return out


@app.post("/api/workspaces")
def create_workspace(body: WorkspaceIn):
    name = body.name
    try:
        db.safe_ws(name)
    except ValueError:
        raise HTTPException(400, "Use letters, numbers, - or _ (max 40)")
    if db.exists(name):
        raise HTTPException(409, "workspace already exists")
    conn = db.connect(name, create=True)
    try:
        reconcile.active_ruleset(conn)
        scheduler.ensure_default(conn)
        files = []
        if body.seed == "sample":
            files.append(importer.import_file(conn, SAMPLE, "system"))
        elif body.seed == "synthetic":
            size = max(100, min(body.size, 30000))
            out_dir = db.ROOT / "data" / "synthetic"
            data = synth.generate(size, seed=body.random_seed, out_dir=out_dir)
            path = out_dir / f"synthetic_202609_{size}.xlsx"
            files.append(importer.import_file(conn, path, "system"))
        if body.seed != "empty":
            service.run(conn, "system")
        db.audit(conn, "system", "workspace.created", name, {"seed": body.seed, "size": body.size})
        conn.commit()
        return {"name": name, "imports": files}
    finally:
        conn.close()


@app.get("/api/users")
def users():
    return service.USERS


@app.get("/api/statuses")
def statuses():
    return STATUSES


# ------------------------------------------------------------------ overview & runs

@app.get("/api/overview")
def overview(ws: str = Depends(workspace)):
    with open_ws(ws) as conn:
        return service.overview(conn)


class RunIn(BaseModel):
    actor: str = "system"
    import_inbox: bool = False


@app.post("/api/runs")
def start_run(body: RunIn, ws: str = Depends(workspace)):
    """Ad-hoc reconciliation (optionally picking up files waiting in the inbox first)."""
    return scheduler.execute(ws, body.actor, "adhoc", body.import_inbox)


@app.get("/api/runs")
def runs(ws: str = Depends(workspace)):
    with open_ws(ws) as conn:
        out = db.rows(conn, "SELECT id, started_at, ruleset_version, triggered_by, trigger, as_of, duration_ms, stats_json FROM run ORDER BY id DESC LIMIT 60")
        for r in out:
            s = json.loads(r.pop("stats_json"))
            r["cases"], r["exceptions"], r["by_route"] = s["cases"], s["exceptions"], s["by_route"]
            dg = service.digest_of(conn, r["id"])
            r["changes"] = dg["counts"] if dg else None
        return out


@app.get("/api/changes")
def changes(ws: str = Depends(workspace), run: Optional[int] = None):
    with open_ws(ws) as conn:
        return service.digest_of(conn, run) or {}


# ------------------------------------------------------------------ schedules & inbox

class ScheduleIn(BaseModel):
    name: str
    kind: str = "daily"          # daily | interval
    at_time: str = "06:00"
    every_hours: float = 24
    days: str = "Mon,Tue,Wed,Thu,Fri,Sat,Sun"
    enabled: bool = True
    import_inbox: bool = True
    by: str


def _sched_out(conn, ws):
    rows = db.rows(conn, "SELECT * FROM schedule ORDER BY id")
    for r in rows:
        r["describe"] = scheduler.describe(r)
    return {"schedules": rows, "inbox": {"path": str(scheduler.inbox_dir(ws)), "files": scheduler.inbox_files(ws)},
            "timezone": str(scheduler.TZ)}


@app.get("/api/schedules")
def schedules(ws: str = Depends(workspace)):
    with open_ws(ws) as conn:
        scheduler.ensure_default(conn)
        return _sched_out(conn, ws)


def _check_sched(body: ScheduleIn):
    if body.kind not in ("daily", "interval"):
        raise HTTPException(400, "kind must be daily or interval")
    if body.kind == "daily":
        try:
            hh, mm = (int(x) for x in body.at_time.split(":"))
            assert 0 <= hh < 24 and 0 <= mm < 60
        except Exception:
            raise HTTPException(400, "time must be HH:MM")
    if body.kind == "interval" and not (0.25 <= body.every_hours <= 24 * 31):
        raise HTTPException(400, "every_hours must be between 0.25 and 744")
    if body.by not in service.ROLE:
        raise HTTPException(400, "choose who is making the change")


@app.post("/api/schedules")
def add_schedule(body: ScheduleIn, ws: str = Depends(workspace)):
    _check_sched(body)
    with open_ws(ws) as conn:
        d = body.model_dump()
        conn.execute("""INSERT INTO schedule(name, kind, every_hours, at_time, days, enabled, import_inbox, created_by, created_at, next_run_at)
                        VALUES (?,?,?,?,?,?,?,?,?,?)""", (d["name"], d["kind"], d["every_hours"], d["at_time"], d["days"], int(d["enabled"]),
                                                         int(d["import_inbox"]), d["by"], db.now(), scheduler.next_run(d)))
        db.audit(conn, body.by, "schedule.created", body.name, d)
        conn.commit()
        return _sched_out(conn, ws)


@app.put("/api/schedules/{sid}")
def edit_schedule(sid: int, body: ScheduleIn, ws: str = Depends(workspace)):
    _check_sched(body)
    with open_ws(ws) as conn:
        d = body.model_dump()
        conn.execute("UPDATE schedule SET name=?, kind=?, every_hours=?, at_time=?, days=?, enabled=?, import_inbox=?, next_run_at=? WHERE id=?",
                     (d["name"], d["kind"], d["every_hours"], d["at_time"], d["days"], int(d["enabled"]), int(d["import_inbox"]), scheduler.next_run(d), sid))
        db.audit(conn, body.by, "schedule.changed", body.name, d)
        conn.commit()
        return _sched_out(conn, ws)


@app.delete("/api/schedules/{sid}")
def delete_schedule(sid: int, by: str = Query(...), ws: str = Depends(workspace)):
    with open_ws(ws) as conn:
        s = db.one(conn, "SELECT * FROM schedule WHERE id=?", (sid,))
        if not s:
            raise HTTPException(404, "no such schedule")
        conn.execute("DELETE FROM schedule WHERE id=?", (sid,))
        db.audit(conn, by, "schedule.deleted", s["name"], {"id": sid})
        conn.commit()
        return _sched_out(conn, ws)


@app.post("/api/schedules/{sid}/run")
def run_schedule_now(sid: int, by: str = Query("system"), ws: str = Depends(workspace)):
    with open_ws(ws) as conn:
        s = db.one(conn, "SELECT * FROM schedule WHERE id=?", (sid,))
    if not s:
        raise HTTPException(404, "no such schedule")
    return scheduler.execute(ws, by, f"adhoc:{s['name']}", bool(s["import_inbox"]), sid)


@app.post("/api/inbox")
async def drop_in_inbox(files: list[UploadFile] = File(...), ws: str = Depends(workspace)):
    """For automated feeds (Power Automate / scripts): save files for the next scheduled run."""
    saved = []
    for f in files:
        name = Path(f.filename or "upload").name
        if not name.lower().endswith((".xlsx", ".csv")):
            raise HTTPException(400, f"{name}: only .xlsx and .csv")
        saved.append(scheduler.save_to_inbox(ws, name, await f.read()))
    return {"saved": saved, "inbox": scheduler.inbox_files(ws)}


# ------------------------------------------------------------------ work assignment & team

class AssignIn(BaseModel):
    ids: list[int]
    assignee: Optional[str] = None
    by: str


@app.post("/api/assign")
def assign(body: AssignIn, ws: str = Depends(workspace)):
    with open_ws(ws) as conn:
        return handle(lambda: service.assign(conn, body.ids, body.assignee, body.by))


class AutoAssignIn(BaseModel):
    by: str
    people: list[str]
    scope: str = "exception"
    strategy: str = "balanced"


@app.post("/api/assign/auto")
def auto_assign(body: AutoAssignIn, ws: str = Depends(workspace)):
    with open_ws(ws) as conn:
        return handle(lambda: service.auto_assign(conn, body.by, body.people, body.scope, body.strategy))


@app.get("/api/workload")
def workload(user: Optional[str] = None, ws: str = Depends(workspace)):
    with open_ws(ws) as conn:
        return service.workload(conn, user)


@app.get("/api/team")
def team(ws: str = Depends(workspace)):
    with open_ws(ws) as conn:
        return service.team(conn)


class PresenceIn(BaseModel):
    user: str
    case_key: str


@app.post("/api/presence")
def presence(body: PresenceIn, ws: str = Depends(workspace)):
    with open_ws(ws) as conn:
        return service.presence(conn, body.user, body.case_key)


# ------------------------------------------------------------------ cases

@app.get("/api/cases")
def cases(ws: str = Depends(workspace), run: Optional[int] = None, status: Optional[str] = None, route: Optional[str] = None,
          state: Optional[str] = None, q: Optional[str] = None, flag: Optional[str] = None, category: Optional[str] = None,
          sort: str = "priority", order: str = "desc", limit: int = 100, offset: int = 0, assignee: Optional[str] = None):
    with open_ws(ws) as conn:
        run_id = run or service.latest_run_id(conn)
        if not run_id:
            return {"total": 0, "items": [], "facets": {}}
        return service.list_cases(conn, run_id, status, route, state, q, flag, category, sort, order, min(limit, 1000), offset, assignee)


@app.get("/api/cases/{case_id}")
def case(case_id: int, ws: str = Depends(workspace)):
    with open_ws(ws) as conn:
        return handle(lambda: service.case_detail(conn, case_id))


@app.get("/api/cases/{case_id}/link-candidates")
def link_candidates(case_id: int, q: Optional[str] = None, ws: str = Depends(workspace)):
    with open_ws(ws) as conn:
        return handle(lambda: service.link_candidates(conn, case_id, q))


class ReviewIn(BaseModel):
    action: str
    reviewer: str
    reason: str = ""
    final_status: Optional[str] = None
    teach: bool = False
    link_changes: list = []
    review_seconds: Optional[float] = None
    seen_reviewed_at: Optional[str] = ""    # optimistic concurrency: what the reviewer saw when they opened it


@app.post("/api/cases/{case_id}/review")
def review(case_id: int, body: ReviewIn, ws: str = Depends(workspace)):
    with open_ws(ws) as conn:
        b = body.model_dump()
        if b["seen_reviewed_at"] == "":
            b.pop("seen_reviewed_at")
        res = handle(lambda: service.review(conn, case_id, b))
        if res.get("needs_rerun"):
            res["run"] = service.run(conn, body.reviewer)
        return res


class BulkIn(BaseModel):
    ids: list[int]
    reviewer: str
    reason: str = ""


@app.post("/api/cases/bulk-accept")
def bulk(body: BulkIn, ws: str = Depends(workspace)):
    with open_ws(ws) as conn:
        return handle(lambda: service.bulk_accept(conn, body.ids, body.reviewer, body.reason))


@app.post("/api/cases/{case_id}/ai")
def ask_ai(case_id: int, ws: str = Depends(workspace)):
    with open_ws(ws) as conn:
        return handle(lambda: service.ask_ai(conn, case_id))


# ------------------------------------------------------------------ records & imports

RECORD_SEARCH = {  # text columns and amount columns searched on each source
    "gift": (["t.nid", "t.payment_ref", "t.donor", "t.channel"], ["t.amount"]),
    "proc": (["t.nid", "t.payment_ref", "t.processor", "t.type", "t.payout_id"], ["t.gross", "t.net", "t.fee"]),
    "bank": (["t.nid", "t.payment_ref", "t.description"], ["t.amount"]),
    "gl": (["t.nid", "t.payment_ref", "t.account"], ["t.amount"]),
}


@app.get("/api/records")
def records(ws: str = Depends(workspace), source: str = "gift", q: Optional[str] = None, limit: int = 200, offset: int = 0):
    if source == "all":
        with open_ws(ws) as conn:
            return all_records(conn, q, limit, offset)
    table = service.TABLE.get(source)
    if not table:
        raise HTTPException(400, "source must be all, gift, proc, bank or gl")
    with open_ws(ws) as conn:
        run_id = service.latest_run_id(conn)
        where, args = "", []
        counts = None
        if q:
            cond, args = db.search_clause(q, *RECORD_SEARCH[source])
            where = f"WHERE {cond}"
            counts = {}
            for src, (tcols, acols) in RECORD_SEARCH.items():   # hits in every source, so the page can show / switch tabs
                c2, a2 = db.search_clause(q, tcols, acols)
                counts[src] = conn.execute(f"SELECT COUNT(*) FROM {service.TABLE[src]} t WHERE {c2}", a2).fetchone()[0]
        total = conn.execute(f"SELECT COUNT(*) FROM {table} t {where}", args).fetchone()[0]
        rows = db.rows(conn, f"""SELECT t.*, s.file_name, s.sheet, s.row_number,
                (SELECT rc.id || '|' || rc.status || '|' || rc.case_key || '|' || cl.role FROM case_link cl JOIN recon_case rc ON rc.id = cl.case_id
                 WHERE cl.run_id = ? AND cl.uid = t.uid LIMIT 1) AS case_info
                FROM {table} t JOIN source_row s ON s.id = t.source_row_id {where} ORDER BY t.date, t.nid LIMIT ? OFFSET ?""",
                       tuple([run_id] + args + [min(limit, 1000), offset]))
        for r in rows:
            ci = r.pop("case_info")
            if ci:
                cid, st, key, role = ci.split("|", 3)
                r["case"] = {"id": int(cid), "status": st, "label": STATUSES[st]["label"], "case_key": key, "role": role}
        return {"total": total, "items": rows, "counts": counts}


# One consolidated list: every gift, processor, bank and ledger row with the same columns.
ALL_COLS = {
    "gift": ("t.amount", "t.donor"),
    "proc": ("t.gross", "t.processor || ' ' || COALESCE(t.type, '')"),
    "bank": ("t.amount", "t.description"),
    "gl": ("t.amount", "t.account"),
}


def all_records(conn, q: Optional[str], limit: int, offset: int) -> dict:
    run_id = service.latest_run_id(conn)
    parts, args, counts = [], [], {}
    for src, (amount, detail) in ALL_COLS.items():
        cond, cargs = db.search_clause(q, *RECORD_SEARCH[src]) if q else ("1=1", [])
        counts[src] = conn.execute(f"SELECT COUNT(*) FROM {service.TABLE[src]} t WHERE {cond}", cargs).fetchone()[0]
        parts.append(f"""SELECT '{src}' AS source, t.uid, t.nid, t.date, {amount} AS amount, t.currency, t.payment_ref, {detail} AS detail,
                         s.file_name, s.sheet, s.row_number FROM {service.TABLE[src]} t JOIN source_row s ON s.id = t.source_row_id WHERE {cond}""")
        args += cargs
    union = " UNION ALL ".join(parts)
    total = sum(counts.values())
    rows = db.rows(conn, f"""SELECT u.*, (SELECT rc.id || '|' || rc.status || '|' || rc.case_key || '|' || cl.role FROM case_link cl
                                            JOIN recon_case rc ON rc.id = cl.case_id WHERE cl.run_id = ? AND cl.uid = u.uid LIMIT 1) AS case_info
                             FROM ({union}) u ORDER BY u.date, u.source, u.nid LIMIT ? OFFSET ?""", tuple([run_id] + args + [min(limit, 1000), offset]))
    for r in rows:
        ci = r.pop("case_info")
        if ci:
            cid, st, key, role = ci.split("|", 3)
            r["case"] = {"id": int(cid), "status": st, "label": STATUSES[st]["label"], "case_key": key, "role": role}
    return {"total": total, "items": rows, "counts": {"all": total, **counts} if q else None}


@app.post("/api/imports")
async def upload(files: list[UploadFile] = File(...), actor: str = Query("system"), run: bool = Query(False), ws: str = Depends(workspace)):
    out = []
    with open_ws(ws) as conn:
        for f in files:
            name = Path(f.filename or "upload").name
            if not name.lower().endswith((".xlsx", ".csv")):
                raise HTTPException(400, f"{name}: only .xlsx and .csv exports are accepted")
            data = await f.read()
            if len(data) > 50 * 1024 * 1024:
                raise HTTPException(413, f"{name}: file too large")
            out.append(importer.import_file(conn, Path(name), actor, content=data))
        if run:
            return {"imports": out, "run": service.run(conn, actor, "upload")}
    return {"imports": out}


@app.get("/api/imports")
def imports(ws: str = Depends(workspace)):
    with open_ws(ws) as conn:
        return db.rows(conn, "SELECT * FROM import_batch ORDER BY id DESC")


# ------------------------------------------------------------------ rules & learning

@app.get("/api/rules")
def rules(ws: str = Depends(workspace)):
    with open_ws(ws) as conn:
        return service.rules_overview(conn)


class ProposalIn(BaseModel):
    patch: dict
    title: str = ""
    description: str = ""
    by: str


@app.post("/api/rules/proposals")
def new_proposal(body: ProposalIn, ws: str = Depends(workspace)):
    with open_ws(ws) as conn:
        return {"id": handle(lambda: service.create_manual_proposal(conn, body.patch, body.title, body.description, body.by))}


@app.post("/api/rules/proposals/{pid}/backtest")
def backtest(pid: int, ws: str = Depends(workspace)):
    with open_ws(ws) as conn:
        return handle(lambda: service.backtest(conn, pid))


class DecideIn(BaseModel):
    decision: str
    by: str
    note: str = ""


@app.post("/api/rules/proposals/{pid}/decide")
def decide(pid: int, body: DecideIn, ws: str = Depends(workspace)):
    with open_ws(ws) as conn:
        return handle(lambda: service.decide(conn, pid, body.decision, body.by, body.note))


class RollbackIn(BaseModel):
    version: int
    by: str
    note: str = ""


@app.post("/api/rules/rollback")
def rollback(body: RollbackIn, ws: str = Depends(workspace)):
    with open_ws(ws) as conn:
        return handle(lambda: service.rollback(conn, body.version, body.by, body.note))


@app.post("/api/learn")
def learn(ws: str = Depends(workspace)):
    with open_ws(ws) as conn:
        v, params = service.params_with_overrides(conn)
        return {"proposals": learner.analyze(conn, params)}


class AISettingIn(BaseModel):
    provider: str
    model: str = "claude-opus-5-5"
    session_model: str = "sonnet"
    bedrock_region: str = "us-east-1"
    local_url: str = "http://localhost:11434"
    local_model: str = "llama3.1:8b"
    oc_url: str = "http://localhost:8001/v1"
    oc_model: str = "default"
    oc_key_env: str = "AI_API_KEY"
    oc_azure: bool = False
    by: str


class WatchIn(BaseModel):
    folder: str = ""


@app.get("/api/watch")
def get_watch(ws: str = Depends(workspace)):
    with open_ws(ws) as conn:
        f = scheduler.watch_folder(conn)
        return {"folder": str(f) if f else "", "exists": bool(f and f.is_dir()), "files": scheduler.watched_files(conn),
                "onedrive": scheduler.onedrive_candidates()}


@app.post("/api/watch")
def set_watch(body: WatchIn, ws: str = Depends(workspace)):
    """Pick the folder to watch (e.g. a OneDrive folder synced to this computer). Only .xlsx / .csv files in it are read."""
    folder = body.folder.strip()
    if folder:
        p = Path(folder).expanduser()
        if not p.is_dir():
            raise HTTPException(400, f"Folder not found on this computer: {folder}")
        folder = str(p.resolve())
    with open_ws(ws) as conn:
        db.set_setting(conn, "watch_folder", folder or None)
        db.audit(conn, "user", "settings.watch_folder", "watch", {"folder": folder})
        conn.commit()
        return get_watch(ws)


@app.get("/api/donors")
def donors(ws: str = Depends(workspace), format: Optional[str] = None, segment: str = "trusted,recurring"):
    with open_ws(ws) as conn:
        if format in ("csv", "xlsx"):
            data = service.donors_export(conn, segment, format)
            mt = "text/csv" if format == "csv" else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            return Response(data, media_type=mt, headers={"Content-Disposition": f'attachment; filename="donors-to-contact-{ws}.{format}"'})
        return service.donors(conn)


@app.get("/api/settings/ai/status")
def ai_status(ws: str = Depends(workspace)):
    """Which AI is actually used right now (what 'Automatic' resolves to). Never returns key values."""
    import shutil
    from .engine.ai import providers as prov
    with open_ws(ws) as conn:
        _, params = service.params_with_overrides(conn)
    chosen = params["ai"]["provider"]
    return {"chosen": chosen, "using": prov.resolve(chosen), "api_key_set": bool(os.environ.get("ANTHROPIC_API_KEY")),
            "claude_session_available": bool(shutil.which("claude"))}


@app.post("/api/settings/ai")
def set_ai(body: AISettingIn, ws: str = Depends(workspace)):
    from .engine.ai import PROVIDERS
    if body.provider not in ("offline", "auto") and body.provider not in PROVIDERS:
        raise HTTPException(400, f"provider must be auto, offline or one of {sorted(PROVIDERS)}")
    if service.ROLE.get(body.by) != "approver":
        raise HTTPException(403, "Only an approver can change the AI provider")
    from .engine.ai.providers import ALLOWED_KEY_ENVS
    if body.oc_key_env not in ALLOWED_KEY_ENVS:
        raise HTTPException(400, f"oc_key_env must name one of {', '.join(ALLOWED_KEY_ENVS)} (the key itself is never stored)")
    with open_ws(ws) as conn:
        val = body.model_dump(exclude={"by"})
        db.set_setting(conn, "ai", val)
        db.audit(conn, body.by, "settings.ai", "ai", val)
        conn.commit()
        return val


# ------------------------------------------------------------------ accuracy, summary, audit, economics

@app.get("/api/accuracy")
def accuracy(ws: str = Depends(workspace), run: Optional[int] = None):
    with open_ws(ws) as conn:
        run_id = run or service.latest_run_id(conn)
        if not run_id:
            return {"has_key": False}
        cs = cases_from_run(conn, run_id)
        engine = evaluate(conn, cs)
        final = evaluate(conn, cs, use_final=True)
        return {"engine": engine, "after_review": {k: final.get(k) for k in ("status_accuracy", "full_accuracy", "exception_recall", "effects")}}


@app.get("/api/summary")
def summary(ws: str = Depends(workspace)):
    with open_ws(ws) as conn:
        return service.summary(conn)


@app.get("/api/summary.md", response_class=PlainTextResponse)
def summary_md(ws: str = Depends(workspace)):
    with open_ws(ws) as conn:
        return service.summary(conn)["markdown"]


# ------------------------------------------------------------------ month-end close & year-end audit

def _zip_response(data: bytes, name: str) -> Response:
    return Response(data, media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{name}"'})


def _csv_response(rows: list[dict], name: str) -> Response:
    return Response(closing._csv(rows), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.get("/api/close")
def close_status(ws: str = Depends(workspace)):
    with open_ws(ws) as conn:
        ck = handle(lambda: closing.checklist(conn))
        ck["history"] = db.rows(conn, "SELECT period, status, closed_by, closed_at, note, pack_sha256, reopened_by, reopened_at FROM period_close ORDER BY period DESC")
        return ck


class ByIn(BaseModel):
    by: str
    note: str = ""
    force_reason: Optional[str] = None
    period: Optional[str] = None


@app.post("/api/close/approve-bulk")
def close_approve_bulk(body: ByIn, ws: str = Depends(workspace)):
    with open_ws(ws) as conn:
        return handle(lambda: closing.approve_all_bulk(conn, body.by))


@app.post("/api/close")
def close_month(body: ByIn, ws: str = Depends(workspace)):
    with open_ws(ws) as conn:
        return handle(lambda: closing.close_period(conn, body.by, body.note, body.force_reason))


@app.post("/api/close/reopen")
def reopen_month(body: ByIn, ws: str = Depends(workspace)):
    with open_ws(ws) as conn:
        return handle(lambda: closing.reopen(conn, body.period or "", body.by, body.note))


@app.get("/api/close/pack.zip")
def close_pack(by: str = "system", ws: str = Depends(workspace)):
    with open_ws(ws) as conn:
        period = handle(lambda: closing.checklist(conn))["period"]
        return _zip_response(closing.close_pack(conn, by), f"close-pack-{ws}-{period}.zip")


@app.get("/api/audit/year-pack.zip")
def year_pack(year: str = Query(..., pattern=r"^\d{4}$"), by: str = "system", ws: str = Depends(workspace)):
    with open_ws(ws) as conn:
        return _zip_response(closing.year_pack(conn, year, by), f"auditor-pack-{ws}-{year}.zip")


@app.get("/api/audit/sample")
def audit_sample(n: int = 25, method: str = "stratified", format: str = "json", ws: str = Depends(workspace)):
    with open_ws(ws) as conn:
        rows = handle(lambda: closing.audit_sample(conn, min(max(n, 1), 500), method))
    return _csv_response(rows, f"audit-sample-{ws}.csv") if format == "csv" else rows


@app.get("/api/approvals")
def approvals(start: Optional[str] = None, end: Optional[str] = None, format: str = "json", ws: str = Depends(workspace)):
    with open_ws(ws) as conn:
        rows = closing.approvals_register(conn, start, end)
    return _csv_response(rows, f"approvals-register-{ws}.csv") if format == "csv" else rows


@app.get("/api/receipting")
def receipting(format: str = "json", ws: str = Depends(workspace)):
    with open_ws(ws) as conn:
        rows = handle(lambda: closing.receipting(conn))
    return _csv_response(rows, f"receipting-actions-{ws}.csv") if format == "csv" else rows


@app.get("/api/risk")
def risk_view(ws: str = Depends(workspace)):
    with open_ws(ws) as conn:
        return risk.overview(conn)


DEMOS = {"team": ("team_demo", "wateraid-team-demo"), "stock": ("stock_demo", "wateraid-stock-two-day-demo"), "days": ("demo_days", "wateraid-4-day-demo"), "learn": ("learn", "wateraid-learn-4-files"), "teach": ("learn_rules", "wateraid-teach-once")}


@app.get("/api/demo-days.zip")
@app.get("/api/demo/{kind}.zip")
def demo_days(kind: str = "days"):
    """Practice datasets: the 4-day walkthrough, one case per outcome, and the 5-gift 'teach once' rule demo."""
    import io, zipfile
    if kind not in DEMOS:
        raise HTTPException(404, "Unknown demo")
    folder, name = DEMOS[kind]
    base = db.ROOT / "data" / folder
    bio = io.BytesIO()
    with zipfile.ZipFile(bio, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(base.rglob("*")):
            if f.is_file() and f.suffix in (".csv", ".md", ".xlsx"):
                z.write(f, f"{name}/{f.relative_to(base)}")
    return Response(bio.getvalue(), media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{name}.zip"'})


@app.get("/api/report.html")
def visual_report(ws: str = Depends(workspace), download: bool = False):
    with open_ws(ws) as conn:
        page = report.build(conn)
    headers = {"Content-Disposition": f'attachment; filename="reconciliation-report-{ws}.html"'} if download else {}
    return Response(page, media_type="text/html", headers=headers)


@app.get("/api/export.xlsx")
def export(ws: str = Depends(workspace)):
    with open_ws(ws) as conn:
        data = service.export_xlsx(conn)
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="reconciliation-{ws}.xlsx"'})


@app.get("/api/audit")
def audit(ws: str = Depends(workspace), limit: int = 300, offset: int = 0, event: Optional[str] = None):
    with open_ws(ws) as conn:
        where, args = ("WHERE event LIKE ?", [f"{event}%"]) if event else ("", [])
        items = db.rows(conn, f"SELECT * FROM audit {where} ORDER BY id DESC LIMIT ? OFFSET ?", tuple(args + [min(limit, 2000), offset]))
        for i in items:
            i["detail"] = json.loads(i.pop("detail_json"))
        return {"items": items, "verify": db.verify_audit(conn), "total": conn.execute(f"SELECT COUNT(*) FROM audit {where}", args).fetchone()[0]}


@app.get("/api/economics")
def economics(ws: str = Depends(workspace), staff_hourly_cad: Optional[float] = None, baseline_minutes_per_txn: Optional[float] = None,
              exception_minutes_per_item: Optional[float] = None, setup_hours: Optional[float] = None, baseline_minutes_per_exception: Optional[float] = None,
              hosting: str = "azure_small", ai: str = "offline", volume: Optional[int] = None):
    ov = {k: v for k, v in dict(staff_hourly_cad=staff_hourly_cad, baseline_minutes_per_txn=baseline_minutes_per_txn,
                                 exception_minutes_per_item=exception_minutes_per_item, setup_hours=setup_hours,
                                 baseline_minutes_per_exception=baseline_minutes_per_exception).items() if v is not None}
    with open_ws(ws) as conn:
        return {**service.economics(conn, ov, hosting, ai, volume), "benchmarks": service.benchmarks()}


@app.get("/api/health")
def health():
    return {"ok": True, "storage": storage.backend().describe(), "version": app.version}


# ------------------------------------------------------------------ static web app

DIST = db.ROOT / "frontend" / "dist"
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")
    for sub in ("media", "brand"):   # animations (range requests for video seeking) and logo files
        if (DIST / sub).exists():
            app.mount(f"/{sub}", StaticFiles(directory=DIST / sub), name=sub)

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        f = DIST / path
        if path and f.is_file() and DIST in f.resolve().parents:
            return FileResponse(f)
        return FileResponse(DIST / "index.html")
