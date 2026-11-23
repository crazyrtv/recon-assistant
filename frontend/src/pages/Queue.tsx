import { useEffect, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { BadgeCheck, Hand, Loader2, Search, UserPlus, X } from "lucide-react";
import { api, CaseRow } from "../api";
import { useApp, useFetch } from "../store";
import GlossaryButton from "../components/Glossary";
import { AiBadge, BandChip, Confidence, Empty, FlagPill, Money, PageHeader, ReviewChip, RouteChip, Seg, Spinner, StatusChip, ChannelBadge } from "../components/ui";
import { METHOD_LABEL, ROUTE, fmtMoney, itemName } from "../theme";

const PAGE = 100;

function OpenFor({ since }: { since: string }) {
  const d = Math.floor((Date.now() - new Date(since).getTime()) / 86400000);
  return <div className={`text-[10px] ${d >= 7 ? "font-semibold text-[#a32626]" : "text-muted"}`}>{d <= 0 ? "new today" : `open ${d} day${d === 1 ? "" : "s"}`}</div>;
}

export default function Queue() {
  const [sp, setSp] = useSearchParams();
  const nav = useNavigate();
  const { user, statuses, toast, refresh } = useApp();
  const tab = sp.get("route") || "";          // "" | exception | signoff | bulk | done
  const isDone = tab === "done";
  const route = isDone ? "" : tab;
  // The queue is the open work: new items plus anything sent back. Approved items move to the Done tab.
  // Searching looks at every item (decided ones too). (A link may still pass ?state=.)
  const state = isDone ? "accepted,corrected" : sp.get("state") ?? (sp.get("q") ? "" : "pending,rejected");
  const openOnly = state === "pending,rejected";
  const status = sp.get("status") || "";
  const flag = sp.get("flag") || "";
  const q = sp.get("q") || "";
  const sort = sp.get("sort") || "priority";
  const { user: me, solo } = useApp();
  // Default view is "Mine"; ?assignee=all shows everyone, ?assignee=unassigned the pool.
  const assignee = sp.get("assignee") ?? (solo ? "all" : me?.name || "all");
  const scope = assignee === me?.name ? "me" : assignee === "unassigned" ? "unassigned" : assignee === "all" ? "all" : "person";
  const { data: wl, reload: reloadWl } = useFetch<any>(me ? `/api/workload?${api.qs({ user: me.name })}` : null, [me?.name]);
  const { users, simple } = useApp();
  const [assignTo, setAssignTo] = useState("");
  const [offset, setOffset] = useState(0);
  const [sel, setSel] = useState<Set<number>>(new Set());
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [qText, setQText] = useState(q);
  useEffect(() => setQText(q), [q]);
  useEffect(() => {  // search as you type
    if (qText === q) return;
    const t = setTimeout(() => set("q", qText.trim()), 300);
    return () => clearTimeout(t);
  }, [qText]);
  useEffect(() => { setOffset(0); setSel(new Set()); }, [route, state, status, flag, q, sort, assignee]);
  const path = `/api/cases?${api.qs({ route, state, status, flag, q, sort, assignee, limit: PAGE, offset })}`;
  const { data, loading } = useFetch<{ total: number; items: CaseRow[]; facets: any }>(path);
  const { data: counts } = useFetch<any>(`/api/cases?${api.qs({ state: isDone ? "pending,rejected" : state, status, flag, q, assignee, limit: 1 })}`);
  const set = (k: string, v: string) => { const n = new URLSearchParams(sp); v ? n.set(k, v) : n.delete(k); setSp(n); };
  useEffect(() => {
    if (data) sessionStorage.setItem("queue", JSON.stringify({ ids: data.items.map((i) => i.id), back: `/queue?${sp.toString()}` }));
  }, [data]);

  const items = data?.items || [];
  const bulkable = items.filter((i) => i.route === "bulk" && i.review_state === "pending");
  const selected = items.filter((i) => sel.has(i.id) && i.route === "bulk" && i.review_state === "pending");
  const isMgr = user?.role === "approver";
  const takeBatch = async () => {
    try {
      const pool = await api.get(`/api/cases?${api.qs({ assignee: "unassigned", state: "pending", route: "exception,signoff", limit: 10 })}`);
      const r = await api.post("/api/assign", { ids: pool.items.map((i: any) => i.id), assignee: me?.name, by: me?.name });
      toast(`${r.assigned} items are now on your list`, "ok", { title: "Taken" });
      reloadWl(); refresh();
    } catch (e: any) { toast(e.message, "err"); }
  };
  const doAssign = async (to: string | null) => {
    try {
      const r = await api.post("/api/assign", { ids: [...sel], assignee: to, by: user?.name });
      toast(to ? `${r.assigned} item(s) assigned to ${to}` : `${r.assigned} item(s) released`);
      setSel(new Set()); setAssignTo(""); reloadWl(); refresh();
    } catch (e: any) { toast(e.message, "err"); }
  };
  const selTotal = selected.reduce((a, b) => a + b.amount_cad, 0);
  const rc = counts?.facets?.route || {};
  const showOwner = assignee === "all" && !solo; // on one person's list (or the unassigned list) the owner is obvious

  const approve = async () => {
    setBusy(true);
    try {
      const r = await api.post("/api/cases/bulk-accept", { ids: [...sel], reviewer: user?.name, reason: "Bulk approval: low-value matches above the confidence threshold, evidence spot-checked" });
      toast(`${r.accepted} item(s) approved by ${user?.name}`);
      setSel(new Set()); setConfirm(false); refresh();
    } catch (e: any) { toast(e.message, "err"); } finally { setBusy(false); }
  };

  return (
    <div>
      <PageHeader title="Review queue" actions={<GlossaryButton />}
        subtitle="Work through items in order: exceptions first, then high-value or lower-confidence matches, then low-value matches that can be approved together. Every decision is recorded." />
      {!solo && <div className="mb-3 flex flex-wrap items-center gap-2 rounded-xl border border-line bg-card p-2">
        <span className="label px-1">Whose items</span>
        <Seg value={scope as any} onChange={(v) => set("assignee", v === "me" ? me?.name || "" : v === "unassigned" ? "unassigned" : v === "all" ? "all" : assignee)}
          options={[{ value: "me", label: "Mine", count: wl?.mine.total }, { value: "unassigned", label: "Not assigned", count: wl?.unassigned.total },
            { value: "all", label: "Whole team", count: wl?.team.total }]} />
        <select className="input" value={scope === "person" ? assignee : ""} onChange={(e) => e.target.value && set("assignee", e.target.value)}>
          <option value="">A colleague…</option>
          {users.filter((u) => u.name !== me?.name).map((u) => <option key={u.name}>{u.name}</option>)}
        </select>
        {scope === "person" && <span className="text-sm text-ink2">Showing <b>{assignee}</b>'s items</span>}
      </div>}
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <Seg value={tab as any} onChange={(v) => set("route", v)} options={[
          { value: "", label: "All", count: Object.values(rc).reduce((a: number, b: any) => a + b, 0) as number },
          { value: "exception", label: <><span className="h-2 w-2 rounded-full" style={{ background: ROUTE.exception.color }} />Exceptions</>, count: rc.exception || 0 },
          { value: "signoff", label: <><span className="h-2 w-2 rounded-full" style={{ background: ROUTE.signoff.color }} />Sign-off</>, count: rc.signoff || 0 },
          { value: "bulk", label: <><span className="h-2 w-2 rounded-full" style={{ background: ROUTE.bulk.color }} />Bulk approve</>, count: rc.bulk || 0 },
          { value: "done", label: <><span className="h-2 w-2 rounded-full bg-[#0ca30c]" />Done</>, count: (counts?.facets?.review_state?.accepted || 0) + (counts?.facets?.review_state?.corrected || 0) },
        ]} />
        <select className="input" value={status} onChange={(e) => set("status", e.target.value)}>
          <option value="">All outcomes</option>
          {Object.entries(statuses).map(([k, v]: any) => <option key={k} value={k}>{v.label}</option>)}
        </select>
        <select className="input" value={sort} onChange={(e) => set("sort", e.target.value)}>
          <option value="priority">Sort: priority</option><option value="amount">Sort: amount</option>
          <option value="confidence">Sort: confidence</option><option value="date">Sort: date</option>
        </select>
        <form className="relative" onSubmit={(e) => { e.preventDefault(); set("q", qText); }}>
          <Search size={14} className="absolute left-2.5 top-2.5 text-muted" />
          <input className="input w-72 pl-8" placeholder="Search a reference, donor, record ID or amount" value={qText} onChange={(e) => setQText(e.target.value)} />
          {qText && <button type="button" className="absolute right-2 top-2.5 text-muted hover:text-ink" onClick={() => setQText("")} aria-label="Clear search"><X size={14} /></button>}
        </form>
        {flag && <button className="btn-outline" onClick={() => set("flag", "")}>Signal: {flag.replace(/_/g, " ")} <X size={13} /></button>}

      </div>
      {sel.size > 0 && (
        <div className="mb-3 flex flex-wrap items-center gap-2 rounded-xl border border-brand/30 bg-brand/[.05] px-3 py-2 text-sm">
          <b>{sel.size} selected</b>
          {selected.length > 0 && (
            <button className="btn-primary bg-[#138a5f] hover:bg-[#0e6d4b]" onClick={() => setConfirm(true)}><BadgeCheck size={15} /> Approve {selected.length} low-value match{selected.length === 1 ? "" : "es"}</button>
          )}
          {!solo && <button className="btn-outline" onClick={() => doAssign(user?.name || null)}><Hand size={14} /> Take them</button>}
          {isMgr && !solo && (
            <>
              <select className="input" value={assignTo} onChange={(e) => setAssignTo(e.target.value)}>
                <option value="">Assign to…</option>
                {users.map((u) => <option key={u.name}>{u.name}</option>)}
              </select>
              <button className="btn-outline" disabled={!assignTo} onClick={() => doAssign(assignTo)}><UserPlus size={14} /> Assign</button>
            </>
          )}
          {!solo && <button className="btn-ghost" onClick={() => doAssign(null)}>Release</button>}
          <button className="btn-ghost ml-auto" onClick={() => setSel(new Set())}><X size={14} /> Clear</button>
        </div>
      )}

      <div className="card overflow-hidden">
        {loading && !data ? <Spinner /> : items.length === 0 ? (
          <div className="p-6">
            {scope === "me" && openOnly ? (
              <div className="grid place-items-center gap-3 rounded-xl border border-dashed border-line p-10 text-center">
                <div className="text-base font-semibold">Nothing is assigned to you right now</div>
                <div className="max-w-md text-sm text-ink2">{wl?.unassigned.total ? `${wl.unassigned.total} items are waiting for someone. Take a batch, or look at the whole team's list.` : "The whole team's list is clear too."}</div>
                <div className="flex gap-2">
                  {!!wl?.unassigned.exception && <button className="btn-primary" onClick={takeBatch}>Take the next {Math.min(10, wl.unassigned.exception + wl.unassigned.signoff)} items</button>}
                  <button className="btn-outline" onClick={() => set("assignee", "unassigned")}>See unassigned</button>
                  <button className="btn-ghost" onClick={() => set("assignee", "all")}>Whole team</button>
                </div>
              </div>
            ) : <Empty title="Nothing here">No items match these filters{openOnly ? " - everything has been reviewed" : ""}.</Empty>}
          </div>
        ) : (
          <div className="max-h-[calc(100vh-250px)] overflow-auto">
            <table className="w-full">
              <thead>
                <tr>
                  <th className="th w-8">
                    <input type="checkbox" checked={items.length > 0 && items.every((b) => sel.has(b.id))}
                      onChange={(e) => setSel(e.target.checked ? new Set(items.map((b) => b.id)) : new Set())} title="Select everything on this page" />
                  </th>
                  <th className="th">Outcome</th><th className="th">Item</th><th className="th">Date</th><th className="th text-right">Amount</th>
                  <th className="th">Confidence</th><th className="th hidden 2xl:table-cell">Matched by</th><th className="th">Signals</th>{!simple && <th className="th">Route</th>}{showOwner && <th className="th">Owner</th>}{!openOnly && <th className="th">Review</th>}
                </tr>
              </thead>
              <tbody>
                {items.map((c, ix) => (
                  <tr key={c.id} data-tour={ix === 0 ? "queue-row" : undefined} className="cursor-pointer hover:bg-brand/[.03]" onClick={() => nav(`/case/${c.id}`)}>
                    <td className="td" onClick={(e) => e.stopPropagation()}>
                      <input type="checkbox" checked={sel.has(c.id)} onChange={(e) => { const n = new Set(sel); e.target.checked ? n.add(c.id) : n.delete(c.id); setSel(n); }} />
                    </td>
                    <td className="td"><StatusChip code={c.status} />{openOnly && c.review_state === "rejected" && <span className="ml-1 rounded bg-[#c98500]/15 px-1.5 py-0.5 text-[10px] font-medium text-[#7a5200]">sent back</span>}{simple && c.category === "exception" && c.first_seen && <OpenFor since={c.first_seen} />}</td>
                    <td className="td max-w-[280px]">
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-xs font-medium">{itemName(c.case_key)}</span>
                        {!!c.has_ai && <AiBadge />}
                      </div>
                      <div className="mt-0.5 flex min-w-0 items-center gap-1.5 text-xs text-muted"><ChannelBadge channel={c.channel} /><span className="truncate">{c.donor || (c.channel ? "" : c.explanation.slice(0, 80))}</span></div>
                    </td>
                    <td className="td num whitespace-nowrap text-ink2">{c.primary_date}</td>
                    <td className="td whitespace-nowrap text-right font-medium"><Money v={c.amount} ccy={c.currency} /></td>
                    <td className="td"><BandChip band={c.band} confidence={c.confidence} /></td>
                    <td className="td hidden whitespace-nowrap text-xs text-ink2 2xl:table-cell">{METHOD_LABEL[c.link_method] || c.link_method}</td>
                    <td className="td"><div className="flex max-w-[180px] items-center gap-1">{c.flags.filter((f) => f.severity !== "low").slice(0, 1).map((f) => <span key={f.code} className="min-w-0 truncate"><FlagPill f={f} /></span>)}
                      {c.flags.filter((f) => f.severity !== "low").length > 1 && <span className="text-[11px] text-muted">+{c.flags.filter((f) => f.severity !== "low").length - 1}</span>}</div></td>
                    {!simple && <td className="td"><RouteChip route={c.route} />{c.category === "exception" && c.first_seen && <OpenFor since={c.first_seen} />}</td>}
                    {showOwner && <td className="td whitespace-nowrap text-xs">{c.assignee ? <span className="rounded-full bg-brand/10 px-2 py-0.5 text-brand-dark">{c.assignee.split(" ")[0]}</span> : <span className="text-muted">-</span>}</td>}
                    {!openOnly && <td className="td"><ReviewChip state={c.review_state} by={c.reviewed_by} /></td>}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {data && data.total > PAGE && (
          <div className="flex items-center justify-between border-t border-line px-4 py-2 text-sm text-ink2">
            <span>{offset + 1}–{Math.min(offset + PAGE, data.total)} of {data.total.toLocaleString()}</span>
            <div className="flex gap-2">
              <button className="btn-outline" disabled={offset === 0} onClick={() => setOffset(offset - PAGE)}>Previous</button>
              <button className="btn-outline" disabled={offset + PAGE >= data.total} onClick={() => setOffset(offset + PAGE)}>Next</button>
            </div>
          </div>
        )}
      </div>

      {confirm && (
        <div className="fixed inset-0 z-40 grid place-items-center bg-black/30" onClick={() => setConfirm(false)}>
          <div className="card w-[480px] p-5" onClick={(e) => e.stopPropagation()}>
            <h3 className="font-semibold">Approve {selected.length} matches?</h3>
            <p className="mt-2 text-sm text-ink2">
              These are low-value matches (under the sign-off value) where every check passed and confidence is at or above the bulk threshold.
              Each item is recorded individually as approved by <b>{user?.name}</b>, with the basis "bulk approval".
            </p>
            <div className="mt-3 grid grid-cols-2 gap-3 rounded-lg bg-surface p-3 text-sm">
              <div><div className="label">Items</div><div className="num text-lg font-semibold">{selected.length}</div></div>
              <div><div className="label">Total value</div><div className="num text-lg font-semibold">{fmtMoney(selTotal, "CAD")}</div></div>
            </div>
            <div className="mt-5 flex justify-end gap-2">
              <button className="btn-outline" onClick={() => setConfirm(false)}>Cancel</button>
              <button className="btn-primary" onClick={approve} disabled={busy}>{busy && <Loader2 size={14} className="animate-spin" />} Approve {selected.length}</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
