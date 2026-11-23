import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { AlertTriangle, ArrowRight, BadgeCheck, CalendarCheck, CalendarClock, CheckCircle2, ChevronDown, Inbox, Scale, ShieldAlert, Signature, Sparkles, UserCheck } from "lucide-react";
import { api } from "../api";
import Gauge from "../components/Gauge";
import { useApp, useFetch } from "../store";
import Chart, { axisCommon } from "../components/Chart";
import { Card, Empty, Money, PageHeader, Seg, Spinner, StatTile, StatusChip, Tone } from "../components/ui";
import { ROUTE, STATUS_COLOR, STATUS_VIS, fmtInt, fmtMoney, fmtPct, fmtTrigger, itemName } from "../theme";

export default function Overview() {
  const { data } = useFetch<any>("/api/overview");
  if (!data) return <Spinner />;
  if (!data.run) return <Empty title="Nothing reconciled yet">Drop exports on <b>Files & runs</b>, or press <b>Run now</b>.</Empty>;
  return (
    <div className="space-y-5">
      <Today data={data} />
      <Essentials data={data} />
    </div>
  );
}

// Below the piles: where the money went, and what kind of problems there are. Nothing else.
function Essentials({ data }: { data: any }) {
  const nav = useNavigate();
  const { statuses } = useApp();
  const st = data.stats;
  const go = (q: string) => nav(`/queue?${q}`);
  return (
    <div className="grid grid-cols-1 gap-4 xl:grid-cols-5">
      <Card className="xl:col-span-3" title="Where the money went" subtitle="Donations by channel, flowing to the bank, fees, refunds and what is still outstanding (CAD). Click a flow to open those items.">
        <MoneyFlow sankey={st.sankey} onPick={(n) => {
          const m: Record<string, string> = { "In transit": "status=IN_TRANSIT", "Missing / unresolved": "status=MISSING_DEPOSIT,AMBIGUOUS", "Refunds & chargebacks": "status=REFUND,CHARGEBACK", "Returned (NSF)": "status=PAD_RETURN" };
          if (m[n]) go(m[n]);
        }} />
      </Card>
      <Card className="xl:col-span-2" title="Problems by type" subtitle="Open items only - approved ones move to Done. Click a bar to open them.">
        <ExceptionBars byStatus={data.open_by_status || st.by_status} statuses={statuses} onPick={(code) => go(`status=${code}`)} />
      </Card>
    </div>
  );
}

