import { useEffect, useMemo, useRef } from "react";
import { Background, Edge, Handle, MarkerType, Node, Position, ReactFlow, ReactFlowProvider, useReactFlow } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { AlertTriangle, FileSpreadsheet, HelpCircle, Truck } from "lucide-react";
import { METHOD_LABEL, SOURCE, SourceKey, STATUS_COLOR, fmtMoney } from "../theme";

const COLS: SourceKey[] = ["gl", "gift", "proc", "bank"];
const COL_X = { gl: 0, gift: 390, proc: 780, bank: 1170 } as Record<SourceKey, number>;
const NODE_W = 240;
const TONE = { pass: STATUS_COLOR.good, info: STATUS_COLOR.info, warn: "#c98500", fail: STATUS_COLOR.critical } as Record<string, string>;
const ROLE_LABEL: Record<string, string> = {
  gift: "gift", charge: "charge", refund: "refund", dispute: "chargeback", return: "return", deposit: "deposit",
  deposit_batch: "batch payout", bank_return: "returned debit", gl: "journal", duplicate: "repeated row", item: "payout item", candidate: "possible match",
};

function RecNode({ data }: { data: any }) {
  const s = SOURCE[data.src as SourceKey];
  const Icon = s.icon;
  if (data.placeholder) {
    const tone = data.tone || "critical";
    const PIcon = tone === "info" ? Truck : tone === "muted" ? HelpCircle : AlertTriangle;
    const col = tone === "info" ? STATUS_COLOR.info : tone === "muted" ? "#8a8985" : STATUS_COLOR.critical;
    return (
      <div className="rounded-xl border-2 border-dashed bg-white/70 px-3 py-3 text-xs" style={{ width: NODE_W, borderColor: col }}>
        <Handle type="target" position={Position.Left} style={{ opacity: 0 }} />
        <div className="flex items-center gap-1.5 font-semibold" style={{ color: col }}><PIcon size={14} /> {data.title}</div>
        <div className="mt-1 text-ink2">{data.text}</div>
        <Handle type="source" position={Position.Right} style={{ opacity: 0 }} />
      </div>
    );
  }
  const r = data.rec;
  const dup = data.role === "duplicate";
  const cand = data.role === "candidate";
  return (
    <div onClick={() => data.onPick?.(r)}
      className={`cursor-pointer rounded-xl border bg-card text-xs shadow-card transition hover:shadow-md ${data.selected ? "ring-2 ring-brand" : ""} ${dup || cand ? "border-dashed opacity-80" : "border-line"}`}
      style={{ width: NODE_W }}>
      <Handle type="target" position={Position.Left} style={{ background: s.color, width: 6, height: 6 }} />
      <div className="flex items-center gap-2 rounded-t-xl px-3 py-1.5 text-white" style={{ background: dup || cand ? "#8a8985" : s.color }}>
        <Icon size={13} />
        <span className="font-semibold">{r.id}</span>
        <span className="ml-auto rounded bg-white/20 px-1.5 text-[10px] uppercase tracking-wide">{ROLE_LABEL[data.role] || data.role}</span>
      </div>
      <div className="px-3 py-2">
        <div className="flex items-baseline justify-between">
          <span className="num text-base font-semibold">{fmtMoney(data.amount ?? r.amount, r.currency)}</span>
          <span className="num text-ink2">{r.date}</span>
        </div>
        <div className="mt-1 space-y-0.5 text-ink2">
          {r.source === "gift" && <div className="truncate">{r.donor} · {r.channel}</div>}
          {r.source === "proc" && <div>gross {fmtMoney(r.gross)} · fee {fmtMoney(r.fee)} · net {fmtMoney(r.net)}</div>}
          {r.source === "proc" && r.payout && <div className="truncate">payout {r.payout}</div>}
          {r.source === "bank" && <div className="truncate" title={r.description}>{r.description || "(no description)"}</div>}
          {r.source === "gl" && <div className="truncate">{r.account}</div>}
          {r.ref && <div className="truncate font-mono text-[11px]">ref {r.ref}</div>}
          {data.allocated !== undefined && data.allocated !== null && data.role === "deposit_batch" &&
            <div className="font-medium text-ink">{fmtMoney(data.allocated)} of {fmtMoney(r.amount)} belongs to this item</div>}
          {cand && <div className="font-medium text-[#9a3d14]">{data.why}</div>}
        </div>
      </div>
      <div className="flex items-center gap-1 border-t border-line/70 px-3 py-1 text-[10px] text-muted">
        <FileSpreadsheet size={11} /> <span className="truncate">{r.file} · {r.sheet} · row {r.row}</span>
      </div>
      <Handle type="source" position={Position.Right} style={{ background: s.color, width: 6, height: 6 }} />
    </div>
  );
}

function HeaderNode({ data }: { data: any }) {
  const s = SOURCE[data.src as SourceKey];
  return (
    <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide text-ink2" style={{ width: NODE_W }}>
      <span className="h-2.5 w-2.5 rounded-sm" style={{ background: s.color }} /> {s.label}
      <span className="font-normal normal-case tracking-normal text-muted">· {s.system}</span>
    </div>
  );
}

