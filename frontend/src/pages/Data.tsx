import { useRef, useState } from "react";
import { Cloud, Download, ExternalLink, FileSpreadsheet, Loader2, UploadCloud } from "lucide-react";
import { api } from "../api";
import { useApp, useFetch } from "../store";
import { Card, PageHeader, Tone } from "../components/ui";

export default function DataPage({ embedded = false }: { embedded?: boolean }) {
  const { user, toast, refresh } = useApp();
  const { data: imports, reload } = useFetch<any[]>("/api/imports");
  const [busy, setBusy] = useState(false);
  const [drag, setDrag] = useState(false);
  const [result, setResult] = useState<any[] | null>(null);
  const [andRun, setAndRun] = useState(true);
  const input = useRef<HTMLInputElement>(null);
  const upload = async (files: FileList | null) => {
    if (!files?.length) return;
    const fd = new FormData();
    Array.from(files).forEach((f) => fd.append("files", f));
    setBusy(true);
    try {
      const r = await api.upload<any>(`/api/imports?actor=${encodeURIComponent(user?.name || "")}&run=${andRun ? 1 : 0}`, fd);
      setResult(r.imports);
      toast(r.run ? `Imported and reconciled: ${r.run.digest.new_exceptions} new to look at, ${r.run.digest.resolved} resolved` : "Imported - press Run now to reconcile");
      reload(); refresh();
    } catch (e: any) { toast(e.message, "err"); } finally { setBusy(false); }
  };
  return (
    <div className="space-y-5">
      {!embedded && <PageHeader title="Upload files"
        subtitle="Drop exports from Fundraise Up / Raiser's Edge, Stripe, CanadaHelps, PAD, the bank and the general ledger (.xlsx or .csv). The type of each sheet is recognised from its column headers. Re-importing the same or an overlapping export never creates duplicates." />}
      <div onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)}
        onDrop={(e) => { e.preventDefault(); setDrag(false); upload(e.dataTransfer.files); }}
        onClick={() => input.current?.click()}
        className={`card grid cursor-pointer place-items-center border-2 border-dashed p-10 text-center transition ${drag ? "border-brand bg-brand/5" : "border-line"}`}>
        {busy ? <Loader2 className="animate-spin text-brand" size={30} /> : <UploadCloud className="text-brand" size={30} />}
        <div className="mt-2 font-semibold">Drop export files here, or click to choose</div>
        <div className="text-xs text-ink2">Multiple files allowed · original rows are stored unchanged with file, sheet and row number</div>
        <input ref={input} type="file" multiple accept=".xlsx,.csv" className="hidden" onChange={(e) => upload(e.target.files)} />
      </div>
      <label className="-mt-2 flex items-center gap-2 text-sm text-ink2"><input type="checkbox" checked={andRun} onChange={(e) => setAndRun(e.target.checked)} /> Reconcile straight after uploading
        <span className="text-xs text-muted">(otherwise the next run picks them up)</span></label>
      <div className="flex flex-wrap gap-x-6 gap-y-1 text-sm">
        <a href="/api/demo/team.zip" className="flex items-center gap-2 text-brand hover:underline"><Download size={15} /> Team demo file (every outcome, one workbook)</a>
        <a href="/api/demo/stock.zip" className="flex items-center gap-2 text-brand hover:underline"><Download size={15} /> Two-day demo (stock gifts, FX teach, late money)</a>
      </div>
      {result && (
        <Card title="Last import">
          {result.map((f) => (
            <div key={f.file} className="mb-2 text-sm"><b>{f.file}</b> <span className="font-mono text-xs text-muted">sha256 {f.sha256.slice(0, 12)}…</span>
              <div className="mt-1 flex flex-wrap gap-2">{f.sheets.map((s: any) => (
                <Tone key={s.sheet} tone={s.skipped ? "critical" : "good"}>{s.sheet}: {s.skipped ? `skipped (${s.reason})` : `${s.type} · ${s.rows_new} new · ${s.rows_already_seen} already imported${s.rows_updated ? ` · ${s.rows_updated} updated` : ""}`}</Tone>
              ))}</div></div>
          ))}
        </Card>
      )}
      <WatchFolder />
      <div>
        <Card title="Import history" subtitle="'Already imported' rows prove repeated imports do not double count." pad={false}>
          <div className="max-h-[420px] overflow-auto"><table className="w-full">
            <thead><tr><th className="th">When</th><th className="th">File</th><th className="th">Contains</th><th className="th text-right">New rows</th><th className="th text-right">Already imported</th><th className="th">By</th></tr></thead>
            <tbody>{(imports || []).map((b) => (
              <tr key={b.id}><td className="td num text-xs">{b.imported_at.replace("T", " ").slice(0, 16)}</td><td className="td text-sm"><FileSpreadsheet size={13} className="mr-1 inline text-muted" />{b.file_name}
                  {(imports || []).some((o) => o.file_name === b.file_name && o.file_sha256 !== b.file_sha256) &&
                    <span className="ml-1 font-mono text-[10px] text-muted" title="Another file with the same name but different contents was also imported - this is its fingerprint">#{b.file_sha256?.slice(0, 7)}</span>}</td>
                <td className="td"><div className="flex flex-wrap items-center gap-1.5"><TypeTag t={b.source_type} />
                  {b.sheet && b.sheet !== b.file_name.replace(/\.[^.]+$/, "") && <span className="rounded bg-surface px-1.5 py-0.5 text-[10px] font-medium text-ink2 ring-1 ring-line">{b.sheet}</span>}</div></td><td className="td num text-right">{b.rows_new}</td>
                <td className="td num text-right text-ink2">{b.rows_already_seen}</td><td className="td text-xs">{b.imported_by}</td></tr>
            ))}</tbody></table></div>
        </Card>
      </div>
    </div>
  );
}