function Today({ data }: { data: any }) {
  const nav = useNavigate();
  const { user, solo } = useApp();
  const { data: wl } = useFetch<any>(user ? `/api/workload?${api.qs({ user: user.name })}` : null, [user?.name]);
  // Associates start on their own list; managers start on the team (each person's choice is remembered).
  const mgr = user?.role === "approver";
  const vKey = `todayView:${user?.name || ""}`;
  const [view0, setView] = useState<"me" | "team">(() => (localStorage.getItem(vKey) as any) || (mgr ? "team" : "me"));
  const view = solo ? "team" : view0;  // one person: their list is the whole list
  useEffect(() => setView((localStorage.getItem(vKey) as any) || (mgr ? "team" : "me")), [vKey, mgr]);
  const pick = (v: "me" | "team") => { localStorage.setItem(vKey, v); setView(v); };
  const st = data.stats;
  const r = data.run;
  const rd = data.readiness;
  const dg = data.digest || { counts: { new_exceptions: 0, resolved: 0, still_open: 0 }, resolved: [], aging: [] };
  const hour = new Date().getHours();
  const hello = hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";
  const go = (q: string) => nav(`/queue?${q}`);
  const me = encodeURIComponent(user?.name || "");
  const m = wl?.mine || { exception: 0, signoff: 0, bulk: 0, total: 0, cad: 0 };
  const u = wl?.unassigned || { exception: 0, signoff: 0, bulk: 0, total: 0 };
  const t = wl?.team || { exception: 0, signoff: 0, bulk: 0, total: 0, cad: 0 };
  const cards = solo ? [
    { icon: AlertTriangle, n: t.exception, title: "To investigate", text: t.exception ? "Problems to fix - plus money still on its way (shown last)" : "Nothing to investigate", color: STATUS_COLOR.critical, go: () => go("route=exception") },
    { icon: Signature, n: t.signoff, title: "To sign off", text: "Matched, but needs a second look: $500+ or a small gap in the evidence", color: ROUTE.signoff.color, go: () => go("route=signoff") },
    { icon: BadgeCheck, n: t.bulk, title: "Approve in one click", text: "Matched, every check passed - no extra review needed", color: ROUTE.bulk.color, go: () => go("route=bulk") },
    { icon: Sparkles, n: data.learned_rules ?? 0, title: "Rules learned", text: "From your Teach decisions - applied automatically", color: "#6250d6", go: () => nav("/rules") },
  ] : view === "me" ? [
    { icon: AlertTriangle, n: m.exception, title: "My items to investigate", text: m.exception ? `${fmtMoney(m.cad, "", 0)} CAD on my list` : "None on your list", color: STATUS_COLOR.critical, go: () => go(`assignee=${me}&route=exception`) },
    { icon: Signature, n: m.signoff, title: "My sign-offs", text: m.signoff ? "Matched, but needs a second look" : "None on your list", color: ROUTE.signoff.color, go: () => go(`assignee=${me}&route=signoff`) },
    { icon: UserCheck, n: u.exception + u.signoff, title: "Free to pick up", text: "Not assigned to anyone yet", color: "#6250d6", go: () => go(`assignee=unassigned`) },
    { icon: BadgeCheck, n: t.bulk, title: "Approve in one click", text: "Shared by the team - every check passed", color: ROUTE.bulk.color, go: () => go("assignee=all&route=bulk") },
  ] : [
    { icon: AlertTriangle, n: t.exception, title: "Team: to investigate", text: `${fmtMoney(st.money_at_risk_cad, "", 0)} CAD in exceptions`, color: STATUS_COLOR.critical, go: () => go("assignee=all&route=exception") },
    { icon: Signature, n: t.signoff, title: "Team: to sign off", text: "Matched, but needs a second look", color: ROUTE.signoff.color, go: () => go("assignee=all&route=signoff") },
    { icon: UserCheck, n: u.exception + u.signoff, title: "Not assigned yet", text: "Share them out on Team & assignments", color: "#6250d6", go: () => nav("/team") },
    { icon: BadgeCheck, n: t.bulk, title: "Approve in one click", text: "Matched, every check passed", color: ROUTE.bulk.color, go: () => go("assignee=all&route=bulk") },
  ];
  return (
    <>
      <div className="card flex flex-wrap items-center gap-6 bg-gradient-to-r from-brand/[.07] to-card p-5">
        <div className="min-w-[280px] flex-1">
          <div className="text-xl font-semibold">{hello}{user && !solo ? `, ${user.name.split(" ")[0]}` : ""}</div>
          <p className="mt-1 max-w-2xl text-sm text-ink2">
            Bank data is in up to <b>{r.as_of || r.period_end}</b>. {st.cases.toLocaleString()} items were checked: <b>{fmtPct(((st.by_status.MATCHED?.count || 0) + (st.by_status.MATCHED_TIMING?.count || 0)) / st.cases)}</b> line up on their own,
            {" "}<b>{st.exceptions}</b> need a person to look, and every bank dollar is {Math.abs(st.bridge.unexplained) < 0.005 ? "accounted for" : <b className="text-[#a32626]">not yet accounted for</b>}.
          </p>
          <div className="mt-3 flex flex-wrap gap-2 text-xs">
            <span className="flex items-center gap-1 rounded-full bg-card px-2.5 py-1 ring-1 ring-line"><CalendarClock size={13} /> Last run {new Date(r.started_at).toLocaleString("en-CA", { weekday: "short", hour: "2-digit", minute: "2-digit" })} ({fmtTrigger(r.trigger)})</span>
            {data.next_schedule && <span className="flex items-center gap-1 rounded-full bg-card px-2.5 py-1 ring-1 ring-line"><CalendarClock size={13} /> Next automatic run {new Date(data.next_schedule.next_run_at).toLocaleString("en-CA", { weekday: "short", hour: "2-digit", minute: "2-digit" })}</span>}
            {data.inbox_waiting > 0 && <button onClick={() => nav("/data#schedules")} className="flex items-center gap-1 rounded-full bg-[#fab219]/15 px-2.5 py-1 text-[#7a5200] ring-1 ring-[#fab219]/40"><Inbox size={13} /> {data.inbox_waiting} file(s) waiting in the inbox</button>}
          </div>
        </div>
        <div className="text-center" title={rd.parts.map((p: any) => `${p.label}: ${Math.round(p.score * 100)}% of ${p.weight} pts`).join("\n")}>
          <Gauge value={rd.score} label={rd.label} />
          <div className="text-[11px] text-muted">Readiness</div>
        </div>
      </div>
      {mgr && !solo && <ManagerStrip data={data} unassigned={u.exception + u.signoff} />}
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-semibold text-ink2">{solo || view === "me" ? "Your work today" : "The team's work today"}</h2>
        {!solo && <Seg value={view} onChange={pick} options={[{ value: "me", label: "Me", count: m.exception + m.signoff }, { value: "team", label: "Team", count: t.exception + t.signoff }]} />}
      </div>
      <div data-tour="piles" className="-mt-2 grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-4">
        {cards.map((c) => (
          <button key={c.title} onClick={c.go} className="card group flex items-center gap-4 p-4 text-left transition hover:border-brand/40 hover:shadow-md">
            <div className="grid h-12 w-12 shrink-0 place-items-center rounded-xl text-white" style={{ background: c.color }}><c.icon size={22} /></div>
            <div className="flex-1">
              <div className="num text-2xl font-semibold leading-none">{c.n.toLocaleString()}</div>
              <div className="mt-1 text-sm font-semibold">{c.title}</div>
              <div className="text-xs text-ink2">{c.text}</div>
            </div>
            <ArrowRight size={16} className="text-muted transition group-hover:translate-x-1" />
          </button>
        ))}
      </div>
    </>
  );
}

