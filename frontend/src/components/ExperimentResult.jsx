import { Card, DataTable, Alert, Stat } from "./ui";
import { ConfusionMatrix, ForecastChart, ImportanceChart, ChartCard, AutoChart } from "./charts";
import { num, compact, title } from "../lib/format";

const COLS = { classification: ["rank", "model", "baseline", "selection_score", "cv_f1", "cv_precision", "cv_recall", "cv_roc_auc", "fit_seconds"],
  regression: ["rank", "model", "baseline", "selection_score", "cv_rmse", "cv_mae", "cv_r2", "fit_seconds"], forecasting: ["rank", "model", "baseline", "rmse", "mae", "mape", "fit_seconds"], clustering: ["model", "n_clusters", "silhouette", "davies_bouldin", "selected"] };

export default function ExperimentResult({ exp }) {
  const t = exp.task_type, m = exp.metrics || {};
  const lb = (exp.leaderboard || []).map((r) => Object.fromEntries(Object.entries(r).map(([k, v]) => [k, typeof v === "number" && !Number.isInteger(v) ? +v.toFixed(4) : v])));
  return (
    <div className="stack" style={{ gap: 16 }}>
      <div className="row between wrap"><h2>Result · {exp.model_type}</h2><span className="muted small">{exp.task_type}{exp.target ? ` · target: ${exp.target}` : ""} · trained in {exp.duration_seconds}s</span></div>
      {t === "classification" && <>
        <div className="grid g5"><Stat label="F1 (positive class)" value={num(m.f1)} /><Stat label="Precision" value={num(m.precision)} /><Stat label="Recall" value={num(m.recall)} /><Stat label="ROC-AUC" value={num(m.roc_auc)} /><Stat label="Accuracy" value={num(m.accuracy)} hint="not used for selection" /></div>
        <div className="grid g2"><ChartCard title="Confusion matrix" subtitle="holdout set"><ConfusionMatrix matrix={m.confusion_matrix} classes={m.classes} /></ChartCard>
          <ChartCard title="What drives the prediction" subtitle="permutation importance on held-out data"><ImportanceChart items={exp.importance || []} /></ChartCard></div></>}
      {t === "regression" && <>
        <div className="grid g5"><Stat label="RMSE" value={compact(m.rmse)} /><Stat label="MAE" value={compact(m.mae)} /><Stat label="R²" value={num(m.r2)} /><Stat label="MAPE" value={m.mape != null ? `${m.mape.toFixed(1)}%` : "–"} /><Stat label="vs mean baseline" value={`${(m.improvement_over_baseline_pct || 0).toFixed(0)}% better`} /></div>
        <div className="grid g2"><AutoChart spec={{ id: "avp", type: "scatter", title: "Actual vs predicted", subtitle: "holdout sample", x: "actual", y: "predicted", data: (m.residual_sample || []).map((r) => ({ x: r.actual, y: r.predicted })) }} />
          <ChartCard title="What drives the prediction" subtitle="permutation importance"><ImportanceChart items={exp.importance || []} /></ChartCard></div></>}
      {t === "forecasting" && <>
        <div className="grid g5"><Stat label="RMSE" value={compact(m.rmse)} /><Stat label="MAE" value={compact(m.mae)} /><Stat label="MAPE" value={m.mape != null ? `${m.mape.toFixed(1)}%` : "–"} /><Stat label="Frequency" value={m.freq} /><Stat label="Backtest periods" value={m.test_periods} /></div>
        <ChartCard title="Chronological backtest and forecast" subtitle="the model never sees the backtest periods while training"><ForecastChart history={m.history} backtest={m.backtest} forecast={m.forecast} label={title(exp.target)} /></ChartCard></>}
      {t === "clustering" && <>
        <div className="grid g3"><Stat label="Clusters" value={m.n_clusters} /><Stat label="Silhouette" value={num(m.silhouette)} hint=">0.5 strong · 0.25–0.5 reasonable" /><Stat label="Davies-Bouldin" value={num(m.davies_bouldin)} hint="lower is better" /></div>
        <DataTable rows={(m.profiles || []).map((p) => ({ cluster: p.cluster, size: p.size, share_pct: p.pct, profile: p.label }))} />
        <ChartCard title="Cluster profiles" subtitle="z-score of each feature vs the overall mean"><div className="table-wrap"><table><thead><tr><th>feature</th>{m.profiles.map((p) => <th key={p.cluster}>cluster {p.cluster}</th>)}</tr></thead><tbody>
          {Object.keys(m.profiles[0]?.z_scores || {}).map((f) => <tr key={f}><td>{f}</td>{m.profiles.map((p) => { const z = p.z_scores[f]; return <td key={p.cluster} style={{ background: z >= 0 ? `rgba(15,139,141,${Math.min(0.75, Math.abs(z) / 3)})` : `rgba(239,106,76,${Math.min(0.75, Math.abs(z) / 3)})` }}>{z.toFixed(2)}</td>; })}</tr>)}</tbody></table></div></ChartCard></>}
      <Card pad={false}><div className="card-head"><div><h3>Model leaderboard</h3><p className="muted small">Cross-validated. Baselines are shown for reference. {(t === "classification" || t === "regression") && "Selection is stability-aware (never accuracy alone)."}</p></div></div><div className="card-body"><DataTable rows={lb} columns={COLS[t].filter((c) => lb.some((r) => c in r))} /></div></Card>
      {(exp.notes || []).map((n, i) => <Alert key={i} tone="info">{n}</Alert>)}
    </div>
  );
}
