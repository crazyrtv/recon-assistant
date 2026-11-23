import { Fragment, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  ArrowLeft, ArrowRight, Check, ChevronDown, ChevronLeft, ChevronRight, Clock, Eye, FileSpreadsheet, GraduationCap, Hand, Keyboard, Link2, Loader2,
  Search, Sparkles, Unlink, X, XCircle,
} from "lucide-react";
import { api } from "../api";
import { useApp, useFetch } from "../store";
import GlossaryButton from "../components/Glossary";
import TraceGraph from "../components/TraceGraph";
import Chart, { axisCommon } from "../components/Chart";
import {
  AiBadge, BandChip, Card, CheckBadge, Confidence, FlagPill, Money, OutcomeCallout, ReviewChip, RouteChip, SourceBadge, Spinner, StatusChip, Tone,
  ChannelBadge,
} from "../components/ui";
import { METHOD_LABEL, SOURCE, SourceKey, STATUS_COLOR, fmtMoney, fmtPct, itemName, AI_NAME } from "../theme";

export default function CaseView() {
  const { id } = useParams();
  const nav = useNavigate();
  const { data: c, error, reload } = useFetch<any>(`/api/cases/${id}`);
  const { simple, user, toast, refresh, solo } = useApp();
  const [pick, setPick] = useState<any>(null);
  const [details, setDetails] = useState(false);
  const [others, setOthers] = useState<any[]>([]);
  const opened = useRef(Date.now());
  useEffect(() => { opened.current = Date.now(); setPick(null); setDetails(false); }, [id]);
  // Presence: tell others we are looking, and show who else is.
  useEffect(() => {
    if (!c || !user) return;
    const beat = () => api.post("/api/presence", { user: user.name, case_key: c.case_key }).then(setOthers).catch(() => {});
    beat();
    const t = setInterval(beat, 15000);
    return () => clearInterval(t);
  }, [c?.case_key, user?.name]);
  const queue = useMemo(() => JSON.parse(sessionStorage.getItem("queue") || "{}"), [id]);
  const pos = queue.ids ? queue.ids.indexOf(Number(id)) : -1;
  const prev = pos > 0 ? queue.ids[pos - 1] : null;
  const next = pos >= 0 && pos < queue.ids.length - 1 ? queue.ids[pos + 1] : null;
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement)?.tagName?.match(/INPUT|TEXTAREA|SELECT/)) return;
      if ((e.key === "ArrowRight" || e.key === "j") && next) nav(`/case/${next}`);
      if ((e.key === "ArrowLeft" || e.key === "k") && prev) nav(`/case/${prev}`);
      if (e.key === "d") setDetails((v) => !v);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [next, prev]);
  if (error) return <div className="text-sm text-[#a32626]">{error}</div>;
  if (!c) return <Spinner />;
  const m = c.money || {};
  const showDetails = !simple || details;
  const take = async (to: string | null) => {
    try { await api.post("/api/assign", { ids: [c.id], assignee: to, by: user?.name }); toast(to ? `Assigned to ${to}` : "Released"); reload(); refresh(); }
    catch (e: any) { toast(e.message, "err"); }
  };
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <Link to={queue.back || "/queue"} className="btn-ghost px-2"><ArrowLeft size={15} /> Queue</Link>
        <div className="flex-1" />
        <span className="hidden items-center gap-1 text-[11px] text-muted lg:flex"><Keyboard size={12} /> ← → move · D details · Ctrl+Enter save</span>
        {pos >= 0 && <span className="text-xs text-muted">Item {pos + 1} of {queue.ids.length}</span>}
        <button className="btn-outline" disabled={!prev} onClick={() => nav(`/case/${prev}`)}><ChevronLeft size={15} /> Previous</button>
        <button className="btn-outline" disabled={!next} onClick={() => nav(`/case/${next}`)}>Next <ChevronRight size={15} /></button>
      </div>

      <div className="card flex flex-wrap items-center gap-x-6 gap-y-3 p-4">
        <StatusChip code={c.status} size="md" />
        <div>
          <div className="font-mono text-sm font-semibold" title={c.case_key}>{itemName(c.case_key)}</div>
          <div className="mt-0.5 flex items-center gap-2 text-xs text-ink2"><ChannelBadge channel={c.channel} />{[c.donor, c.primary_date].filter(Boolean).join(" · ")}</div>
        </div>
        <div>
          <div className="label">Amount</div>
          <div className="num text-lg font-semibold"><Money v={c.amount} ccy={c.currency} />
            {c.currency !== "CAD" && <span className="ml-2 text-xs font-normal text-ink2">≈ {fmtMoney(c.amount_cad, "CAD")}</span>}</div>
        </div>
        <div><div className="label mb-1">Confidence</div><BandChip band={c.band} confidence={c.confidence} /></div>
        <div><div className="label mb-1">Route</div><RouteChip route={c.route} /></div>
        <div><div className="label mb-1">Review</div><ReviewChip state={c.review_state} by={c.reviewed_by} /></div>
        {!solo && <div>
          <div className="label mb-1">Owner</div>
          {c.assignee ? <span className="text-sm">{c.assignee}{c.assignee === user?.name && <button className="ml-2 text-xs text-brand hover:underline" onClick={() => take(null)}>release</button>}</span>
            : <button className="btn-outline py-0.5 text-xs" onClick={() => take(user?.name || null)}><Hand size={12} /> Take it</button>}
        </div>}
        {others.length > 0 && !solo && (
          <div className="basis-full rounded-md bg-[#6250d6]/10 px-3 py-1.5 text-xs text-[#4a3aa7]"><Eye size={12} className="mr-1 inline" />
            {others.map((o) => o.user).join(", ")} {others.length === 1 ? "is" : "are"} also looking at this item right now - coordinate before deciding.</div>
        )}
        {c.review_note && <div className="basis-full text-xs text-ink2"><Clock size={12} className="mr-1 inline" />{c.review_note}</div>}
        {!c.is_latest_run && <div className="basis-full rounded-md bg-[#fab219]/15 px-3 py-1.5 text-xs text-[#7a5200]">A newer run exists. If nothing changed for this item your decision is applied to the latest run; otherwise you will be asked to reopen it.</div>}
      </div>

      <div data-tour="trace"><Card title="Trace: how the records connect" subtitle="Each card is one original row - click it to see the row exactly as exported. Lines show the rule that linked them; colour shows whether the checks passed (green), need a look (amber) or failed (red).">
        <TraceGraph c={c} selected={pick?.uid} onPick={setPick} />
        <Legend />
      </Card></div>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-3">
        <div className="space-y-4 xl:col-span-2">
          <div data-tour="what"><Card title="What this means" actions={<GlossaryButton compact />}>
            <OutcomeCallout code={c.status} meta={c.status_meta} guidance={c.guidance} />
            <Lifecycle rows={c.lifecycle} />
          </Card></div>
          {!details ? (
            <button className="btn-outline w-full justify-center" onClick={() => setDetails(true)}><ChevronDown size={15} /> Show the checks and the original rows</button>
          ) : <>
            <Card title="Checks" subtitle="Each conclusion with its expected and actual values." pad={false}>
              <ChecksTable checks={c.checks} />
            </Card>
            <EvidenceTable c={c} pick={pick} setPick={setPick} />
          </>}
        </div>

        <div className="space-y-4">
          <div data-tour="decision"><Decision c={c} opened={opened.current} next={next} onDone={(r: any) => {
            if (r.needs_rerun) nav(queue.back || "/queue");
            else if (next) nav(`/case/${next}`);
            else reload();
          }} /></div>
          <AiPanel c={c} reload={reload} />
          <History h={c.history} />
        </div>
      </div>
    </div>
  );
}