// What only a manager can unblock - shown first, so a Director sees "what needs me" without hunting.
function ManagerStrip({ data, unassigned }: { data: any; unassigned: number }) {
  const nav = useNavigate();
  const items = [
    { n: data.open_proposals, show: data.open_proposals > 0, icon: Sparkles, text: `rule change${data.open_proposals === 1 ? "" : "s"} waiting for your approval`, act: "Review", to: "/rules" },
    { n: unassigned, show: unassigned > 0, icon: UserCheck, text: "items nobody owns yet", act: "Share out", to: "/team" },
  ].filter((x) => x.show);
  return (
    <div className="card flex flex-wrap items-center gap-2 border-[#6250d6]/30 bg-[#6250d6]/[.04] px-4 py-3">
      <span className="mr-1 text-xs font-semibold uppercase tracking-wide text-[#6250d6]">Needs a manager</span>
      {items.map((x) => (
        <button key={x.to} onClick={() => nav(x.to)} className="flex items-center gap-2 rounded-full bg-card px-3 py-1.5 text-sm ring-1 ring-line transition hover:ring-[#6250d6]/50">
          <x.icon size={14} className="text-[#6250d6]" /><b className="num">{x.n.toLocaleString()}</b><span className="text-ink2">{x.text}</span>
          <span className="font-medium text-[#6250d6]">{x.act} →</span>
        </button>
      ))}
    </div>
  );
}

