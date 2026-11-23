import { Background, Edge, Handle, MarkerType, Node, Position, ReactFlow } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { Card, PageHeader } from "../components/ui";
import { SOURCE } from "../theme";

function Box({ data }: { data: any }) {
  return (
    <div className="rounded-xl border bg-card px-3 py-2 text-xs shadow-card" style={{ width: data.w || 190, borderColor: data.color || "#e7e6e2", borderLeftWidth: 4 }}>
      <Handle type="target" position={Position.Left} style={{ opacity: 0 }} />
      <Handle type="target" id="t" position={Position.Top} style={{ opacity: 0 }} />
      <div className="font-semibold text-ink">{data.t}</div>
      {data.d && <div className="mt-0.5 leading-snug text-ink2">{data.d}</div>}
      <Handle type="source" position={Position.Right} style={{ opacity: 0 }} />
      <Handle type="source" id="b" position={Position.Bottom} style={{ opacity: 0 }} />
    </div>
  );
}

const n = (id: string, x: number, y: number, t: string, d = "", color?: string, w?: number): Node => ({ id, type: "box", position: { x, y }, data: { t, d, color, w } });
const e = (a: string, b: string, label = "", opts: Partial<Edge> = {}): Edge => ({
  id: `${a}-${b}`, source: a, target: b, label, type: "smoothstep", markerEnd: { type: MarkerType.ArrowClosed, color: "#8a8985" },
  style: { stroke: "#8a8985", strokeWidth: 1.5 }, labelStyle: { fontSize: 10, fill: "rgb(var(--ink2))" }, labelBgStyle: { fill: "rgb(var(--surface))" }, ...opts,
});

const nodes: Node[] = [
  n("fu", 0, 0, "Fundraise Up / Raiser's Edge", "gift export", SOURCE.gift.color),
  n("st", 0, 75, "Stripe · CanadaHelps · PAD", "processor exports", SOURCE.proc.color),
  n("bk", 0, 150, "Bank statement", "deposits & debits", SOURCE.bank.color),
  n("gl", 0, 225, "General ledger", "journal lines", SOURCE.gl.color),
  n("fx", 0, 300, "Bank of Canada rates", "documented FX", "#8a8985"),
  n("imp", 260, 120, "Import & standardise", "detect sheet type, keep raw row + file/sheet/row, hash for idempotent re-imports", "#2a78d6", 210),
  n("db", 520, 120, "SQLite workspace", "source rows (never edited), runs, items, decisions, rule versions, audit chain", "#2a78d6", 200),
  n("eng", 780, 40, "Rule engine", "link layers: reference → payout id → typo → batch total → name+amount → amount+date", "#0b0b0b", 210),
  n("chk", 780, 165, "Checks & confidence", "fees, timing, refunds, FX, GL, duplicates, fraud signals; itemised confidence", "#0b0b0b", 210),
  n("ai", 780, 300, "AI assist (only if rules can't)", "ambiguous / unidentified items; turns reviewer notes into rule proposals", "#6250d6", 210),
  n("rt", 1050, 120, "Route", "bulk-approve · sign-off ≥ value · exception", "#1baf7a", 180),
  n("rev", 1290, 120, "Reviewer screen", "trace, evidence, explanation → accept / correct / reject + reason", "#1baf7a", 190),
  n("out", 1530, 40, "Summary & Excel pack", "bridge, exceptions, sign-offs, evidence links", "#2a78d6", 190),
  n("aud", 1530, 165, "Audit trail", "who / when / why, hash-chained", "#2a78d6", 190),
  n("learn", 1290, 300, "Learning loop", "calibration (auto) + rule proposals → back-test", "#6250d6", 190),
  n("appr", 1050, 300, "Approver sign-off", "new rule set version", "#c98500", 180),
];
const edges: Edge[] = [
  e("fu", "imp"), e("st", "imp"), e("bk", "imp"), e("gl", "imp"), e("fx", "imp"),
  e("imp", "db"), e("db", "eng"), e("eng", "chk"), e("chk", "rt"), e("chk", "ai", "unresolved", { sourceHandle: "b", targetHandle: "t" }),
  e("ai", "rt", "suggestion"), e("rt", "rev"), e("rev", "out"), e("rev", "aud"),
  e("rev", "learn", "decisions", { sourceHandle: "b", targetHandle: "t" }), e("learn", "appr", "proposal"),
  e("appr", "eng", "rule set vN", { animated: true, style: { stroke: "#c98500", strokeWidth: 2 } }),
];