function Lifecycle({ rows }: { rows: any[] }) {
  if (!rows || rows.length < 2) return null;
  const shown = rows.slice(-8);
  return (
    <div className="mt-3">
      <div className="label mb-1.5">History across runs</div>
      <div className="flex flex-wrap items-center gap-1.5">
        {shown.map((r, i) => (
          <Fragment key={r.run_id}>
            {i > 0 && <ArrowRight size={12} className="text-muted" />}
            <div className="text-center" title={`Run #${r.run_id} · ${r.trigger || "manual"} · ${r.review_state}`}>
              <StatusChip code={r.status} size="xs" />
              <div className="mt-0.5 text-[10px] text-muted">{new Date(r.started_at).toLocaleDateString("en-CA", { month: "short", day: "numeric" })} · #{r.run_id}</div>
            </div>
          </Fragment>
        ))}
      </div>
    </div>
  );
}

function SimpleConfidence({ c }: { c: any }) {
  if (c.band === "certain") {
    return (
      <Card title={<span className="flex items-center gap-2">How sure are we? <BandChip band="certain" /></span>}>
        <p className="text-xs text-ink2">Every check passed and the records share an exact reference, so there is nothing to weigh up - no score needed.
          Switch to <b>Detailed</b> to see the calculation anyway.</p>
      </Card>
    );
  }
  const base = c.breakdown.find((b: any) => b.kind === "base");
  const link = c.breakdown.find((b: any) => b.kind === "factor");
  const pen = c.breakdown.filter((b: any) => b.kind === "penalty");
  return (
    <Card title={<span className="flex items-center gap-2">How sure are we? <BandChip band={c.band} confidence={c.confidence} showPct /></span>}>
      <ol className="space-y-1.5 text-xs text-ink2">
        <li><b className="text-ink">Start</b> with how often this kind of suggestion has been right: <b className="text-ink">{fmtPct(base?.value)}</b>.</li>
        <li><b className="text-ink">Multiply</b> by how strong the weakest link is{link ? <> ({link.label.replace("Weakest link: ", "")}): <b className="text-ink">×{link.value.toFixed(2)}</b></> : ": every link is exact"}.</li>
        <li><b className="text-ink">Subtract</b> points for anything left unexplained{pen.length ? ":" : ": nothing."}
          {pen.map((p: any, i: number) => <div key={i} className="ml-3">− {Math.round(-p.value * 100)} pts · {p.label.replace(/^(Failed|Warning|Signal): /, "")}</div>)}</li>
      </ol>
    </Card>
  );
}

