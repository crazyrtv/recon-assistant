"""Turn a linked chain into a reviewable case: checks, status, confidence, explanation.

Every conclusion is backed by a *check* (expected vs actual, pass / warn / fail),
and the confidence score is the product of an explicit, itemised calculation, so
nobody has to trust an unexplained number.
"""
from __future__ import annotations

import hashlib
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Callable, Optional

from . import playbook
from .matcher import METHOD_LABEL, METHOD_SCORE, Chain
from .params import fee_profile, settlement_for, money_tol
from .statuses import MATCHED_STATUSES, STATUSES

PENALTY = {"fail": 0.15, "warn": 0.06}
FLAG_PENALTY = {"high": 0.10, "medium": 0.04, "low": 0.0}


def money(x: Optional[float], ccy: str = "") -> str:
    if x is None:
        return "-"
    s = f"${abs(x):,.2f}"
    s = f"-{s}" if x < 0 else s
    return f"{s} {ccy}".strip()


SOURCE_NAME = {"gift": "donor system export", "proc": "processor (Stripe) export", "bank": "bank export", "gl": "ledger export"}


def half_up(x: Decimal) -> Decimal:
    return x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _dec(v) -> Decimal:
    return Decimal(repr(v)) if isinstance(v, float) else Decimal(str(v))


def review_payout(pid: str, bank, ctx: "Ctx") -> dict:
    """Check one payout end to end: its item list, its total, any currency conversion against the cited FX evidence,
    and the bank deposit. Exact cents throughout; a rate must come from approved evidence, never a guess."""
    P, book = ctx.params, ctx.book
    po = book.payouts[pid]
    items = book.items.get(pid, [])
    checks, story, trig = [], [], set()
    fx_ok, converted, rate = False, False, None

    def chk(cid, label, ok, detail, trigger, warn=False, exp=None, act=None):
        res = "pass" if ok else ("warn" if warn else "fail")
        _check(checks, cid, label, res, detail, exp, act, triggers=None if ok or warn else trigger)
        if not ok and not warn:
            trig.add(trigger)

    bad = {**po.get("bad", {}), **{f"item {i['nid']}.{k}": v for i in items for k, v in i.get("bad", {}).items()}}
    src_ccy, ccy = (po.get("source_currency") or po.get("currency")), po.get("currency")
    src_net, amount, fee = po.get("source_net"), po.get("amount"), po.get("conversion_fee") or 0.0
    if bad:
        chk("payout_data", "Payout record readable", False, "Unreadable values: " + ", ".join(f"{k} = '{v}'" for k, v in bad.items()), "INVALID_DATA")
    # 1. items
    ids = [i["stripe_id"] for i in items]
    dup = sorted({x for x in ids if ids.count(x) > 1})
    missing = [x for x in ids if x not in ctx.proc_by_nid]
    item_sum = round(sum(i["net"] or 0 for i in items), 2)
    chk("payout_items", "Payout lists each charge once", not dup, f"Charge {', '.join(dup)} is listed {max(ids.count(x) for x in dup)} times" if dup else f"{len(items)} item(s)", "PAYOUT_VARIANCE")
    if missing:
        chk("payout_members", "Every payout item is a known charge", False, f"Not in the processor export: {', '.join(missing[:5])}", "PAYOUT_VARIANCE")
    wrong = [i for i in items if i["stripe_id"] in ctx.proc_by_nid and abs((i["net"] or 0) - ctx.proc_by_nid[i["stripe_id"]].net) > 0.0049]
    if wrong:
        chk("payout_item_net", "Item amounts equal the charges' net", False,
            "; ".join(f"{i['stripe_id']}: item {i['net']:.2f} vs charge net {ctx.proc_by_nid[i['stripe_id']].net:.2f}" for i in wrong[:3]), "PAYOUT_VARIANCE")
    if any((i.get("currency") or src_ccy) != src_ccy for i in items):
        chk("payout_item_ccy", "Items are in the payout's source currency", False, "Mixed currencies inside one payout - unlike currencies are never added.", "PAYOUT_VARIANCE")
    if src_net is not None:
        chk("payout_source_net", "Payout source total equals its items", abs(item_sum - src_net) < 0.005,
            f"Items {money(item_sum, src_ccy)}, payout says {money(src_net, src_ccy)}", "PAYOUT_VARIANCE", exp=item_sum, act=src_net)
    # 2. conversion
    if src_ccy == ccy:
        if src_net is not None and amount is not None:
            chk("payout_amount", "Payout amount equals its source total", abs(amount - src_net) < 0.005,
                f"{money(src_net, src_ccy)} -> {money(amount, ccy)} (same currency, no conversion)", "PAYOUT_VARIANCE", exp=src_net, act=amount)
        if po.get("fx_rate_id") or fee:
            chk("payout_fx_unneeded", "No conversion on a same-currency payout", False,
                f"Cites rate {po.get('fx_rate_id') or '-'} / conversion fee {fee:.2f} although no conversion happened", "FX")
    else:
        converted = True
        fxid = (po.get("fx_rate_id") or "").upper()
        ev = book.fx.get(fxid, []) if fxid else []
        problems = []
        if not fxid:
            problems.append("no FX evidence is cited")
        elif not ev:
            problems.append(f"cited rate {fxid} is not in the FX evidence")
        elif len(ev) > 1:
            problems.append(f"rate {fxid} appears {len(ev)} times in the evidence")
        else:
            e = ev[0]
            rate = e["rate"]
            if e.get("bad"):
                trig.add("INVALID_DATA"); problems.append("the evidence row has unreadable values: " + ", ".join(f"{k} = '{v}'" for k, v in e["bad"].items()))
            if not e.get("approved") or not P["fx"].get("trust_uploaded_approvals", True):
                problems.append(f"rate {fxid} is not approved" if not e.get("approved") else "uploaded approvals are not trusted (policy)")
            if (e["from_ccy"], e["to_ccy"]) != (src_ccy, ccy):
                problems.append(f"evidence is for {e['from_ccy']}->{e['to_ccy']}, the payout is {src_ccy}->{ccy}")
            ar = po.get("applied_rate")
            if ar is None:
                problems.append("no applied rate on the payout")
            elif rate and abs(ar - rate) > 1e-9:
                inv = abs(ar * rate - 1) < 0.002
                problems.append(f"applied rate {ar:g} " + ("is the inverse of" if inv else "differs from") + f" the approved {rate:g}")
            rd, pd = po.get("rate_date"), po.get("date")
            if not rd or rd != e.get("rate_date"):
                problems.append(f"payout rate date {rd or '-'} differs from the evidence date {e.get('rate_date') or '-'}")
            if rd and not ((e.get("valid_from") or rd) <= rd <= (e.get("valid_to") or rd)):
                problems.append(f"rate date {rd} is outside the evidence's validity {e.get('valid_from')} to {e.get('valid_to')}")
            if rd and pd and rd != pd:
                problems.append(f"rate date {rd} is not the payout date {pd} (stale rate)")
            if rate and src_net is not None and amount is not None and not problems:
                exp = half_up(_dec(src_net) * _dec(rate) - _dec(fee))
                no_fee = half_up(_dec(src_net) * _dec(rate))
                if _dec(amount) != exp:
                    why = (" - the conversion fee was not deducted" if fee and _dec(amount) == no_fee else
                           " - rounded the wrong way (round half up)" if abs(_dec(amount) - exp) == Decimal("0.01") else "")
                    problems.append(f"expected {money(float(exp), ccy)} = round-half-up({src_net:.2f} x {rate:g} - {fee:.2f}), payout shows {money(amount, ccy)}{why}")
                else:
                    story.append(f"Converted {money(src_net, src_ccy)} at the approved rate {rate:g} ({fxid}, {e.get('rate_date')}) less a {money(fee, ccy)} conversion fee = {money(amount, ccy)}.")
        fx_ok = not problems
        if problems:
            story.append(f"Payout {pid} converted {money(src_net, src_ccy)} to {money(amount, ccy)}, but this does not agree with the FX evidence: " + "; ".join(problems) + ".")
        chk("payout_fx", "Conversion matches approved FX evidence", fx_ok, "; ".join(problems) if problems else f"rate {rate:g} from {fxid}, exact to the cent", "FX")
    # 3. bank
    if bank is not None and amount is not None:
        same = bank.currency == ccy and abs(bank.amount - amount) < 0.005
        chk("payout_bank", "Bank deposit equals the payout", same, f"Payout {money(amount, ccy)}, bank {money(bank.amount, bank.currency)} ({bank.nid})", "DEPOSIT_VARIANCE",
            exp=amount, act=bank.amount)
        if bank.date and po.get("date") and bank.date.isoformat() < po["date"]:
            chk("payout_bank_date", "Deposit is not before the payout", False, f"Bank {bank.date} is before payout date {po['date']}", "PAYOUT_VARIANCE")
    return {"checks": checks, "story": story, "triggers": trig, "fx_ok": fx_ok, "converted": converted, "rate": rate,
            "ok": not trig, "payout": po, "items": items}


