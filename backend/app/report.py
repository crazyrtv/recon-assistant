"""Visual reconciliation report: one self-contained HTML file (inline SVG charts, embedded logo).

Opens in any browser, prints cleanly to PDF, attaches to email / SharePoint.
"""
from __future__ import annotations

import base64
import html
import json
import math

from . import db, service
from .engine.evaluate import cases_from_run, evaluate
from .engine.statuses import STATUSES

LOGO = db.ROOT / "frontend" / "public" / "brand" / "wateraid-logo.png"
TONE = {"good": "#0ca30c", "info": "#2a78d6", "warning": "#c98500", "serious": "#d9622c", "critical": "#d03b3b"}
STATUS_TONE = {"MATCHED": "good", "MATCHED_TIMING": "good", "IN_TRANSIT": "info", "DUPLICATE": "warning", "REFUND": "serious", "FX": "serious",
               "FEE_ANOMALY": "serious", "DEPOSIT_VARIANCE": "serious", "PAYOUT_VARIANCE": "serious", "GL_ISSUE": "serious", "AMBIGUOUS": "serious"}


def trigger_label(t: str | None) -> str:
    t = t or "manual"
    if t.startswith("schedule:"):
        return f"scheduled · {t.split(':', 1)[1]}"
    if t.startswith("adhoc:"):
        return f"run now · {t.split(':', 1)[1]}"
    return {"adhoc": "run now", "upload": "after upload", "manual": "manual"}.get(t, t)


def esc(x) -> str:
    return html.escape(str(x if x is not None else ""))


def money(v, dp=2) -> str:
    if v is None:
        return "-"
    return f"{'-' if v < 0 else ''}${abs(v):,.{dp}f}"


def gauge(score: int, label: str) -> str:
    r, cx, cy = 70, 90, 90
    a = math.pi * (1 - score / 100)
    x, y = cx + r * math.cos(a), cy - r * math.sin(a)
    col = TONE["good"] if score >= 95 else "#2a78d6" if score >= 75 else TONE["warning"] if score >= 40 else TONE["critical"]
    return f"""<svg viewBox="0 0 180 110" width="220"><path d="M20 90 A70 70 0 0 1 160 90" fill="none" stroke="#ecebe7" stroke-width="14" stroke-linecap="round"/>
<path d="M20 90 A70 70 0 0 1 {x:.1f} {y:.1f}" fill="none" stroke="{col}" stroke-width="14" stroke-linecap="round"/>
<text x="90" y="80" text-anchor="middle" font-size="30" font-weight="700" fill="#0b0b0b">{score}</text>
<text x="90" y="102" text-anchor="middle" font-size="11" fill="#52514e">{esc(label)}</text></svg>"""


def hbars(rows: list[tuple[str, float, str, str]], width=520, unit=lambda v: f"{v:,.0f}") -> str:
    """rows: (label, value, colour, hover text). Thin bars, labels in ink, value at the end."""
    if not rows:
        return "<p class='muted'>None.</p>"
    m = max(abs(v) for _, v, _, _ in rows) or 1
    h = 24 * len(rows) + 8
    out = [f'<svg viewBox="0 0 {width} {h}" width="100%" role="img">']
    for i, (lab, v, col, tip) in enumerate(rows):
        y = 8 + i * 24
        w = max(2, (width - 260) * abs(v) / m)
        out.append(f'<g><title>{esc(tip)}</title><text x="170" y="{y + 12}" text-anchor="end" font-size="11" fill="#52514e">{esc(lab)}</text>'
                   f'<rect x="178" y="{y + 3}" width="{w:.1f}" height="12" rx="4" fill="{col}"/>'
                   f'<text x="{178 + w + 6:.1f}" y="{y + 13}" font-size="11" fill="#0b0b0b">{esc(unit(v))}</text></g>')
    out.append("</svg>")
    return "".join(out)


