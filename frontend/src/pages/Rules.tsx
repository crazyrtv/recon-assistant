import React, { useState } from "react";
import {
  ArrowLeftRight, ArrowRight, BrainCircuit, Calculator, CheckCircle2, Clock, FlaskConical, GitBranch, GraduationCap, Link2, Loader2, RotateCcw, Settings2,
  ShieldCheck, Siren, Sparkles, UserCheck, XCircle,
} from "lucide-react";
import { api } from "../api";
import { useApp, useFetch } from "../store";
import Chart, { axisCommon } from "../components/Chart";
import { Card, Empty, PageHeader, Spinner, StatusChip, Tone } from "../components/ui";
import { fmtMoney, fmtPct, itemName, AI_NAME } from "../theme";

export default function Rules() {
  const { data, reload } = useFetch<any>("/api/rules");
  const { solo, simple } = useApp();
  if (!data) return <Spinner />;
  if (solo) return <SoloRules data={data} reload={reload} simple={simple} />;
  const open = data.proposals.filter((p: any) => p.status === "open");
  const closed = data.proposals.filter((p: any) => p.status !== "open");
  return (
    <div className="space-y-5">
      <PageHeader title="Rules & learning"
        subtitle="What the assistant does today, in plain words. When someone ticks Teach on a decision, it suggests a rule change here. Back-test it on this month's data, then approve or reject it. Nothing changes on its own."
      />
      {open.length > 0 && <div className="card border-[#6250d6]/40 bg-[#6250d6]/[.04] p-4">
        <div className="mb-3 text-sm font-semibold text-[#6250d6]">{open.length} suggested rule change{open.length === 1 ? "" : "s"} waiting for approval - back-test, then approve or reject</div>
        <div className="space-y-3">{open.map((p: any) => <Proposal key={p.id} p={p} onChange={reload} />)}</div>
      </div>}
      <RuleBook p={data.params} onChange={reload} />
      <LoopDiagram />
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-3">
        <div className="space-y-4 xl:col-span-2">
          <Card title={`Proposals waiting for approval (${open.length})`} subtitle="Each proposal shows the evidence it came from, exactly what would change, and its effect when re-run on this month's data.">
            {open.length === 0 ? <Empty title="No open proposals">Confirm or correct an item with “Teach the rules” ticked. A proposal appears here once the pattern has been seen {data.params.learning?.min_support ?? 1} time(s).</Empty> :
              <p className="text-sm text-ink2">Shown at the top of this page.</p>}
          </Card>
          {closed.length > 0 && (
            <Card title="Decided proposals" pad={false}>
              <table className="w-full"><tbody>
                {closed.map((p: any) => (
                  <tr key={p.id}><td className="td"><Tone tone={p.status === "approved" ? "good" : "critical"}>{p.status}</Tone></td>
                    <td className="td text-sm font-medium">{p.title}</td><td className="td text-xs text-ink2">{p.decided_by} · {p.decided_at?.slice(0, 16).replace("T", " ")}</td>
                    <td className="td text-xs text-ink2">{p.decision_note}</td></tr>
                ))}
              </tbody></table>
            </Card>
          )}
          <Calibration rows={data.calibration} />
        </div>
        <div className="space-y-4">
          <Versions versions={data.versions} active={data.active_version} onChange={reload} />
          <Patterns rows={data.patterns} />
        </div>
      </div>
    </div>
  );
}