class Ctx:
    """Everything classification needs beyond the chain itself."""

    def __init__(self, params: dict, fx_lookup: Callable, period_end, rule_stats: dict, anomalies: dict, groups: dict, book=None, proc_by_nid=None):
        self.book = book or {}
        self.proc_by_nid = proc_by_nid or {}
        self._payout_cache: dict = {}
        self.params = params
        self.fx = fx_lookup
        self.period_end = period_end
        self.rule_stats = rule_stats
        self.anomalies = anomalies
        self.groups = groups
        self.group_status: dict[str, str] = {}

    def payout_review(self, bank) -> dict | None:
        pid = getattr(bank, "payout", "") if bank is not None else ""
        if not (self.book and pid and pid in self.book.payouts):
            return None
        if pid not in self._payout_cache:
            self._payout_cache[pid] = review_payout(pid, bank, self)
        return self._payout_cache[pid]

    def prior(self, status: str) -> tuple[float, str]:
        p = self.params["status_prior"].get(status, 0.9)
        st = self.rule_stats.get(status)
        if not st or not self.params["learning"]["calibration_enabled"]:
            return p, f"rule reliability {p:.0%} (default, no reviews yet)"
        k = self.params["learning"]["prior_strength"]
        n = st["accepted"] + st["corrected"] + st["rejected"]
        post = (p * k + st["accepted"]) / (k + n) if n else p
        return post, f"rule reliability {post:.0%} (default {p:.0%}, {st['accepted']}/{n} reviewer approvals)"

    def to_cad(self, amount: float, ccy: str, d) -> float:
        fc = self.params["functional_currency"]
        if ccy == fc or amount is None:
            return amount or 0.0
        r = self.fx(ccy, d)
        return round(amount * r[0], 2) if r else amount


def pair_key(src: str, dst: str | None, fc: str) -> str:
    """Learned rates are per currency pair: 'USD' means USD->CAD, 'GBP>USD' a GBP gift banked in US dollars."""
    return src if not dst or dst == fc else f"{src}>{dst}"


def reference_rate(P: dict, ccy: str, d) -> dict | None:
    """A reviewer-learned, manager-approved rate for a currency, used only when no documented daily rate is on file."""
    ref = (P["fx"].get("reference_rates") or {}).get(ccy)
    if not ref or not d:
        return None
    try:
        start = date.fromisoformat(ref["from"]) if ref.get("from") else None
    except ValueError:
        start = None
    if start and abs((d - start).days) > ref.get("valid_days", 45):
        return None  # rates drift: an old reference rate stops applying, so the item goes back to a person
    return ref


def gap_hint(expected: float, actual: float) -> str:
    """Name the likely keying error behind a wrong amount, in words a reviewer can act on."""
    d = actual - expected
    out = f"{money(abs(d))} {'short' if d < 0 else 'too much'}"
    if actual == 0:
        return out + " - not posted"
    r = actual / expected if expected else 0
    if abs(r - 0.1) < 0.002 or abs(r - 0.01) < 0.0002:
        return out + " - looks like a missing zero"
    if abs(r - 10) < 0.02 or abs(r - 100) < 0.2:
        return out + " - looks like an extra zero"
    if abs(r - 2) < 0.002:
        return out + " - posted twice?"
    if sorted(f"{expected:.2f}") == sorted(f"{actual:.2f}"):
        return out + " - digits in a different order"
    return out


def _check(checks, cid, label, result, detail="", expected=None, actual=None, triggers=None, impact=None):
    checks.append({"id": cid, "label": label, "result": result, "detail": detail, "expected": expected,
                   "actual": actual, "triggers": triggers, "impact": impact})


def _fingerprint(uids: list[str], amounts: list[float]) -> str:
    return hashlib.sha1(("|".join(sorted(uids)) + "|" + ",".join(f"{a:.2f}" for a in sorted(amounts))).encode()).hexdigest()[:16]


def _amount_hint(a: float, b: float) -> str:
    sa, sb = f"{a:.2f}".replace(".", "").lstrip("0"), f"{b:.2f}".replace(".", "").lstrip("0")
    if sorted(sa) == sorted(sb) and sa != sb:
        return " The digits are the same in a different order - probably a keying (transposition) error."
    if b and abs(a / b - 10) < 1e-6 or a and abs(b / a - 10) < 1e-6:
        return " One amount is ten times the other - probably a misplaced decimal point or extra zero."
    return ""


