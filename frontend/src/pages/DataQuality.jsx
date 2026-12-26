import { useState } from "react";
import { Sparkles } from "lucide-react";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useDatasets } from "../context/DatasetContext";
import { useToast } from "../context/ToastContext";
import useAsync from "../lib/useAsync";
import { ChartCard, AutoChart } from "../components/charts";
import { Alert, Button, Card, DataTable, Field, Loading, PageHeader, Select, SeverityBadge, Stat } from "../components/ui";
import { int } from "../lib/format";

export default function DataQuality() {
  const { active, refresh } = useDatasets(); const { canWrite } = useAuth(); const toast = useToast();
  const { data, loading, error, reload } = useAsync(() => api.get(`/api/datasets/${active.id}/profile`), [active.id]);
  const sugg = useAsync(() => api.get(`/api/datasets/${active.id}/cleaning-suggestions`), [active.id]);
  const [o, setO] = useState({ drop_duplicates: true, missing_numeric: "median", missing_categorical: "mode", outliers: "none", thr: 60 });
  const [busy, setBusy] = useState(false); const [result, setResult] = useState(null);
  if (loading) return <Loading />; if (error) return <Alert tone="danger">{error.message}</Alert>;
  const q = data.quality;
  const run = async () => {
    setBusy(true);
    try { const r = await api.post(`/api/datasets/${active.id}/preprocess`, { drop_duplicates: o.drop_duplicates, missing_numeric: o.missing_numeric, missing_categorical: o.missing_categorical, outliers: o.outliers, drop_high_missing_threshold: o.thr / 100 });
      setResult(r); toast.success(`Version ${r.version} created.`); await refresh(); reload(); sugg.reload(); } catch (e) { toast.error(e.message); } finally { setBusy(false); }
  };
  const missing = { id: "m", type: "hbar", title: "Missing values by column", subtitle: "% of rows", x: "category", series: ["value"], format: "percent_raw", tone: "warn", data: q.columns_with_missing.map((c) => ({ category: c.column, value: c.missing_pct })).sort((a, b) => b.value - a.value).slice(0, 12) };
  return (
    <div className="stack" style={{ gap: 18 }}>
      <PageHeader title="Data Quality" subtitle={`Validation of version ${data.version}: completeness, uniqueness and validity checks.`} />
      <div className="grid g5">
        <Stat label="Quality score" value={`${q.quality_score}/100`} tone={q.quality_score >= 90 ? "up" : q.quality_score < 75 ? "down" : ""} /><Stat label="Missing cells" value={`${q.missing_pct}%`} hint={`${int(q.missing_cells)} cells`} />
        <Stat label="Duplicate rows" value={int(q.duplicate_rows)} hint={`${q.duplicate_pct}%`} /><Stat label="Invalid rows" value={int(q.invalid_rows)} /><Stat label="Records" value={int(q.rows)} hint={`${q.columns} columns`} />
      </div>
      {sugg.data?.suggestions?.length > 0 && (
        <Card>
          <h3 style={{ marginBottom: 10 }}>Automated cleaning suggestions</h3>
          <div className="stack-sm">
            {sugg.data.suggestions.map((s, idx) => (
              <div className="row between mini-stat wrap" key={idx}>
                <div className="row" style={{ gap: 10 }}>
                  <SeverityBadge s={s.severity} />
                  <div><b className="small">{s.title}</b><div className="muted small">{s.reason}</div></div>
                </div>
                {canWrite && (
                  <Button size="sm" onClick={() => setO((prev) => ({
                    ...prev,
                    ...(s.recommended_option.drop_duplicates !== undefined ? { drop_duplicates: s.recommended_option.drop_duplicates } : {}),
                    ...(s.recommended_option.missing_numeric ? { missing_numeric: s.recommended_option.missing_numeric } : {}),
                    ...(s.recommended_option.missing_categorical ? { missing_categorical: s.recommended_option.missing_categorical } : {}),
                    ...(s.recommended_option.outliers ? { outliers: s.recommended_option.outliers } : {}),
                  }))}>Apply option</Button>
                )}
              </div>
            ))}
          </div>
        </Card>
      )}
      <div className="grid g2">
        {missing.data.length ? <AutoChart spec={missing} /> : <ChartCard title="Missing values"><Alert tone="success">No missing values detected.</Alert></ChartCard>}
        <Card><h3 style={{ marginBottom: 10 }}>Validation findings</h3>
          {q.issues.length === 0 ? <Alert tone="success">No invalid or suspicious values found.</Alert> : <div className="stack-sm">{q.issues.map((i, k) => <Alert key={k} tone="warn"><b>{i.column}</b> · {i.type.replace(/_/g, " ")} · {int(i.count)}{i.note && <div className="small">{i.note}</div>}</Alert>)}</div>}</Card>
      </div>
      <Card pad={false}><div className="card-head"><h3>Detected schema</h3></div><div className="card-body"><DataTable rows={data.schema.map(({ examples, ...r }) => r)} columns={["name", "semantic_type", "dtype", "missing", "missing_pct", "unique", "unique_pct"]} /></div></Card>
      {canWrite && (
        <Card><h3>Automated preprocessing</h3><p className="muted small" style={{ margin: "4px 0 14px" }}>Creates a <b>new dataset version</b>; the original stays untouched and every step is logged so the result is reproducible.</p>
          <div className="grid g4">
            <Field label="Duplicates"><Select value={o.drop_duplicates ? "yes" : "no"} onChange={(v) => setO({ ...o, drop_duplicates: v === "yes" })} options={[{ value: "yes", label: "Remove duplicate rows" }, { value: "no", label: "Keep" }]} /></Field>
            <Field label="Missing numeric"><Select value={o.missing_numeric} onChange={(v) => setO({ ...o, missing_numeric: v })} options={["median", "mean", "zero", "drop", "none"]} /></Field>
            <Field label="Missing categorical"><Select value={o.missing_categorical} onChange={(v) => setO({ ...o, missing_categorical: v })} options={["mode", "unknown", "drop", "none"]} /></Field>
            <Field label="Outliers"><Select value={o.outliers} onChange={(v) => setO({ ...o, outliers: v })} options={["none", "clip_iqr", "winsorize", "remove_iqr"]} /></Field>
          </div>
          <div className="row" style={{ marginTop: 14 }}><Button variant="primary" icon={Sparkles} loading={busy} onClick={run}>Run preprocessing</Button></div>
          {result && <Alert tone="success">Version {result.version}: {int(result.rows_before)} → {int(result.rows_after)} rows.<pre className="code" style={{ marginTop: 8 }}>{JSON.stringify(result.steps, null, 1)}</pre></Alert>}
        </Card>)}
    </div>
  );
}