// One person: a change (edited here, or taught from a decision) applies straight away and re-checks everything.
// Nothing to approve - every change is still versioned and one click undoes it.
function SoloRules({ data, reload, simple }: { data: any; reload: () => void; simple: boolean }) {
  const { user, toast, refresh } = useApp();
  const learned = data.proposals.filter((p: any) => p.status === "approved");
  const ver = (pid: number) => data.versions.find((v: any) => v.proposal_id === pid);
  const undo = async (p: any) => {
    const v = ver(p.id);
    if (!v || !confirm(`Undo "${p.title}"? The rules go back to how they were before it, and everything is re-checked.`)) return;
    try { await api.post("/api/rules/rollback", { version: v.parent, by: user?.name, note: `Undo: ${p.title}` }); toast(`Undone: ${p.title}`); reload(); refresh(); }
    catch (e: any) { toast(e.message, "err"); }
  };
  return (
    <div className="space-y-5">
      <PageHeader title="Rules & learning"
        subtitle="What the assistant does, in plain words. Change a value here, or tick Teach on a decision: the change applies straight away and everything is re-checked. Every change is kept and can be undone." />
      <div className="card flex flex-wrap items-center gap-3 p-4 text-sm">
        {[[UserCheck, "You decide an item", "tick Teach if it is normal"], [Sparkles, "A rule is learned", "and applied at once"], [GitBranch, "Everything is re-checked", "undo any time below"]].map(([I, t, d]: any, i) => (
          <div key={i} className="flex items-center gap-3">
            <div className="flex items-center gap-2 rounded-lg bg-surface px-3 py-2"><I size={16} className="text-brand" /><div><b>{t}</b><div className="text-xs text-ink2">{d}</div></div></div>
            {i < 2 && <ArrowRight size={16} className="text-muted" />}
          </div>
        ))}
      </div>
      <Card title={`What it has learned (${learned.length})`} subtitle="Rules added by your Teach decisions or your changes, newest first." pad={false}>
        {learned.length === 0 ? <div className="p-4"><Empty title="Nothing learned yet">Confirm or correct an item with “Teach the rules” ticked - the rule is created and applied straight away.</Empty></div> : (
          <table className="w-full"><tbody>
            {learned.map((p: any) => (
              <tr key={p.id}>
                <td className="td"><div className="text-sm font-medium">{p.title}</div><div className="text-xs text-ink2">{p.description}</div></td>
                <td className="td whitespace-nowrap text-xs text-ink2">{p.decided_at?.slice(0, 10)}</td>
                <td className="td text-right">{ver(p.id)?.version === data.active_version
                  ? <button className="btn-outline py-1 text-xs" onClick={() => undo(p)}><RotateCcw size={12} /> Undo</button>
                  : <span className="text-[11px] text-muted">earlier change</span>}</td>
              </tr>))}
          </tbody></table>
        )}
      </Card>
      <RuleBook p={data.params} onChange={reload} />
      {!simple && <div className="grid grid-cols-1 gap-4 xl:grid-cols-3">
        <div className="xl:col-span-2"><Calibration rows={data.calibration} /></div>
        <Versions versions={data.versions} active={data.active_version} onChange={reload} />
      </div>}
    </div>
  );
}

function LoopDiagram() {
  const steps = [
    { icon: UserCheck, t: "Reviewer decides", d: "Accept, correct or reject - with a reason. Tick “teach” if the pattern is normal." },
    { icon: BrainCircuit, t: "Calibrate", d: "Rule reliability updates from approvals vs corrections (automatic, visible)." },
    { icon: Sparkles, t: "Propose", d: "Repeated, consistent corrections become a small rule change (statistics, or AI reading the reason)." },
    { icon: FlaskConical, t: "Back-test", d: "Re-run this month with the change: what moves, accuracy before / after." },
    { icon: ShieldCheck, t: "You approve", d: "After the back-test you approve or reject it (in team mode, someone other than the proposer)." },
    { icon: GitBranch, t: "New rule set version", d: "Versioned, diffable, reversible - next run uses it." },
  ];
  return (
    <div className="card flex flex-wrap items-stretch gap-2 p-4">
      {steps.map((s, i) => (
        <div key={i} className="flex flex-1 items-center gap-2" style={{ minWidth: 180 }}>
          <div className="flex-1 rounded-lg bg-surface p-3">
            <div className="flex items-center gap-2 text-sm font-semibold"><s.icon size={16} className="text-brand" />{s.t}</div>
            <div className="mt-1 text-xs text-ink2">{s.d}</div>
          </div>
          {i < steps.length - 1 && <ArrowRight size={16} className="shrink-0 text-muted" />}
        </div>
      ))}
    </div>
  );
}