// Watch a folder - e.g. the OneDrive folder the OneDrive app syncs to this computer. Each run imports new files from it.
function WatchFolder() {
  const { toast, refresh, user } = useApp();
  const { data, reload } = useFetch<any>("/api/watch");
  const [folder, setFolder] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  if (!data) return null;
  const value = folder ?? data.folder;
  const save = async (f: string) => {
    try { await api.post("/api/watch", { folder: f }); setFolder(null); reload(); toast(f ? "Watching this folder - new files are picked up on every run" : "Stopped watching the folder"); }
    catch (e: any) { toast(e.message, "err"); }
  };
  const pull = async () => {
    setBusy(true);
    try { const r = await api.post<any>("/api/runs", { actor: user?.name, import_inbox: true }); reload(); refresh();
      toast(`${r.imported?.length || 0} new file(s) imported and reconciled`); }
    catch (e: any) { toast(e.message, "err"); } finally { setBusy(false); }
  };
  const waiting = data.files.filter((f: any) => !f.imported).length;
  return (
    <Card title={<span className="flex items-center gap-2"><Cloud size={16} className="text-brand" /> OneDrive folder</span>}
      subtitle="Point this at the OneDrive folder where the exports are saved (the OneDrive app keeps it in sync on this computer). Every run - and the button below - imports new files from it. Files are only read, never moved."
      actions={<a className="btn-outline" href="https://onedrive.live.com/" target="_blank" rel="noreferrer"><ExternalLink size={14} /> Open OneDrive</a>}>
      <div className="flex flex-wrap items-center gap-2">
        <input className="input min-w-[360px] flex-1 font-mono text-xs" placeholder="e.g. /Users/you/Library/CloudStorage/OneDrive-WaterAid/Finance/Exports"
          value={value} onChange={(e) => setFolder(e.target.value)} />
        <button className="btn-primary" onClick={() => save(value)} disabled={!value.trim() || value === data.folder}>Watch this folder</button>
        {data.folder && <button className="btn-ghost text-xs" onClick={() => save("")}>Stop watching</button>}
      </div>
      {data.onedrive.length > 0 && !data.folder && (
        <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-ink2">OneDrive found on this computer:
          {data.onedrive.map((o: string) => <button key={o} className="rounded-full bg-surface px-2.5 py-1 font-mono ring-1 ring-line hover:ring-brand" onClick={() => setFolder(o)}>{o}</button>)}
        </div>
      )}
      {data.onedrive.length === 0 && !data.folder && (
        <p className="mt-2 text-xs text-muted">No OneDrive app found on this computer. Install OneDrive (or use any shared folder), choose the exports folder, then paste its path here.</p>
      )}
      {data.folder && (
        <div className="mt-3">
          {!data.exists ? <p className="text-sm text-[#a32626]">This folder is not reachable right now - is OneDrive running?</p> : (
            <>
              <div className="mb-2 flex items-center gap-3 text-sm">
                <span>{data.files.length} file(s) in the folder · <b>{waiting}</b> not imported yet</span>
                <button className="btn-outline py-1 text-xs" onClick={pull} disabled={busy || !waiting}>{busy ? <Loader2 size={13} className="animate-spin" /> : <Download size={13} />} Import new files now</button>
              </div>
              <ul className="max-h-40 space-y-1 overflow-auto text-sm">{data.files.map((f: any) => (
                <li key={f.name} className="flex items-center gap-2"><FileSpreadsheet size={14} className="text-muted" />{f.name}
                  <span className={`ml-auto text-xs ${f.imported ? "text-good" : "text-[#c98500]"}`}>{f.imported ? "imported" : "new"}</span></li>))}</ul>
            </>
          )}
        </div>
      )}
    </Card>
  );
}


// What a sheet was recognised as - a coloured tag instead of a raw type name.
const TYPE_TAG: Record<string, [string, string]> = {
  donation: ["Gifts", "#2a78d6"], processor: ["Stripe / processor", "#eb6834"], bank: ["Bank", "#1baf7a"], gl: ["Ledger", "#6250d6"],
  payout: ["Payouts", "#c98500"], payout_item: ["Payout items", "#c98500"], fx_evidence: ["FX rates", "#0d9488"], fx: ["FX rates", "#0d9488"],
  answer_key: ["Answer key", "#8a8985"],
};
function TypeTag({ t }: { t: string }) {
  const [label, color] = TYPE_TAG[t] || [t, "#8a8985"];
  return <span className="rounded-full px-2 py-0.5 text-[11px] font-medium" style={{ background: color + "1a", color }}>{label}</span>;
}