def waterfall(steps: list[dict], bank_total: float, width=560) -> str:
    items = [s for s in steps if abs(s["amount"]) > 0.004]
    rows = items + [{"label": "Bank statement", "amount": bank_total, "total": True}]
    top = max([sum(s["amount"] for s in items[: i + 1]) for i in range(len(items))] + [bank_total, 1])
    h = 26 * len(rows) + 10
    x0, span = 210, width - 300
    sc = lambda v: x0 + span * v / top
    out = [f'<svg viewBox="0 0 {width} {h}" width="100%" role="img">']
    run = 0.0
    for i, s in enumerate(rows):
        y = 8 + i * 26
        if i == 0 or s.get("total"):
            a, b, col = 0, s["amount"], "#2a78d6"
            run = s["amount"] if i == 0 else run
        else:
            a, b = run, run + s["amount"]
            col = "#1baf7a" if s["amount"] >= 0 else "#eb6834"
            run = b
        lo, hi = sorted((a, b))
        out.append(f'<g><title>{esc(s["label"])}: {money(s["amount"])}</title>'
                   f'<text x="{x0 - 8}" y="{y + 13}" text-anchor="end" font-size="11" fill="#52514e">{esc(s["label"])}</text>'
                   f'<rect x="{sc(lo):.1f}" y="{y + 4}" width="{max(2, sc(hi) - sc(lo)):.1f}" height="12" rx="4" fill="{col}"/>'
                   f'<text x="{sc(hi) + 6:.1f}" y="{y + 14}" font-size="11" fill="#0b0b0b">{money(s["amount"], 0)}</text></g>')
    out.append("</svg>")
    return "".join(out)


def change_text(changes: list[dict]) -> str:
    return "; ".join(f"{c['path']}: {c['old']} → {c['new']}" for c in changes[:3])


