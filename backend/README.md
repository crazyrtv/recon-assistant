# Backend code map

```
app/
  config.py        every setting (env vars) in one place
  logs.py          logging: text or JSON lines, with workspace / run context
  storage/         database interface + SQLite and PostgreSQL implementations  <- swap the database here
  db.py            schema, migrations, audit hash chain, small query helpers
  importer.py      read xlsx/csv exports, detect their type, keep originals, skip re-imports, supersede corrected rows
  engine/
    records.py     load + normalise references + detect repeated rows
    matcher.py     the linking layers (reference -> payout id -> typo -> name -> amount -> batch totals)
    classify.py    checks, outcome, confidence, explanation
    anomaly.py     fraud / error signals
    playbook.py    item-by-item "what to do" checklists
    learner.py     calibration + rule proposals from reviewer decisions
    evaluate.py    accuracy against an answer key
    ai/            AI assist: core.py (when/how it is used) + providers.py (offline, local Llama, Claude, Bedrock, OpenAI-compatible)  <- add a model here
    reconcile.py   run the engine, store a run, carry decisions forward, digest of changes
  service.py       application use-cases used by the API (reviews, assignment, rules, economics...)
  closing.py       month-end checklist, period lock, close / auditor packs, registers
  risk.py          risk & fraud overview
  report.py        visual HTML report
  scheduler.py     daily / custom schedules and the inbox  <- replace with an external scheduler if hosting needs it
  main.py          HTTP API (FastAPI) + serves the web app
```

Rules of thumb: the engine never touches HTTP; the API never contains business rules; SQL stays in the portable subset
(`?` placeholders, `ON CONFLICT` upserts) so both databases run the same code (`tests/test_postgres.py`).