function Proposal({ p, onChange }: { p: any; onChange: () => void }) {
  const { user, toast, refresh } = useApp();
  const [busy, setBusy] = useState("");
  const [note, setNote] = useState("");
  const bt = p.backtest;
  const act = async (what: string, fn: () => Promise<any>) => {
    setBusy(what);
    try { const r = await fn(); toast(what === "approve" ? `Rule set v${r.version} is live - reconciliation re-run` : what === "reject" ? "Proposal rejected" : "Back-test complete"); onChange(); refresh(); }
    catch (e: any) { toast(e.message, "err"); } finally { setBusy(""); }
  };
  const approver = user?.role === "approver";
  return (
    <div className="rounded-xl border border-line p-4">
      <div className="flex flex-wrap items-center gap-2">
        <Tone tone={p.source === "ai" ? "info" : "good"} icon={p.source === "ai" ? Sparkles : BrainCircuit}>
          {p.source === "learner" ? "learned from decisions" : p.source === "ai" ? "AI read reviewer reasons" : p.source === "text" ? "parsed from reviewer reason" : "manual"}
        </Tone>
        <span className="font-semibold">{p.title}</span>
        <span className="ml-auto text-xs text-muted">taught {p.support} time{p.support === 1 ? "" : "s"} · {p.created_at.slice(0, 10)}</span>
      </div>
      <p className="mt-1 text-sm text-ink2">{p.description}</p>
      <div className="mt-3 grid grid-cols-1 gap-3 lg:grid-cols-2">
        <div>
          <div className="label mb-1">What changes</div>
          {p.changes.map((c: any, i: number) => (
            <div key={i} className="mb-1 flex flex-wrap items-center gap-1.5 rounded-md bg-surface px-2 py-1 font-mono text-xs">
              <span className="text-ink2">{c.path}</span>
              <span className="rounded bg-[#d03b3b]/10 px-1 text-[#a32626] line-through">{JSON.stringify(c.old)}</span>
              <ArrowRight size={11} /> <span className="rounded bg-[#0ca30c]/10 px-1 text-[#086b08]">{JSON.stringify(c.new)}</span>
            </div>
          ))}
        </div>
        <div>
          <div className="label mb-1">Evidence (reviewer decisions)</div>
          <ul className="max-h-28 space-y-0.5 overflow-auto text-xs text-ink2">
            {p.evidence.map((e: any, i: number) => <li key={i}>• <span className="font-mono">{e.case_key}</span> {e.value && `(${e.value})`} - {e.by}: “{e.reason}”</li>)}
          </ul>
        </div>
      </div>
      {bt && (
        <div className="mt-3 rounded-lg bg-surface p-3">
          <div className="label mb-2">Back-test on current data · {bt.changed} item(s) change</div>
          <div className="grid grid-cols-2 gap-2 text-center text-xs sm:grid-cols-5">
            <BT label="Exceptions" a={bt.before.exceptions} b={bt.after.exceptions} lowerBetter />
            <BT label="Need sign-off" a={bt.before.signoff} b={bt.after.signoff} lowerBetter />
            <BT label="Bulk-approvable" a={bt.before.bulk} b={bt.after.bulk} />
            <BT label="Agrees with reviewers" a={bt.reviewer_agreement_before} b={bt.reviewer_agreement_after} pct />
            <BT label="Answer-key accuracy" a={bt.accuracy_before} b={bt.accuracy_after} pct />
          </div>
          {bt.changes.length > 0 && (
            <details className="mt-2 text-xs"><summary className="cursor-pointer text-brand">Items that change</summary>
              <div className="mt-1 max-h-40 overflow-auto">{bt.changes.slice(0, 60).map((c: any) => (
                <div key={c.case_key} className="flex items-center gap-2 py-0.5"><span className="w-40 truncate font-mono">{itemName(c.case_key)}</span>
                  {c.before && <StatusChip code={c.before} size="xs" />}<ArrowRight size={11} />{c.after && <StatusChip code={c.after} size="xs" />}
                  <span className="text-muted">{c.route_before} → {c.route_after}</span></div>))}</div>
            </details>
          )}
        </div>
      )}
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <button className="btn-outline" disabled={!!busy} onClick={() => act("backtest", () => api.post(`/api/rules/proposals/${p.id}/backtest`))}>
          {busy === "backtest" ? <Loader2 size={14} className="animate-spin" /> : <FlaskConical size={14} />} {bt ? "Re-run back-test" : "Back-test"}
        </button>
        <input className="input flex-1" placeholder={approver ? "Approval note (why this is right)" : "Only an approver can decide"} value={note} onChange={(e) => setNote(e.target.value)} disabled={!approver} />
        <button className="btn-outline" disabled={!approver || !!busy} onClick={() => act("reject", () => api.post(`/api/rules/proposals/${p.id}/decide`, { decision: "reject", by: user?.name, note }))}>
          <XCircle size={14} /> Reject
        </button>
        <button className="btn-primary" disabled={!approver || !!busy} onClick={() => act("approve", () => api.post(`/api/rules/proposals/${p.id}/decide`, { decision: "approve", by: user?.name, note }))}>
          {busy === "approve" ? <Loader2 size={14} className="animate-spin" /> : <CheckCircle2 size={14} />} Approve & activate
        </button>
      </div>
      {!approver && <div className="mt-1 text-[11px] text-muted">Switch user (top right) to a Finance Manager or Director to approve.</div>}
    </div>
  );
}