def build(conn) -> str:
    """Audit report: does the bank reconcile, from which files, who decided what, under which rules, and is the trail intact."""
    ov = service.overview(conn)
    if not ov["run"]:
        return "<html><body><p>No reconciliation has been run yet.</p></body></html>"
    r, st = ov["run"], ov["stats"]
    br = st["bridge"]
    ok = abs(br["unexplained"]) < 0.005
    logo = f'<img src="data:image/png;base64,{base64.b64encode(LOGO.read_bytes()).decode()}" alt="WaterAid" height="38">' if LOGO.exists() else "<b>WaterAid</b>"
    matched = sum(v["count"] for k, v in st["by_status"].items() if k in ("MATCHED", "MATCHED_TIMING"))
    files = db.rows(conn, """SELECT file_name, sheet, MAX(source_type) source_type, SUM(rows_new) rows_new, file_sha256, MIN(imported_at) at
                             FROM import_batch GROUP BY file_name, sheet, file_sha256 ORDER BY MIN(imported_at)""")
    file_rows = "".join(f"<tr><td>{esc(f['file_name'])}</td><td>{esc(f['sheet'])}</td><td>{esc(f['source_type'])}</td><td class='n'>{f['rows_new']:,}</td>"
                        f"<td class='mono'>{esc((f['file_sha256'] or '')[:16])}</td><td class='muted'>{esc((f['at'] or '')[:16].replace('T', ' '))}</td></tr>" for f in files)
    rev = db.rows(conn, "SELECT action, basis, reviewer, COUNT(*) n FROM review GROUP BY action, basis, reviewer")
    kinds = {"accept": "Confirmed", "correct": "Corrected", "reject": "Sent back"}
    by_kind = {}
    by_person = {}
    for x in rev:
        k = "Approved in one click" if x["basis"] == "bulk" else kinds.get(x["action"], x["action"])
        by_kind[k] = by_kind.get(k, 0) + x["n"]
        by_person[x["reviewer"]] = by_person.get(x["reviewer"], 0) + x["n"]
    kind_rows = "".join(f"<tr><td>{esc(k)}</td><td class='n'>{v:,}</td></tr>" for k, v in by_kind.items()) or "<tr><td colspan=2>No decisions recorded yet.</td></tr>"
    person_rows = "".join(f"<tr><td>{esc(k)}</td><td class='n'>{v:,}</td></tr>" for k, v in sorted(by_person.items(), key=lambda kv: -kv[1]))
    changes = db.rows(conn, """SELECT at, reviewer, case_key, action, original_status, final_status, reason FROM review
                               WHERE action IN ('correct','reject') ORDER BY id DESC LIMIT 40""")
    label = lambda c: STATUSES.get(c, {}).get("label", c or "-")
    change_rows = "".join(f"<tr><td class='muted'>{esc(x['at'][:10])}</td><td>{esc(x['reviewer'])}</td><td class='mono'>{esc(x['case_key'].replace('REF:', ''))}</td>"
                          f"<td>{esc(label(x['original_status']))} → {esc(label(x['final_status']) if x['action'] == 'correct' else 'sent back')}</td>"
                          f"<td class='small'>{esc(x['reason'])}</td></tr>" for x in changes)
    versions = service.rules_overview(conn)["versions"]
    rule_rows = "".join(f"<tr><td><b>v{v['version']}</b></td><td class='muted'>{esc(v['created_at'][:10])}</td><td>{esc(v['note'])}</td>"
                        f"<td>{esc(v['approved_by'] or v['created_by'])}</td><td class='small'>{esc(change_text(v['changes']))}</td></tr>"
                        for v in versions)
    still = sorted(((v["label"], v["count"], v["amount_cad"]) for k, v in st["by_status"].items() if v["category"] != "matched"), key=lambda x: -x[1])
    open_rs = db.one(conn, "SELECT COUNT(*) n FROM recon_case WHERE run_id=? AND review_state IN ('pending','rejected') AND category != 'matched'", (r["id"],))["n"]
    still_rows = "".join(f"<tr><td>{esc(l)}</td><td class='n'>{n}</td><td class='n'>{money(a)}</td></tr>" for l, n, a in still) or "<tr><td colspan=3>Nothing open.</td></tr>"
    integ = db.verify_audit(conn)
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Reconciliation audit report - {esc(r['period_start'])} to {esc(r['period_end'])}</title>
<style>
body{{font-family:Inter,ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif;color:#0b0b0b;background:#fcfcfb;margin:0}}
.page{{max-width:1040px;margin:0 auto;padding:32px}} h1{{font-size:22px;margin:0}} h2{{font-size:15px;margin:28px 0 10px;border-bottom:1px solid #e7e6e2;padding-bottom:6px}}
.muted{{color:#52514e;font-size:12px}} .small{{font-size:11px;color:#52514e}} .mono{{font-family:ui-monospace,Menlo,monospace;font-size:11px}}
.head{{display:flex;justify-content:space-between;align-items:flex-start;gap:20px}} .grid{{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}}
.tile{{background:#fff;border:1px solid #e7e6e2;border-radius:12px;padding:12px 14px;border-left:4px solid var(--c)}} .tile b{{display:block;font-size:22px;margin-top:4px}}
.row{{display:grid;grid-template-columns:1fr 1fr;gap:18px}} .card{{background:#fff;border:1px solid #e7e6e2;border-radius:12px;padding:14px}}
table{{width:100%;border-collapse:collapse;font-size:12px}} td,th{{padding:6px 8px;border-bottom:1px solid #efeeea;text-align:left;vertical-align:top}} th{{font-size:10px;text-transform:uppercase;color:#8a8985}}
.n{{text-align:right;font-variant-numeric:tabular-nums}} .stamp{{display:inline-block;padding:8px 14px;border-radius:10px;font-weight:600;font-size:13px}}
.sign{{margin-top:34px;display:flex;gap:40px}} .sign div{{flex:1;border-top:1px solid #0b0b0b;padding-top:6px;font-size:12px}}
@media print{{body{{background:#fff}} .page{{padding:0}} .card,.tile{{break-inside:avoid}}}}
</style></head><body><div class="page">
<div class="head"><div>{logo}<h1 style="margin-top:10px">Donation reconciliation - audit report</h1>
<div class="muted">Period {esc(r['period_start'])} → {esc(r['period_end'])} · bank data up to {esc(r.get('as_of') or r['period_end'])} · run #{r['id']} ({esc(trigger_label(r.get('trigger')))}) · rules v{r['ruleset_version']} · generated {esc(db.now()[:16].replace('T', ' '))} UTC</div></div>
<div class="stamp" style="background:{'#0ca30c1a' if ok else '#d03b3b1a'};color:{'#086b08' if ok else '#a32626'}">{'Bank statement fully explained' if ok else 'Bank statement NOT fully explained'}</div></div>

<div class="grid" style="margin-top:18px">
<div class="tile" style="--c:#2a78d6">Received in the bank<b>{money(br['bank_total'])}</b><span class="muted">CAD, per the bank statement</span></div>
<div class="tile" style="--c:#0ca30c">Explained by records<b>{money(br['computed'])}</b><span class="muted">gifts, fees, refunds, timing</span></div>
<div class="tile" style="--c:{'#0ca30c' if ok else '#d03b3b'}">Unexplained<b>{money(br['unexplained'])}</b><span class="muted">difference to the bank</span></div>
<div class="tile" style="--c:#6250d6">Items reconciled<b>{st['cases']:,}</b><span class="muted">{matched / max(st['cases'], 1):.0%} matched by the rules · {open_rs} still open</span></div>
</div>

<h2>Every bank dollar explained (CAD)</h2><div class="card">{waterfall(br['steps'], br['bank_total'], width=900)}</div>

<h2>Source files reconciled</h2><div class="card"><table><tr><th>File</th><th>Sheet</th><th>Type</th><th class="n">Rows</th><th>Fingerprint (SHA-256)</th><th>Imported</th></tr>{file_rows}</table>
<p class="small">Each original row is stored unchanged with its file, sheet and row number; re-sent files are recognised by content and never counted twice.</p></div>

<div class="row"><div><h2>Decisions recorded</h2><div class="card"><table><tr><th>Decision</th><th class="n">Items</th></tr>{kind_rows}</table></div></div>
<div><h2>Decided by</h2><div class="card"><table><tr><th>Person</th><th class="n">Decisions</th></tr>{person_rows or '<tr><td colspan=2>-</td></tr>'}</table></div></div></div>

<h2>Corrections and items sent back</h2><div class="card"><table><tr><th>Date</th><th>By</th><th>Item</th><th>Change</th><th>Reason</th></tr>{change_rows or '<tr><td colspan=5>None.</td></tr>'}</table></div>

<h2>Rules in effect, and every change</h2><div class="card"><table><tr><th>Version</th><th>Date</th><th>Change</th><th>By</th><th>What changed</th></tr>{rule_rows}</table></div>

<div class="row"><div><h2>Still open at the time of this report</h2><div class="card"><table><tr><th>Outcome</th><th class="n">Items</th><th class="n">CAD</th></tr>{still_rows}</table></div></div>
<div><h2>Integrity of the audit trail</h2><div class="card"><p style="margin:0"><b style="color:{'#086b08' if integ['ok'] else '#a32626'}">{'Verified' if integ['ok'] else 'FAILED'}</b> - {integ['entries']:,} entries, each chained to the one before by a SHA-256 hash, so any later edit would show.</p>
<p class="mono" style="margin:8px 0 0">chain head {esc((integ.get('head') or '')[:32])}</p></div></div></div>

<p class="small" style="margin-top:20px">Prepared by the Donation Reconciliation Assistant. The rules suggest; every problem item and every match at or above the sign-off value was decided by a named person, and every decision above is in the tamper-proof audit trail.</p>
<div class="sign"><div>Reviewed by</div><div>Approved by</div><div>Date</div></div>
</div></body></html>"""
