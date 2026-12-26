import { useState } from "react";
import { Archive, CheckCircle2, ShieldAlert, XCircle } from "lucide-react";
import { api } from "../api/client";
import { useToast } from "../context/ToastContext";
import useAsync from "../lib/useAsync";
import { Alert, Badge, Button, Card, DataTable, Empty, Input, Loading, PageHeader, Tabs } from "../components/ui";
import { timeAgo } from "../lib/format";

function keyMetric(metrics = {}) {
  for (const k of ["f1", "roc_auc", "accuracy", "r2", "rmse", "silhouette", "mape"]) {
    if (metrics[k] != null && typeof metrics[k] === "number") return `${k.toUpperCase()}: ${metrics[k].toFixed(3)}`;
  }
  return "–";
}

export default function AdminModelGovernance() {
  const toast = useToast();
  const models = useAsync(() => api.get("/api/admin/models"), []);
  const requests = useAsync(() => api.get("/api/admin/deployment-requests"), []);
  const drift = useAsync(() => api.get("/api/admin/drift-alerts"), []);
  const history = useAsync(() => api.get("/api/admin/approval-history"), []);
  const [comment, setComment] = useState("");
  const [busyId, setBusyId] = useState(null);

  const reloadAll = () => { models.reload(); requests.reload(); drift.reload(); history.reload(); };

  const decide = async (reqId, decision) => {
    setBusyId(reqId);
    try {
      await api.post(`/api/admin/deployment-requests/${reqId}/${decision}`, { comment: comment.trim() || null });
      setComment("");
      reloadAll();
      toast.success(decision === "approve" ? "Model approved & promoted to production." : "Deployment request rejected.");
    } catch (e) {
      toast.error(e.message);
    } finally {
      setBusyId(null);
    }
  };

  const promoteDirect = async (modelId) => {
    if (!window.confirm("Promote this model to production? Any previous production model for the same dataset/task will be archived.")) return;
    try {
      await api.post(`/api/ml/models/${modelId}/promote`);
      reloadAll();
      toast.success("Model promoted to production.");
    } catch (e) {
      toast.error(e.message);
    }
  };

  const archiveModel = async (modelId) => {
    if (!window.confirm("Archive this model? It will remain in the audit record.")) return;
    try {
      await api.post(`/api/admin/models/${modelId}/archive`);
      reloadAll();
      toast.success("Model archived.");
    } catch (e) {
      toast.error(e.message);
    }
  };

  const modelRows = models.data || [];
  const reqRows = requests.data || [];
  const pendingCount = reqRows.filter((r) => r.status === "pending").length;
  const prodCount = modelRows.filter((m) => m.stage === "production").length;

  return (
    <div className="stack" style={{ gap: 18 }}>
      <PageHeader
        title="Model Governance"
        subtitle="Centralized model inventory, production deployment approvals, drift alerts and compliance history. Model training remains in the Analyst workspace."
      />

      <div className="grid g4">
        <div className="card stat"><div className="label">Registered Models</div><div className="value">{modelRows.length}</div></div>
        <div className="card stat up"><div className="label">Production Models</div><div className="value">{prodCount}</div></div>
        <div className={`card stat ${pendingCount ? "down" : ""}`}><div className="label">Pending Approvals</div><div className="value">{pendingCount}</div></div>
        <div className={`card stat ${(drift.data || []).length ? "down" : ""}`}><div className="label">Drift Alerts</div><div className="value">{(drift.data || []).length}</div></div>
      </div>

      <Card>
        <Tabs tabs={[
          {
            id: "requests",
            label: `Deployment Requests (${pendingCount})`,
            content: requests.loading ? <Loading /> : reqRows.length === 0 ? (
              <Empty icon={CheckCircle2} title="No deployment requests" text="When analysts submit a model for production approval, it appears here for review." />
            ) : (
              <div className="stack">
                <div style={{ maxWidth: 460 }}>
                  <Input value={comment} onChange={(e) => setComment(e.target.value)} placeholder="Optional review comment for approve / reject decision…" />
                </div>
                <div className="table-wrap"><table>
                  <thead><tr><th>Model</th><th>Dataset</th><th>Requested By</th><th>Metric</th><th>Notes</th><th>Status</th><th>When</th><th /></tr></thead>
                  <tbody>{reqRows.map((r) => (
                    <tr key={r.id}>
                      <td><b>{r.model_name}</b> <span className="muted small">v{r.model_version}</span></td>
                      <td>{r.dataset_name}</td>
                      <td>{r.requested_by_name}</td>
                      <td className="mono">{keyMetric(r.metrics)}</td>
                      <td className="small muted">{r.notes || "–"}</td>
                      <td><Badge tone={r.status === "approved" ? "ok" : r.status === "rejected" ? "rejected" : "staging"}>{r.status}</Badge></td>
                      <td className="small muted">{timeAgo(r.created_at)}</td>
                      <td style={{ textAlign: "right" }}>
                        {r.status === "pending" ? (
                          <div className="row" style={{ gap: 6, justifyContent: "flex-end" }}>
                            <Button size="sm" variant="primary" icon={CheckCircle2} loading={busyId === r.id} onClick={() => decide(r.id, "approve")}>Approve</Button>
                            <Button size="sm" variant="danger" icon={XCircle} loading={busyId === r.id} onClick={() => decide(r.id, "reject")}>Reject</Button>
                          </div>
                        ) : <span className="small muted">{r.review_comment || r.reviewed_by_email || "Reviewed"}</span>}
                      </td>
                    </tr>
                  ))}</tbody>
                </table></div>
              </div>
            ),
          },
          {
            id: "inventory",
            label: `Model Inventory (${modelRows.length})`,
            content: models.loading ? <Loading /> : modelRows.length === 0 ? (
              <Empty icon={Archive} title="No registered models" text="No models have been trained on the platform yet." />
            ) : (
              <div className="table-wrap"><table>
                <thead><tr><th>#</th><th>Name</th><th>Ver</th><th>Task</th><th>Workspace</th><th>Owner</th><th>Metric</th><th>Stage</th><th>Drift</th><th /></tr></thead>
                <tbody>{modelRows.map((m) => (
                  <tr key={m.id}>
                    <td>{m.id}</td>
                    <td><b>{m.name}</b><div className="small muted">{m.dataset_name}</div></td>
                    <td>v{m.version}</td>
                    <td>{m.task_type}</td>
                    <td>{m.workspace_name}</td>
                    <td>{m.owner_name}</td>
                    <td className="mono">{keyMetric(m.metrics)}</td>
                    <td><Badge tone={m.stage}>{m.stage}</Badge></td>
                    <td>{m.drift_alert ? <Badge tone="critical">Alert</Badge> : <Badge tone="ok">Clear</Badge>}</td>
                    <td style={{ textAlign: "right" }}>
                      <div className="row" style={{ gap: 6, justifyContent: "flex-end" }}>
                        {m.stage !== "production" && m.stage !== "archived" && <Button size="sm" onClick={() => promoteDirect(m.id)}>Approve</Button>}
                        {m.stage !== "archived" && <Button size="sm" variant="danger" onClick={() => archiveModel(m.id)}>Archive</Button>}
                      </div>
                    </td>
                  </tr>
                ))}</tbody>
              </table></div>
            ),
          },
          {
            id: "drift",
            label: `Drift Alerts (${(drift.data || []).length})`,
            content: drift.loading ? <Loading /> : !(drift.data || []).length ? (
              <Alert tone="success">No active model drift alerts across the platform.</Alert>
            ) : (
              <div className="stack-sm">
                {drift.data.map((d) => (
                  <Alert key={d.id} tone="warn" icon={ShieldAlert}>
                    <b>{d.model_name}</b> ({d.dataset_name}) · {d.drifted_features} drifted feature(s) · {timeAgo(d.created_at)}
                    {d.alerts?.length > 0 && <div className="small" style={{ marginTop: 4 }}>{d.alerts.join(" · ")}</div>}
                  </Alert>
                ))}
              </div>
            ),
          },
          {
            id: "history",
            label: "Approval History",
            content: history.loading ? <Loading /> : (
              <DataTable rows={(history.data || []).map((h) => ({
                when: timeAgo(h.created_at), user_id: h.user_id ?? "system",
                action: h.action, resource: h.resource || "–", detail: h.detail ? JSON.stringify(h.detail) : "–",
              }))} empty="No governance actions recorded yet." />
            ),
          },
        ]} />
      </Card>
    </div>
  );
}
