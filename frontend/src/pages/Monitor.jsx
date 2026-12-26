import { useState } from "react";
import { Activity, Send, ShieldAlert } from "lucide-react";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useDatasets } from "../context/DatasetContext";
import { useToast } from "../context/ToastContext";
import useAsync from "../lib/useAsync";
import { AutoChart } from "../components/charts";
import { Alert, Badge, Button, Card, DataTable, Empty, Field, Loading, PageHeader, Select, Stat } from "../components/ui";
import { num, signed, timeAgo } from "../lib/format";

export default function Monitor() {
  const { active } = useDatasets(); const { canWrite } = useAuth(); const toast = useToast();
  const models = useAsync(() => api.get("/api/ml/models", { dataset_id: active.id }), [active.id]);
  const [sel, setSel] = useState(null); const [src, setSrc] = useState("dataset"); const [res, setRes] = useState(null); const [busy, setBusy] = useState(false);
  const mid = sel ?? models.data?.[0]?.id;
  const hist = useAsync(() => (mid ? api.get("/api/monitoring/drift", { model_id: mid }) : []), [mid, res]);

  if (models.loading) return <Loading />;
  if (!models.data?.length) return <div className="stack"><PageHeader title="Model Monitor" /><Card><Empty icon={Activity} title="No registered models" text="Train a model in ML Studio to monitor it here." /></Card></div>;

  const requestApproval = async (modelId) => {
    try {
      await api.post(`/api/ml/models/${modelId}/request-approval`, { notes: "Submitted from Model Monitor." });
      toast.success("Deployment request sent for administrator review.");
      models.reload();
    } catch (e) { toast.error(e.message); }
  };

  const check = async () => {
    setBusy(true);
    try { setRes(await api.post("/api/monitoring/check", { model_id: Number(mid), source: src })); }
    catch (e) { toast.error(e.message); } finally { setBusy(false); }
  };

  return (
    <div className="stack" style={{ gap: 18 }}>
      <PageHeader title="Model Monitor" subtitle="Model versions, drift detection, performance checks and deployment approval requests. Production promotion is approved centrally by Administrators." />
      <Card pad={false}>
        <div className="card-head"><h3>Model registry</h3></div>
        <div className="card-body">
          <div className="table-wrap"><table>
            <thead><tr><th>#</th><th>Name</th><th>Version</th><th>Stage</th><th>Governance</th><th>Task</th><th>Created</th><th /></tr></thead>
            <tbody>{models.data.map((m) => (
              <tr key={m.id}>
                <td>{m.id}</td>
                <td>{m.name}</td>
                <td>v{m.version}</td>
                <td><Badge tone={m.stage}>{m.stage}</Badge></td>
                <td>
                  {m.deployment_request_status
                    ? <Badge tone={m.deployment_request_status === "approved" ? "ok" : m.deployment_request_status === "rejected" ? "rejected" : "staging"}>{m.deployment_request_status}</Badge>
                    : <span className="muted small">–</span>}
                </td>
                <td>{m.task_type}</td>
                <td>{timeAgo(m.created_at)}</td>
                <td style={{ textAlign: "right" }}>
                  {canWrite && m.stage === "staging" && m.deployment_request_status !== "pending" && (
                    <Button size="sm" icon={Send} onClick={() => requestApproval(m.id)}>Request approval</Button>
                  )}
                </td>
              </tr>
            ))}</tbody>
          </table></div>
        </div>
      </Card>

      {canWrite && (
        <Card>
          <h3>Drift &amp; performance check</h3>
          <p className="muted small" style={{ margin: "4px 0 12px" }}>Compares the model&apos;s training data with a newer dataset version or logged prediction inputs.</p>
          <div className="row wrap" style={{ alignItems: "flex-end" }}>
            <div style={{ width: 340 }}><Field label="Model"><Select value={mid} onChange={(v) => { setSel(Number(v)); setRes(null); }} options={models.data.filter((m) => m.task_type !== "forecasting").map((m) => ({ value: m.id, label: `#${m.id} ${m.name}` }))} /></Field></div>
            <div style={{ width: 200 }}><Field label="Current data"><Select value={src} onChange={setSrc} options={[{ value: "dataset", label: "Latest dataset version" }, { value: "predictions", label: "Logged predictions" }]} /></Field></div>
            <Button variant="primary" icon={ShieldAlert} loading={busy} onClick={check}>Run check</Button>
          </div>
        </Card>
      )}

      {res && (
        <div className="stack">
          {res.alert ? (
            <Alert tone="danger" icon={ShieldAlert}>
              <b>Attention needed</b>
              <ul style={{ margin: "4px 0 0", paddingLeft: 18 }}>{res.alerts.map((a, i) => <li key={i}>{a}</li>)}</ul>
              <b className="small">Recommended next steps</b>
              <ol style={{ margin: "2px 0 0", paddingLeft: 18 }}>{res.recommendations.map((a, i) => <li key={i}>{a}</li>)}</ol>
            </Alert>
          ) : <Alert tone="success">No significant drift or performance degradation detected.</Alert>}
          <div className="grid g4">
            {res.performance && <>
              <Stat label={`${res.performance.metric.toUpperCase()} on current data`} value={num(res.performance.current)} hint={`training baseline ${num(res.performance.baseline)}`} />
              <Stat label="Change vs baseline" value={signed(res.performance.relative_change * 100)} tone={res.performance.degraded ? "down" : "up"} />
            </>}
            {res.drift && <>
              <Stat label="Drifted features" value={`${res.drift.drifted_features}/${res.drift.n_features}`} />
              <Stat label="Rows checked" value={res.rows_checked.toLocaleString("en-IN")} />
            </>}
          </div>
          {res.drift && <AutoChart spec={{ id: "psi", type: "hbar", title: "Population Stability Index by feature", subtitle: res.drift.interpretation, x: "category", series: ["value"], data: res.drift.features.slice(0, 14).map((f) => ({ category: f.feature, value: f.psi })) }} />}
        </div>
      )}

      {hist.data?.length > 0 && (
        <Card pad={false}>
          <div className="card-head"><h3>Check history</h3></div>
          <div className="card-body"><DataTable rows={hist.data.map((h) => ({ when: timeAgo(h.created_at), alert: h.alert ? "ALERT" : "ok", details: (h.result.alerts || []).join(" · ") || "no issues" }))} /></div>
        </Card>
      )}
    </div>
  );
}