function BT({ label, a, b, pct, lowerBetter }: { label: string; a: number | null; b: number | null; pct?: boolean; lowerBetter?: boolean }) {
  const f = (v: number | null) => (v === null || v === undefined ? "–" : pct ? fmtPct(v, 1) : v.toLocaleString());
  const better = a !== null && b !== null && (lowerBetter ? b < a : b > a);
  const worse = a !== null && b !== null && (lowerBetter ? b > a : b < a);
  return (
    <div className="rounded-md bg-card p-2 ring-1 ring-line">
      <div className="text-[11px] text-muted">{label}</div>
      <div className="num mt-0.5 font-semibold">{f(a)} <ArrowRight size={11} className="inline" /> <span className={better ? "text-[#086b08]" : worse ? "text-[#a32626]" : ""}>{f(b)}</span></div>
    </div>
  );
}

function Calibration({ rows }: { rows: any[] }) {
  const shown = rows.filter((r) => r.n > 0);
  return (
    <Card title="Calibration: how reliable is each rule?" subtitle="Hollow = starting reliability; filled = after reviewer decisions. Confidence scores use the filled value.">
      {shown.length === 0 ? <Empty title="No reviews yet">As reviewers accept or correct suggestions, each rule's reliability moves here.</Empty> : (
        <Chart height={Math.max(140, shown.length * 34 + 40)} option={{
          grid: { left: 8, right: 70, top: 24, bottom: 8, containLabel: true },
          legend: { top: 0, left: 0, itemWidth: 10, itemHeight: 10, textStyle: { color: "#52514e", fontSize: 11 } },
          tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, formatter: (p: any[]) => { const r = shown[p[0].dataIndex]; return `<b>${r.label}</b><br/>start ${fmtPct(r.prior, 1)} → now ${fmtPct(r.posterior, 1)}<br/>${r.accepted} accepted · ${r.corrected} corrected · ${r.rejected} rejected`; } },
          xAxis: { type: "value", min: 0, max: 1, ...axisCommon, axisLabel: { ...axisCommon.axisLabel, formatter: (v: number) => `${v * 100}%` } },
          yAxis: { type: "category", data: shown.map((r) => r.label), ...axisCommon, splitLine: { show: false } },
          series: [
            { name: "Starting reliability", type: "scatter", symbolSize: 12, data: shown.map((r) => r.prior), itemStyle: { color: "#fff", borderColor: "#2a78d6", borderWidth: 2 } },
            { name: "After reviews", type: "scatter", symbolSize: 12, data: shown.map((r) => r.posterior), itemStyle: { color: "#2a78d6", borderColor: "#fff", borderWidth: 2 },
              label: { show: true, position: "right", formatter: (p: any) => `${fmtPct(p.value, 0)} (n=${shown[p.dataIndex].n})`, color: "#52514e", fontSize: 11 } },
          ],
        }} />
      )}
    </Card>
  );
}

function Patterns({ rows }: { rows: any[] }) {
  return (
    <Card title="What reviewers change" subtitle="Suggested outcome → final outcome." pad={false} className="overflow-hidden">
      {rows.length === 0 ? <div className="p-4 text-xs text-muted">No decisions yet.</div> : (
        <table className="w-full"><tbody>
          {rows.slice(0, 12).map((r, i) => (
            <tr key={i}><td className="td"><StatusChip code={r.original_status} size="xs" /></td>
              <td className="td text-center text-[11px] text-muted">{r.action === "accept" ? "kept" : r.action === "correct" ? "→" : "rejected"}</td>
              <td className="td">{r.final_status ? <StatusChip code={r.final_status} size="xs" /> : <span className="text-xs text-muted">needs investigation</span>}</td>
              <td className="td num text-right font-semibold">{r.n}</td></tr>
          ))}
        </tbody></table>
      )}
    </Card>
  );
}