def classify_payment(c: Chain, ctx: Ctx) -> dict:
    P = ctx.params
    tol = money_tol(P)
    fc = P["functional_currency"]
    checks: list[dict] = []
    flags = list(c.flags) + [f for r in c.all_recs() for f in r.flags if f["code"] != "ambiguous"] + ctx.anomalies.get(c.key, [])
    triggered: set[str] = set()
    story: list[str] = []

    gifts, charges = c.gifts, c.charges
    refunds = [p for p in c.procs if p.type == "Refund"]
    disputes = [p for p in c.procs if p.type in ("Dispute", "Chargeback")]
    proc_returns = [p for p in c.procs if p.type == "Return"]
    channel = gifts[0].channel if gifts else next(
        (name for name, cfg in P["channels"].items() if c.procs and cfg.get("processor") == c.procs[0].processor), "")
    chan = P["channels"].get(channel, {})
    processor = c.processor() or chan.get("processor") or ""
    expects_proc = chan.get("expects_processor", True) if gifts else True
    stock = chan.get("kind") == "securities" and bool(gifts)   # gift of shares: receipted at fair market value, sold later at any price
    txn_ccy = (charges[0].currency if charges else gifts[0].currency if gifts else c.procs[0].currency if c.procs else
               (c.banks[0].currency if c.banks else fc))
    gift_total = round(sum(g.amount for g in gifts), 2)
    gross = round(sum(p.gross for p in charges), 2)
    fees = round(sum(p.fee for p in charges), 2)
    refund_total = round(sum(p.gross for p in refunds), 2)
    dispute_total = round(sum(p.gross for p in disputes), 2)
    dispute_fees = round(sum(p.fee for p in disputes), 2)
    deps = c.deposits()
    dep_total = round(sum(d["amount"] for d in deps), 2)
    dep_ccy = None
    if deps:
        dep_ccy = next((b.currency for b in c.banks if b.uid == deps[0]["uid"]), None) or \
            (ctx.groups.get(deps[0]["group"], {}).get("bank").currency if deps[0].get("group") else txn_ccy)
    rets = c.returns()
    start = c.first_date()

    # --- who / what
    if gifts:
        g = gifts[0]
        story.append(f"Gift {g.nid} for {money(gift_total, g.currency)} from {g.donor or 'unknown donor'} via {channel or 'unknown channel'} on {g.date}.")
    _check(checks, "legs", "Records found in each source", "info",
           ", ".join(f"{n}: {'yes' if ok else 'no'}" for n, ok in
                     [("Gift", bool(gifts)), ("Processor", bool(c.procs)), ("Bank", bool(deps or rets)), ("GL", bool(c.gls))]))

    # --- unreadable source values (an impossible date, "not-a-number"...): never guessed, always a person
    bad = [(r, k, v) for r in (c.gifts + c.procs + c.banks + c.gls) for k, v in (r.bad or {}).items()]
    if bad:
        triggered.add("INVALID_DATA")
        _check(checks, "readable", "Source values are readable", "fail",
               "; ".join(f"{r.nid} ({r.sheet} row {r.row}) {k} = '{v}'" for r, k, v in bad[:4]), triggers="INVALID_DATA")
        story.append("Some source values could not be read (" + ", ".join(f"{k} '{v}'" for _, k, v in bad[:3]) + "), so nothing is assumed about them.")

    # --- duplicates
    ok_rep = (P.get("duplicates") or {}).get("ignore_repeated_rows") or {}
    if c.dups and all(d.dup_kind == "repeated_row" and ok_rep.get(d.source) for d in c.dups):
        # learned: this export repeats identical rows - count once, nothing to review
        _check(checks, "duplicates", "Each record appears once", "info",
               f"{len(c.dups)} identical repeated row(s) in the {SOURCE_NAME.get(c.dups[0].source, 'export')} counted once (learned rule).")
    elif c.dups:
        triggered.add("DUPLICATE")
        lines = []
        for d in c.dups:
            kind = {"repeated_row": "identical repeated row", "duplicate_gift_record": "second gift record for the same payment"}.get(d.dup_kind, d.dup_kind)
            lines.append(f"{d.nid} ({d.sheet} row {d.row}) - {kind}")
        _check(checks, "duplicates", "Each record appears once", "fail", "; ".join(lines) + ". Counted once.",
               expected="1 row each", actual=f"{len(c.dups)} extra row(s)", triggers="DUPLICATE")
        story.append(f"{len(c.dups)} repeated row(s) were found ({'; '.join(lines)}); they are shown but counted only once.")
    else:
        _check(checks, "duplicates", "Each record appears once", "pass")

    # --- gift vs processor
    if gifts and charges:
        m = c.methods.get(charges[0].uid, "ref_exact")
        how = METHOD_LABEL.get(c.methods.get(gifts[0].uid, m), "linked")
        story.append(f"It matches {processor} charge {', '.join(p.nid for p in charges)} ({how}).")
        if gifts[0].currency != charges[0].currency:
            triggered.add("AMOUNT_MISMATCH")
            _check(checks, "gift_vs_processor", "Gift amount equals processor gross", "fail",
                   f"Currencies differ: gift {gifts[0].currency}, processor {charges[0].currency}.", triggers="AMOUNT_MISMATCH")
        elif abs(gift_total - gross) > tol:
            triggered.add("AMOUNT_MISMATCH")
            hint = _amount_hint(gift_total, gross)
            _check(checks, "gift_vs_processor", "Gift amount equals processor gross", "fail",
                   f"Gift says {money(gift_total)}, processor charged {money(gross)} (difference {money(gross - gift_total)}).{hint}",
                   expected=gift_total, actual=gross, triggers="AMOUNT_MISMATCH")
            story.append(f"But the amounts disagree: gift {money(gift_total)} vs charge {money(gross)}.{hint}")
        else:
            _check(checks, "gift_vs_processor", "Gift amount equals processor gross", "pass", f"{money(gift_total, txn_ccy)} in both", gift_total, gross)
    elif c.procs and not gifts:
        triggered.add("MISSING_DONATION")
        p0 = c.procs[0]
        _check(checks, "gift_vs_processor", "A gift record exists for the payment", "fail",
               f"{p0.processor} {p0.type.lower()} {p0.nid} ({money(p0.gross, p0.currency)}, ref {p0.ref_raw or '-'}) has no gift in the donor system.",
               triggers="MISSING_DONATION")
        story.append(f"{p0.processor} {p0.type.lower()} {p0.nid} for {money(p0.gross, p0.currency)} on {p0.date} has no matching gift record, so the donor cannot be receipted.")
    elif gifts and not c.procs and expects_proc:
        if c.candidates:
            triggered.add("AMBIGUOUS")
        else:
            triggered.add("MISSING_PROCESSOR")
        _check(checks, "gift_vs_processor", "Processor payment exists for the gift", "fail",
               f"No {processor or 'processor'} payment found for reference {gifts[0].ref_raw or '(blank)'}.",
               triggers="AMBIGUOUS" if c.candidates else "MISSING_PROCESSOR")
        story.append(f"No {processor or 'processor'} payment was found for it - the payment may have failed or be missing from the export.")

    # --- fees and net
    prof = fee_profile(P, processor)
    tiers = [prof] + list(prof.get("alternatives", []))
    for p in charges:
        exp0 = round(prof["pct"] * p.gross + prof["fixed"], 2)
        hit = None
        for t in tiers:
            exp = round(t["pct"] * p.gross + t["fixed"], 2)
            if abs(p.fee - exp) <= max(P["fee_tolerance"]["abs"], P["fee_tolerance"]["rel"] * exp):
                hit = (t, exp)
                break
        rate = p.fee / p.gross if p.gross else 0
        desc = f"{processor} fee {money(p.fee)} = {rate:.2%} of {money(p.gross)}; schedule {prof['pct']:.2%}{' + ' + money(prof['fixed']) if prof['fixed'] else ''} = {money(exp0)}"
        data = {"gross": p.gross, "fee": p.fee, "processor": processor, "currency": p.currency}
        if hit and hit[0] is prof:
            _check(checks, f"fee:{p.nid}", "Fee matches the fee schedule", "pass", desc, exp0, p.fee)
        elif hit:
            _check(checks, f"fee:{p.nid}", "Fee matches the fee schedule", "pass",
                   desc + f"; matches approved alternative tier {hit[0]['pct']:.2%}{' + ' + money(hit[0]['fixed']) if hit[0]['fixed'] else ''}"
                   + (f" ({hit[0]['note']})" if hit[0].get('note') else ""), hit[1], p.fee)
        else:
            triggered.add("FEE_ANOMALY")
            _check(checks, f"fee:{p.nid}", "Fee matches the fee schedule", "fail", desc, exp0, p.fee, triggers="FEE_ANOMALY")
        checks[-1]["data"] = data
        if abs(round(p.gross - p.fee, 2) - p.net) > tol:
            _check(checks, f"net:{p.nid}", "Net equals gross minus fee", "fail",
                   f"{money(p.gross)} - {money(p.fee)} should be {money(p.gross - p.fee)}, export says {money(p.net)}", p.gross - p.fee, p.net,
                   triggers="DEPOSIT_VARIANCE")
            triggered.add("DEPOSIT_VARIANCE")
    if charges:
        story.append(f"{processor} kept a {money(fees)} fee ({(fees / gross if gross else 0):.2%}), leaving {money(gross - fees, txn_ccy)}.")

    # --- refunds / disputes / returns
    if refunds:
        triggered.add("REFUND")
        kind = "full" if abs(-refund_total - gross) <= tol else ("over" if -refund_total > gross else "partial")
        many = f"{len(refunds)} refunds" if len(refunds) > 1 else "A refund"
        _check(checks, "refund", "Refunds identified", "warn",
               f"{many} totalling {money(-refund_total)} ({kind} refund of {money(gross)}): " +
               ", ".join(f"{r.nid} on {r.date}" for r in refunds), expected=0, actual=refund_total, triggers="REFUND")
        story.append(f"{many} of {money(-refund_total)} ({kind}) on {', '.join(str(r.date) for r in refunds)} reduced the amount due to {money(c.expected_net, txn_ccy)}.")
    if disputes:
        triggered.add("CHARGEBACK")
        _check(checks, "dispute", "Chargebacks / disputes", "fail",
               f"Dispute {', '.join(d.nid for d in disputes)} withdrew {money(-dispute_total)} plus a {money(dispute_fees)} dispute fee.", triggers="CHARGEBACK")
        story.append(f"The donor's bank disputed the payment: {money(-dispute_total)} was withdrawn plus a {money(dispute_fees)} dispute fee.")
    if rets or proc_returns:
        triggered.add("PAD_RETURN")
        r_amt = round(sum(b.amount for b in rets), 2) or round(sum(p.gross for p in proc_returns), 2)
        _check(checks, "return", "Payment returned by the donor's bank", "fail",
               f"Return of {money(r_amt)}: " + ", ".join(f"{b.nid} '{b.description}'" for b in rets), triggers="PAD_RETURN")
        story.append(f"The bank returned the debit ({money(r_amt)}{', ' + rets[0].description if rets else ''}).")

    # --- deposit, timing, FX
    expected = c.expected_net if c.procs else gift_total
    fx_needed = txn_ccy != fc or (dep_ccy and dep_ccy != txn_ccy)
    implied = doc = None
    sett = settlement_for(P, processor or "Bank")
    if deps:
        ddate = min(d["date"] for d in deps if d["date"])
        dep_ids = ", ".join(sorted({(f"{ctx.groups[d['group']]['bank'].nid}, payout {d['group'].split(':', 1)[1]}" if d.get("group") in ctx.groups
                                     else d["uid"].split(":", 1)[1].split("#")[0]) for d in deps}))
        via = sorted({METHOD_LABEL.get(d["method"], d["method"]) for d in deps})
        # Payout-level evidence (Payouts / PayoutItems / FXRates): check the payout this money came in.
        reviews = []
        for d in deps:
            if d.get("group"):
                gst = ctx.group_status.get(d["group"])
                if gst and STATUSES[gst]["category"] != "matched":
                    # the payout itself is flagged as its own item; this gift is still individually checked
                    _check(checks, "payout_group", "The payout this belongs to is correct", "warn",
                           f"Payout {d['group'].split(':', 1)[1]} needs review ({STATUSES[gst]['label']}).")
                rv = ctx.payout_review(ctx.groups[d["group"]]["bank"]) if d["group"] in ctx.groups else None
            else:
                rv = ctx.payout_review(next((b for b in c.banks if b.uid == d["uid"]), None))
                if rv:
                    checks.extend(rv["checks"]); triggered |= rv["triggers"]; story.extend(rv["story"])
            if rv:
                reviews.append(rv)
        payout_fx = bool(reviews) and all(r["converted"] for r in reviews)
        if payout_fx:
            # the conversion was verified (or rejected) against the payout's FX evidence above
            doc = reviews[0]["rate"]
            implied = round(dep_total / expected, 6) if expected else None
        elif stock:
            gain = round(dep_total - expected, 2)
            _check(checks, "stock_sale", "Shares sold - proceeds received", "pass",
                   f"Receipted at {money(expected)} (fair market value on the gift date); sold for {money(dep_total, dep_ccy)} - "
                   f"{'a gain' if gain > 0 else 'a loss' if gain < 0 else 'no gain or loss'} of {money(abs(gain))}", expected, dep_total)
            story.append(f"The shares were sold for {money(dep_total, dep_ccy)}: {'gain' if gain >= 0 else 'loss'} of {money(abs(gain))} against the receipted value.")
        elif dep_ccy == txn_ccy:
            var = round(dep_total - expected, 2)
            if abs(var) <= tol:
                _check(checks, "deposit", "Bank deposit equals amount due", "pass",
                       f"Expected {money(expected, txn_ccy)}, bank shows {money(dep_total, dep_ccy)}", expected, dep_total)
            else:
                triggered.add("DEPOSIT_VARIANCE")
                _check(checks, "deposit", "Bank deposit equals amount due", "fail",
                       f"Expected {money(expected, txn_ccy)}, bank shows {money(dep_total, dep_ccy)} (difference {money(var)})",
                       expected, dep_total, triggers="DEPOSIT_VARIANCE")
        else:
            implied = round(dep_total / expected, 6) if expected else None
            # Documented daily rates are "to CAD"; a deposit in another currency (e.g. GBP -> USD) never borrows them.
            r = ctx.fx(txn_ccy, ddate) if txn_ccy != fc and dep_ccy == fc else None
            ref = None if r else reference_rate(P, pair_key(txn_ccy, dep_ccy, fc), ddate)
            if r or ref:
                if r:
                    doc, src, ftol = r[0], f"documented {r[1]}", P["fx"]["tolerance_pct"]
                else:
                    doc, src, ftol = ref["rate"], f"approved reference rate (from {ref.get('from', 'a reviewer decision')})", ref.get("band_pct", 0.03)
                dev = abs(implied / doc - 1) if implied else 1
                if dev <= ftol:
                    ok = not P["fx"].get("require_review", True)
                    res, det = ("pass" if ok else "warn"), f"Implied rate {implied:.4f} vs {src} {doc:.4f}: difference {dev:.2%}, within {ftol:.1%}"
                    if not ok:
                        triggered.add("FX")
                else:
                    triggered.add("FX")
                    inverted = implied and abs(implied * doc - 1) < 0.05
                    res, det = "fail", (f"Implied rate {implied:.4f} vs {src} {doc:.4f}: difference {dev:.2%}, above {ftol:.1%}" +
                                        (" - looks like the rate was applied the wrong way round" if inverted else ""))
                    if dev > 3 * ftol or inverted:
                        flags.append({"code": "fx_rate_outlier", "severity": "high",
                                      "label": "Conversion looks inverted (wrong way round)" if inverted else f"Conversion rate is {dev:.1%} away from the expected rate",
                                      "detail": "Check the amount and currency of the deposit."})
                _check(checks, "fx", "Currency conversion documented and reasonable", res, det, doc, implied, triggers="FX")
            else:
                triggered.add("FX")
                _check(checks, "fx", "Currency conversion documented and reasonable", "fail",
                       f"No documented {txn_ccy}->{dep_ccy} rate for {ddate}. Implied rate {implied:.4f}." if implied else "No documented rate.",
                       None, implied, triggers="FX")
            story.append(f"{money(expected, txn_ccy)} was converted to {money(dep_total, dep_ccy)} - an implied rate of {implied:.4f}" +
                         (f" against {'a documented' if r else 'the approved reference'} rate of {doc:.4f}." if doc else "; no documented rate is on file."))
        lag = (ddate - start).days if start and ddate and not stock else None  # a share sale can take weeks: not a settlement delay
        timing = ""
        if lag is not None:
            if lag < 0:
                _check(checks, "timing", "Settled after the payment", "fail", f"Deposit dated {-lag} day(s) BEFORE the payment", sett["normal_lag_days"], lag)
            elif lag <= sett["normal_lag_days"]:
                _check(checks, "timing", "Settled within the usual time", "pass", f"{lag} day(s); usual is up to {sett['normal_lag_days']}", sett["normal_lag_days"], lag)
            elif lag <= sett["max_lag_days"]:
                triggered.add("MATCHED_TIMING")
                timing = " - a normal settlement delay; check the period cut-off"
                _check(checks, "timing", "Settled within the usual time", "info",
                       f"{lag} day(s); usual is {sett['normal_lag_days']}, expected range up to {sett['max_lag_days']}", sett["normal_lag_days"], lag, triggers="MATCHED_TIMING")
            else:
                triggered.add("MATCHED_TIMING")
                timing = " - longer than expected"
                _check(checks, "timing", "Settled within the expected range", "warn",
                       f"{lag} day(s); expected at most {sett['max_lag_days']} for {processor or 'this channel'}", sett["max_lag_days"], lag)
                flags.append({"code": "unusual_lag", "severity": "medium", "label": f"Settled after {lag} days (expected up to {sett['max_lag_days']})",
                              "detail": "If this is normal for this channel, approve and tick 'teach' - the system will propose a new limit.", "value": lag})
        story.append(f"The bank received {money(dep_total, dep_ccy)} ({dep_ids}) on {ddate}" +
                     (f", {lag} day(s) after the payment{timing}" if lag is not None else "") + f" - matched by {', '.join(via)}.")
        for d in deps:
            if d.get("group") and ctx.group_status.get(d["group"]) == "PAYOUT_VARIANCE":
                _check(checks, "payout", "The payout this belongs to balances", "warn",
                       f"Payout {d['group'].split(':', 1)[1]} does not equal the sum of its items.")
    elif rets and not deps:
        pass
    elif stock:
        triggered.add("STOCK_PENDING_SALE")
        _check(checks, "deposit", "Sale proceeds received", "warn",
               f"Shares worth {money(expected)} on the gift date are not sold yet (or the proceeds are not in the bank data). "
               f"They match by reference {c.ref or ''} as soon as the broker's deposit arrives - at whatever price they sell for.")
        story.append("The shares have not been sold yet; nothing reaches the bank until they are.")
    elif abs(expected) > tol:
        if c.candidates:
            triggered.add("AMBIGUOUS")
            _check(checks, "deposit", "Bank deposit found", "fail",
                   f"{len(c.candidates)} possible deposit(s) - the rules cannot tell which: " + "; ".join(x["label"] for x in c.candidates[:4]),
                   triggers="AMBIGUOUS")
            story.append(f"Several bank records could be this payment; a person needs to choose.")
        elif start:
            due = start.toordinal() + sett["max_lag_days"]
            if ctx.period_end and due > ctx.period_end.toordinal():
                triggered.add("IN_TRANSIT")
                _check(checks, "deposit", "Bank deposit found", "warn",
                       f"Paid {start}; expected in the bank within {sett['max_lag_days']} day(s), which is after the statement end {ctx.period_end}.",
                       triggers="IN_TRANSIT")
                story.append(f"No deposit yet - it is expected after the statement end date ({ctx.period_end}), so it is in transit.")
            else:
                triggered.add("MISSING_DEPOSIT")
                _check(checks, "deposit", "Bank deposit found", "fail",
                       f"{money(expected, txn_ccy)} was due in the bank within {sett['max_lag_days']} day(s) of {start}; nothing found by {ctx.period_end}.",
                       triggers="MISSING_DEPOSIT")
                story.append(f"No bank deposit of {money(expected, txn_ccy)} was found, although it was due within {sett['max_lag_days']} day(s).")
    else:
        _check(checks, "deposit", "Nothing left to deposit", "pass", "Net amount after refunds is zero.")

    # --- general ledger
    acc = P["gl_accounts"]
    rev = [e for e in c.gls if e.account in acc["revenue"]]
    fee_e = [e for e in c.gls if e.account in acc["fee"]]
    ref_e = [e for e in c.gls if e.account in acc["refund"]]
    other = [e for e in c.gls if e not in rev + fee_e + ref_e]
    gl_rev, gl_fee, gl_ref = round(sum(e.amount for e in rev), 2), round(sum(e.amount for e in fee_e), 2), round(sum(abs(e.amount) for e in ref_e), 2)
    exp_rev = gross if charges else gift_total   # the GL should follow the money actually charged
    rate_for_gl = implied or doc                 # realised rate first, documented rate otherwise
    if gifts or charges:
        payout_gl = [gl for d in deps if d.get("group") in ctx.groups for gl in ctx.groups[d["group"]].get("gls", [])]
        if not c.gls and payout_gl:
            _check(checks, "gl_revenue", "Revenue posted in the GL", "info",
                   f"Posted for the whole payout ({', '.join(sorted({gl.nid for gl in payout_gl}))}) - checked on the payout item.")
            story.append("The ledger posts this gift as part of its payout; the payout's journal lines are checked together.")
        elif not c.gls and chan.get("expects_gl") is False:
            _check(checks, "gl_revenue", "Revenue posted in the GL", "info",
                   f"{channel} gifts are posted to the ledger as a summary, not one by one (learned rule).")
        elif not c.gls:
            triggered.add("GL_ISSUE")
            _check(checks, "gl_revenue", "Revenue posted in the GL", "fail", "No journal entry found for this payment reference.",
                   exp_rev, 0, triggers="GL_ISSUE")
            story.append("No general-ledger entry was found.")
        else:
            gl_ccys = {e.currency for e in rev + fee_e} or {fc}
            if txn_ccy != fc and gl_ccys == {txn_ccy}:
                if not P["fx"].get("gl_in_functional_currency", False) or (P["fx"].get("gl_currency_ok") or {}).get(txn_ccy):
                    _check(checks, "gl_currency", f"GL currency", "pass", f"Journal posted in {txn_ccy} - accepted by an approved rule.")
                else:
                    _check(checks, "gl_currency", f"GL posted in {fc}", "fail",
                           f"Journal posted in {txn_ccy}; it should be in {fc} at a documented rate.", triggers="FX")
                    triggered.add("FX")
                scale = 1.0
            else:
                scale = rate_for_gl if txn_ccy != fc and rate_for_gl else 1.0
            ftol = tol if scale == 1.0 else max(tol, P["fx"]["tolerance_pct"] * exp_rev * scale)
            if abs(gl_rev - exp_rev * scale) <= ftol:
                _check(checks, "gl_revenue", "GL revenue equals the gift", "pass",
                       f"{money(gl_rev)} in {', '.join(e.nid for e in rev)}", round(exp_rev * scale, 2), gl_rev)
            else:
                triggered.add("GL_ISSUE")
                extra = f" ({len(rev)} revenue postings - possible double posting)" if len(rev) > 1 else ""
                _check(checks, "gl_revenue", "GL revenue equals the gift", "fail",
                       f"Expected {money(exp_rev * scale)}, GL shows {money(gl_rev)}{extra}", round(exp_rev * scale, 2), gl_rev, triggers="GL_ISSUE")
            exp_fee = round((fees + dispute_fees) * scale, 2)
            if abs(gl_fee - exp_fee) <= max(ftol if scale != 1.0 else tol, 0.01) or (not fee_e and exp_fee == 0):
                _check(checks, "gl_fee", "GL fee equals the processor fee", "pass", f"{money(gl_fee)}", exp_fee, gl_fee)
            else:
                triggered.add("GL_ISSUE")
                _check(checks, "gl_fee", "GL fee equals the processor fee", "fail", f"Expected {money(exp_fee)}, GL shows {money(gl_fee)}",
                       exp_fee, gl_fee, triggers="GL_ISSUE")
            exp_ref = round((-refund_total - dispute_total) * scale + (sum(-b.amount for b in rets) if rets else 0), 2)
            if exp_ref > tol or gl_ref > tol:
                if abs(gl_ref - exp_ref) <= max(tol, ftol if scale != 1.0 else tol):
                    _check(checks, "gl_refund", "Refund / reversal posted in the GL", "pass", f"{money(gl_ref)} in {', '.join(e.nid for e in ref_e)}", exp_ref, gl_ref)
                else:
                    triggered.add("GL_ISSUE")
                    _check(checks, "gl_refund", "Refund / reversal posted in the GL", "fail",
                           f"Expected a reversal of {money(exp_ref)}, GL shows {money(gl_ref)}" + (" - the refund has not been posted" if not ref_e else ""),
                           exp_ref, gl_ref, triggers="GL_ISSUE")
            want_rev = round(exp_rev * scale, 2)
            rev_wrong = abs(gl_rev - want_rev) > tol
            story.append(f"The ledger shows revenue {money(gl_rev)}" + (f" instead of {money(want_rev)} ({gap_hint(want_rev, gl_rev)})" if rev_wrong else "") +
                         (f", fees {money(gl_fee)}" + (f" instead of {money(exp_fee)}" if abs(gl_fee - exp_fee) > max(tol, 0.01) else "") if fee_e else "") +
                         (f", refunds {money(gl_ref)}" if ref_e else "") + f" ({', '.join(e.nid for e in c.gls)}).")
            gl_gain_e = [e for e in other if e.account in acc.get("gain_loss", [])]
            other = [e for e in other if e not in gl_gain_e]
            if stock and deps:
                want = round(dep_total - expected, 2)
                got_g = round(sum(e.amount for e in gl_gain_e), 2)
                if abs(want) <= tol and not gl_gain_e:
                    pass
                elif abs(got_g - want) <= tol:
                    _check(checks, "gl_gain", "Gain / loss on the sale booked", "pass", f"{money(got_g)} in {', '.join(e.nid for e in gl_gain_e)}", want, got_g)
                else:
                    triggered.add("GL_ISSUE")
                    _check(checks, "gl_gain", "Gain / loss on the sale booked", "fail",
                           f"Expected a {'gain' if want >= 0 else 'loss'} of {money(abs(want))} (proceeds minus receipted value); the ledger shows {money(got_g)}",
                           want, got_g, triggers="GL_ISSUE")
            if other:
                _check(checks, "gl_other", "Journal lines on expected accounts", "warn", ", ".join(f"{e.nid} on '{e.account}'" for e in other))
            if not deps and not rets and abs(expected) > tol and gl_rev and not stock:
                _check(checks, "gl_cash", "Revenue is backed by cash", "warn", "Revenue is booked but no money has reached the bank yet.",
                       triggers="IN_TRANSIT" if "IN_TRANSIT" in triggered else "MISSING_DEPOSIT")
            if not gifts and gl_rev:
                flags.append({"code": "gl_without_donor", "severity": "medium", "label": "Revenue booked with no donor record",
                              "detail": "Receipting risk: the CRA expects every receipt to trace to a donor record."})

    if chan.get("receipted_by") and chan["receipted_by"] != "WaterAid":
        flags.append({"code": "external_receipt", "severity": "low", "label": f"Tax receipt issued by {chan['receipted_by']}",
                      "detail": "Do not issue a WaterAid receipt for this gift."})

    if any(f["severity"] == "high" for f in flags if f["code"] not in ("possible_double_charge",)):
        triggered.add("UNUSUAL")
    if any(f["code"] == "possible_double_charge" for f in flags):
        triggered.add("DOUBLE_CHARGE")
    if not triggered & set(STATUSES) - {"MATCHED_TIMING"}:
        triggered.add("MATCHED")

    status = next(s for s in P["status_priority"] if s in triggered)
    amount = gift_total if gifts else (gross or (c.procs[0].gross if c.procs else 0))
    lead_date = start or (gifts[0].date if gifts else None)
    if txn_ccy == fc:
        amount_cad = amount
    elif implied:
        amount_cad = round(amount * implied, 2)
    else:
        amount_cad = ctx.to_cad(amount, txn_ccy, lead_date)
    links = _links(c)
    return _finish(c, ctx, status, checks, flags, story, links, triggered, amount, txn_ccy, amount_cad, lead_date, {
        "currency": txn_ccy, "processor": processor, "channel": channel, "direct": bool(gifts) and not c.procs and not expects_proc, "gift": gift_total if gifts else None, "gross": gross if charges else None, "fee": -fees if charges else None,
        "refunds": refund_total or None, "disputes": (dispute_total - dispute_fees) or None, "expected": expected,
        "deposit": dep_total if deps else None, "deposit_currency": dep_ccy, "returns": round(sum(b.amount for b in rets), 2) or None,
        "fx_implied": implied, "fx_documented": doc, "gl_revenue": gl_rev if c.gls else None, "gl_fee": gl_fee if fee_e else None,
        "gl_refund": gl_ref if ref_e else None})