function Legend() {
  const it = [["pass", "Checks pass"], ["warn", "Needs a look"], ["fail", "Check failed"]] as const;
  const col = { pass: STATUS_COLOR.good, warn: "#c98500", fail: STATUS_COLOR.critical };
  return (
    <div className="mt-2 flex flex-wrap items-center gap-4 text-[11px] text-ink2">
      {it.map(([k, l]) => <span key={k} className="flex items-center gap-1.5"><span className="h-0.5 w-6" style={{ background: col[k] }} />{l}</span>)}
      <span className="flex items-center gap-1.5"><span className="h-0 w-6 border-t-2 border-dashed border-[#8a8985]" />Possible match / repeated row</span>
      <span className="flex items-center gap-1.5"><span className="h-3 w-5 rounded border-2 border-dashed border-[#d03b3b]" />Missing record</span>
    </div>
  );
}

function MoneyTrail({ m }: { m: any }) {
  const steps: { label: string; v: number; total?: boolean }[] = [];
  if (m.gift !== null && m.gift !== undefined) steps.push({ label: "Gift", v: m.gift, total: true });
  if (m.gross !== null && m.gross !== undefined && m.gross !== m.gift) steps.push({ label: "Charged", v: m.gross, total: true });
  if (m.gross !== null && m.gross !== undefined && m.gross === m.gift && !steps.length) steps.push({ label: "Charged", v: m.gross, total: true });
  if (m.fee) steps.push({ label: "Fee", v: m.fee });
  if (m.refunds) steps.push({ label: "Refunds", v: m.refunds });
  if (m.disputes) steps.push({ label: "Chargeback", v: m.disputes });
  if (m.expected !== null && m.expected !== undefined && steps.length > 1) steps.push({ label: "Due", v: m.expected, total: true });
  const fx = m.deposit_currency && m.currency && m.deposit_currency !== m.currency;
  if (m.deposit !== null && m.deposit !== undefined) steps.push({ label: fx ? `Bank ${m.deposit_currency}` : "Bank", v: m.deposit, total: true });
  if (m.returns) steps.push({ label: "Returned", v: m.returns });
  if (m.gl_revenue !== null && m.gl_revenue !== undefined) steps.push({ label: "GL", v: m.gl_revenue, total: true });
  if (!steps.length) return <div className="text-sm text-muted">No amounts to show.</div>;
  const base: any[] = [], pos: any[] = [], neg: any[] = [], tot: any[] = [];
  let run = 0;
  steps.forEach((s) => {
    if (s.total) { base.push(0); tot.push(s.v); pos.push("-"); neg.push("-"); run = s.v; }
    else if (s.v >= 0) { base.push(run); pos.push(s.v); neg.push("-"); tot.push("-"); run += s.v; }
    else { run += s.v; base.push(Math.max(run, 0)); neg.push(Math.min(-s.v, run - s.v)); pos.push("-"); tot.push("-"); }
  });
  return (
    <div>
      <Chart height={200} option={{
        grid: { left: 4, right: 4, top: 22, bottom: 4, containLabel: true },
        tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, formatter: (p: any[]) => `<b>${steps[p[0].dataIndex].label}</b><br/>${fmtMoney(steps[p[0].dataIndex].v)}` },
        xAxis: { type: "category", data: steps.map((s) => s.label), ...axisCommon, splitLine: { show: false }, axisLabel: { ...axisCommon.axisLabel, interval: 0, fontSize: 10 } },
        yAxis: { type: "value", ...axisCommon, axisLabel: { ...axisCommon.axisLabel, formatter: (v: number) => `$${v}` } },
        series: [
          { type: "bar", stack: "a", data: base, itemStyle: { color: "transparent" }, silent: true },
          { type: "bar", stack: "a", data: tot, barWidth: 22, itemStyle: { color: "#2a78d6", borderRadius: 4 },
            label: { show: true, position: "top", fontSize: 10, color: "#0b0b0b", formatter: (p: any) => p.value === "-" ? "" : fmtMoney(p.value, "", 2) } },
          { type: "bar", stack: "a", data: pos, barWidth: 22, itemStyle: { color: "#1baf7a", borderRadius: 4 } },
          { type: "bar", stack: "a", data: neg, barWidth: 22, itemStyle: { color: "#eb6834", borderRadius: 4 },
            label: { show: true, position: "top", fontSize: 10, color: "#9a3d14", formatter: (p: any) => p.value === "-" ? "" : `−${fmtMoney(p.value, "", 2)}` } },
        ],
      }} />
      {fx && (
        <div className="mt-2 rounded-lg bg-surface p-2 text-xs text-ink2">
          Converted {m.currency} → {m.deposit_currency}: implied rate <b className="num">{m.fx_implied?.toFixed(4)}</b>
          {m.fx_documented ? <> vs documented <b className="num">{m.fx_documented.toFixed(4)}</b> ({fmtPct(Math.abs(m.fx_implied / m.fx_documented - 1), 2)} apart)</> : " - no documented rate on file"}
        </div>
      )}
    </div>
  );
}

