import { Link } from "react-router-dom";
import {
  Database, FileText, FlaskConical, Lightbulb, MessageSquareText, Sparkles, UploadCloud, Wand2,
} from "lucide-react";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";
import useAsync from "../lib/useAsync";
import { Alert, Badge, Card, DataTable, Loading, PageHeader, SeverityBadge, Stat } from "../components/ui";
import { compact, int, timeAgo } from "../lib/format";

function keyMetric(metrics = {}) {
  for (const k of ["f1", "roc_auc", "accuracy", "r2", "rmse", "silhouette"]) {
    if (metrics[k] != null && typeof metrics[k] === "number") return `${k.toUpperCase()}: ${metrics[k].toFixed(3)}`;
  }
  return "–";
}

export default function PersonalDashboard() {
  const { user, canWrite } = useAuth();
  const { data, loading, error } = useAsync(() => api.get("/api/dashboard"), []);

  if (loading) return <Loading label="Loading your analytics workspace…" />;
  if (error) return <Alert tone="danger">Could not load your dashboard: {error.message}</Alert>;

  if (!data.datasets.length) {
    return (
      <div className="stack" style={{ gap: 20 }}>
        <div className="hero">
          <p className="small" style={{ letterSpacing: ".1em", textTransform: "uppercase", color: "#5eead4" }}>Welcome, {user.name}</p>
          <h1 style={{ margin: "6px 0" }}>Your AI Analytics Workspace is ready</h1>
          <p style={{ maxWidth: "60ch" }}>
            {canWrite
              ? "Upload a CSV, Excel, or JSON dataset to unlock automated dashboards, data quality scoring, AutoML, predictions, anomaly detection, and natural-language AI analysis."
              : "No datasets have been shared with your workspace yet. Ask an administrator or analyst to share a workspace with you."}
          </p>
          {canWrite && (
            <div className="row wrap" style={{ marginTop: 18 }}>
              <Link className="btn btn-primary" to="/datasets"><UploadCloud size={16} /> Upload your first dataset</Link>
            </div>
          )}
        </div>
        <div className="grid g3">
          <Card>
            <Badge tone="brand">Step 1</Badge>
            <h3 style={{ marginTop: 10 }}>Connect &amp; Profile Data</h3>
            <p className="muted small" style={{ marginTop: 4 }}>IntelliPulse detects column types, missing values, duplicates, and computes a quality score automatically.</p>
          </Card>
          <Card>
            <Badge tone="brand">Step 2</Badge>
            <h3 style={{ marginTop: 10 }}>Explore &amp; Train Models</h3>
            <p className="muted small" style={{ marginTop: 4 }}>Inspect auto-generated charts, run AutoML experiments, and submit best models for production approval.</p>
          </Card>
          <Card>
            <Badge tone="brand">Step 3</Badge>
            <h3 style={{ marginTop: 10 }}>Predict, Ask AI &amp; Report</h3>
            <p className="muted small" style={{ marginTop: 4 }}>Simulate predictions, ask validated read-only SQL questions, and export PDF or Excel executive reports.</p>
          </Card>
        </div>
      </div>
    );
  }

  const s = data.summary || {
    total_datasets: data.datasets.length,
    total_records: data.datasets.reduce((sum, d) => sum + (d.row_count || 0), 0),
    total_experiments: data.experiments.length,
    total_models: data.models.length,
    production_models: data.models.filter((m) => m.stage === "production").length,
    total_predictions: data.predictions.length,
    total_reports: data.reports.length,
    avg_quality_score: null,
  };

  return (
    <div className="stack" style={{ gap: 20 }}>
      <PageHeader
        title={`Welcome back, ${user.name.split(" ")[0]}`}
        subtitle="Your personalized analytics overview across datasets, ML experiments, predictions, AI insights and reports."
      />

      <div className="grid g4">
        <Stat label="My Datasets" value={s.total_datasets} hint={`${compact(s.total_records)} total records`} />
        <Stat label="ML Experiments" value={s.total_experiments} hint={`${s.total_models} trained models`} />
        <Stat label="Predictions" value={s.total_predictions} hint={`${s.production_models} in production`} />
        <Stat label="Avg Data Quality" value={s.avg_quality_score === null ? "–" : `${s.avg_quality_score}/100`} hint={`${s.total_reports} reports generated`} tone={s.avg_quality_score >= 85 ? "up" : s.avg_quality_score != null && s.avg_quality_score < 70 ? "down" : ""} />
      </div>

      <Card>
        <h3 style={{ marginBottom: 12 }}>Quick Actions</h3>
        <div className="row wrap">
          {canWrite && <Link className="btn btn-primary" to="/datasets"><Database size={16} /> Upload Dataset</Link>}
          <Link className="btn" to="/dataset-dashboard"><Sparkles size={16} /> Explore Data</Link>
          <Link className="btn" to="/ml"><FlaskConical size={16} /> Train ML Model</Link>
          <Link className="btn" to="/predictions"><Wand2 size={16} /> Generate Prediction</Link>
          <Link className="btn" to="/assistant"><MessageSquareText size={16} /> Ask AI Assistant</Link>
          <Link className="btn" to="/reports"><FileText size={16} /> Generate Report</Link>
        </div>
      </Card>

      <div className="grid g2">
        <Card pad={false}>
          <div className="card-head">
            <div><h3>My Datasets</h3><p className="muted small">Recently updated accessible datasets.</p></div>
            <Link to="/datasets" className="small">Open</Link>
          </div>
          <div className="card-body">
            <DataTable rows={data.datasets.map((d) => ({
              name: d.name, rows: int(d.row_count), cols: d.col_count, added: timeAgo(d.created_at),
            }))} empty="No datasets available" />
          </div>
        </Card>
        <Card pad={false}>
          <div className="card-head">
            <div><h3>Model Performance Summary</h3><p className="muted small">Latest trained models and stages.</p></div>
            <Link to="/monitor" className="small">Monitor</Link>
          </div>
          <div className="card-body">
            <DataTable rows={data.models.map((m) => ({
              model: m.name, task: m.task_type, stage: m.stage, metric: keyMetric(m.metrics),
            }))} empty="No trained models yet." />
          </div>
        </Card>
      </div>

      <div className="grid g2">
        <Card>
          <div className="row between" style={{ marginBottom: 10 }}>
            <h3><Lightbulb size={16} style={{ verticalAlign: -2, color: "#0f8b8d" }} /> Recent AI Insights</h3>
            <Link to="/recommendations" className="small">View all</Link>
          </div>
          {data.recommendations?.length ? (
            <div className="stack-sm">
              {data.recommendations.map((rec) => (
                <div className="row between mini-stat" key={rec.id}>
                  <div className="row" style={{ gap: 8 }}>
                    <SeverityBadge s={rec.priority} />
                    <span className="small"><b>{rec.title}</b></span>
                  </div>
                  <Badge tone={rec.status}>{rec.status}</Badge>
                </div>
              ))}
            </div>
          ) : <p className="muted small">No AI recommendations generated yet. Visit Recommendations to generate evidence-based insights.</p>}
        </Card>

        <Card>
          <h3 style={{ marginBottom: 10 }}>Data Quality Overview</h3>
          <div className="stack-sm">
            {data.quality.map((row) => (
              <div key={row.dataset_id}>
                <div className="row between small">
                  <b>{row.name}</b>
                  <span>{row.quality_score === null ? "Not profiled" : `${row.quality_score}/100`}</span>
                </div>
                <div className="progress" style={{ marginTop: 4 }}>
                  <div style={{ width: `${row.quality_score ?? 0}%` }} />
                </div>
              </div>
            ))}
          </div>
        </Card>
      </div>

      <div className="grid g2">
        <Card pad={false}>
          <div className="card-head"><h3>Recent Reports</h3><Link to="/reports" className="small">Reports</Link></div>
          <div className="card-body">
            <DataTable rows={data.reports.map((r) => ({
              report: `#${r.id}`, format: r.format.toUpperCase(), created: timeAgo(r.created_at),
            }))} empty="No reports generated yet." />
          </div>
        </Card>
        <Card pad={false}>
          <div className="card-head"><h3>Recent Activity</h3></div>
          <div className="card-body">
            <DataTable rows={data.recent_activity.map((a) => ({
              action: a.action, resource: a.resource || "–", when: timeAgo(a.created_at),
            }))} empty="No recent activity." />
          </div>
        </Card>
      </div>
    </div>
  );
}