def _links(c: Chain) -> list[dict]:
    out = []
    acc_role = {}
    for r in c.gifts:
        out.append({"uid": r.uid, "source": "gift", "role": "gift", "method": c.methods.get(r.uid)})
    for r in c.procs:
        role = {"Refund": "refund", "Dispute": "dispute", "Chargeback": "dispute", "Return": "return"}.get(r.type, "charge")
        out.append({"uid": r.uid, "source": "proc", "role": role, "method": c.methods.get(r.uid)})
    for r in c.banks:
        out.append({"uid": r.uid, "source": "bank", "role": "bank_return" if r.amount < 0 and "RETURN" in (r.description or "").upper() else "deposit",
                    "method": c.methods.get(r.uid), "allocated": r.amount})
    for a in c.alloc:
        out.append({"uid": a["uid"], "source": "bank", "role": "deposit_batch", "method": a["method"], "allocated": a["amount"], "group": a["group"]})
    for r in c.gls:
        out.append({"uid": r.uid, "source": "gl", "role": "gl", "method": c.methods.get(r.uid)})
    for r in c.dups:
        out.append({"uid": r.uid, "source": r.source, "role": "duplicate", "method": "duplicate"})
    for o in out:
        o["score"] = c.scores.get(o["uid"]) or METHOD_SCORE.get(o["method"] or "", 1.0)
    return out


