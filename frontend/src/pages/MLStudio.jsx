import { useState } from "react";
import { FlaskConical, GitCompare, Lightbulb, Send } from "lucide-react";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useDatasets } from "../context/DatasetContext";
import { useToast } from "../context/ToastContext";
import useAsync from "../lib/useAsync";
import ExperimentResult from "../components/ExperimentResult";
import { Alert, Badge, Button, Card, DataTable, Field, Input, Loading, PageHeader, Select } from "../components/ui";
import { timeAgo } from "../lib/format";

export default function MLStudio() {
  const { active } = useDatasets(); const { canWrite } = useAuth(); const toast = useToast();
  const meta = useAsync(async () => {
    const [d, s] = await Promise.all([api.get(`/api/datasets/${active.id}`), api.get(`/api/datasets/${active.id}/suggestions`)]);
    return { schema: d.schema, sugg: s };
  }, [active.id]);
  const hist = useAsync(() => api.get("/api/ml/experiments", { dataset_id: active.id }), [active.id]);
  const [f, setF] = useState({ task: "auto", target: "", features: [], date_column: "", horizon: 6, tune: true, max_clusters: 8 });
  const [busy, setBusy] = useState(false);
  const [last, setLast] = useState(null);
  const [reqNote, setReqNote] = useState("");
  const [reqSent, setReqSent] = useState(false);
  const [compareIds, setCompareIds] = useState([]);
  const [comparison, setComparison] = useState(null);

  if (meta.loading) return <Loading />;
  const cols = meta.data.schema.map((c) => c.name);
  const dates = meta.data.schema.filter((c) => c.semantic_type === "datetime").map((c) => c.name);
  const apply = (s) => setF({ ...f, task: s.task, target: s.target || "", date_column: s.date_column || "", features: [] });

  const train = async () => {
    setBusy(true); setLast(null); setReqSent(false);
    try {
      const body = {
        dataset_id: active.id, task: f.task, target: f.target || null,
        features: f.features.length ? f.features : null, date_column: f.date_column || null,
        horizon: +f.horizon, tune: f.tune, max_clusters: +f.max_clusters,
      };
      const r = await api.post("/api/ml/train", body);
      setLast(r);
      hist.reload();
      toast.success(`Model #${r.model.id} registered as ${r.model.stage}.`);
    } catch (e) { toast.error(e.message); } finally { setBusy(false); }
  };

  const requestApproval = async () => {
    try {
      await api.post(`/api/ml/models/${last.model.id}/request-approval`, { notes: reqNote || null });
      setReqSent(true);
      setReqNote("");
      toast.success("Production approval request submitted to Platform Administrators.");
    } catch (e) { toast.error(e.message); }
  };

  const open = async (id) => {
    try {
      const e = await api.get(`/api/ml/experiments/${id}`);
      setLast({ experiment: e, model: null });
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (x) { toast.error(x.message); }
  };

  const toggleCompare = (id) => {
    setCompareIds((prev) => prev.includes(id) ? prev.filter((x) => x !== id) : prev.length < 6 ? [...prev, id] : prev);
  };

  const runCompare = async () => {
    try {
      const res = await api.post("/api/ml/experiments/compare", compareIds);
      setComparison(res);
    } catch (e) { toast.error(e.message); }
  };

  return (
    <div className="stack" style={{ gap: 18 }}>
      <PageHeader title="ML Studio" subtitle="AutoML: candidate models are cross-validated against a baseline; the best model is registered as staging until an administrator approves production deployment." />

      {meta.data.sugg.length > 0 && (
        <Card>
          <h3 style={{ marginBottom: 8 }}><Lightbulb size={16} style={{ verticalAlign: -2, color: "#d97706" }} /> Suggested for this dataset</h3>
          <div className="chips">{meta.data.sugg.slice(0, 8).map((s, i) => <button key={i} className="chip" onClick={() => apply(s)} title={s.reason}>{s.task}{s.target ? ` → ${s.target}` : ""}</button>)}</div>
        </Card>
      )}

      {canWrite ? (
        <Card>
          <div className="grid g3">
            <Field label="Task"><Select value={f.task} onChange={(v) => setF({ ...f, task: v })} options={["auto", "classification", "regression", "forecasting", "clustering"]} /></Field>
            <Field label="Target / measure" hint={f.task === "clustering" ? "Not needed for clustering" : undefined}><Select value={f.target} onChange={(v) => setF({ ...f, target: v })} placeholder="— none —" options={cols} /></Field>
            <Field label="Date column (forecasting)"><Select value={f.date_column} onChange={(v) => setF({ ...f, date_column: v })} placeholder="—" options={dates} /></Field>
            <Field label="Forecast horizon"><Input type="number" min={1} max={120} value={f.horizon} onChange={(e) => setF({ ...f, horizon: e.target.value })} /></Field>
            <Field label="Max clusters"><Input type="number" min={2} max={15} value={f.max_clusters} onChange={(e) => setF({ ...f, max_clusters: e.target.value })} /></Field>
            <Field label="Hyper-parameter tuning"><Select value={f.tune ? "on" : "off"} onChange={(v) => setF({ ...f, tune: v === "on" })} options={["on", "off"]} /></Field>
          </div>
          <details style={{ marginTop: 12 }}>
            <summary className="muted small" style={{ cursor: "pointer" }}>Choose features manually (default: automatic selection that drops IDs, text and leaky columns) {f.features.length ? `· ${f.features.length} selected` : ""}</summary>
            <div className="chips" style={{ marginTop: 8 }}>{cols.filter((c) => c !== f.target).map((c) => { const on = f.features.includes(c); return <button key={c} className="chip" onClick={() => setF({ ...f, features: on ? f.features.filter((x) => x !== c) : [...f.features, c] })} style={on ? { background: "var(--brand)", color: "#fff" } : {}}>{c}</button>; })}</div>
          </details>
          <div className="row" style={{ marginTop: 16 }}>
            <Button variant="primary" icon={FlaskConical} loading={busy} onClick={train}>{busy ? "Training & cross-validating…" : "Train & compare models"}</Button>
          </div>
        </Card>
      ) : <Alert tone="info">Read-only role: you can browse existing experiments and model metrics.</Alert>}

      {last && (
        <Card>
          <ExperimentResult exp={last.experiment} />
          {last.model && (
            <div className="stack-sm" style={{ marginTop: 16, borderTop: "1px solid var(--line)", paddingTop: 14 }}>
              <div className="row between wrap">
                <div className="row" style={{ gap: 8 }}>
                  <Badge tone={last.model.stage}>{last.model.stage}</Badge>
                  <span className="muted small">Model #{last.model.id} · version {last.model.version}. Production promotion requires Administrator approval in Model Governance.</span>
                </div>
                {reqSent && <Badge tone="staging">Approval Requested</Badge>}
              </div>
              {canWrite && last.model.stage !== "production" && !reqSent && (
                <div className="row wrap" style={{ marginTop: 6 }}>
                  <div className="grow"><Input value={reqNote} onChange={(e) => setReqNote(e.target.value)} placeholder="Optional notes for the administrator reviewing this model…" /></div>
                  <Button variant="primary" icon={Send} onClick={requestApproval}>Request production approval</Button>
                </div>
              )}
            </div>
          )}
        </Card>
      )}

      {comparison && (
        <Card pad={false}>
          <div className="card-head">
            <h3>Experiment Comparison</h3>
            <Button size="sm" onClick={() => setComparison(null)}>Close</Button>
          </div>
          <div className="card-body">
            <DataTable rows={comparison.map((e) => ({
              id: `#${e.id}`, task: e.task_type, target: e.target || "–", model: e.model_type,
              duration_s: e.duration_seconds?.toFixed(2),
              f1: e.metrics.f1?.toFixed?.(3) ?? "–",
              roc_auc: e.metrics.roc_auc?.toFixed?.(3) ?? "–",
              r2: e.metrics.r2?.toFixed?.(3) ?? "–",
              rmse: e.metrics.rmse?.toFixed?.(3) ?? "–",
              silhouette: e.metrics.silhouette?.toFixed?.(3) ?? "–",
            }))} />
          </div>
        </Card>
      )}

      <Card pad={false}>
        <div className="card-head">
          <div><h3>Experiment history</h3><p className="muted small">Select 2 or more runs to compare side by side.</p></div>
          {compareIds.length >= 2 && <Button size="sm" variant="primary" icon={GitCompare} onClick={runCompare}>Compare ({compareIds.length})</Button>}
        </div>
        <div className="card-body">
          {hist.loading ? <Loading /> : (
            <div className="table-wrap"><table>
              <thead><tr><th style={{ width: 34 }} /><th>#</th><th>Task</th><th>Target</th><th>Model</th><th>Key metric</th><th>When</th><th /></tr></thead>
              <tbody>{(hist.data || []).map((e) => {
                const k = e.metrics.f1 ?? e.metrics.rmse ?? e.metrics.silhouette;
                const kn = e.metrics.f1 != null ? "F1" : e.metrics.rmse != null ? "RMSE" : "Silhouette";
                return (
                  <tr key={e.id}>
                    <td><input type="checkbox" checked={compareIds.includes(e.id)} onChange={() => toggleCompare(e.id)} aria-label={`Select experiment ${e.id}`} /></td>
                    <td>{e.id}</td><td><Badge>{e.task_type}</Badge></td><td>{e.target || "–"}</td><td>{e.model_type}</td>
                    <td>{kn} {k != null ? Number(k).toFixed(3) : "–"}</td><td>{timeAgo(e.created_at)}</td>
                    <td><Button size="sm" onClick={() => open(e.id)}>Open</Button></td>
                  </tr>
                );
              })}</tbody>
            </table></div>
          )}
        </div>
      </Card>
    </div>
  );
}