function Learned() {
  const nav = useNavigate();
  const { data } = useFetch<any>("/api/rules");
  if (!data) return <Spinner />;
  const done = data.proposals.filter((p: any) => p.status === "approved").slice(0, 4);
  const open = data.proposals.filter((p: any) => p.status === "open").length;
  return (
    <div className="space-y-2 text-xs">
      {done.length === 0 ? <p className="text-ink2">Nothing yet. Approve or correct an item with <b>Teach</b> ticked - a rule is suggested straight away.</p> :
        done.map((p: any) => (
          <button key={p.id} onClick={() => nav("/rules")} className="flex w-full items-start gap-2 text-left hover:underline">
            <CheckCircle2 size={14} className="mt-0.5 shrink-0 text-good" /><span><b>{p.title}</b><span className="text-muted"> · {p.decided_at?.slice(0, 10)}</span></span>
          </button>))}
      {open > 0 && <button onClick={() => nav("/rules")} className="font-medium text-[#6250d6]">{open} waiting →</button>}
    </div>
  );
}

const statusLabel = (c: string) => ({ MISSING_DEPOSIT: "Missing Deposit", AMOUNT_MISMATCH: "Amount Mismatch", IN_TRANSIT: "In Transit", AMBIGUOUS: "Needs Investigation",
  UNIDENTIFIED_DEPOSIT: "Unidentified Deposit", MISSING_DONATION: "Missing Donation", MISSING_PROCESSOR: "Missing Processor Record" } as Record<string, string>)[c] || c?.replace(/_/g, " ").toLowerCase();

function Delta({ n, label, color }: { n: number; label: string; color: string }) {
  return <div className="rounded-lg bg-surface p-3"><div className="num text-2xl font-semibold" style={{ color }}>{n}</div><div className="text-[11px] text-ink2">{label}</div></div>;
}

function Aging({ rows, onPick }: { rows: any[]; onPick: () => void }) {
  const max = Math.max(1, ...rows.map((r) => r.count));
  const shades = ["#9ec5f4", "#5598e7", "#2a78d6", "#1c5cab", "#0d366b"];
  if (!rows.some((r) => r.count)) return <Empty title="Nothing open">No open exceptions.</Empty>;
  return (
    <button onClick={onPick} className="w-full space-y-2 text-left">
      {rows.map((r, i) => (
        <div key={r.bucket} className="flex items-center gap-2 text-xs" title={`${r.count} items · ${fmtMoney(r.amount_cad, "CAD")}`}>
          <span className="w-16 text-ink2">{r.bucket}</span>
          <div className="h-3 flex-1 rounded-full bg-black/[.05]"><div className="h-full rounded-full" style={{ width: `${(r.count / max) * 100}%`, background: shades[i] }} /></div>
          <span className="num w-8 text-right font-semibold">{r.count}</span>
        </div>
      ))}
    </button>
  );
}

function TeamMini() {
  const { data } = useFetch<any>("/api/team");
  const nav = useNavigate();
  if (!data) return <Spinner />;
  const ppl = data.people.filter((p: any) => p.assigned || p.decided_today);
  return (
    <div className="space-y-2 text-xs">
      {ppl.length === 0 && <div className="text-ink2">No work assigned yet. A manager can share it out on <button className="text-brand hover:underline" onClick={() => nav("/team")}>Team & assignments</button>.</div>}
      {ppl.map((p: any) => (
        <button key={p.name} onClick={() => nav(`/queue?assignee=${encodeURIComponent(p.name)}`)} className="flex w-full items-center gap-2 rounded-md px-1 py-1 text-left hover:bg-surface">
          <span className="grid h-7 w-7 place-items-center rounded-full bg-brand/10 text-[11px] font-semibold text-brand-dark">{p.name.split(" ").map((x: string) => x[0]).join("")}</span>
          <span className="flex-1"><b>{p.name}</b><div className="text-muted">{p.pending} to do · {p.decided_today} done today</div></span>
        </button>
      ))}
      {data.unassigned_pending > 0 && <div className="text-muted">{data.unassigned_pending} items not assigned to anyone.</div>}
    </div>
  );
}