function Versions({ versions, active, onChange }: { versions: any[]; active: number; onChange: () => void }) {
  const { user, toast, refresh, solo } = useApp();
  const rollback = async (v: number) => {
    if (!confirm(`Roll back to rule set v${v}? This creates a new version with v${v}'s settings and re-runs the reconciliation.`)) return;
    try { await api.post("/api/rules/rollback", { version: v, by: user?.name, note: "Rollback from rules page" }); toast(`Rolled back to v${v}`); onChange(); refresh(); }
    catch (e: any) { toast(e.message, "err"); }
  };
  return (
    <Card title={solo ? "History" : "Rule set versions"} subtitle={solo ? "Every version of the rules; restore any of them." : "Every change is versioned with who approved it."}>
      <ol className="space-y-3">
        {versions.map((v) => (
          <li key={v.version} className={`rounded-lg border p-2.5 text-xs ${v.version === active ? "border-brand/50 bg-brand/[.04]" : "border-line"}`}>
            <div className="flex items-center gap-2">
              <span className="rounded bg-ink px-1.5 font-mono text-[11px] text-white">v{v.version}</span>
              <span className="font-medium">{v.note}</span>
              {v.version === active ? <Tone tone="good">active</Tone> :
                user?.role === "approver" && <button className="ml-auto text-brand hover:underline" onClick={() => rollback(v.version)}><RotateCcw size={11} className="inline" /> restore</button>}
            </div>
            <div className="mt-1 text-muted">{v.created_at.slice(0, 16).replace("T", " ")} · {solo ? `by ${v.approved_by || v.created_by}` : `proposed by ${v.created_by} · approved by ${v.approved_by}`}</div>
            {v.changes.slice(0, 4).map((c: any, i: number) => <div key={i} className="mt-0.5 font-mono text-[11px] text-ink2">{c.path}: {JSON.stringify(c.old)} → {JSON.stringify(c.new)}</div>)}
          </li>
        ))}
      </ol>
    </Card>
  );
}

type Field = { path: string; label: string; kind: "money" | "days" | "pct" | "number" | "count"; step?: number };
type Rule = { group: string; icon: any; color: string; title: string; text: React.ReactNode; fields?: Field[] };

const get = (o: any, path: string) => path.split(".").reduce((x, k) => (x == null ? x : x[k]), o);
const V = ({ children }: { children: React.ReactNode }) => <b className="rounded bg-brand/10 px-1 text-brand-dark">{children}</b>;