export default function HowItWorks() {
  return (
    <div className="space-y-5">
      <PageHeader title="How it works" subtitle="Data flow, where AI is (and is not) used, and how the human stays in charge." />
      <Card title="Data flow">
        <div style={{ height: 420 }} className="rounded-lg bg-surface">
          <ReactFlow nodes={nodes} edges={edges} nodeTypes={{ box: Box }} fitView nodesDraggable={false} nodesConnectable={false} zoomOnScroll={false} panOnScroll={false} preventScrolling={false}>
            <Background color={document.documentElement.classList.contains("dark") ? "#3a3a37" : "#e7e6e2"} gap={18} />
          </ReactFlow>
        </div>
      </Card>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card title="1 · Rules first">
          <ul className="space-y-1.5 text-sm text-ink2">
            <li>• Links are made by explicit, ordered rules - each link records which rule made it and how strong it is.</li>
            <li>• Every outcome is backed by checks with expected vs actual values: fee schedule, settlement window, refunds, FX rate, GL postings, duplicates.</li>
            <li>• Confidence = rule reliability × weakest link − penalties for any unexplained warning - shown step by step.</li>
            <li>• A bridge proves the bank statement is fully explained; any unexplained cent is shown.</li>
          </ul>
        </Card>
        <Card title="2 · AI only where rules stop">
          <ul className="space-y-1.5 text-sm text-ink2">
            <li>• Ambiguous matches (e.g. “BILL OKAFOR” on an e-transfer with two Okafor donors) and unidentified deposits get an AI hypothesis and a checklist.</li>
            <li>• Reviewer free-text reasons can be turned into a structured rule proposal.</li>
            <li>• AI output is labelled, capped in confidence, never applied automatically, and logged. Offline mode needs no external service.</li>
          </ul>
        </Card>
        <Card title="3 · People decide, rules learn">
          <ul className="space-y-1.5 text-sm text-ink2">
            <li>• Every exception and every match at or above the sign-off value is decided individually; low-value, high-confidence matches can be approved together - still one logged decision per item.</li>
            <li>• Decisions carry forward when evidence is unchanged and re-open when it changes.</li>
            <li>• “Teach” decisions become rule proposals: back-tested, approved by a different person, versioned and reversible.</li>
          </ul>
        </Card>
      </div>
      <Card title="Fit with WaterAid's Microsoft tools">
        <div className="grid grid-cols-1 gap-3 text-sm md:grid-cols-2 xl:grid-cols-4">
          {[
            ["SharePoint / OneDrive", "A 'Reconciliation exports' folder; Power Automate posts new files to the import API (or staff drag-and-drop them here)."],
            ["Microsoft Entra ID", "Single sign-on in front of the app (App Service authentication); reviewer identity and approver role come from Entra groups."],
            ["Azure App Service / Container Apps", "Hosts the Python service and web app; SQLite file on Azure Files for a pilot, Azure SQL when volumes grow."],
            ["Excel & Teams", "Month-end pack downloads as Excel; Power Automate can post 'n exceptions waiting' to a Finance Teams channel."],
          ].map(([t, d]) => <div key={t} className="rounded-lg bg-surface p-3"><div className="font-semibold">{t}</div><div className="mt-1 text-xs text-ink2">{d}</div></div>)}
        </div>
      </Card>
      <Card title="Limitations to be aware of">
        <ul className="grid grid-cols-1 gap-1.5 text-sm text-ink2 md:grid-cols-2">
          <li>• Accuracy is measured on synthetic data whose answer key shares the engine's assumptions; a pilot on anonymised real exports is the real test.</li>
          <li>• Batches without a payout id are matched by totals; coincidental sums are possible (guarded by processor keywords and uniqueness).</li>
          <li>• Name matching for e-transfers depends on what the bank prints; nicknames and initials may need AI or a person.</li>
          <li>• FX checks need documented daily rates to be imported; without them every FX item is a manual review.</li>
          <li>• The tool does not post to the GL, move money or issue receipts - by design.</li>
          <li>• SQLite suits a single finance team; multi-user scale-out should move to Azure SQL.</li>
        </ul>
      </Card>
    </div>
  );
}
