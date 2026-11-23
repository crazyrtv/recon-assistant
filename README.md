<img src="frontend/public/brand/wateraid-logo.png" height="40" alt="WaterAid">

# Donation Reconciliation Assistant: WaterAid Canada

Drop in the day's exports: donations, Stripe, bank and ledger. The assistant checks that every gift was charged, reached the bank and was booked in the ledger, exact to the cent. You get a short to-do list with the reason for each item and what to do about it. Rules come first. AI helps only on items the rules can't settle, and a person always decides.

**36-second walkthrough:** [frontend/public/media/user-flow.mp4](frontend/public/media/user-flow.mp4), also slide 1 of the in-app Presentation.

## 1. Run it on your laptop (about 5 minutes)

**You need:** **Python 3.10 or newer.**
- Mac: `brew install python@3.12`, or use [python.org](https://www.python.org/downloads/). The Python that ships with macOS (3.9) is too old.
- Windows: [python.org](https://www.python.org/downloads/), and tick **"Add to PATH"** while installing.

The web pages come pre-built in `frontend/dist/`, so Node.js is only needed if that folder is missing.

**Mac / Linux**
```bash
cd recon-assistant
./run.sh
```
Open **http://127.0.0.1:8000**. The first start sets up Python packages in `.venv/` (about a minute); after that it starts in seconds.

**Windows**: double-click `run.bat`, or in PowerShell / Command Prompt:
```powershell
cd recon-assistant
.\run.bat
```
(Manual steps if you prefer: `py -3.12 -m venv .venv`, `.venv\Scripts\pip install -r requirements.txt`, `.venv\Scripts\uvicorn backend.app.main:app --host 127.0.0.1 --port 8000`.)

**Docker** (written for hosting): `docker compose up --build`, then open http://127.0.0.1:8000.

**To stop:** Ctrl + C. **To start over:** delete `data/workspaces/`.

No login, no API keys and no internet are needed. Everything runs on your laptop and is only reachable from it.

| If you see… | Do this |
|---|---|
| `Python 3.10 or newer is needed` | Install Python 3.12 (above) and run `./run.sh` again |
| pip errors such as `anthropic>=1.0 not found` | The Python is too old: delete `.venv/`, then run `PYTHON=python3.12 ./run.sh` |
| `Address already in use` | Something else uses port 8000: run `PORT=8010 ./run.sh` and open http://127.0.0.1:8010 |
| `Permission denied: ./run.sh` | `chmod +x run.sh` |
| Windows: `'py' is not recognized` | Reinstall Python from python.org and tick "Add to PATH" (and the "py launcher") |
| The presentation video does not play | Check that `frontend/dist/media/user-flow.mp4` exists; slide 1 falls back to the live animation if not |
| A blank page | Check that `frontend/dist/index.html` exists. If not, install Node.js 18+ and run `./run.sh` again; it builds the pages |

## 2. Try it with the team demo file (15 minutes)

1. Click **+ New** (next to the workspace name at the top) to create an empty workspace, e.g. `my-test`.
2. On **Files & runs**, click *Download the team demo file*. Drop `WaterAid_Team_Demo.xlsx` on the upload area. It reconciles straight away.
3. Open **Review queue** and search for any reference from `DEMO_GUIDE.md` (e.g. `PAY220`).

The workbook has 33 cases, one for every outcome:
- clean matches and timing differences;
- missing deposits, donations and processor records;
- wrong amounts, refunds, chargebacks, duplicates and double charges;
- two donors who could be the same deposit (Ask AI);
- card testing;
- **teach-once** cases: fix one item and its twin fixes itself;
- batch payouts and FX evidence;
- unreadable data.

The guide includes a 15-minute demo script. Use a fresh workspace per person, so one person's Teach decisions don't change what the next person sees.

**Two-day demo** (*Files & runs → Two-day demo*). It covers stock gifts, an FX teach and late money:
1. Upload `Day1_Sources.xlsx`. You'll see matches (one-click and sign-off), gifts of shares as **Stock Gift – Pending Bank**, gifts in transit, a missing deposit, and three GBP gifts.
2. Teach one GBP gift. The other two match.
3. Upload `Day2_Sources.xlsx`, which holds only bank and ledger lines. The share sales match at whatever price they sold for, and the late deposits clear.

The included guide shows each item at every step.

Other practice sets on the same page:
- **Learn the tool:** one example per outcome, as 4 CSV files.
- **See a rule being learned:** 5 gifts.
- **4-day walkthrough:** 16 files, uploaded one day at a time.

## 3. Using it day to day

| Page | What it is for |
|---|---|
| **Today** | The piles: *To investigate*; *To sign off* (matched, but needs a second look: $500+ or a small gap in the evidence); *Approve in one click* (matched, every check passed); *Rules learned*. Plus where the money went and problems by type. |
| **Review queue** | Everything still open, most urgent first. Open an item to see the trace (gift → Stripe → bank → ledger), what's wrong, and what to do. Then **Confirm**, **Correct it** or **Reject**, with a reason. |
| **Files & runs** | Upload files, or point it at your **OneDrive folder** (the one the OneDrive app syncs to your laptop): every run imports new files from it. Plus the schedules (daily at 06:00; or press **Run now**) and import history. |
| **Risk & fraud** | Fraud and error patterns, each with *what it looks like* and *what to do*, and the riskiest items first. |
| **Donors** | Recurring and trusted donors from their gift history, with a download for stewardship calls. |
| **Audit report** | The audit report: every bank dollar explained (waterfall), source files with fingerprints, every decision and correction, rule changes, open counts, integrity check, sign-off lines. Print to PDF. |
| **All records** | Every imported row (gifts, Stripe, bank, ledger), with the file and row it came from. |
| **Rules & learning** | The rules in plain words. Change any value, or tick **Teach** on a decision: the rule applies straight away, similar items are re-checked, and **Undo** is one click. |
| **Audit trail** | Every action in plain words: who, when and why. Tamper-proof. |
| **Presentation** | Four slides: the 36-second walkthrough video, impact targets (545 hours freed, 68% less review time, C$0.17 per transaction), time saved per kind of item, and operating cost vs. value over five years. Arrow keys to move, F for full screen. |

**Teach:** when an item is normal for your organisation (e.g. Stripe charges 3.5% on international cards, or a GBP rate), confirm it with **Teach** ticked. The rule is learned and every similar item is fixed at once, and in every later run. If nothing can be learned, the message says why. For example, an FX rate marked *not approved* in the FX rates file can't be approved by a decision: fix it in the file and run again.

**Tour** (top bar) replays a one-minute guided tour. **What do these mean?** (queue and item pages) explains every outcome and confidence level: *Certain* = 100%, *Very likely* 90–99%, *Likely* 70–89%, *Unsure* below 70%.

## 4. What it checks

- **Every payment:** gift ↔ Stripe charge (fee 3%) ↔ bank deposit ↔ ledger revenue and fee lines, linked by payment reference.
  - Formatting differences in references are ignored.
  - With no reference, it falls back to name and amount, then amount and date.
- **Timing:** Stripe money normally arrives within 2 days. Three days is still normal but flagged as a timing difference; later than that is investigated.
- **Exact cents:** even a one-cent difference goes to a person. The allowance can be changed on Rules.
- **Batch payouts** (Payouts / PayoutItems sheets): each charge is listed once, items add up to the payout, and the deposit equals the payout. The ledger may post the payout as one line.
- **Foreign currency:**
  - **With an FX rates sheet**, a conversion must cite an approved rate for the right currency pair, dated on the payout date, applied exactly. The payout must equal `round-half-up(source net × rate − conversion fee)` to the cent. Wrong, inverted, stale, unapproved or missing rates are each named.
  - **Without an FX rates sheet**, confirm one gift per currency pair with **Teach**. That rate (±3%, 45 days either side) is then used for the rest.
- **Gifts of shares** (channel *Stock*): receipted at fair market value on the gift date. They show as *Stock Gift – Pending Bank* until the broker's sale proceeds arrive, then match by reference at any sale price; the gain or loss must be booked to *Gain/Loss on Sale of Securities*.
- **Unreadable values** (e.g. 30 February, or text instead of an amount) become **Invalid Source Data**. They are never guessed.
- **Re-sent or corrected files:** identical rows are skipped, and a corrected row replaces the old one, which is kept for audit. Two different files with the same name are both kept.
- **Risk signals** show on the item: card testing, possible double charge, quick large refund, refund larger than the gift, FX rate far off, unusual amounts. High-risk items are never one-click.

## 5. AI: what it does and what it sees

- **The rules do the matching.** AI is only used when you click **Ask AI** on a hard item. It gives the likely cause, up to 3 reasons and up to 3 checks. Its confidence is capped at 60%, and you decide.
- **Which AI:** *Automatic* (the default) picks the first that's available:
  1. the Claude API, if `ANTHROPIC_API_KEY` is set;
  2. the **Claude Code session signed in on this laptop** (the `claude` command), which runs with no tools and sees only that item, at about 2 cents a question;
  3. a free built-in helper that never leaves the laptop.

  To pin a provider (local Llama via Ollama, Azure OpenAI, Bedrock...), set it in `.env` - see `.env.example`.
- **What it sees:** only that one item's records (dates, amounts, fees, references, donor name, description) and the checks that failed. Never your files, never other gifts.

## 6. Security and privacy

- There are **no credentials in the code**. Optional keys are read from environment variables and are never stored, logged or shown.
- The server listens on `127.0.0.1` only. The pilot has no sign-in: put it behind Microsoft Entra ID before hosting it for a team (see [docs/SETUP.md](docs/SETUP.md)).
- `.env`, databases, logs and archives are git-ignored. Every bundled file is the challenge sample or synthetic; there are no real donors.

## 7. Settings (all optional)

Copy `.env.example` to `.env`. The common ones:

| Setting | Default | What it does |
|---|---|---|
| `RECON_TEAM_MODE` | `0` | `1` = several people, with roles, assignments, and a manager approving rule changes |
| `RECON_USER_NAME` | `Finance Manager` | Your name in the audit trail |
| `ANTHROPIC_API_KEY` | – | Use the Claude API for **Ask AI** |
| `RECON_AI_SESSION` | `1` | `0` = never use the laptop's Claude Code session |
| `DATABASE_URL` | SQLite in `data/workspaces/` | `postgresql://…` to run on PostgreSQL |
| `RECON_TZ` | `America/Toronto` | Time zone for schedules |
| `PORT` | `8000` | Port for `./run.sh` |

## 8. For developers

```
backend/app/        FastAPI app: importer, service, scheduler, storage (SQLite / PostgreSQL)
backend/app/engine/ matcher, classify (checks + outcomes), learner (Teach -> rules), playbook (what to do), ai/
frontend/src/       React + Vite UI   (frontend/dist = built copy that the server serves)
scripts/            make_team_demo.py, make_learning_files.py, benchmark.py, bench_v3.py, ui_smoke.py
data/               sample, practice and demo files   (data/workspaces = your databases, git-ignored)
docs/               WORKFLOW, SETUP, DESIGN, ARCHITECTURE (Microsoft / AWS), RESULTS
```

| Task | Command |
|---|---|
| Run the tests | `.venv/bin/python -m pytest backend/tests -q` (32 tests; the PostgreSQL test runs only if `pgserver` is installed) |
| Click through every page | `.venv/bin/python scripts/ui_smoke.py` (with the app running; needs `pip install playwright` and Chrome) |
| Rebuild the demo file | `.venv/bin/python scripts/make_team_demo.py` (checks all 33 cases against the engine) |
| Accuracy at scale | `.venv/bin/python scripts/benchmark.py 1000 3000` |
| A1 benchmark v3 sanity check | `.venv/bin/python scripts/bench_v3.py <benchmark inputs folder>` |
| Rebuild the web pages after UI changes | `cd frontend && npm install && npm run build` |

Results on the A1 benchmark v3 inputs (there is no answer key, so these are sanity checks, not scores):
- **evaluation_challenge:** 0 false automatic matches.
- **currency_evaluation:** exactly the 160 eligible payouts auto-matched, and each of the 8 FX error families caught for its own reason.
- **Speed:** about 4 seconds for 1,000 payouts.

Docs: [WORKFLOW](docs/WORKFLOW.md) (the daily routine) · [SETUP](docs/SETUP.md) (hosting, schedules, inbox) · [DESIGN](docs/DESIGN.md) (matching, scoring, learning) · [ARCHITECTURE](docs/ARCHITECTURE.md) (on Microsoft tools) · [ARCHITECTURE_AWS](docs/ARCHITECTURE_AWS.md) · [RESULTS](docs/RESULTS.md)
