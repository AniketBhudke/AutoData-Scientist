import { ShieldCheck } from "lucide-react";
import { PageHeader } from "../components/ui";
import ChatPanel from "../components/ChatPanel";

export default function Assistant() {
  return (
    <div className="stack" style={{ gap: 14 }}>
      <PageHeader title="AI Assistant" subtitle="Ask questions in plain English. Answers show the SQL, the data and the knowledge they were built from." />
      <div className="card" style={{ height: "calc(100vh - 215px)", minHeight: 480, overflow: "hidden", background: "var(--bg)" }}><ChatPanel /></div>
      <p className="muted small"><ShieldCheck size={13} style={{ verticalAlign: -2 }} /> Queries are validated (single read-only SELECT on your dataset only), executed in a sandbox with a timeout and row limit.</p>
    </div>
  );
}
