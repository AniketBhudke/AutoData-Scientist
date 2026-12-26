import { useState } from "react";
import { Check, Siren, X } from "lucide-react";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useDatasets } from "../context/DatasetContext";
import { useToast } from "../context/ToastContext";
import useAsync from "../lib/useAsync";
import { AutoChart } from "../components/charts";
import { Alert, Badge, Button, Card, Empty, Field, Input, Loading, PageHeader, SeverityBadge, Stat } from "../components/ui";

const METHODS = [["isolation_forest", "Isolation Forest"], ["robust_zscore", "Robust z-score"], ["lof", "Local Outlier Factor"], ["ocsvm", "One-Class SVM"], ["dbscan", "DBSCAN"]];

export default function Anomalies() {
  const { active } = useDatasets(); const { canWrite } = useAuth(); const toast = useToast();
  const res = useAsync(() => api.get("/api/anomalies", { dataset_id: active.id }), [active.id]);
  const [methods, setMethods] = useState(["isolation_forest", "robust_zscore", "lof"]); const [cont, setCont] = useState(1); const [busy, setBusy] = useState(false);
  const [sev, setSev] = useState("all");
  const run = async () => { setBusy(true); try { const r = await api.post("/api/anomalies/detect", { dataset_id: active.id, methods, contamination: cont / 100 }); toast.success(`${r.found} records flagged of ${r.records_scanned.toLocaleString("en-IN")}.`); res.reload(); } catch (e) { toast.error(e.message); } finally { setBusy(false); } };
  const review = async (id, status) => { try { await api.patch(`/api/anomalies/${id}`, { status }); res.reload(); } catch (e) { toast.error(e.message); } };
  const d = res.data; const items = (d?.items || []).filter((i) => sev === "all" || i.severity === sev);
  const nums = items[0] ? Object.keys(items[0].row_data).filter((k) => typeof items[0].row_data[k] === "number") : [];
  return (
    <div className="stack" style={{ gap: 18 }}>
      <PageHeader title="Anomaly Center" subtitle="Records that are statistically unusual are flagged for human review — not declared fraud. Your feedback teaches future runs." />
      {canWrite && <Card><div className="row wrap" style={{ alignItems: "flex-end" }}>
        <Field label="Detection methods (ensemble)"><div className="chips">{METHODS.map(([k, l]) => { const on = methods.includes(k); return <button key={k} className="chip" aria-pressed={on} onClick={() => setMethods(on ? methods.filter((m) => m !== k) : [...methods, k])} style={on ? { background: "var(--brand)", color: "#fff" } : {}}>{l}</button>; })}</div></Field>
        <div style={{ width: 170 }}><Field label="Expected anomalies (%)"><Input type="number" min={0.1} max={10} step={0.1} value={cont} onChange={(e) => setCont(+e.target.value)} /></Field></div>
        <Button variant="primary" icon={Siren} loading={busy} disabled={!methods.length} onClick={run}>Detect anomalies</Button></div></Card>}
      {res.loading ? <Loading /> : !d?.items?.length ? <Card><Empty icon={Siren} title="No anomaly run yet" text="Run detection to scan every record for unusual patterns." /></Card> : <>
        <div className="grid g5"><Stat label="Critical" value={d.summary.critical} tone={d.summary.critical ? "down" : ""} /><Stat label="High" value={d.summary.high} /><Stat label="Medium" value={d.summary.medium} /><Stat label="Low" value={d.summary.low} />
          <Stat label="Analyst precision" value={d.analyst_precision != null ? `${Math.round(d.analyst_precision * 100)}%` : "n/a"} hint={`${d.reviewed} reviewed`} /></div>
        {nums.length >= 2 && <AutoChart spec={{ id: "an", type: "scatter", title: "Flagged records", subtitle: `${nums[0]} vs ${nums[1]}`, x: nums[0], y: nums[1], data: items.map((i) => ({ x: i.row_data[nums[0]], y: i.row_data[nums[1]] })) }} />}
        <div className="chips">{["all", "critical", "high", "medium", "low"].map((s) => <button key={s} className="chip" onClick={() => setSev(s)} style={sev === s ? { background: "var(--brand)", color: "#fff" } : {}}>{s}</button>)}</div>
        <div className="stack">{items.slice(0, 40).map((it) => (
          <Card key={it.id}><div className="row between wrap"><div className="row"><SeverityBadge s={it.severity} /><b>Row {it.record_id}</b><span className="muted small">score {it.anomaly_score.toFixed(3)}</span><Badge tone={it.status === "confirmed" ? "critical" : it.status === "false_positive" ? "archived" : ""}>{it.status.replace("_", " ")}</Badge></div>
            {canWrite && <div className="row"><Button size="sm" icon={Check} onClick={() => review(it.id, "confirmed")}>Confirm</Button><Button size="sm" icon={X} onClick={() => review(it.id, "false_positive")}>False positive</Button></div>}</div>
            <ul style={{ margin: "8px 0 0", paddingLeft: 18 }}>{it.explanation.reasons.map((r, i) => <li key={i}>{r.text}</li>)}</ul>
            <details><summary className="small muted" style={{ cursor: "pointer", marginTop: 6 }}>Full record</summary><pre className="code">{JSON.stringify(it.row_data, null, 1)}</pre></details></Card>))}</div></>}
    </div>
  );
}