const nodeTypes = { rec: RecNode, hdr: HeaderNode };

function worst(checks: any[], ids: string[]): string {
  const rs = checks.filter((c) => ids.some((i) => c.id === i || c.id.startsWith(i + ":"))).map((c) => c.result);
  return rs.includes("fail") ? "fail" : rs.includes("warn") ? "warn" : rs.includes("info") ? "info" : rs.length ? "pass" : "info";
}

/** Re-fit whenever the box changes size (sidebar, window, first layout) so nothing is cut off. */
function FitOnResize({ box, deps }: { box: React.RefObject<HTMLDivElement>; deps: unknown[] }) {
  const rf = useReactFlow();
  useEffect(() => {
    const fit = () => requestAnimationFrame(() => rf.fitView({ padding: 0.06, maxZoom: 1 }));
    fit();
    const ro = new ResizeObserver(fit);
    if (box.current) ro.observe(box.current);
    return () => ro.disconnect();
  }, deps);
  return null;
}

export default function TraceGraph(props: { c: any; selected?: string; onPick: (r: any) => void }) {
  return <ReactFlowProvider><Graph {...props} /></ReactFlowProvider>;
}

function Graph({ c, selected, onPick }: { c: any; selected?: string; onPick: (r: any) => void }) {
  const { nodes, edges, height } = useMemo(() => build(c, selected, onPick), [c, selected]);
  const box = useRef<HTMLDivElement>(null);
  return (
    <div ref={box} style={{ height }} className="relative rounded-lg bg-surface">
      <ReactFlow nodes={nodes} edges={edges} nodeTypes={nodeTypes} fitView fitViewOptions={{ padding: 0.06, maxZoom: 1 }} nodesDraggable={false}
        nodesConnectable={false} elementsSelectable={false} panOnScroll={false} zoomOnScroll={false} preventScrolling={false} minZoom={0.25} maxZoom={1}>
        <FitOnResize box={box} deps={[c.id, nodes.length]} />
        <Background color={document.documentElement.classList.contains("dark") ? "#3a3a37" : "#e7e6e2"} gap={18} />
      </ReactFlow>
    </div>
  );
}

