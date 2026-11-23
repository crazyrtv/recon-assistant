# Setup and operations manual

## Local / pilot (one finance laptop or a small VM)
Requirements: Python 3.10+, Node 18+ (only to build the web app once).

```bash
./run.sh                      # http://127.0.0.1:8000 (binds to localhost only)
```
- Data lives in `data/workspaces/<name>.db` (SQLite; one file per workspace / entity / year). Back it up like any finance file.
- Users are selected in the top-right picker in the prototype. Production identity comes from Entra ID (below).
- AI provider: *Data & imports → AI assist provider* (approvers only).
  - `offline`: default, no network.
  - `anthropic`: set `ANTHROPIC_API_KEY` on the server.
  - `bedrock`: uses the server's AWS credentials and region.

## Production on WaterAid's Microsoft stack

| Need | Microsoft component | How |
|---|---|---|
| Hosting | Azure App Service (Linux, Python) or Azure Container Apps | Deploy the repo; start command `uvicorn backend.app.main:app --host 0.0.0.0 --port 8000`. Build `frontend/dist` in CI. |
| Sign-in & roles | Microsoft Entra ID (App Service Authentication, "Easy Auth") | Require sign-in for all routes. Map the Entra groups *Finance-Reviewers* and *Finance-Approvers* to the `reviewer` / `approver` roles (replace `service.USERS` with the `X-MS-CLIENT-PRINCIPAL` header). Anonymous access must be denied before any data is uploaded. |
| Storage | Azure Files (pilot, SQLite) → Azure SQL (scale) | Point `RECON_WORKSPACES` at the mounted share. For multi-user scale, port `db.py` to Azure SQL (the schema is plain SQL). |
| Export drop | SharePoint / OneDrive folder | Power Automate flow: "When a file is created in /Reconciliation/Exports" → HTTP POST to `/api/imports?ws=<entity>` with the file → POST `/api/runs`. |
| Notifications | Teams | Power Automate: after the run, post "*n* exceptions waiting, CAD *x*" to the Finance channel with a link to the queue. |
| Month-end pack | Excel | `/api/export.xlsx` → save to the SharePoint close folder. |
| Secrets | Azure Key Vault | API keys (if an LLM provider is enabled) via App Service Key Vault references. |
| Backups | Azure Backup / Files snapshots | Daily. The audit chain lets anyone verify a restore has not been altered. |

Network: keep the app private (Entra-protected, or a private endpoint). The database is never exposed directly.

## Continuity (staff turnover)
- No code changes for routine tuning. Fee schedules, settlement windows, tolerances, sign-off value and aliases are rule-set settings, changed through proposals with approval and full history.
- New processors or channels: add a channel entry and fee / settlement profile via *Propose a change* (or `engine/params.py` defaults). Header aliases for new export formats live in `importer.FIELD_ALIASES`.
- Everything the tool concluded is explained in the item and stored in the export, so a successor can follow last month's reasoning.
- `pytest` and `scripts/benchmark.py` give a quick health check after any change.

## Operating checklist (monthly)
1. Exports in → **Run** → Unexplained = $0.00.
2. Exceptions reviewed; sign-offs approved; bulk approved.
3. Rule proposals decided (approver).
4. Export pack + summary saved; audit integrity verified.

## Useful scripts
| Script | Purpose |
|---|---|
| `scripts/benchmark.py [sizes...]` | Generate and reconcile synthetic months; writes `data/benchmarks.json`. |
| `scripts/demo_learning.py <ws>` | Drives the learning loop through the API for a demo. |
| `scripts/diagnose.py <n> <seed>` | Lists answer-key mismatches for a synthetic month. |

## API (selected)
`GET /api/overview` · `POST /api/runs` · `GET /api/cases?route=&status=&state=&q=&flag=` · `GET /api/cases/{id}` · `POST /api/cases/{id}/review` · `POST /api/cases/bulk-accept` · `POST /api/cases/{id}/ai` · `POST /api/imports` · `GET /api/rules` · `POST /api/rules/proposals/{id}/backtest|decide` · `POST /api/rules/rollback` · `GET /api/accuracy` · `GET /api/summary(.md)` · `GET /api/export.xlsx` · `GET /api/audit` · `GET /api/economics`. Workspace via the `X-Workspace` header or `?ws=`.

