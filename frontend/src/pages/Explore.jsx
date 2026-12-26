import { useState } from "react";
import { api } from "../api/client";
import { useDatasets } from "../context/DatasetContext";
import useAsync from "../lib/useAsync";
import { AutoChart, Heatmap, ChartCard } from "../components/charts";
import { Alert, Card, DataTable, Field, Loading, PageHeader, Select, Tabs } from "../components/ui";
import { num, title } from "../lib/format";

export default function Explore() {
  const { active } = useDatasets();
  const { data: e, loading, error } = useAsync(() => api.get(`/api/datasets/${active.id}/eda`), [active.id]);
  const [col, setCol] = useState("");
  if (loading) return <Loading />; if (error) return <Alert tone="danger">{error.message}</Alert>;
  const cols = e.numeric.filter((n) => n.hist).map((n) => n.column);
  const sel = e.numeric.find((n) => n.column === (col || cols[0]));
  const hist = sel && { id: "h", type: "histogram", title: `Distribution of ${title(sel.column)}`, subtitle: `mean ${num(sel.mean, 2)} · median ${num(sel.median, 2)} · skew ${num(sel.skew, 2)}`, x: "label", series: ["count"],
    data: sel.hist.counts.map((c, i) => ({ label: ((sel.hist.edges[i] + sel.hist.edges[i + 1]) / 2).toPrecision(4), count: c })), insight: `${sel.outliers_iqr} IQR outliers (${sel.outlier_pct}%)${sel.normality_p != null ? ` · Shapiro-Wilk p = ${sel.normality_p.toExponential(2)}` : ""}` };
  return (
    <div className="stack" style={{ gap: 18 }}>
      <PageHeader title="Exploratory Analysis" subtitle="Automatic statistics, distributions, correlations and relationships." />
      <Card><h3 style={{ marginBottom: 8 }}>Automatically generated insights</h3>{e.insights.map((t, i) => <div key={i} className="insight"><span className="badge brand">{i + 1}</span><span>{t}</span></div>)}</Card>
      <Tabs tabs={[
        { id: "s", label: "Statistics", content: <DataTable rows={e.numeric.map(({ hist, outlier_bounds, ...r }) => r)} columns={["column", "count", "mean", "median", "mode", "std", "min", "q1", "q3", "max", "skew", "outlier_pct"]} /> },
        { id: "d", label: "Distributions", content: <div className="stack"><div style={{ maxWidth: 320 }}><Field label="Numeric column"><Select value={col || cols[0]} onChange={setCol} options={cols} /></Field></div>{hist && <AutoChart spec={hist} />}</div> },
        { id: "c", label: "Correlations", content: e.correlations.matrix.length ? <div className="stack"><ChartCard title="Correlation matrix" subtitle="Pearson - linear association only, not causation"><Heatmap labels={e.correlations.columns.slice(0, 14)} data={e.correlations.matrix.slice(0, 14).map((r) => r.slice(0, 14))} /></ChartCard><DataTable rows={e.correlations.top_pairs} /></div> : <Alert tone="info">At least two numeric columns are required.</Alert> },
        { id: "k", label: "Categories", content: <div className="grid g2">{e.categorical.slice(0, 12).map((c) => <AutoChart key={c.column} spec={{ id: `c${c.column}`, type: "bar", title: title(c.column), subtitle: `${c.unique} distinct values`, x: "category", series: ["value"], data: c.top.map((t) => ({ category: t.value, value: t.count })) }} />)}</div> },
        { id: "t", label: "Trends & groups", content: <div className="stack">{e.time_series?.length > 0 && <AutoChart spec={{ id: "ts", type: "area", title: `${title(e.overview.main_measure)} over time`, x: "period", series: ["value"], data: e.time_series }} />}
          {e.relationships?.length > 0 && <Card pad={false}><div className="card-head"><div><h3>Grouping strength</h3><p className="muted small">Share of variance in “{e.overview.main_measure}” explained by each category (η²)</p></div></div><div className="card-body"><DataTable rows={e.relationships.map((r) => ({ ...r, eta_squared: +r.eta_squared.toFixed(4) }))} /></div></Card>}</div> },
      ]} />
    </div>
  );
}
