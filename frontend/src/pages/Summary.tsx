import { useRef } from "react";
import { Download, Printer } from "lucide-react";
import { getWs } from "../api";
import { useApp } from "../store";
import { PageHeader } from "../components/ui";

export default function Summary() {
  const ws = getWs();
  const { version } = useApp();
  const frame = useRef<HTMLIFrameElement>(null);
  return (
    <div>
      <PageHeader title="Audit report"
        subtitle="One page to share: every bank dollar explained, what changed and what is still open."
        actions={<>
          <a className="btn-primary" href={`/api/report.html?ws=${ws}&download=1`}><Download size={15} /> Download report</a>
          <button className="btn-outline" onClick={() => frame.current?.contentWindow?.print()}><Printer size={15} /> Print / save as PDF</button>
        </>} />
      <iframe key={version} ref={frame} title="Audit report" src={`/api/report.html?ws=${ws}`} className="h-[calc(100vh-190px)] w-full rounded-xl border border-line bg-card shadow-card" />
    </div>
  );
}
