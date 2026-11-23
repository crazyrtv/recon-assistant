"""Link records from the four sources into reconciliation chains.

Linking layers, strongest first. Each link records the rule that made it and a
score, so every match can be explained and audited:

  1. reviewer      - a person linked / unlinked this record before (link memory)
  2. ref_*         - shared payment reference (exact, re-formatted, alias, or
                     extracted from a bank description)
  3. payout_id     - bank deposit names a processor payout/batch id
  4. ref_fuzzy     - reference differs by a typo AND amount + date agree
  5. name_amount   - amount + date window + donor name in the bank narrative
  6. amount_date   - unique amount + date window match
  7. amount_date_fungible - k identical deposits for k identical items
  8. batch_sum     - deposit equals the sum of one processor's items over a
                     contiguous run of settlement dates (excluding at most three
                     unrelated items, only if that explanation is unique)
Anything left over becomes an orphan / ambiguous case for a person.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import timedelta
from difflib import SequenceMatcher
from typing import Optional

from .. import logs
from .params import settlement_for, money_tol
from .records import Rec

log = logs.get("engine.match")

METHOD_SCORE = {
    "reviewer": 0.999, "ref_exact": 0.995, "ref_normalized": 0.985, "ref_extracted": 0.975,
    "ref_alias": 0.97, "payout_id": 0.98, "ref_fuzzy": 0.88, "batch_sum": 0.90,
    "name_amount": 0.80, "amount_date": 0.80, "amount_date_fungible": 0.72,
}
METHOD_LABEL = {
    "reviewer": "confirmed by a reviewer", "ref_exact": "same payment reference",
    "ref_normalized": "same payment reference (different formatting)",
    "ref_extracted": "payment reference found in the bank description",
    "ref_alias": "payment reference via an approved alias rule",
    "payout_id": "payout id in the bank description", "ref_fuzzy": "reference differs by one character; amount and date agree",
    "batch_sum": "deposit equals the sum of the processor's items for those dates",
    "name_amount": "same amount, close date and donor name in bank narrative",
    "amount_date": "only record with this amount within the settlement window",
    "amount_date_fungible": "identical amounts on the same dates (interchangeable)",
}
RETURN_WORDS = re.compile(r"\b(RETURN|RETURNED|NSF|REVERSAL|REJECT)\b")
NAME_STOP = {"INTERAC", "E", "TRF", "ETRF", "ETRANSFER", "TRANSFER", "FROM", "DEPOSIT", "MOBILE", "CHQ", "CHEQUE",
             "REF", "PAYMENT", "MISC", "BRANCH", "ONLINE", "AUTODEPOSIT", "DEP", "THE", "AND", "OF", "SEND"}


@dataclass
class Chain:
    key: str
    kind: str = "payment"        # payment | payout | orphan_bank | orphan_gl
    ref: Optional[str] = None
    gifts: list = field(default_factory=list)
    procs: list = field(default_factory=list)
    banks: list = field(default_factory=list)      # ref-linked bank lines (deposits or returns)
    gls: list = field(default_factory=list)
    dups: list = field(default_factory=list)
    alloc: list = field(default_factory=list)      # deposits via payouts/batches: {uid, amount, method, group, date}
    methods: dict = field(default_factory=dict)    # uid -> method
    scores: dict = field(default_factory=dict)     # uid -> score when it depends on the evidence
    candidates: list = field(default_factory=list)
    groups: set = field(default_factory=set)
    flags: list = field(default_factory=list)

    def add(self, r: Rec, method: str) -> None:
        getattr(self, {"gift": "gifts", "proc": "procs", "bank": "banks", "gl": "gls"}[r.source]).append(r)
        self.methods[r.uid] = method

    def remove(self, r: Rec) -> None:
        lst = getattr(self, {"gift": "gifts", "proc": "procs", "bank": "banks", "gl": "gls"}[r.source])
        if r in lst:
            lst.remove(r)
        self.methods.pop(r.uid, None)

    def all_recs(self) -> list[Rec]:
        return self.gifts + self.procs + self.banks + self.gls

    @property
    def charges(self):
        return [p for p in self.procs if p.type in ("Charge", "Payment", "")]

    @property
    def expected_net(self) -> float:
        return round(sum(p.net for p in self.procs), 2)

    def deposits(self) -> list[dict]:
        out = [{"uid": b.uid, "amount": b.amount, "method": self.methods.get(b.uid, "ref_exact"), "date": b.date, "group": None}
               for b in self.banks if not is_return(b)]
        return out + self.alloc

    def returns(self) -> list[Rec]:
        return [b for b in self.banks if is_return(b)]

    @property
    def has_cash(self) -> bool:
        return bool(self.deposits())

    def first_date(self):
        ds = [r.date for r in (self.charges or self.procs or self.gifts) if r.date]
        return min(ds) if ds else None

    def processor(self) -> str:
        return (self.procs[0].processor if self.procs else "") or ""


def is_return(b: Rec) -> bool:
    return b.amount < 0 and bool(RETURN_WORDS.search((b.description or "").upper()))


def levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def _tokens(s: str) -> list[str]:
    return [t for t in re.findall(r"[A-Z]+", (s or "").upper()) if t not in NAME_STOP and not t.isdigit()]


def name_similarity(desc: str, donor: str) -> float:
    a, b = _tokens(desc), _tokens(donor)
    if not a or not b:
        return 0.0
    hits = 0
    used = set()
    for t in a:
        for j, u in enumerate(b):
            if j in used:
                continue
            if t == u or (len(t) == 1 and u.startswith(t)) or (len(u) == 1 and t.startswith(u)) or \
                    (min(len(t), len(u)) >= 4 and (t.startswith(u) or u.startswith(t))):
                hits += 1
                used.add(j)
                break
    overlap = 2 * hits / (len(a) + len(b))
    ratio = SequenceMatcher(None, " ".join(sorted(a)), " ".join(sorted(b))).ratio()
    return round(max(overlap, 0.9 * ratio), 3)


def build_chains(recs: dict[str, list[Rec]], params: dict, memory: list[dict]) -> tuple[dict[str, Chain], dict[str, dict]]:
    tol = money_tol(params)
    chains: dict[str, Chain] = {}
    where: dict[str, str] = {}            # uid -> chain key
    loose: dict[str, list[Rec]] = defaultdict(list)
    by_uid = {r.uid: r for lst in recs.values() for r in lst}
    unlink = {(m["uid"], m["case_key"]) for m in memory if m["action"] == "unlink"}
    forced = {m["uid"]: m["case_key"] for m in memory if m["action"] == "link"}

    def chain(key: str, kind: str = "payment") -> Chain:
        if key not in chains:
            chains[key] = Chain(key=key, kind=kind, ref=key[4:] if key.startswith("REF:") else None)
        return chains[key]

    def put(r: Rec, key: str, method: str, kind: str = "payment"):
        chain(key, kind).add(r, method)
        where[r.uid] = key

    def take(r: Rec):
        k = where.pop(r.uid, None)
        if k:
            chains[k].remove(r)
        elif r in loose[r.source]:
            loose[r.source].remove(r)

    # 1. shared references ------------------------------------------------------
    for src in ("gift", "proc", "bank", "gl"):
        for r in recs[src]:
            if r.dup_of:
                continue
            key = f"REF:{r.ref}" if r.ref else None
            if key and (r.uid, key) not in unlink:
                put(r, key, "ref_" + (r.ref_method or "exact"))
            else:
                loose[src].append(r)

    # 1b. reviewer link memory overrides -------------------------------------------
    for uid, key in forced.items():
        r = by_uid.get(uid)
        if r and not r.dup_of:
            take(r)
            put(r, key, "reviewer", "orphan_bank" if key.startswith("ORPHAN:") else "payment")

    # References used by only one source are not links: dissolve bank-only chains so
    # their deposits can be matched by the weaker layers below.
    for key in list(chains):
        c = chains[key]
        if c.banks and not (c.gifts or c.procs) and not any(c.methods.get(b.uid) == "reviewer" for b in c.banks):
            for b in list(c.banks):
                take(b)
                loose["bank"].append(b)

    # 2. gift <-> processor by fuzzy reference / amount when the reference failed ---
    _link_gifts_to_processor(chains, where, params, put, take)

    # 3. payouts named in the bank description ----------------------------------
    groups: dict[str, dict] = {}
    items_by_payout: dict[str, list[Rec]] = defaultdict(list)
    for p in recs["proc"]:
        if p.payout and not p.dup_of:
            items_by_payout[p.payout].append(p)
    for b in list(loose["bank"]):
        if b.payout and b.payout in items_by_payout:
            loose["bank"].remove(b)
            gkey = f"PAYOUT:{b.payout}"
            _attach_group(gkey, b, items_by_payout[b.payout], "payout_id", chains, where, groups, chain)

    # 4. single deposits by amount / date / name ---------------------------------
    _match_single_deposits(loose, chains, where, params, put)

    # 5. batches without an id: deposit == sum of one processor's items over a date run
    for b in sorted(list(loose["bank"]), key=lambda x: (x.date, x.nid)):
        if b.amount <= 0:
            continue
        hit = _find_batch(b, chains, params)
        if hit:
            loose["bank"].remove(b)
            _attach_group(f"BATCH:{b.nid}", b, hit, "batch_sum", chains, where, groups, chain)

    # 5b. ledger lines posted per payout (no payment reference, a PayoutID) belong to that payout
    for gl in list(loose["gl"]):
        gkey = f"PAYOUT:{gl.payout}" if gl.payout else None
        if gkey in groups:
            loose["gl"].remove(gl)
            groups[gkey].setdefault("gls", []).append(gl)
            where[gl.uid] = gkey

    # 6. leftovers -------------------------------------------------------------------
    for b in loose["bank"]:
        put(b, f"ORPHAN:{b.uid}", "none", "orphan_bank")
    for g in loose["gift"]:
        put(g, f"ORPHAN:{g.uid}", "none")
    for p in loose["proc"]:
        put(p, f"ORPHAN:{p.uid}", "none")
    for gl in loose["gl"]:
        put(gl, f"ORPHAN:{gl.uid}", "none", "orphan_gl")
    for c in chains.values():
        if c.gls and not (c.gifts or c.procs or c.banks or c.alloc):
            c.kind = "orphan_gl"
        if c.banks and not (c.gifts or c.procs) and c.kind == "payment":
            c.kind = "orphan_bank"

    # 7. attach duplicates to the chain of the row they repeat --------------------
    for lst in recs.values():
        for r in lst:
            if r.dup_of:
                k = where.get(r.dup_of)
                if k:
                    chains[k].dups.append(r)
                    chains[k].methods[r.uid] = "duplicate"
    for k in [k for k, c in chains.items() if not (c.all_recs() or c.alloc or c.dups)]:
        del chains[k]
    methods = Counter(m for c in chains.values() for m in c.methods.values())
    methods.update(a["method"] for c in chains.values() for a in c.alloc)
    log.info("linked %d records into %d chains | by rule: %s | payout/batch groups: %d | unmatched bank: %d | unmatched GL: %d | ambiguous: %d",
             sum(len(v) for v in recs.values()), len(chains), dict(methods.most_common()), len(groups),
             sum(1 for c in chains.values() if c.kind == "orphan_bank"), sum(1 for c in chains.values() if c.kind == "orphan_gl"),
             sum(1 for c in chains.values() if c.candidates))
    if log.isEnabledFor(10):
        for g in groups.values():
            log.debug("group %s: bank %s %.2f <- %d processor items (%s)", g["key"], g["bank"].nid, g["bank"].amount, len(g["items"]), g["method"])
    return chains, groups


def _attach_group(gkey, bank, items, method, chains, where, groups, chain):
    groups[gkey] = {"key": gkey, "bank": bank, "items": list(items), "method": method}
    per_chain: dict[str, float] = defaultdict(float)
    for it in items:
        k = where.get(it.uid)
        if not k:
            k = f"ORPHAN:{it.uid}"
            chain(k).add(it, "none")
            where[it.uid] = k
        per_chain[k] += it.net
    for k, amt in per_chain.items():
        chains[k].alloc.append({"uid": bank.uid, "amount": round(amt, 2), "method": method, "date": bank.date, "group": gkey})
        chains[k].groups.add(gkey)


def _unpaid(chains: dict[str, Chain]) -> list[Chain]:
    return [c for c in chains.values() if c.procs and not c.has_cash and abs(c.expected_net) > 0.004]


def _find_batch(b: Rec, chains: dict[str, Chain], params: dict) -> Optional[list[Rec]]:
    tol = money_tol(params)
    by_proc: dict[str, dict] = defaultdict(lambda: defaultdict(list))
    desc = (b.description or "").upper()
    kw = params["matching"].get("batch_keywords", {})
    for c in _unpaid(chains):
        if c.procs[0].currency != b.currency or not c.first_date():
            continue
        words = kw.get(c.processor(), [c.processor().upper()])
        if desc and not any(w in desc for w in words):
            continue
        s = settlement_for(params, c.processor())
        lag = (b.date - c.first_date()).days
        if 0 <= lag <= s["max_lag_days"] + 3:
            by_proc[c.processor()][c.first_date()].append(c)
    hits: dict[int, dict] = {0: {}, 1: {}, 2: {}, 3: {}}   # exclusions needed -> {member keys: members}
    for proc, by_date in by_proc.items():
        dates = sorted(by_date)
        for i in range(len(dates)):
            total, members = 0.0, []
            for j in range(i, min(len(dates), i + 4)):
                for c in by_date[dates[j]]:
                    total += c.expected_net
                    members.append(c)
                if len(members) > params["matching"]["batch_max_items"]:
                    break
                if len(members) < 2:
                    continue
                diff = round(total - b.amount, 2)
                found, k = None, 0
                if abs(diff) <= tol:
                    found = list(members)
                else:
                    # The run may contain items paid elsewhere or never paid: allow excluding up to three.
                    ex = _exclusions(members, diff, tol)
                    if ex:
                        k = len(ex)
                        drop = {id(x) for x in ex}
                        found = [m for m in members if id(m) not in drop]
                if found and len(found) >= 2:
                    hits[k][tuple(sorted(c.key for c in found))] = found
    # Prefer the explanation that needs the fewest exclusions; it must be unique.
    for k in (0, 1, 2, 3):
        if hits[k]:
            if len(hits[k]) == 1:
                return [p for c in next(iter(hits[k].values())) for p in c.procs]
            return None
    return None


def _exclusions(members: list, diff: float, tol: float):
    """The set of 1-3 members whose nets add up to diff (fewest exclusions first).

    Unique answer -> that set. Several answers that differ only by swapping identical
    amounts -> pick one deterministically and flag every look-alike for a person
    (totals are right whichever is picked). Genuinely different answers -> None.
    """
    cents = lambda x: int(round(x * 100))
    target = cents(diff)
    t = max(1, cents(tol))
    by_net: dict[int, list] = defaultdict(list)
    for m in members:
        by_net[cents(m.expected_net)].append(m)

    def near(v):
        return [m for d in range(-t, t + 1) for m in by_net.get(v + d, [])]

    by_key = {m.key: m for m in members}

    def candidates(k: int, cap: int = 400) -> list[tuple]:
        out: set = set()
        if k == 1:
            out = {(m.key,) for m in near(target)}
        elif k == 2 and len(members) <= 2000:
            for x in members:
                for y in near(target - cents(x.expected_net)):
                    if y is not x:
                        out.add(tuple(sorted((x.key, y.key))))
                if len(out) > cap:
                    return []
        elif k == 3 and len(members) <= 450:
            for i, x in enumerate(members):
                for y in members[i + 1:]:
                    for z in near(target - cents(x.expected_net) - cents(y.expected_net)):
                        if z is not x and z is not y:
                            out.add(tuple(sorted((x.key, y.key, z.key))))
                    if len(out) > cap:
                        return []
        return [tuple(by_key[k] for k in c) for c in sorted(out)]

    for k in (1, 2, 3):
        sets = candidates(k)
        if not sets:
            continue
        if len(sets) == 1:
            return list(sets[0])
        if len({tuple(sorted(cents(m.expected_net) for m in c)) for c in sets}) == 1:
            pick = sets[-1]
            peers = {m.key: m for c in sets for m in c}
            for m in peers.values():  # every look-alike is flagged so none can be bulk-approved unseen
                m.flags.append({"code": "batch_exclusion_guess", "severity": "medium",
                                "label": f"Identical items: {len(peers)} could be the {k} not in the bank batch",
                                "detail": "The batch total is explained by leaving out items of these amounts, but identical items could be "
                                          "the ones. Totals are right; confirm which donor's payment is outstanding.",
                                "peers": sorted(peers)})
            return list(pick)
        return None
    return None


def _link_gifts_to_processor(chains, where, params, put, take):
    tol = money_tol(params)
    channels = params["channels"]
    gift_only = [c for c in chains.values() if c.gifts and not c.procs
                 and channels.get(c.gifts[0].channel, {"expects_processor": True}).get("expects_processor", True)]
    proc_only = [c for c in chains.values() if c.procs and not c.gifts]
    if not gift_only or not proc_only:
        return
    idx: dict[tuple, list[Chain]] = defaultdict(list)
    for pc in proc_only:
        ch = pc.charges
        if ch:
            idx[(round(sum(p.gross for p in ch), 2), ch[0].currency, ch[0].processor)].append(pc)
    for gc in gift_only:
        g = gc.gifts[0]
        cands = []
        proc = channels.get(g.channel, {}).get("processor") or "Stripe"
        for pc in idx.get((round(sum(x.amount for x in gc.gifts), 2), g.currency, proc), []):
            pd = pc.first_date()
            if pd and g.date and abs((pd - g.date).days) <= 2:
                dist = levenshtein(g.ref or "", pc.ref or "") if g.ref and pc.ref else 99
                cands.append((dist, pc))
        fuzzy = [pc for d, pc in cands if d <= params["reference"]["fuzzy_max_distance"]]
        target, method = None, None
        if len(fuzzy) == 1:
            target, method = fuzzy[0], "ref_fuzzy"
        elif len(cands) == 1:
            target, method = cands[0][1], "amount_date"
        if target and target.key in chains and not target.gifts:
            for r in list(gc.gifts) + list(gc.gls):
                take(r)
                put(r, target.key, method)
            target.flags.append({"code": "ref_mismatch", "severity": "medium",
                                 "label": f"Reference differs: gift says {g.ref_raw or '(blank)'}, processor says {target.procs[0].ref_raw}",
                                 "detail": "Linked on amount and date. Correct the reference in the donor system."})
        elif len(cands) > 1:
            gc.candidates += [{"key": pc.key, "uid": pc.procs[0].uid, "label": f"{pc.procs[0].nid} {pc.procs[0].gross:.2f} {pc.procs[0].currency}",
                               "score": 0.5, "why": "same amount, close date"} for _, pc in cands]


def _match_single_deposits(loose, chains, where, params, put):
    tol = money_tol(params)
    window = params["matching"]["amount_date_window_days"]
    smin = params["matching"]["name_similarity_min"]
    margin = params["matching"]["name_similarity_margin"]
    channels = params["channels"]

    targets = []   # (chain, expected amount, currency, date, donor)
    for c in _unpaid(chains):
        d = c.first_date()
        if d:
            targets.append((c, c.expected_net, c.procs[0].currency, d, c.gifts[0].donor if c.gifts else ""))
    for c in chains.values():
        if c.gifts and not c.procs and not c.has_cash and \
                not channels.get(c.gifts[0].channel, {"expects_processor": True}).get("expects_processor", True):
            g = c.gifts[0]
            targets.append((c, round(sum(x.amount for x in c.gifts), 2), g.currency, g.date, g.donor))

    banks = [b for b in loose["bank"] if abs(b.amount) > 0.004]
    cand: dict[str, list[tuple]] = {}
    for b in banks:
        lst = []
        for c, amt, ccy, d, donor in targets:
            if ccy != b.currency or abs(amt - b.amount) > tol or not d or not b.date:
                continue
            lag = (b.date - d).days
            if -2 <= lag <= window:
                lst.append((c, name_similarity(b.description, donor) if donor else 0.0, lag))
        cand[b.uid] = lst
    bank_by_uid = {b.uid: b for b in banks}
    linked_chains: set[str] = set()

    def link(b, c, method, score):
        loose["bank"].remove(b)
        put(b, c.key, method)
        if method == "name_amount":
            c.scores[b.uid] = round(0.6 + 0.35 * score, 3)
        linked_chains.add(c.key)

    changed = True
    while changed:
        changed = False
        claims: dict[str, list[str]] = defaultdict(list)
        for buid, lst in cand.items():
            if buid in bank_by_uid and bank_by_uid[buid] in loose["bank"]:
                for c, s, lag in lst:
                    if c.key not in linked_chains:
                        claims[c.key].append(buid)
        for buid, lst in list(cand.items()):
            b = bank_by_uid[buid]
            if b not in loose["bank"]:
                continue
            live = [(c, s, lag) for c, s, lag in lst if c.key not in linked_chains]
            if not live:
                continue
            live.sort(key=lambda x: (-x[1], abs(x[2])))
            if len(live) == 1 and claims[live[0][0].key] == [buid]:
                c, s, _ = live[0]
                link(b, c, "name_amount" if s >= smin else "amount_date", s)
                changed = True
            elif live[0][1] >= smin and (len(live) == 1 or live[0][1] - live[1][1] >= margin):
                link(b, live[0][0], "name_amount", live[0][1])
                changed = True
    # fungible: k identical deposits competing for k identical items
    groups: dict[tuple, list] = defaultdict(list)
    for buid, lst in cand.items():
        b = bank_by_uid[buid]
        if b in loose["bank"]:
            live = tuple(sorted(c.key for c, _, _ in lst if c.key not in linked_chains))
            if live:
                groups[(live, b.amount)].append(b)
    for (keys, _), bs in groups.items():
        if len(bs) == len(keys) and len(bs) > 1:
            cs = sorted((chains[k] for k in keys), key=lambda c: (c.first_date(), c.key))
            for b, c in zip(sorted(bs, key=lambda x: (x.date, x.nid)), cs):
                link(b, c, "amount_date_fungible", 0)
    # still ambiguous: tell both sides about each other
    for buid, lst in cand.items():
        b = bank_by_uid[buid]
        live = [(c, s, lag) for c, s, lag in lst if c.key not in linked_chains]
        if b in loose["bank"] and live:
            b.flags.append({"code": "ambiguous", "severity": "medium",
                            "label": f"{len(live)} possible matches for this deposit", "detail": ""})
            b_cands = []
            for c, s, lag in live:
                lead = (c.gifts or c.procs)[0]
                c.candidates.append({"uid": b.uid, "key": f"ORPHAN:{b.uid}", "label": f"Deposit {b.nid} {b.amount:.2f} {b.currency} on {b.date}",
                                     "score": s, "why": f"same amount, {lag} day(s) after; name match {s:.0%}" if s else f"same amount, {lag} day(s) after"})
                b_cands.append({"uid": lead.uid, "key": c.key, "label": f"{'Gift' if c.gifts else 'Charge'} {lead.nid} {(lead.amount or lead.gross):.2f} {lead.currency} ({c.gifts[0].donor if c.gifts else ''})",
                                "score": s, "why": f"same amount, {lag} day(s) earlier; name match {s:.0%}" if s else f"same amount, {lag} day(s) earlier"})
            b.flags[-1]["candidates"] = b_cands
