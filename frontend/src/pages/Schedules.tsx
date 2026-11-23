import { useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { CalendarClock, Clock, Copy, FileSpreadsheet, Hand, Inbox, Loader2, Pencil, Play, Plus, Trash2, Upload, UploadCloud } from "lucide-react";
import { api } from "../api";
import { useApp, useFetch } from "../store";
import Chart, { axisCommon } from "../components/Chart";
import { Card, Empty, PageHeader, Spinner, Tone } from "../components/ui";
import { fmtTrigger } from "../theme";

const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const blank = { name: "", kind: "daily", at_time: "06:00", every_hours: 24, days: DAYS.join(","), enabled: true, import_inbox: true };

export default function Schedules({ embedded = false }: { embedded?: boolean }) {
  const { user, toast, refresh } = useApp();
  const { data, reload } = useFetch<any>("/api/schedules");
  const { data: runs, reload: reloadRuns } = useFetch<any[]>("/api/runs");
  const [edit, setEdit] = useState<any>(null);
  const [busy, setBusy] = useState("");
  const drop = useRef<HTMLInputElement>(null);
  const nav = useNavigate();
  if (!data) return <Spinner />;
  const runNow = async (key: string, fn: () => Promise<any>) => {
    setBusy(key);
    try {
      const r = await fn();
      toast(`Run #${r.run_id} done${r.imported?.length ? ` · ${r.imported.length} file(s) imported` : ""} · ${r.digest.new_exceptions} new, ${r.digest.resolved} resolved`);
      reload(); reloadRuns(); refresh();
    } catch (e: any) { toast(e.message, "err"); } finally { setBusy(""); }
  };
  const save = async () => {
    try {
      const body = { ...edit, by: user?.name };
      if (edit.id) await api.put(`/api/schedules/${edit.id}`, body);
      else await api.post("/api/schedules", body);
      toast("Schedule saved");
      setEdit(null); reload();
    } catch (e: any) { toast(e.message, "err"); }
  };
  const toggle = async (s: any) => {
    try { await api.put(`/api/schedules/${s.id}`, { ...s, enabled: !s.enabled, import_inbox: !!s.import_inbox, by: user?.name }); reload(); } catch (e: any) { toast(e.message, "err"); }
  };
  const del = async (s: any) => {
    if (!confirm(`Delete schedule "${s.name}"?`)) return;
    try { await api.del(`/api/schedules/${s.id}?by=${encodeURIComponent(user?.name || "")}`); reload(); } catch (e: any) { toast(e.message, "err"); }
  };
  const toInbox = async (files: FileList | null) => {
    if (!files?.length) return;
    const fd = new FormData();
    Array.from(files).forEach((f) => fd.append("files", f));
    try {
      const r: any = await api.upload("/api/inbox", fd);
      const ren = r.saved.filter((x: any) => x.renamed_from), skip = r.saved.filter((x: any) => x.skipped);
      toast(`${r.saved.length - skip.length} file(s) waiting for the next run` +
        (ren.length ? `. Same name as a waiting file, so kept as: ${ren.map((x: any) => x.name).join(", ")}` : "") +
        (skip.length ? `. ${skip.length} identical copy skipped` : ""));
      reload(); refresh();
    } catch (e: any) { toast(e.message, "err"); }
  };
  const hist = [...(runs || [])].reverse();
  return (
    <div className="space-y-5">
      {!embedded && <PageHeader title="Schedules & runs"
        subtitle="By default the assistant picks up new files from the inbox and reconciles every morning at 06:00. Add your own schedules, or run it any time." />}
      <Card title="Automatic schedules" subtitle={`When it runs by itself (${data.timezone}). Each run picks up new files, reconciles, and records what changed. Use Run now at the top any time.`}
        actions={<button className="btn-primary" onClick={() => setEdit({ ...blank, name: "My schedule" })}><Plus size={14} /> Add schedule</button>}>
        <div className="grid grid-cols-1 gap-3 lg:grid-cols-2 2xl:grid-cols-3">
          {data.schedules.map((s: any) => (
            <div key={s.id} className={`rounded-xl border p-4 ${s.enabled ? "border-brand/30 bg-brand/[.03]" : "border-line opacity-70"}`}>
              <div className="flex items-start gap-3">
                <div className={`grid h-10 w-10 place-items-center rounded-xl ${s.enabled ? "bg-brand text-white" : "bg-black/10 text-ink2"}`}><CalendarClock size={18} /></div>
                <div className="flex-1">
                  <div className="font-semibold">{s.name}</div>
                  <div className="text-xs text-ink2">{s.describe}{s.import_inbox ? " · imports the inbox" : ""}</div>
                </div>
                <label className="flex cursor-pointer items-center gap-1.5 text-xs">
                  <input type="checkbox" checked={!!s.enabled} onChange={() => toggle(s)} /> {s.enabled ? "On" : "Off"}
                </label>
              </div>
              <div className="mt-3 grid grid-cols-2 gap-2 text-xs">
                <div className="rounded-md bg-card p-2 ring-1 ring-line"><div className="text-muted">Next run</div><b>{s.enabled ? new Date(s.next_run_at).toLocaleString("en-CA", { weekday: "short", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }) : "paused"}</b></div>
                <div className="rounded-md bg-card p-2 ring-1 ring-line"><div className="text-muted">Last run</div><b>{s.last_run_at ? new Date(s.last_run_at).toLocaleString("en-CA", { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }) : "not yet"}</b>
                  {s.last_status && <div className="text-muted">{s.last_status}</div>}</div>
              </div>
              <div className="mt-3 flex gap-2">
                <button className="btn-outline" disabled={!!busy} onClick={() => runNow(`s${s.id}`, () => api.post(`/api/schedules/${s.id}/run?by=${encodeURIComponent(user?.name || "")}`))}>
                  {busy === `s${s.id}` ? <Loader2 size={13} className="animate-spin" /> : <Play size={13} />} Run now</button>
                <button className="btn-ghost" onClick={() => setEdit({ ...s, enabled: !!s.enabled, import_inbox: !!s.import_inbox })}><Pencil size={13} /> Edit</button>
                <button className="btn-ghost ml-auto text-[#a32626]" onClick={() => del(s)}><Trash2 size={13} /></button>
              </div>
            </div>
          ))}
        </div>
      </Card>


      {edit && (
        <div className="fixed inset-0 z-40 grid place-items-center bg-black/30" onClick={() => setEdit(null)}>
          <div className="card w-[480px] p-5" onClick={(e) => e.stopPropagation()}>
            <h3 className="font-semibold">{edit.id ? "Edit schedule" : "New schedule"}</h3>
            <div className="mt-4 space-y-3 text-sm">
              <label className="block"><span className="label">Name</span><input className="input mt-1 w-full" value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} /></label>
              <div className="grid grid-cols-2 gap-2">
                {[["daily", "At a time of day"], ["interval", "Every few hours"]].map(([k, l]) => (
                  <button key={k} onClick={() => setEdit({ ...edit, kind: k })} className={`rounded-lg border px-3 py-2 ${edit.kind === k ? "border-brand bg-brand/5 font-semibold" : "border-line"}`}>{l}</button>
                ))}
              </div>
              {edit.kind === "daily" ? (
                <>
                  <label className="block"><span className="label">Time</span><input type="time" className="input mt-1" value={edit.at_time} onChange={(e) => setEdit({ ...edit, at_time: e.target.value })} /></label>
                  <div><span className="label">On</span>
                    <div className="mt-1 flex flex-wrap gap-1">{DAYS.map((d) => {
                      const on = edit.days.split(",").includes(d);
                      return <button key={d} onClick={() => { const set = new Set(edit.days.split(",").filter(Boolean)); on ? set.delete(d) : set.add(d); setEdit({ ...edit, days: DAYS.filter((x) => set.has(x)).join(",") }); }}
                        className={`rounded-full px-3 py-1 text-xs ${on ? "bg-brand text-white" : "bg-surface ring-1 ring-line"}`}>{d}</button>;
                    })}</div>
                    <div className="mt-1 flex gap-2 text-[11px]"><button className="text-brand" onClick={() => setEdit({ ...edit, days: DAYS.slice(0, 5).join(",") })}>Weekdays</button><button className="text-brand" onClick={() => setEdit({ ...edit, days: DAYS.join(",") })}>Every day</button></div>
                  </div>
                </>
              ) : (
                <label className="block"><span className="label">Every (hours)</span><input type="number" min={0.25} step={0.25} className="input mt-1 w-32" value={edit.every_hours} onChange={(e) => setEdit({ ...edit, every_hours: +e.target.value })} /></label>
              )}
              <label className="flex items-center gap-2"><input type="checkbox" checked={edit.import_inbox} onChange={(e) => setEdit({ ...edit, import_inbox: e.target.checked })} /> Import files waiting in the inbox first</label>
              <label className="flex items-center gap-2"><input type="checkbox" checked={edit.enabled} onChange={(e) => setEdit({ ...edit, enabled: e.target.checked })} /> Turned on</label>
              <p className="text-[11px] text-muted">Tip: during month-end close, add "Every 4 hours" so late bank lines are picked up quickly.</p>
            </div>
            <div className="mt-5 flex justify-end gap-2"><button className="btn-outline" onClick={() => setEdit(null)}>Cancel</button><button className="btn-primary" onClick={save} disabled={!edit.name.trim()}>Save</button></div>
          </div>
        </div>
      )}
    </div>
  );
}