def _finish(c, ctx: Ctx, status, checks, flags, story, links, triggered, amount, ccy, amount_cad, d, money_d, group=None) -> dict:
    P = ctx.params
    prior, prior_txt = ctx.prior(status)
    breakdown = [{"label": prior_txt.capitalize(), "value": round(prior, 4), "kind": "base"}]
    link_methods = [l for l in links if l["role"] not in ("duplicate",) and l["method"] not in (None, "none")]
    weakest = min(link_methods, key=lambda l: l["score"]) if link_methods else None
    conf = prior
    if weakest and weakest["score"] < 1:
        conf *= weakest["score"]
        breakdown.append({"label": f"Weakest link: {METHOD_LABEL.get(weakest['method'], weakest['method'])}", "value": weakest["score"], "kind": "factor"})
    for ch in checks:
        if ch["result"] in PENALTY and ch.get("triggers") != status:
            imp = PENALTY[ch["result"]]
            ch["impact"] = -imp
            conf -= imp
            breakdown.append({"label": f"{'Failed' if ch['result'] == 'fail' else 'Warning'}: {ch['label']}", "value": -imp, "kind": "penalty"})
    for f in flags:
        imp = FLAG_PENALTY.get(f["severity"], 0)
        if imp and not (status == "UNUSUAL" and f["severity"] == "high") and not (status == "DOUBLE_CHARGE" and f["code"] == "possible_double_charge"):
            conf -= imp
            breakdown.append({"label": f"Signal: {f['label']}", "value": -imp, "kind": "penalty"})
    conf = max(0.02, min(0.995, conf))
    s = STATUSES[status]
    routing = P["routing"]
    high_flag = any(f["severity"] == "high" for f in flags)
    if s["category"] in ("exception", "reconciling") or high_flag:  # in transit / awaiting sale: an exception, but a low-concern one
        route = "exception"
    elif status in routing["bulk_statuses"] and conf >= routing["bulk_min_confidence"] and (amount_cad or 0) < routing["signoff_threshold"] \
            and not any(f["severity"] in ("medium", "high") for f in flags):
        route = "bulk"
    else:
        route = "signoff"
    why = [ch["detail"] for ch in checks if ch.get("triggers") == status and ch["result"] in ("fail", "warn", "info") and ch["detail"]]
    explanation = " ".join(story)
    if s["category"] == "exception":
        explanation += f" Why flagged: {s['meaning']}" + (f" ({why[0]})" if why else "")
    explanation += f" Suggested next step: {s['action']}"
    lead = (c.gifts[0] if c is not None and c.gifts else None)
    uids = [l["uid"] for l in links]
    amts = [l.get("allocated") or 0 for l in links] + [amount or 0]
    # Certainty band: exact, fully-checked matches don't need a percentage to be trusted.
    unexplained = [b for b in breakdown if b["kind"] == "penalty"]
    weak = weakest["score"] if weakest else 1.0
    if conf >= 0.97 and not unexplained and weak >= 0.97:
        band = "certain"
    elif conf >= 0.90:
        band = "very_likely"
    elif conf >= 0.70:
        band = "likely"
    else:
        band = "unsure"
    channel_txt = lead.channel if lead else ""
    primary_link = weakest["method"] if weakest else "none"
    return {
        "case_key": c.key if c is not None else group["key"], "status": status, "label": s["label"], "category": s["category"], "route": route,
        "confidence": round(conf, 4), "breakdown": breakdown, "checks": checks, "flags": flags, "explanation": explanation,
        "amount": round(amount or 0, 2), "currency": ccy, "amount_cad": round(amount_cad or 0, 2), "date": d.isoformat() if d else None,
        "ref": (c.ref if c is not None else None), "channel": lead.channel if lead else (money_d.get("channel") or (c.procs[0].processor if c is not None and c.procs else "") or (group or {}).get("processor", "")),
        "donor": lead.donor if lead else "", "link_method": primary_link, "links": links,
        "candidates": (c.candidates if c is not None else []), "money": money_d, "triggered": sorted(triggered),
        "fingerprint": _fingerprint(uids, amts), "band": band,
        "guidance": playbook.build(status, money_d, flags, checks, channel_txt),
    }