function rulesFrom(p: any, solo = false): Rule[] {
  const procs = ["Stripe", "CanadaHelps", "PAD"];
  const out: Rule[] = [
    { group: "People decide", icon: UserCheck, color: "#0ca30c", title: "Who must sign off",
      text: <>Every match of <V>{fmtMoney(p.routing.signoff_threshold, "", 0)}</V> or more is signed off by a person, one by one. Smaller matches can be approved in one click when confidence is <V>High</V> and nothing looks unusual. Every exception is always reviewed individually.</>,
      fields: [{ path: "routing.signoff_threshold", label: "Sign-off value (CAD)", kind: "money" }] },
    { group: "Matching", icon: Link2, color: "#2a78d6", title: "How records are linked",
      text: <>Records are linked when they share a payment reference (spaces, dashes and upper/lower case are ignored){p.reference.aliases.length ? <>, including <V>{p.reference.aliases.length}</V> learned reference format(s)</> : ""}. Without a reference, a deposit is linked when it is the only one with the same amount within <V>{p.matching.amount_date_window_days} days</V>. E-transfers also need the donor's name to be at least <V>{fmtPct(p.matching.name_similarity_min)}</V> similar.</>,
      fields: [{ path: "matching.amount_date_window_days", label: "Search window (days)", kind: "days" }, { path: "matching.name_similarity_min", label: "Name similarity needed", kind: "pct", step: 0.05 }] },
    { group: "Matching", icon: Calculator, color: "#2a78d6", title: "Rounding",
      text: p.amount_tolerance > 0 ? <>Differences of up to <V>{fmtMoney(p.amount_tolerance)}</V> are treated as rounding, not as a problem.</>
        : <>Amounts must agree <V>to the cent</V> - even a one-cent difference goes to a person.</>,
      fields: [{ path: "amount_tolerance", label: "Rounding allowance (CAD)", kind: "money", step: 0.01 }] },
  ];
  for (const pr of procs) {
    const st = p.settlement[pr] || p.settlement.default, fee = p.fees[pr] || p.fees.default;
    out.push({ group: "Processors", icon: Clock, color: "#eb6834", title: `${pr}: timing and fees`,
      text: <>Money usually reaches the bank within <V>{st.normal_lag_days} day{st.normal_lag_days === 1 ? "" : "s"}</V>; up to <V>{st.max_lag_days} days</V> is a normal delay, later is flagged. The fee should be <V>{fmtPct(fee.pct, 2)}{fee.fixed ? ` + ${fmtMoney(fee.fixed)}` : ""}</V>{fee.alternatives?.length ? <> (also accepted: {fee.alternatives.map((a: any, i: number) => <V key={i}>{fmtPct(a.pct, 2)}</V>)})</> : ""}.</>,
      fields: [{ path: `settlement.${pr}.normal_lag_days`, label: "Usual days to bank", kind: "days" }, { path: `settlement.${pr}.max_lag_days`, label: "Latest normal day", kind: "days" },
        { path: `fees.${pr}.pct`, label: "Fee %", kind: "pct", step: 0.001 }, { path: `fees.${pr}.fixed`, label: "Fixed fee (CAD)", kind: "money", step: 0.05 }] });
  }
  out.push(
    { group: "Currency", icon: ArrowLeftRight, color: "#0d9488", title: "Foreign currency",
      text: <>Foreign-currency gifts are always reviewed by a person. The conversion must be within <V>{fmtPct(p.fx.tolerance_pct, 1)}</V> of the documented (Bank of Canada) rate for the day.</>,
      fields: [{ path: "fx.tolerance_pct", label: "Allowed difference from documented rate", kind: "pct", step: 0.001 }] },
    { group: "Risk signals", icon: Siren, color: "#d03b3b", title: "What looks like fraud or error",
      text: <>Flag <V>{p.anomaly.card_testing_min_count}+</V> gifts of <V>{fmtMoney(p.anomaly.card_testing_max_amount, "", 0)}</V> or less from one donor in a day (card testing); gifts of <V>{fmtMoney(p.anomaly.large_gift_cad, "", 0)}</V>+ (large gift); and gifts of <V>{fmtMoney(p.anomaly.quick_refund_min_cad, "", 0)}</V>+ refunded within <V>{p.anomaly.quick_refund_days} days</V>.</>,
      fields: [{ path: "anomaly.card_testing_min_count", label: "Card testing: number of gifts", kind: "count" }, { path: "anomaly.card_testing_max_amount", label: "Card testing: max amount", kind: "money" },
        { path: "anomaly.large_gift_cad", label: "Large gift from (CAD)", kind: "money" }, { path: "anomaly.quick_refund_min_cad", label: "Quick refund: gift from (CAD)", kind: "money" },
        { path: "anomaly.quick_refund_days", label: "Quick refund: within days", kind: "days" }] },
    { group: "Learning", icon: GraduationCap, color: "#6250d6", title: "How the rules learn",
      text: solo
        ? <>When you tick <V>Teach</V> on a decision, a rule is learned and <V>applied straight away</V> - similar items are re-checked at once. Each change is listed above and can be undone.</>
        : p.learning.min_support <= 1
        ? <>When a reviewer ticks <V>Teach</V> on a decision, a rule change is proposed <V>straight away</V> and shown at the top of this page. Back-test it on this month's data, then approve or reject it. Nothing changes until it is approved, and every version can be restored.</>
        : <>When reviewers tick <V>Teach</V> on the same pattern <V>{p.learning.min_support} times</V>, a rule change is proposed and shown at the top of this page. Back-test it, then approve or reject it. Every version can be restored.</>,
      fields: [{ path: "learning.min_support", label: "Teach decisions needed before a proposal", kind: "count" }, { path: "learning.min_support_alias", label: "...for a new reference pattern", kind: "count" }] },
    { group: "AI", icon: Sparkles, color: "#6250d6", title: "Where AI is used",
      text: <>Only for items the rules cannot settle, and only as a suggestion (confidence capped at <V>{fmtPct(p.ai.max_confidence)}</V>). Current helper: <V>{AI_NAME[p.ai.provider] || p.ai.provider}</V>.</> },
  );
  return out;
}

