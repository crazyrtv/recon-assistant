import { useState } from "react";
import { BookOpen, X } from "lucide-react";
import { useApp } from "../store";
import { BAND } from "../theme";
import { BandChip, StatusChip } from "./ui";

// Every outcome and confidence level in one place, in plain words.
const GROUPS: [string, string][] = [["matched", "Matched - nothing to fix"], ["reconciling", "Waiting - nothing to fix yet"], ["exception", "Needs a person"]];

export default function GlossaryButton({ compact = false }: { compact?: boolean }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button className={compact ? "text-xs text-brand hover:underline" : "btn-outline"} onClick={() => setOpen(true)}>
        <BookOpen size={compact ? 12 : 15} className={compact ? "mr-1 inline" : ""} /> What do these mean?
      </button>
      {open && <Glossary onClose={() => setOpen(false)} />}
    </>
  );
}

function Glossary({ onClose }: { onClose: () => void }) {
  const { statuses } = useApp();
  const all = Object.entries(statuses) as [string, any][];
  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-black/40 p-4" onClick={onClose}>
      <div className="card max-h-[88vh] w-[880px] max-w-full overflow-auto p-6" onClick={(e) => e.stopPropagation()}>
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-lg font-semibold">What the outcomes mean</h2>
          <button className="btn-ghost px-1" onClick={onClose} aria-label="Close"><X size={18} /></button>
        </div>
        <h3 className="label mb-2">Confidence - how sure the assistant is</h3>
        <div className="mb-5 grid grid-cols-1 gap-2 sm:grid-cols-3">
          {(["certain", "likely", "unsure"] as const).map((k) => (
            <div key={k} className="flex flex-col gap-2 rounded-lg bg-surface p-3">
              <BandChip band={k} />
              <div className="text-xs text-ink2">{BAND[k].text}</div>
            </div>
          ))}
        </div>
        {GROUPS.map(([cat, title]) => (
          <div key={cat} className="mb-4">
            <h3 className="label mb-2">{title}</h3>
            <table className="w-full"><tbody>
              {all.filter(([, v]) => v.category === cat).map(([code, v]) => (
                <tr key={code} className="align-top">
                  <td className="td w-56"><StatusChip code={code} /></td>
                  <td className="td text-sm">{v.meaning}<div className="mt-0.5 text-xs text-ink2"><b>Do:</b> {v.action}</div></td>
                </tr>
              ))}
            </tbody></table>
          </div>
        ))}
      </div>
    </div>
  );
}