## Schedules, inbox and daily files
- Every workspace starts with **Daily reconciliation, 06:00 Toronto time** (`RECON_TZ` changes the zone). Add or edit schedules on *Files & runs*: daily at a time on chosen weekdays, or every N hours.
- **Inbox:** `data/inbox/<workspace>/` (`RECON_INBOX` changes the root). Files are imported in arrival order, then moved to `processed/` with a timestamp. A file that fails stays in the inbox, and the failure is logged in the audit trail.
- Automated feeds can `POST /api/inbox` (multipart files) to queue files for the next run, or `POST /api/imports?run=1` to import and reconcile at once.
- **Daily cumulative exports** are expected. Identical rows are skipped. A row whose ID already exists with different values replaces the old one (`active=0`, `superseded_by`), and the old one is kept for audit.
- **Cut-off:** a deposit is only "missing" if it was due before the last date the bank file covers. Otherwise it is "In Transit / Not Yet Due".
- Turn the background scheduler off with `RECON_SCHEDULER=0` (e.g. when an external scheduler such as EventBridge calls `POST /api/schedules/{id}/run`).

## Several people at once
- One writer at a time per workspace (process lock + SQLite WAL with a 30 s busy timeout). Reads are concurrent.
- **Optimistic check on decisions:** the screen sends what it saw. If someone else decided the item in the meantime, the API returns *409* with who decided and when.
- If a scheduled run happens while an item is open, the decision is applied to the same item in the new run, provided its records are unchanged. Otherwise the reviewer is asked to reopen it.
- **Presence:** the item page shows who else has it open (heartbeat every 15 s).
- **Assignments** are stored by item key, so they survive re-runs. Managers can assign anyone and share work out automatically. Associates can take unassigned items or release their own.
- For many concurrent users, run the API on Azure SQL / Aurora PostgreSQL with row versioning (see `ARCHITECTURE_AWS.md`).

## Recording the animations
`.venv/bin/python scripts/record_diagrams.py` (app running, Chrome installed) writes `user-flow` and `aws-architecture` as GIF and MP4 into `frontend/public/media` and `frontend/dist/media` (the docs link to the first).


## Storage: SQLite or PostgreSQL
- Default: `DATABASE_URL=sqlite:///data/workspaces`, one file per workspace.
- PostgreSQL: `DATABASE_URL=postgresql://user:pass@host:5432/db`, one schema (`ws_<name>`) per workspace. Install `psycopg[binary]`.
- The app talks to `storage.Connection` only (`backend/app/storage/`). Application SQL stays in the portable subset; the Postgres backend translates placeholders, `LIKE` and the DDL.
- `backend/tests/test_postgres.py` runs the full flow on an embedded PostgreSQL 16 (`pip install pgserver`).

## Logs
- Lines go to stdout and `data/logs/recon.log` (rotating). `RECON_LOG_JSON=1` gives JSON lines for Azure Monitor / CloudWatch.
- At `INFO`, each run logs:
  - records loaded and repeated rows excluded;
  - links made by each rule;
  - outcomes and routes;
  - the unexplained amount;
  - every decision;
  - every import with new / already-seen / corrected row counts.
- `RECON_LOG_LEVEL=DEBUG` adds one line per item: outcome, confidence, band, route, linking rule and signals.

```
INFO  recon.engine.match linked 103 records into 20 chains | by rule: {'ref_exact': 98, 'duplicate': 5} | payout/batch groups: 0 | ...
INFO  recon.engine.run   classified 20 items in 3 ms (cut-off 2026-09-30) | {'DUPLICATE': 5, 'MATCHED': 5, ...} | routes {...} | unexplained 0.00
INFO  recon.service      decision on REF:PAY9021: accept -> REFUND by Alex Rivera (individual)
```

## AI providers
Choose one on *Files & runs → AI assist provider*, or set `ai.provider`:

| Provider | Setting |
|---|---|
| Built-in | `offline` |
| Llama via Ollama | `local` (`local_url`, `local_model`) |
| Claude | `anthropic` (`ANTHROPIC_API_KEY`) |
| Claude on Bedrock | `bedrock` |
| Any OpenAI-compatible server | `openai_compatible` (`oc_url`, `oc_model`, key in `AI_API_KEY`) |

If a provider is unreachable, the built-in helper answers and the error is logged.

## Containers
`Dockerfile` (web build + Python runtime, non-root, health check) and `docker-compose.yml` (profiles: `postgres`, `llama`), configured through `.env` (see `.env.example`). Note: these were written for hosting but not built here, because Docker isn't installed in this environment.
