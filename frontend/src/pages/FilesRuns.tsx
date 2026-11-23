import { useEffect } from "react";
import { useLocation } from "react-router-dom";
import { PageHeader } from "../components/ui";
import DataPage from "./Data";
import Schedules from "./Schedules";

// One place for getting data in: upload files, the inbox, schedules and the run history.
export default function FilesRuns() {
  const loc = useLocation();
  useEffect(() => { if (loc.hash === "#schedules") document.getElementById("schedules")?.scrollIntoView(); }, [loc.hash]);
  return (
    <div className="space-y-8">
      <PageHeader title="Files & runs"
        subtitle="Drop the day's exports here, or let it read them from your OneDrive folder. They are reconciled straight away, and every morning at 06:00. Re-sending a file never counts anything twice." />
      <DataPage embedded />
      <section id="schedules" className="scroll-mt-20 space-y-3">
        <h2 className="text-lg font-semibold">Schedules & runs</h2>
        <Schedules embedded />
      </section>
    </div>
  );
}