def classify_group(g: dict, ctx: Ctx) -> dict:
    P = ctx.params
    b = g["bank"]
    items = g["items"]
    total = round(sum(i.net for i in items), 2)
    var = round(b.amount - total, 2)
    checks, flags, story = [], [], []
    proc = items[0].processor if items else ""
    dates = sorted(i.date for i in items if i.date)
    story.append(f"Bank deposit {b.nid} of {money(b.amount, b.currency)} on {b.date} ('{b.description}') is a {proc} batch payout"
                 f" covering {len(items)} item(s) dated {dates[0]} to {dates[-1]}." if dates else "")
    story.append(f"The items add up to {money(total, b.currency)} (gross {money(sum(i.gross for i in items))}, fees {money(-sum(i.fee for i in items))}).")
    how = METHOD_LABEL.get(g["method"], g["method"])
    if abs(var) <= money_tol(P):
        status = "MATCHED"
        _check(checks, "payout_total", "Payout equals the sum of its items", "pass", f"{money(total)} = {money(b.amount)}", total, b.amount)
        story.append(f"The payout balances exactly (matched by {how}).")
    else:
        status = "PAYOUT_VARIANCE"
        _check(checks, "payout_total", "Payout equals the sum of its items", "fail",
               f"Items {money(total)}, deposit {money(b.amount)}, difference {money(var)}", total, b.amount, triggers="PAYOUT_VARIANCE")
        story.append(f"The payout is {money(var)} {'more' if var > 0 else 'less'} than its items - an item may be missing from the processor export.")
    rv = ctx.payout_review(b)
    triggered_g = {status}
    gls = g.get("gls", [])
    if gls:
        charges = [i for i in items if i.type == "Charge"]
        want_rev, want_fee = round(sum(i.gross for i in charges), 2), round(sum(i.fee for i in charges), 2)
        rev = round(sum(e.amount for e in gls if "revenue" in e.account.lower() or "donation" in e.account.lower()), 2)
        fee = round(sum(e.amount for e in gls if "fee" in e.account.lower()), 2)
        ok = abs(rev - want_rev) < 0.005 and abs(fee - want_fee) < 0.005
        _check(checks, "gl_payout", "Payout journal equals its items", "pass" if ok else "fail",
               f"Revenue {money(rev)} vs items {money(want_rev)}; fees {money(fee)} vs {money(want_fee)} ({', '.join(e.nid for e in gls)})",
               want_rev, rev, triggers=None if ok else "GL_ISSUE")
        if not ok and status == "MATCHED":
            status = "GL_ISSUE"
        triggered_g.add("GL_ISSUE") if not ok else None
        story.append(f"The ledger posts the payout in {len(gls)} line(s): revenue {money(rev)}, fees {money(fee)}.")
    if rv:
        checks.extend(rv["checks"]); story.extend(rv["story"])
        if rv["triggers"]:
            order = P["status_priority"]
            status = min(rv["triggers"] | ({status} if status != "MATCHED" else set()), key=lambda x: order.index(x) if x in order else 99)
            triggered_g = rv["triggers"] | {status}
    bad = [(i, k, v) for i in items for k, v in (i.bad or {}).items()] + [(b, k, v) for k, v in (b.bad or {}).items()]
    if bad:
        status = "INVALID_DATA"; triggered_g.add("INVALID_DATA")
        _check(checks, "readable", "Source values are readable", "fail", "; ".join(f"{r.nid} {k} = '{v}'" for r, k, v in bad[:4]), triggers="INVALID_DATA")
    sett = settlement_for(P, proc)
    if dates:
        lag = (b.date - dates[-1]).days
        _check(checks, "timing", "Payout timing", "pass" if lag <= sett["max_lag_days"] else "warn",
               f"{lag} day(s) after the last item; expected up to {sett['max_lag_days']}", sett["max_lag_days"], lag)
    links = [{"uid": b.uid, "source": "bank", "role": "deposit", "method": g["method"], "allocated": b.amount, "score": METHOD_SCORE.get(g["method"], 0.9)}]
    links += [{"uid": i.uid, "source": "proc", "role": "item", "method": g["method"], "allocated": i.net, "score": METHOD_SCORE.get(g["method"], 0.9)} for i in items]
    links += [{"uid": e.uid, "source": "gl", "role": "gl", "method": "payout_id", "allocated": e.amount, "score": 1.0} for e in g.get("gls", [])]
    g2 = dict(g, processor=proc)
    ctx.group_status[g["key"]] = status
    return _finish(None, ctx, status, checks, flags, story, links, triggered_g, b.amount, b.currency, ctx.to_cad(b.amount, b.currency, b.date), b.date,
                   {"currency": b.currency, "expected": total, "deposit": b.amount, "gross": round(sum(i.gross for i in items), 2),
                    "fee": -round(sum(i.fee for i in items), 2), "items": len(items)}, group=g2)