function build(c: any, selected: string | undefined, onPick: (r: any) => void) {
  const isGroup = c.case_key.startsWith("PAYOUT:") || c.case_key.startsWith("BATCH:");
  const X: Record<string, number> = isGroup ? { gl: -9999, gift: -9999, proc: 0, bank: 420 } : COL_X;
  const cols = isGroup ? (["proc", "bank"] as SourceKey[]) : COLS;
  const nodes: Node[] = cols.map((k) => ({ id: `hdr:${k}`, type: "hdr", position: { x: X[k], y: 0 }, data: { src: k }, selectable: false }));
  const edges: Edge[] = [];
  const y: Record<string, number> = { gl: 40, gift: 40, proc: 40, bank: 40 };
  const H = 142;
  const links = c.links.filter((l: any) => l.record);
  const shown = isGroup ? [...links.filter((l: any) => l.source === "bank"), ...links.filter((l: any) => l.source !== "bank").slice(0, 5)] : links;
  const add = (l: any) => {
    const src = l.source as SourceKey;
    const id = `${l.role}:${l.uid}`;
    if (nodes.find((n) => n.id === id)) return id;
    nodes.push({ id, type: "rec", position: { x: X[src], y: y[src] }, data: {
      src, rec: l.record, role: l.role, allocated: l.allocated, amount: l.role === "deposit_batch" ? l.record.amount : undefined,
      selected: selected === l.uid, onPick, why: l.why } });
    y[src] += H;
    return id;
  };
  const placeholder = (src: SourceKey, title: string, text: string, tone = "critical") => {
    const id = `ph:${src}`;
    nodes.push({ id, type: "rec", position: { x: X[src], y: y[src] }, data: { src, placeholder: true, title, text, tone } });
    y[src] += 100;
    return id;
  };
  const edge = (a: string, b: string, label: string, result: string, dashed = false) => {
    const col = TONE[result] || "#8a8985";
    edges.push({ id: `${a}->${b}`, source: a, target: b, label, type: "default", animated: result === "fail",
      style: { stroke: col, strokeWidth: 2, strokeDasharray: dashed ? "5 4" : undefined },
      markerEnd: { type: MarkerType.ArrowClosed, color: col, width: 16, height: 16 },
      labelStyle: { fill: "rgb(var(--ink))", fontSize: 11, fontWeight: 600 }, labelBgStyle: { fill: "rgb(var(--card))" }, labelBgPadding: [6, 3], labelBgBorderRadius: 6 });
  };

  const ids: Record<string, string[]> = { gift: [], charge: [], refund: [], deposit: [], gl: [], dup: [] };
  for (const l of shown) {
    if (l.role === "duplicate") continue;
    const id = add(l);
    const k = l.source === "gift" ? "gift" : l.source === "gl" ? "gl" : l.source === "bank" ? "deposit" : ["refund", "dispute", "return"].includes(l.role) ? "refund" : "charge";
    ids[k].push(id);
  }
  if (isGroup && links.length > shown.length) placeholder("proc", `+${links.length - shown.length} more items`, `${links.length - 1} items in this payout - all are listed in the evidence table below.`, "muted");

  const m = c.money || {};
  const checks = c.checks || [];
  const meth = (uid?: string) => METHOD_LABEL[c.links.find((l: any) => l.uid === uid)?.method] || "linked";
  const isPayment = c.case_key.startsWith("REF:") || (c.case_key.startsWith("ORPHAN:") && !c.case_key.startsWith("ORPHAN:bank") && !c.case_key.startsWith("ORPHAN:gl"));
  if (isPayment) {
    if (!ids.gift.length) ids.gift.push(placeholder("gift", "No gift record", "Money arrived but nobody recorded the gift - the donor cannot be receipted."));
    if (!ids.charge.length && !m.direct) ids.charge.push(placeholder("proc", "No processor payment", "The donor system has a gift, but the processor export has no matching payment."));
    if (!ids.charge.length && m.direct) placeholder("proc", "Not applicable", `${c.channel || "This channel"} goes straight to the bank - no processor.`, "muted");
    if (!ids.deposit.length && (m.expected ?? 0) !== 0) {
      if (c.status === "IN_TRANSIT") ids.deposit.push(placeholder("bank", "In transit", `Expected in the bank after the statement end (${c.run?.period_end}).`, "info"));
      else if (c.status === "AMBIGUOUS") ids.deposit.push(placeholder("bank", "Which deposit?", "Several deposits could be this payment - see the candidates.", "muted"));
      else ids.deposit.push(placeholder("bank", "No bank deposit", "Nothing in the bank statement matches what the processor owes."));
    }
    if (!ids.gl.length) ids.gl.push(placeholder("gl", "No journal entry", "The ledger has no posting for this payment."));
  }
  // candidates (possible matches)
  for (const cand of c.candidates || []) {
    if (!cand.record) continue;
    const src = cand.record.source as SourceKey;
    const id = add({ uid: cand.uid, source: src, record: cand.record, role: "candidate", why: cand.why });
    const from = src === "bank" ? (ids.charge[0] || ids.gift[0]) : ids.deposit[0];
    if (from) edge(src === "bank" ? from : id, src === "bank" ? id : from, `possible · ${Math.round((cand.score || 0) * 100)}% name`, "warn", true);
  }
  // duplicates attach to the row they repeat
  for (const l of links.filter((x: any) => x.role === "duplicate")) {
    const id = add(l);
    const twin = nodes.find((n) => n.id !== id && (n.data as any).rec?.id === l.record.id && (n.data as any).role !== "duplicate");
    if (twin) edges.push({ id: `${twin.id}~${id}`, source: twin.id, target: id, label: "repeated row - counted once", type: "smoothstep",
      style: { stroke: "#c98500", strokeWidth: 2, strokeDasharray: "4 4" }, labelStyle: { fontSize: 11, fill: "#7a5200", fontWeight: 600 }, labelBgStyle: { fill: "#fff8e6" } });
  }

  const giftId = ids.gift[0];
  const procIds = ids.charge;
  const depIds = ids.deposit;
  const lag = checks.find((x: any) => x.id === "timing");
  if (giftId && procIds.length) procIds.forEach((p) => edge(giftId, p, meth(links.find((l: any) => `${l.role}:${l.uid}` === p)?.uid), worst(checks, ["gift_vs_processor"])));
  if (giftId && !procIds.length && depIds.length) depIds.forEach((d) => edge(giftId, d, meth(links.find((l: any) => `${l.role}:${l.uid}` === d)?.uid), worst(checks, ["deposit", "timing"])));
  const feeTxt = m.fee ? `fee ${fmtMoney(Math.abs(m.fee))}` : "";
  const lagTxt = lag && lag.actual !== null && lag.actual !== undefined ? `${lag.actual} day${lag.actual === 1 ? "" : "s"}` : "";
  procIds.forEach((p) => depIds.forEach((d) => edge(p, d, [feeTxt, lagTxt].filter(Boolean).join(" · ") || "settled", worst(checks, ["deposit", "timing", "fx", "fee"]))));
  ids.refund.forEach((r) => {
    if (procIds[0]) edge(procIds[0], r, "reversal", "warn");
    depIds.forEach((d) => edge(r, d, "deducted", "warn"));
  });
  const glFrom = giftId || procIds[0];
  ids.gl.forEach((g) => glFrom && edge(g, glFrom, "posted", worst(checks, ["gl_revenue", "gl_fee", "gl_refund", "gl_currency"])));
  if (isGroup) {
    const bankNode = depIds[0];
    nodes.filter((n) => (n.data as any).role === "item").forEach((n) => bankNode && edge(n.id, bankNode, "", worst(checks, ["payout_total"])));
  }
  const height = Math.max(260, Math.max(...Object.values(y)) + 30);
  return { nodes, edges, height: Math.min(Math.max(height * 0.85, 300), 640) };
}