function Timeline({ events }: { events: any[] }) {
  if (!events?.length) return <div className="text-sm text-muted">No dated records.</div>;
  const ds = events.map((e) => new Date(e.date).getTime());
  const min = Math.min(...ds), max = Math.max(...ds);
  const span = Math.max(max - min, 86400000 * 2);
  const days = Math.round((max - min) / 86400000);
  const lanes: SourceKey[] = ["gift", "proc", "bank", "gl"];
  return (
    <div>
      <div className="relative mt-1 space-y-2">
        {lanes.map((ln) => (
          <div key={ln} className="flex items-center gap-2">
            <div className="w-20 shrink-0"><SourceBadge src={ln} /></div>
            <div className="relative h-7 flex-1 rounded-md bg-surface">
              {events.filter((e) => e.source === ln).map((e, i) => {
                const x = ((new Date(e.date).getTime() - min) / span) * 100;
                return (
                  <div key={i} className="group absolute top-1/2 -translate-x-1/2 -translate-y-1/2" style={{ left: `calc(${4 + x * 0.92}%)` }}>
                    <div className="h-3.5 w-3.5 rounded-full border-2 border-white shadow" style={{ background: SOURCE[ln].color }} />
                    <div className="pointer-events-none absolute bottom-5 left-1/2 z-10 hidden -translate-x-1/2 whitespace-nowrap rounded-md border border-line bg-card px-2 py-1 text-[11px] shadow group-hover:block">
                      <b>{e.id}</b> · {e.role} · {e.date}<br />{fmtMoney(e.amount, e.currency)}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        ))}
      </div>
      <div className="ml-[88px] mt-1 flex justify-between text-[11px] text-muted">
        <span>{new Date(min).toISOString().slice(0, 10)}</span>
        <span>{days} day{days === 1 ? "" : "s"} end to end</span>
        <span>{new Date(max).toISOString().slice(0, 10)}</span>
      </div>
    </div>
  );
}

function ChecksTable({ checks }: { checks: any[] }) {
  return (
    <table className="w-full">
      <thead><tr><th className="th w-28">Result</th><th className="th">Check</th><th className="th">Detail</th><th className="th text-right">Expected</th><th className="th text-right">Actual</th><th className="th text-right">Effect on confidence</th></tr></thead>
      <tbody>
        {checks.map((ch, i) => (
          <tr key={i}>
            <td className="td"><CheckBadge result={ch.result} /></td>
            <td className="td font-medium">{ch.label}</td>
            <td className="td text-xs text-ink2">{ch.detail}</td>
            <td className="td num text-right text-xs">{fmtVal(ch.expected)}</td>
            <td className="td num text-right text-xs">{fmtVal(ch.actual)}</td>
            <td className="td num text-right text-xs">{ch.impact ? <span className="text-[#a32626]">{(ch.impact * 100).toFixed(0)} pts</span> : ch.triggers ? <span className="text-muted">sets outcome</span> : ""}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
const fmtVal = (v: any) => (v === null || v === undefined ? "" : typeof v === "number" ? (Math.abs(v) < 20 && !Number.isInteger(v) ? v.toFixed(4).replace(/0+$/, "").replace(/\.$/, "") : v.toLocaleString("en-CA", { maximumFractionDigits: 2 })) : String(v));

function ConfidenceCard({ c }: { c: any }) {
  let run = 0;
  return (
    <Card title="Why this confidence?" subtitle="The score is calculated, not guessed - here is every step.">
      <div className="space-y-2">
        {c.breakdown.map((b: any, i: number) => {
          if (b.kind === "base") run = b.value;
          else if (b.kind === "factor") run = run * b.value;
          else run = run + b.value;
          const w = Math.max(0, Math.min(1, run));
          return (
            <div key={i}>
              <div className="flex justify-between gap-2 text-xs">
                <span className="text-ink2">{b.kind === "factor" ? "× " : b.kind === "penalty" ? "− " : ""}{b.label}</span>
                <span className="num font-medium">{b.kind === "factor" ? `×${b.value.toFixed(3)}` : b.kind === "penalty" ? `${(b.value * 100).toFixed(0)} pts` : fmtPct(b.value, 1)}</span>
              </div>
              <div className="mt-1 h-1.5 rounded-full bg-black/[.06]"><div className="h-full rounded-full" style={{ width: `${w * 100}%`, background: b.kind === "penalty" ? "#eb6834" : "#2a78d6" }} /></div>
            </div>
          );
        })}
        <div className="flex items-center justify-between border-t border-line pt-2 text-sm">
          <span className="font-semibold">Confidence</span><span className="num text-lg font-semibold">{fmtPct(c.confidence, 1)}</span>
        </div>
        <p className="text-[11px] text-muted">Rule reliability updates automatically as reviewers accept or correct this kind of suggestion.</p>
      </div>
    </Card>
  );
}

const PROVIDER_NAME = AI_NAME;

function AiPanel({ c, reload }: { c: any; reload: () => void }) {
  const { toast } = useApp();
  const [busy, setBusy] = useState(false);
  const eligible = c.category === "exception";
  if (!eligible && !c.ai) return null;
  const ask = async () => {
    setBusy(true);
    try {
      const r = await api.post(`/api/cases/${c.id}/ai`);
      reload();
      // Make the result visible even when the answer is unchanged (the offline helper is deterministic).
      const same = c.ai && c.ai.hypothesis === r.hypothesis && c.ai.suggested_uid === r.suggested_uid;
      if (r.error) toast(`The AI service could not be reached (${r.error}). Showing the built-in helper's answer instead.`, "err", { title: "AI unavailable" });
      else if (r.provider === "offline") toast(same ? "Same answer: the built-in helper uses fixed rules, so asking again gives the same result. To use Claude, sign in to Claude Code on this computer or set ANTHROPIC_API_KEY (Files & runs → AI assist provider)." : "Suggestion updated.", "ok", { title: "Built-in helper (offline)", ms: same ? 7000 : 3000 });
      else toast(same ? `${PROVIDER_NAME[r.provider] || r.provider} gave the same answer.` : `New suggestion from ${PROVIDER_NAME[r.provider] || r.provider}.`, "ok", { title: "AI suggestion" });
    } catch (e: any) { toast(e.message, "err"); } finally { setBusy(false); }
  };
  const a = c.ai;
  const cand = a?.suggested_uid ? (c.candidates || []).find((x: any) => x.uid === a.suggested_uid) : null;
  return (
    <Card title={<span className="flex items-center gap-2"><AiBadge /> AI assist - where the rules run out</span>}
      actions={<button className="btn-outline" onClick={ask} disabled={busy}>{busy ? <Loader2 size={14} className="animate-spin" /> : <Sparkles size={14} />} {a ? "Ask again" : "Ask AI"}</button>}>
      {!a ? <p className="text-xs text-ink2">The rules could not settle this item. Ask for a suggested explanation. It is advisory only, never applied automatically.</p> : (
        <div className="space-y-2 text-sm">
          <div className="rounded-lg bg-gradient-to-br from-[#6250d6]/[.06] to-[#2a78d6]/[.06] p-3">
            <div className="font-medium">{a.hypothesis}</div>
            <div className="mt-2 flex flex-wrap items-center gap-2 text-xs">
              <span className="text-ink2">Suggests</span><StatusChip code={a.suggested_status} size="xs" />
              <span className="text-ink2">· a suggestion only - you decide</span>
            </div>
            {cand && <div className="mt-2 text-xs"><Link2 size={12} className="mr-1 inline" />Best candidate: <b>{cand.label}</b></div>}
          </div>
          {a.reasoning?.length > 0 && <ul className="list-disc space-y-0.5 pl-5 text-xs text-ink2">{a.reasoning.map((r: string, i: number) => <li key={i}>{r}</li>)}</ul>}
          {a.checks_for_reviewer?.length > 0 && (
            <div><div className="label mb-1">Check before deciding</div>
              <ul className="space-y-0.5 text-xs">{a.checks_for_reviewer.map((r: string, i: number) => <li key={i} className="flex gap-1.5"><Check size={12} className="mt-0.5 shrink-0 text-good" />{r}</li>)}</ul></div>
          )}
          <div className="text-[11px] text-muted">From: <b>{PROVIDER_NAME[a.provider] || a.provider}</b>{a.model ? ` (${a.model})` : ""} · {new Date(a.generated_at).toLocaleString("en-CA", { dateStyle: "medium", timeStyle: "medium" })}{a.error ? ` · AI service unreachable, built-in helper used: ${a.error}` : ""}</div>
        </div>
      )}
    </Card>
  );
}

const REASONS: Record<string, string[]> = {
  matched: ["Evidence checked: references, amounts and dates agree", "Spot-checked against the processor report"],
  MATCHED_TIMING: ["Weekend / holiday settlement delay", "Normal processor payout schedule"],
  DUPLICATE: ["Confirmed repeated export row - count once"],
  REFUND: ["Refund authorised by donor services", "Refund confirmed; GL reversal to be posted"],
  FX: ["Rate checked against Bank of Canada daily rate", "Processor conversion confirmed"],
  FEE_ANOMALY: ["International / Amex card surcharge - expected", "Fee confirmed on processor invoice"],
  MISSING_DEPOSIT: ["Raised with processor - payout outstanding", "Confirmed missing; ticket opened"],
  MISSING_DONATION: ["Gift record created in donor system", "Donor identified; record to be added"],
  AMBIGUOUS: ["Payer name confirmed on bank deposit detail"],
  GL_ISSUE: ["Correcting journal posted - waiting for the next ledger export", "Journal correction requested from accounting"],
  UNIDENTIFIED_DEPOSIT: ["Bank interest - not a donation", "Grant identified with Philanthropy"],
};

function Decision({ c, opened, next, onDone }: { c: any; opened: number; next: number | null; onDone: (r: any) => void }) {
  const { user, statuses, toast, refresh, solo } = useApp();
  const [mode, setMode] = useState<"accept" | "correct" | "reject">("accept");
  const [reason, setReason] = useState("");
  const [teach, setTeach] = useState(false);
  const [final, setFinal] = useState<string>(c.status === "AMBIGUOUS" ? "MATCHED" : c.status);
  const [changes, setChanges] = useState<{ uid: string; action: "link" | "unlink"; label: string }[]>([]);
  const [busy, setBusy] = useState(false);
  const [search, setSearch] = useState<any[] | null>(null);
  const [sq, setSq] = useState("");
  useEffect(() => { setMode("accept"); setReason(""); setTeach(false); setChanges([]); setSearch(null); setFinal(c.status === "AMBIGUOUS" ? "MATCHED" : c.status); }, [c.id]);

  const decided = c.review_state !== "pending";
  const above = c.amount_cad >= c.signoff_threshold;
  const acceptLabel = c.category === "matched" ? "Approve match" : c.category === "reconciling" ? "Confirm reconciling item" : "Confirm exception as described";
  const quick = REASONS[c.status] || (c.category === "matched" ? REASONS.matched : []);
  const toggle = (uid: string, action: "link" | "unlink", label: string) =>
    setChanges((cs) => cs.find((x) => x.uid === uid) ? cs.filter((x) => x.uid !== uid) : [...cs, { uid, action, label }]);
  const useAi = () => {
    const a = c.ai;
    setMode("correct");
    setFinal(a.suggested_status);
    if (a.suggested_uid && !changes.find((x) => x.uid === a.suggested_uid)) {
      const cand = c.candidates.find((x: any) => x.uid === a.suggested_uid);
      setChanges([...changes, { uid: a.suggested_uid, action: "link", label: cand?.label || a.suggested_uid }]);
    }
    setReason(`AI suggestion checked and accepted: ${a.hypothesis}`);
  };
  const submit = async () => {
    setBusy(true);
    try {
      const r = await api.post(`/api/cases/${c.id}/review`, {
        action: mode, reviewer: user?.name, reason, teach, final_status: mode === "correct" ? final : undefined,
        link_changes: mode === "correct" ? changes.map(({ uid, action }) => ({ uid, action })) : [],
        review_seconds: Math.round((Date.now() - opened) / 1000),
        seen_reviewed_at: c.reviewed_at,
      });
      const done = `${itemName(c.case_key)} ${mode === "accept" ? "confirmed" : mode === "correct" ? "corrected" : "sent back for investigation"}.`;
      if (r.applied?.length) toast(`${r.applied.join("; ")}. Similar items were re-checked.`, "ok", { title: "Rule learned and applied", ms: 8000 });
      else if (r.proposals?.length) toast(`${done} ${r.proposals.length} rule change(s) suggested - approve on Rules & learning.`, "ok", { title: "Decision recorded" });
      else if (r.teach_note) toast(`${done} ${r.teach_note}`, "info", { title: "Decision recorded - nothing learned", ms: 14000 });
      else toast(done, "ok", { title: "Decision recorded" });
      refresh();
      onDone(r);
    } catch (e: any) {
      toast(e.message, "err");
      if (/while you|data changed/.test(e.message)) refresh();
    } finally { setBusy(false); }
  };
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if ((e.ctrlKey || e.metaKey) && e.key === "Enter" && !busy) submit(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });
  const doSearch = async () => setSearch(await api.get(`/api/cases/${c.id}/link-candidates?${api.qs({ q: sq })}`));
  const linked = c.links.filter((l: any) => l.record && l.role !== "duplicate" && l.source !== "gift");
  return (
    <Card title="Your decision" subtitle={decided ? <>Already {c.review_state} by {c.reviewed_by}. You can record a new decision - both are kept.</> : "Record what you decide and why. This is the audit record."}>
      {above && c.category !== "exception" && (
        <div className="mb-3 rounded-lg bg-[#2a78d6]/10 px-3 py-2 text-xs text-[#1c5cab]">
          Individual sign-off required: {fmtMoney(c.amount_cad, "CAD")} is at or above the {fmtMoney(c.signoff_threshold, "CAD", 0)} sign-off value.
        </div>
      )}
      {c.ai && (c.ai.suggested_uid || c.ai.suggested_status !== c.status) && (
        <button className="mb-3 flex w-full items-center gap-2 rounded-lg border border-[#6250d6]/30 bg-[#6250d6]/5 px-3 py-2 text-left text-xs" onClick={useAi}>
          <Sparkles size={14} className="text-[#6250d6]" /> Start from the AI suggestion (you still confirm)
        </button>
      )}
      <div className="grid grid-cols-3 gap-1 rounded-lg bg-surface p-1">
        {([["accept", acceptLabel, Check], ["correct", "Correct it", ArrowRight], ["reject", "Reject - investigate", XCircle]] as const).map(([k, l, I]) => (
          <button key={k} onClick={() => setMode(k)} className={`flex items-center justify-center gap-1 rounded-md px-2 py-1.5 text-xs font-medium ${mode === k ? "bg-card shadow ring-1 ring-line" : "text-ink2"}`}>
            <I size={13} /> {l}
          </button>
        ))}
      </div>
      <p className="mt-2 rounded-md bg-surface px-2.5 py-1.5 text-[11px] leading-snug text-ink2">{({
        accept: c.category === "exception"
          ? "The assistant's finding is right. Fix it where the data lives (ledger, Stripe, bank, donor system) - this tool never edits source records. The item clears itself when the corrected file is uploaded."
          : "The assistant is right - record that you checked it.",
        correct: "The assistant got it wrong: pick the right outcome, or add / remove records from this item. Use this when the records are linked wrongly - not when a record itself has a wrong amount.",
        reject: "Not sure yet - it stays open and goes back on the list for investigation.",
      } as const)[mode]}</p>

      {mode === "correct" && (
        <div className="mt-3 space-y-3">
          <label className="block"><span className="label">Correct outcome</span>
            <select className="input mt-1 w-full" value={final} onChange={(e) => setFinal(e.target.value)}>
              {Object.entries(statuses).map(([k, v]: any) => <option key={k} value={k}>{v.label}</option>)}
            </select>
          </label>
          {c.candidates?.length > 0 && (
            <div><div className="label mb-1">Possible matches</div>
              {c.candidates.map((x: any) => (
                <label key={x.uid} className="mb-1 flex cursor-pointer items-center gap-2 rounded-md border border-line px-2 py-1.5 text-xs hover:bg-surface">
                  <input type="checkbox" checked={!!changes.find((y) => y.uid === x.uid)} onChange={() => toggle(x.uid, "link", x.label)} />
                  <Link2 size={12} /> <span className="flex-1">{x.label}</span><span className="text-muted">{x.why}</span>
                </label>
              ))}
            </div>
          )}
          {linked.length > 0 && (
            <div><div className="label mb-1">Remove a wrong link</div>
              {linked.map((l: any) => (
                <label key={l.uid} className="mb-1 flex cursor-pointer items-center gap-2 rounded-md border border-line px-2 py-1.5 text-xs hover:bg-surface">
                  <input type="checkbox" checked={!!changes.find((y) => y.uid === l.uid)} onChange={() => toggle(l.uid, "unlink", `${l.record.id}`)} />
                  <Unlink size={12} /> <SourceBadge src={l.source} /> {l.record.id} · {fmtMoney(l.allocated ?? l.record.amount)} · {METHOD_LABEL[l.method] || l.method}
                </label>
              ))}
            </div>
          )}
          <div>
            <div className="label mb-1">Link another record</div>
            <div className="flex gap-1">
              <input className="input flex-1" placeholder="ID, reference or amount (blank = nearest amounts)" value={sq} onChange={(e) => setSq(e.target.value)} />
              <button className="btn-outline" onClick={doSearch}><Search size={13} /></button>
            </div>
            {search && (
              <div className="mt-1 max-h-48 overflow-auto rounded-md border border-line">
                {search.length === 0 && <div className="p-2 text-xs text-muted">No unmatched records found.</div>}
                {search.map((r) => (
                  <label key={r.uid} className="flex cursor-pointer items-center gap-2 border-b border-line/60 px-2 py-1.5 text-xs hover:bg-surface">
                    <input type="checkbox" checked={!!changes.find((y) => y.uid === r.uid)} onChange={() => toggle(r.uid, "link", `${r.id}`)} />
                    <SourceBadge src={r.source} /> <b>{r.id}</b> {fmtMoney(r.amount, r.currency)} · {r.date} <span className="truncate text-muted">{r.description || r.donor || r.ref}</span>
                  </label>
                ))}
              </div>
            )}
          </div>
          {changes.length > 0 && <div className="text-xs text-ink2">Link changes: {changes.map((x) => `${x.action} ${x.label}`).join("; ")} - the reconciliation re-runs after saving and remembers this link.</div>}
        </div>
      )}

      <div className="mt-3">
        <span className="label">Reason (optional)</span>
        <textarea className="input mt-1 h-20 w-full" placeholder="What did you check, and why is this the right outcome?" value={reason} onChange={(e) => setReason(e.target.value)} />
        <div className="mt-1 flex flex-wrap gap-1">
          {quick.map((q) => <button key={q} className="rounded-full bg-surface px-2 py-0.5 text-[11px] text-ink2 ring-1 ring-line hover:bg-black/5" onClick={() => setReason(q)}>{q}</button>)}
        </div>
      </div>
      {mode !== "reject" && (
        <label className="mt-3 flex cursor-pointer items-start gap-2 rounded-lg border border-line p-2.5 text-xs">
          <input type="checkbox" className="mt-0.5" checked={teach} onChange={(e) => setTeach(e.target.checked)} />
          <span><GraduationCap size={13} className="mr-1 inline text-[#6250d6]" /><b>Teach the rules.</b> This pattern is normal and should be handled automatically next time.
            {solo ? "A rule is learned and applied straight away, so similar items are fixed too. You can undo it on Rules & learning."
              : "The system proposes a rule change once it has seen it enough; an approver signs it off before it takes effect."}</span>
        </label>
      )}
      <button className="btn-primary mt-3 w-full justify-center py-2" onClick={submit} disabled={busy || (mode === "correct" && final === c.status && !changes.length)}>
        {busy ? <Loader2 size={15} className="animate-spin" /> : <Check size={15} />}
        {solo ? "Record decision" : `Record decision as ${user?.name}`}{next ? " & open next" : ""}
      </button>
    </Card>
  );
}

function History({ h }: { h: any[] }) {
  if (!h?.length) return null;
  const ACT: Record<string, [string, string]> = { accept: ["#0ca30c", "Approved"], correct: ["#c98500", "Corrected"], reject: ["#d03b3b", "Sent back"] };
  return (
    <Card title="Approval record" subtitle="Who decided what, when and on what basis - kept for every run, and chained into the audit trail.">
      <ol className="space-y-3">
        {h.map((r) => {
          const [col, word] = ACT[r.action] || ["#8a8985", r.action];
          const when = new Date(r.at);
          return (
            <li key={r.id} className="overflow-hidden rounded-xl border border-line">
              <div className="flex items-center gap-3 px-3 py-2.5" style={{ background: col + "12", borderLeft: `4px solid ${col}` }}>
                <div className="grid h-8 w-8 shrink-0 place-items-center rounded-full text-[11px] font-bold text-white" style={{ background: col }}>
                  {r.reviewer.split(" ").map((x: string) => x[0]).join("")}
                </div>
                <div className="min-w-0 flex-1 text-sm">
                  <div><b>{word}</b> by <b>{r.reviewer}</b> <span className="text-xs text-muted">({r.role === "approver" ? "manager" : "reviewer"})</span></div>
                  <div className="text-xs text-ink2">{when.toLocaleString("en-CA", { weekday: "short", month: "short", day: "numeric", year: "numeric", hour: "2-digit", minute: "2-digit" })} · run #{r.run_id}{r.review_seconds ? ` · ${r.review_seconds}s to decide` : ""}</div>
                </div>
                {r.final_status && r.final_status !== r.original_status && <StatusChip code={r.final_status} size="xs" />}
              </div>
              <div className="space-y-1.5 px-3 py-2.5 text-xs">
                <div><span className="label mr-1">Basis</span>{r.basis === "bulk" ? "One-click approval (low value, every check passed)" : "Individual review"}{r.teach ? " · taught the rules" : ""}</div>
                <div><span className="label mr-1">Reason</span><span className="text-ink">“{r.reason}”</span></div>
                {r.evidence && (
                  <div><span className="label mr-1">Evidence then</span>{r.evidence.records} records · {r.evidence.passed} checks passed
                    {r.evidence.open?.length ? <> · open: {r.evidence.open.join(", ")}</> : ""}{r.evidence.confidence != null ? ` · confidence ${Math.round(r.evidence.confidence * 100)}%` : ""}</div>
                )}
                <div className="font-mono text-[10px] text-muted" title="Evidence fingerprint and audit-chain hash for this decision">
                  evidence {r.fingerprint?.slice(0, 10)} · audit {r.audit_hash ? r.audit_hash.slice(0, 16) : "-"}</div>
              </div>
            </li>
          );
        })}
      </ol>
    </Card>
  );
}

function EvidenceTable({ c, pick, setPick }: { c: any; pick: any; setPick: (r: any) => void }) {
  const recs = c.links.filter((l: any) => l.record);
  return (
    <Card title="Evidence: original rows" subtitle="Exactly as imported - never modified. File, sheet and row let anyone find the source." pad={false}
      actions={pick && <button className="btn-ghost" onClick={() => setPick(null)}><X size={14} /> Clear</button>}>
      <div className="max-h-[420px] overflow-auto">
        <table className="w-full">
          <thead><tr><th className="th">Source</th><th className="th">Role</th><th className="th">ID</th><th className="th">Date</th><th className="th text-right">Amount</th><th className="th">Matched by</th><th className="th">Location</th></tr></thead>
          <tbody>
            {recs.map((l: any) => (
              <Fragment key={l.role + l.uid}>
                <tr onClick={() => setPick(pick?.uid === l.uid ? null : l.record)} className={`cursor-pointer hover:bg-surface ${pick?.uid === l.uid ? "bg-brand/5" : ""}`}>
                  <td className="td"><SourceBadge src={l.source} /></td>
                  <td className="td text-xs">{l.role.replace("_", " ")}</td>
                  <td className="td font-mono text-xs">{l.record.id}</td>
                  <td className="td num text-xs">{l.record.date}</td>
                  <td className="td text-right text-sm"><Money v={l.role === "deposit_batch" ? l.allocated : l.record.amount} ccy={l.record.currency} /></td>
                  <td className="td text-xs text-ink2">{METHOD_LABEL[l.method] || l.method}{l.score && l.score < 1 ? ` (${Math.round(l.score * 100)}%)` : ""}</td>
                  <td className="td text-xs text-ink2"><FileSpreadsheet size={12} className="mr-1 inline" />{l.record.file} · {l.record.sheet} · row {l.record.row}</td>
                </tr>
                {pick?.uid === l.uid && (
                  <tr><td colSpan={7} className="bg-surface px-4 py-3">
                    <div className="label mb-1">Original row</div>
                    <div className="overflow-auto rounded-md border border-line bg-card">
                      <table className="text-xs"><thead><tr>{Object.keys(l.record.raw).map((k) => <th key={k} className="border-b border-line px-2 py-1 text-left font-semibold">{k}</th>)}</tr></thead>
                        <tbody><tr>{Object.values(l.record.raw).map((v: any, i) => <td key={i} className="px-2 py-1 font-mono">{String(v ?? "")}</td>)}</tr></tbody></table>
                    </div>
                  </td></tr>
                )}
              </Fragment>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}