def classify_orphan_bank(c: Chain, ctx: Ctx) -> dict:
    b = c.banks[0]
    checks, story = [], []
    amb = next((f for f in b.flags if f["code"] == "ambiguous"), None)
    flags = [f for f in b.flags if f["code"] != "ambiguous"]
    story.append(f"Bank {'deposit' if b.amount >= 0 else 'withdrawal'} {b.nid} of {money(b.amount, b.currency)} on {b.date}" +
                 (f" ('{b.description}')" if b.description else "") + (f" with reference {b.ref_raw}" if b.ref_raw else "") + ".")
    if amb:
        status = "AMBIGUOUS"
        c.candidates = amb.get("candidates", [])
        _check(checks, "match", "One clear counterpart", "fail", f"{len(c.candidates)} gifts/payments have this amount in the window.", triggers="AMBIGUOUS")
        story.append(f"{len(c.candidates)} records could explain it: " + "; ".join(x["label"] for x in c.candidates[:4]) + ".")
    else:
        status = "UNIDENTIFIED_DEPOSIT"
        why = f"Reference {b.ref_raw} is not found in any other source." if b.ref_raw else "No reference, payout id or matching amount found."
        _check(checks, "match", "Deposit explained by a gift or payout", "fail", why, triggers="UNIDENTIFIED_DEPOSIT")
        story.append(why)
    if abs(b.amount) >= ctx.params["anomaly"]["large_gift_cad"]:
        flags.append({"code": "large_unidentified", "severity": "medium", "label": "Large unexplained bank item", "detail": ""})
    links = [{"uid": b.uid, "source": "bank", "role": "deposit", "method": c.methods.get(b.uid, "none"), "allocated": b.amount, "score": 1.0}]
    return _finish(c, ctx, status, checks, flags, story, links, {status}, b.amount, b.currency, ctx.to_cad(b.amount, b.currency, b.date), b.date,
                   {"currency": b.currency, "deposit": b.amount, "expected": None})


def classify_orphan_gl(c: Chain, ctx: Ctx) -> dict:
    checks, story = [], []
    e = c.gls[0]
    total = round(sum(x.amount for x in c.gls), 2)
    story.append(f"Journal {', '.join(x.nid for x in c.gls)} posts {money(total, e.currency)} to {', '.join(sorted({x.account for x in c.gls}))} on {e.date}"
                 f" with reference {e.ref_raw or '(blank)'}, but no gift, payment or deposit has that reference.")
    _check(checks, "gl_source", "Journal traces to a source transaction", "fail", "No supporting gift, processor or bank record.", triggers="GL_ISSUE")
    links = [{"uid": x.uid, "source": "gl", "role": "gl", "method": "none", "score": 1.0} for x in c.gls]
    return _finish(c, ctx, "GL_ISSUE", checks, [], story, links, {"GL_ISSUE"}, total, e.currency, ctx.to_cad(total, e.currency, e.date), e.date,
                   {"currency": e.currency, "gl_revenue": total})