function Dashboard({ data }: { data: any }) {
  const nav = useNavigate();
  const { statuses } = useApp();
  const st = data.stats;
  const byStatus: Record<string, any> = st.by_status;
  const matched = (byStatus.MATCHED?.count || 0) + (byStatus.MATCHED_TIMING?.count || 0);
  const rs = data.review_states || {};
  const decided = (rs.accepted || 0) + (rs.corrected || 0) + (rs.rejected || 0);
  const total = st.cases;
  const br = st.bridge;
  const go = (q: string) => nav(`/queue?${q}`);
  return (
    <div className="space-y-5">
      <PageHeader
        title="Full dashboard"
        subtitle={<>Donor system, payment processors, bank and general ledger for <b>{data.run.period_start} → {data.run.period_end}</b>. Click any tile, bar or flow to open the matching items.</>}
      />
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-3 xl:grid-cols-6">
        <StatTile label="Items reconciled" value={fmtInt(total)} icon={CheckCircle2} accent={STATUS_COLOR.good}
          sub={<><b>{fmtPct(matched / total)}</b> matched automatically</>} onClick={() => go("assignee=all")} />
        <StatTile label="Exceptions" value={fmtInt(st.exceptions)} icon={AlertTriangle} accent={STATUS_COLOR.critical}
          sub={<>{fmtMoney(st.money_at_risk_cad, "", 0)} CAD to investigate</>} onClick={() => go("assignee=all&route=exception")} />
        <StatTile label="Needs sign-off" value={fmtInt(st.by_route.signoff || 0)} icon={Signature} accent={ROUTE.signoff.color}
          sub="High value or lower confidence" onClick={() => go("assignee=all&route=signoff")} />
        <StatTile label="Bulk-approvable" value={fmtInt(st.by_route.bulk || 0)} icon={BadgeCheck} accent={ROUTE.bulk.color}
          sub="Low value, high confidence" onClick={() => go("assignee=all&route=bulk")} />
        <StatTile label="Reviewed" value={fmtPct(decided / total)} icon={ShieldAlert} accent="#6250d6"
          sub={<>{fmtInt(decided)} of {fmtInt(total)} decided</>} onClick={() => go("assignee=all&state=pending")} />
        <StatTile label="Unexplained" value={fmtMoney(br.unexplained)} icon={Scale}
          accent={Math.abs(br.unexplained) < 0.005 ? STATUS_COLOR.good : STATUS_COLOR.critical}
          sub={Math.abs(br.unexplained) < 0.005 ? "Bank statement fully explained" : "Bridge does not close - investigate"} />
      </div>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-5">
        <Card className="xl:col-span-3" title="Where the money went" subtitle="Gross donations by channel, flowing to the bank, fees, refunds and what is still outstanding (CAD). Hover for amounts.">
          <MoneyFlow sankey={st.sankey} onPick={(n) => {
            const m: Record<string, string> = { "In transit": "status=IN_TRANSIT", "Missing / unresolved": "status=MISSING_DEPOSIT,AMBIGUOUS", "Refunds & chargebacks": "status=REFUND,CHARGEBACK", "Returned (NSF)": "status=PAD_RETURN" };
            if (m[n]) go(`assignee=all&${m[n]}`);
          }} />
        </Card>
        <Card className="xl:col-span-2" title="Bridge: processor gross → bank statement" subtitle="Every dollar on the bank statement explained, step by step (CAD).">
          <Bridge br={br} />
        </Card>
      </div>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-3">
        <Card title="Exceptions by type" subtitle="Count of items needing investigation; hover for value. Click a bar to open them.">
          <ExceptionBars byStatus={byStatus} statuses={statuses} onPick={(code) => go(`assignee=all&status=${code}`)} />
        </Card>
        <Card title="Confidence drives the work queue" subtitle="Items per confidence band (log scale), split by where they are routed.">
          <ConfidenceHist hist={st.confidence_hist} />
        </Card>
        <Card title="Review progress" subtitle="Who has decided what - nothing is approved without a person.">
          <ReviewProgress rs={rs} total={total} />
          <div className="mt-4 space-y-2">
            {data.open_proposals > 0 && (
              <button onClick={() => nav("/rules")} className="flex w-full items-center gap-2 rounded-lg border border-[#6250d6]/30 bg-[#6250d6]/5 p-3 text-left text-xs">
                <Sparkles size={16} className="text-[#6250d6]" />
                <span><b>{data.open_proposals} rule change(s)</b> learned from reviewer decisions are waiting for approval.</span>
              </button>
            )}
          </div>
        </Card>
      </div>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-3">
        <Card className="xl:col-span-2" title="Largest open exceptions" pad={false}
          actions={<button className="btn-outline" onClick={() => go("assignee=all&route=exception&state=pending")}>Open queue</button>}>
          {data.top_exceptions.length === 0 ? <div className="p-4"><Empty title="No open exceptions" /></div> : (
            <table className="w-full">
              <tbody>
                {data.top_exceptions.map((e: any) => (
                  <tr key={e.id} className="cursor-pointer hover:bg-surface" onClick={() => nav(`/case/${e.id}`)}>
                    <td className="td w-56"><StatusChip code={e.status} /></td>
                    <td className="td font-mono text-xs">{e.case_key}</td>
                    <td className="td text-ink2">{e.donor || "–"}</td>
                    <td className="td text-ink2">{e.primary_date}</td>
                    <td className="td text-right font-medium"><Money v={e.amount_cad} ccy="CAD" /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>
        <Card title="Risk signals" subtitle="Patterns that can mean an error or fraud.">
          <RiskList flags={st.flags} onPick={(f) => go(`assignee=all&flag=${f}`)} />
        </Card>
      </div>
    </div>
  );
}

function Metric({ label, v }: { label: string; v: number | null }) {
  return <div><div className="num text-lg font-semibold">{fmtPct(v, 1)}</div><div className="text-[11px] text-muted">{label}</div></div>;
}

const OUT = {
  deposited: { name: "Deposited in bank", color: STATUS_COLOR.good },
  fees: { name: "Processor fees", color: "#8a8985" },
  refunds: { name: "Refunds & chargebacks", color: STATUS_COLOR.serious },
  returned: { name: "Returned (NSF)", color: STATUS_COLOR.critical },
  in_transit: { name: "In transit", color: STATUS_COLOR.info },
  missing: { name: "Missing / unresolved", color: STATUS_COLOR.critical },
} as const;

function MoneyFlow({ sankey, onPick }: { sankey: Record<string, Record<string, number>>; onPick: (n: string) => void }) {
  const nodes: any[] = [];
  const links: any[] = [];
  const used = new Set<string>();
  Object.entries(sankey).forEach(([ch, v]) => {
    nodes.push({ name: ch, itemStyle: { color: "#52514e" }, depth: 0 });
    (Object.keys(OUT) as (keyof typeof OUT)[]).forEach((k) => {
      const val = Math.abs(v[k] || 0);
      if (val > 0.5) {
        links.push({ source: ch, target: OUT[k].name, value: Math.round(val * 100) / 100 });
        used.add(k);
      }
    });
  });
  (Object.keys(OUT) as (keyof typeof OUT)[]).filter((k) => used.has(k)).forEach((k) => nodes.push({ name: OUT[k].name, itemStyle: { color: OUT[k].color }, depth: 1 }));
  return (
    <Chart height={300} onClick={(p) => p.dataType === "node" && onPick(p.name)} option={{
      tooltip: { trigger: "item", formatter: (p: any) => p.dataType === "edge" ? `${p.data.source} → ${p.data.target}<br/><b>${fmtMoney(p.data.value, "CAD")}</b>` : `<b>${p.name}</b><br/>${fmtMoney(p.value, "CAD")}` },
      series: [{
        type: "sankey", left: 8, right: 200, top: 10, bottom: 10, nodeWidth: 12, nodeGap: 14, draggable: false,
        data: nodes, links, emphasis: { focus: "adjacency" },
        lineStyle: { color: "gradient", opacity: 0.28, curveness: 0.5 },
        label: { color: "#0b0b0b", fontSize: 12, formatter: (p: any) => `${p.name}  ${fmtMoney(p.value, "", 0)}` },
      }],
    }} />
  );
}

function Bridge({ br }: { br: any }) {
  const steps = br.steps.filter((s: any) => Math.abs(s.amount) > 0.004);
  const labels = [...steps.map((s: any) => s.label), "Bank statement"];
  const base: number[] = [], up: (number | string)[] = [], down: (number | string)[] = [], totals: (number | string)[] = [];
  let run = 0;
  steps.forEach((s: any, i: number) => {
    if (i === 0) { base.push(0); totals.push(s.amount); up.push("-"); down.push("-"); run = s.amount; return; }
    if (s.amount >= 0) { base.push(run); up.push(s.amount); down.push("-"); run += s.amount; }
    else { run += s.amount; base.push(run); down.push(-s.amount); up.push("-"); }
    totals.push("-");
  });
  base.push(0); totals.push(br.bank_total); up.push("-"); down.push("-");
  const short = (l: string) => {
    const t = l.replace("Not yet deposited - ", "").replace("Not deposited - ", "").replace(" (no processor)", "").replace("Gross collected by processors", "Gross collected");
    return t.charAt(0).toUpperCase() + t.slice(1);
  };
  return (
    <Chart height={300} option={{
      grid: { left: 8, right: 16, top: 10, bottom: 8, containLabel: true },
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, formatter: (ps: any[]) => {
        const i = ps[0].dataIndex;
        const s = i < steps.length ? steps[i] : { label: "Bank statement total", amount: br.bank_total };
        return `<b>${s.label}</b><br/>${fmtMoney(s.amount, "CAD")}`;
      } },
      xAxis: { type: "value", ...axisCommon, axisLabel: { ...axisCommon.axisLabel, formatter: (v: number) => `$${(v / 1000).toFixed(0)}k` } },
      yAxis: { type: "category", inverse: true, data: labels.map(short), ...axisCommon, splitLine: { show: false } },
      series: [
        { type: "bar", stack: "w", data: base, itemStyle: { color: "transparent" }, emphasis: { disabled: true }, silent: true },
        { name: "Total", type: "bar", stack: "w", data: totals, barWidth: 14, itemStyle: { color: "#2a78d6", borderRadius: 4 },
          label: { show: true, position: "insideLeft", color: "#fff", fontSize: 10, formatter: (p: any) => (p.value === "-" ? "" : fmtMoney(p.value, "", 0)) } },
        { name: "Adds", type: "bar", stack: "w", data: up, barWidth: 14, itemStyle: { color: "#1baf7a", borderRadius: 4 } },
        { name: "Reduces", type: "bar", stack: "w", data: down, barWidth: 14, itemStyle: { color: "#eb6834", borderRadius: 4 } },
      ],
    }} />
  );
}

function ExceptionBars({ byStatus, statuses, onPick }: { byStatus: Record<string, any>; statuses: any; onPick: (c: string) => void }) {
  const rows = Object.entries(byStatus).filter(([, v]) => v.category === "exception").sort((a, b) => a[1].count - b[1].count);
  if (!rows.length) return <Empty title="No exceptions" />;
  return (
    <Chart height={Math.max(160, rows.length * 26 + 30)} onClick={(p) => onPick(rows[p.dataIndex][0])} option={{
      grid: { left: 8, right: 40, top: 4, bottom: 4, containLabel: true },
      tooltip: { trigger: "item", formatter: (p: any) => { const [c, v] = rows[p.dataIndex]; return `<b>${v.label}</b><br/>${v.count} item(s) · ${fmtMoney(v.amount_cad, "CAD")}<br/><span style="color:#52514e">${statuses[c]?.action || ""}</span>`; } },
      xAxis: { type: "value", ...axisCommon, minInterval: 1 },
      yAxis: { type: "category", data: rows.map(([, v]) => v.label), ...axisCommon, splitLine: { show: false } },
      series: [{ type: "bar", data: rows.map(([c, v]) => ({ value: v.count, itemStyle: { color: STATUS_COLOR[STATUS_VIS[c]?.tone || "serious"] } })),
        barWidth: 12, itemStyle: { borderRadius: [0, 4, 4, 0] }, label: { show: true, position: "right", color: "#52514e", fontSize: 11 } }],
    }} />
  );
}

function ConfidenceHist({ hist }: { hist: any[] }) {
  const keys = ["bulk", "signoff", "exception"] as const;
  return (
    <Chart height={240} option={{
      grid: { left: 8, right: 8, top: 34, bottom: 4, containLabel: true },
      legend: { top: 0, left: 0, itemWidth: 10, itemHeight: 10, textStyle: { color: "#52514e", fontSize: 11 }, data: keys.map((k) => ROUTE[k].short) },
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
      xAxis: { type: "category", data: hist.map((h) => `${Math.round(parseFloat(h.bin) * 100)}%`), ...axisCommon, splitLine: { show: false }, axisLabel: { ...axisCommon.axisLabel, interval: 0 } },
      yAxis: { type: "log", logBase: 10, min: 1, ...axisCommon },
      series: keys.map((k) => ({ name: ROUTE[k].short, type: "bar", barGap: "10%", barWidth: "26%", data: hist.map((h) => h[k] || null),
        itemStyle: { color: ROUTE[k].color, borderColor: "#fff", borderWidth: 1 } })),
    }} />
  );
}

function ReviewProgress({ rs, total }: { rs: Record<string, number>; total: number }) {
  const seg = [
    { k: "accepted", label: "Accepted", c: STATUS_COLOR.good },
    { k: "corrected", label: "Corrected", c: "#eda100" },
    { k: "rejected", label: "Rejected", c: STATUS_COLOR.critical },
    { k: "pending", label: "Pending", c: "#d9d8d3" },
  ];
  return (
    <div>
      <div className="flex h-3 w-full gap-[2px] overflow-hidden rounded-full">
        {seg.map((s) => (rs[s.k] || 0) > 0 && <div key={s.k} title={`${s.label}: ${rs[s.k]}`} style={{ width: `${((rs[s.k] || 0) / total) * 100}%`, background: s.c }} />)}
      </div>
      <div className="mt-3 grid grid-cols-2 gap-2">
        {seg.map((s) => (
          <div key={s.k} className="flex items-center gap-2 text-xs">
            <span className="h-2.5 w-2.5 rounded-sm" style={{ background: s.c }} />
            <span className="text-ink2">{s.label}</span>
            <span className="num ml-auto font-semibold">{fmtInt(rs[s.k] || 0)}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

const FLAG_TEXT: Record<string, string> = {
  card_testing: "Possible card testing", possible_double_charge: "Possible double charge", quick_large_refund: "Large gift refunded quickly",
  over_refund: "Refund larger than charge", large_gift: "Large gift", amount_outlier: "Unusual amount", fx_rate_outlier: "FX rate far off",
  unusual_lag: "Unusually slow settlement", gl_without_donor: "Revenue without donor record", external_receipt: "Receipted by CanadaHelps",
  ref_mismatch: "Reference typo", id_conflict: "Same ID, different values", large_unidentified: "Large unexplained bank item", has_twin: "Same-day twin gift",
};

function RiskList({ flags, onPick }: { flags: Record<string, number>; onPick: (f: string) => void }) {
  const rows = Object.entries(flags || {}).sort((a, b) => b[1] - a[1]);
  if (!rows.length) return <Empty title="No risk signals" />;
  return (
    <div className="space-y-1.5">
      {rows.map(([k, n]) => (
        <button key={k} onClick={() => onPick(k)} className="flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-left text-sm hover:bg-surface">
          <Tone tone={["card_testing", "possible_double_charge", "quick_large_refund", "over_refund", "fx_rate_outlier", "id_conflict"].includes(k) ? "critical" : k === "external_receipt" || k === "has_twin" ? "info" : "serious"} icon={AlertTriangle}>
            {FLAG_TEXT[k] || k}
          </Tone>
          <span className="num ml-auto text-ink2">{n}</span>
        </button>
      ))}
    </div>
  );
}