function RuleBook({ p, onChange }: { p: any; onChange: () => void }) {
  const [edit, setEdit] = useState<Rule | null>(null);
  const { solo } = useApp();
  const rules = rulesFrom(p, solo);
  // One line per rule: what it does today, and a way to change it. (Learning / AI settings live elsewhere.)
  const shown = rules.filter((r) => !["Learning", "AI"].includes(r.group));
  return (
    <Card title="Your rules, in plain words" subtitle={solo ? "Exactly what the assistant checks today. 'Change…' applies a new value straight away." : "Exactly what the assistant checks today. 'Change…' proposes a new value for approval."} pad={false}>
      <ul className="divide-y divide-line">
        {shown.map((r) => (
          <li key={r.title} className="flex items-start gap-3 px-4 py-3">
            <div className="mt-0.5 grid h-7 w-7 shrink-0 place-items-center rounded-full text-white" style={{ background: r.color }}><r.icon size={14} /></div>
            <div className="min-w-0 flex-1">
              <div className="text-sm font-semibold">{r.title}</div>
              <p className="text-sm text-ink2">{r.text}</p>
            </div>
            {r.fields && <button className="btn-outline shrink-0 py-1 text-xs" onClick={() => setEdit(r)}>Change…</button>}
          </li>
        ))}
      </ul>
      {edit && <Editor rule={edit} params={p} onClose={() => setEdit(null)} onDone={() => { setEdit(null); onChange(); }} />}
    </Card>
  );
}

function Editor({ rule, params, onClose, onDone }: { rule: Rule; params: any; onClose: () => void; onDone: () => void }) {
  const { user, toast, solo, refresh } = useApp();
  const [vals, setVals] = useState<Record<string, number>>(Object.fromEntries((rule.fields || []).map((f) => [f.path, get(params, f.path) ?? 0])));
  const [why, setWhy] = useState("");
  const save = async () => {
    const patch: any = {};
    for (const f of rule.fields || []) {
      if (vals[f.path] === get(params, f.path)) continue;
      const keys = f.path.split(".");
      let o = patch;
      keys.slice(0, -1).forEach((k) => (o = o[k] = o[k] || {}));
      o[keys[keys.length - 1]] = Number(vals[f.path]);
    }
    if (!Object.keys(patch).length) return toast("Nothing changed", "err");
    try { await api.post("/api/rules/proposals", { patch, title: `Change: ${rule.title}`, description: why, by: user?.name }); toast(solo ? "Saved - applied and everything re-checked" : "Proposal created - back-test it, then approve it at the top of this page"); onDone(); refresh(); }
    catch (e: any) { toast(e.message, "err"); }
  };
  const show = (f: Field, v: number) => (f.kind === "pct" ? `${(v * 100).toFixed(f.step && f.step < 0.01 ? 1 : 0)}%` : f.kind === "money" ? fmtMoney(v) : f.kind === "days" ? `${v} day(s)` : String(v));
  return (
    <div className="fixed inset-0 z-40 grid place-items-center bg-black/30" onClick={onClose}>
      <div className="card w-[520px] p-5" onClick={(e) => e.stopPropagation()}>
        <h3 className="font-semibold">Change: {rule.title}</h3>
        <p className="mt-1 text-xs text-ink2">{solo ? "Saving applies the new value straight away and re-checks this month. You can undo it on this page." : "This creates a proposal. Nothing changes until it is back-tested and approved."}</p>
        <div className="mt-4 space-y-3 text-sm">
          {(rule.fields || []).map((f) => (
            <label key={f.path} className="flex items-center gap-3">
              <span className="flex-1">{f.label}<div className="text-[11px] text-muted">now {show(f, get(params, f.path) ?? 0)}</div></span>
              <input type="number" step={f.step ?? (f.kind === "money" ? 1 : 1)} className="input w-32 text-right" value={vals[f.path]}
                onChange={(e) => setVals({ ...vals, [f.path]: e.target.value === "" ? 0 : +e.target.value })} />
            </label>
          ))}
        </div>
        <label className="mt-3 block"><span className="label">Why (optional)</span><textarea className="input mt-1 h-16 w-full" value={why} onChange={(e) => setWhy(e.target.value)} /></label>
        <div className="mt-4 flex justify-end gap-2"><button className="btn-outline" onClick={onClose}>Cancel</button><button className="btn-primary" onClick={save}>{solo ? "Save & apply" : "Create proposal"}</button></div>
      </div>
    </div>
  );
}
