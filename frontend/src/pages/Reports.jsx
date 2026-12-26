import { useState } from "react";
import { Download, FileText } from "lucide-react";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useDatasets } from "../context/DatasetContext";
import { useToast } from "../context/ToastContext";
import useAsync from "../lib/useAsync";
import { Badge, Button, Card, Empty, Field, Loading, PageHeader, Select } from "../components/ui";
import { timeAgo } from "../lib/format";

export default function Reports() {
  const { active } = useDatasets(); const { canWrite } = useAuth(); const toast = useToast();
  const list = useAsync(() => active ? api.get("/api/reports", { dataset_id: active.id }) : [], [active?.id]);
  const [fmt, setFmt] = useState("pdf"); const [section, setSection] = useState("stats"); const [busy, setBusy] = useState(false);
  if (!active) return <div className="stack"><PageHeader title="Reports" subtitle="Upload or select a dataset first to generate executive reports." /><Card><Empty icon={FileText} title="No dataset selected" text="Select or upload a dataset from the Datasets page." /></Card></div>;
  const gen = async () => { setBusy(true); try { await api.post("/api/reports/generate", { dataset_id: active.id, format: fmt, csv_section: section }); toast.success("Report ready."); list.reload(); } catch (e) { toast.error(e.message); } finally { setBusy(false); } };
  const dl = async (r) => { try { const b = await api.download(`/api/reports/${r.id}/download`); const a = document.createElement("a"); a.href = URL.createObjectURL(b); a.download = r.filename; a.click(); } catch (e) { toast.error(e.message); } };
  return (
    <div className="stack" style={{ gap: 18 }}>
      <PageHeader title="Reports" subtitle="Executive summary, data quality, EDA, statistics, model performance, predictions, anomalies and recommendations in one document." />
      {canWrite && <Card><div className="row wrap" style={{ alignItems: "flex-end" }}><div style={{ width: 200 }}><Field label="Format"><Select value={fmt} onChange={setFmt} options={[{ value: "pdf", label: "PDF report" }, { value: "xlsx", label: "Excel workbook" }, { value: "csv", label: "CSV export" }]} /></Field></div>
        {fmt === "csv" && <div style={{ width: 200 }}><Field label="CSV section"><Select value={section} onChange={setSection} options={["stats", "schema", "anomalies", "recommendations", "data"]} /></Field></div>}
        <Button variant="primary" icon={FileText} loading={busy} onClick={gen}>Generate report</Button></div></Card>}
      <Card pad={false}><div className="card-head"><h3>Generated reports</h3></div><div className="card-body">{list.loading ? <Loading /> : !list.data?.length ? <Empty icon={FileText} title="No reports yet" text="Generate your first report above." /> :
        <div className="table-wrap"><table><thead><tr><th>File</th><th>Format</th><th>Created</th><th /></tr></thead><tbody>{list.data.map((r) => <tr key={r.id}><td>{r.filename}</td><td><Badge>{r.format}</Badge></td><td>{timeAgo(r.created_at)}</td><td style={{ textAlign: "right" }}><Button size="sm" icon={Download} onClick={() => dl(r)}>Download</Button></td></tr>)}</tbody></table></div>}</div></Card>
    </div>
  );
}
