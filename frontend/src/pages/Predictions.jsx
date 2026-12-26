import { useRef, useState } from "react";
import { Wand2 } from "lucide-react";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useDatasets } from "../context/DatasetContext";
import { useToast } from "../context/ToastContext";
import useAsync from "../lib/useAsync";
import { ChartCard, ContributionChart, ForecastChart, ImportanceChart, AutoChart } from "../components/charts";
import { Alert, Badge, Button, Card, DataTable, Empty, Field, Input, Loading, PageHeader, Select, Tabs } from "../components/ui";
import { compact, num, timeAgo, title } from "../lib/format";

function parseCSV(text) {
  const rows = []; let row = [], cur = "", q = false;
  for (let i = 0; i < text.length; i++) { const c = text[i];
    if (q) { if (c === '"' && text[i + 1] === '"') { cur += '"'; i++; } else if (c === '"') q = false; else cur += c; }
    else if (c === '"') q = true; else if (c === ",") { row.push(cur); cur = ""; } else if (c === "\n" || c === "\r") { if (c === "\r" && text[i + 1] === "\n") i++; row.push(cur); rows.push(row); row = []; cur = ""; } else cur += c; }
  if (cur || row.length) { row.push(cur); rows.push(row); }
  const [h, ...b] = rows.filter((r) => r.length > 1 || r[0]);
  return b.map((r) => Object.fromEntries(h.map((k, i) => [k.trim(), r[i] === "" ? null : r[i]])));
}

function SingleForm({ model, schema }) {
  const toast = useToast();
  const [rec, setRec] = useState(() => Object.fromEntries(Object.entries(schema.defaults).map(([k, d]) => [k, d.default])));
  const [res, setRes] = useState(null); const [busy, setBusy] = useState(false);
  const go = async () => { setBusy(true); try { setRes(await api.post("/api/ml/predict", { model_id: model.id, records: [rec], explain: schema.task !== "clustering" })); } catch (e) { toast.error(e.message); } finally { setBusy(false); } };
  const p = res?.predictions?.[0];
  return (
    <div className="grid g2" style={{ alignItems: "start" }}>
      <Card><h3 style={{ marginBottom: 12 }}>Input record</h3><div className="grid g2">
        {Object.entries(schema.defaults).map(([k, d]) => <Field key={k} label={title(k)} hint={d.type === "numeric" ? `training range ${compact(d.min)} … ${compact(d.max)}` : undefined}>
          {d.type === "categorical" ? <Select value={rec[k]} onChange={(v) => setRec({ ...rec, [k]: v })} options={d.options} /> : d.type === "datetime" ? <Input type="date" value={String(rec[k]).slice(0, 10)} onChange={(e) => setRec({ ...rec, [k]: e.target.value })} /> : <Input type="number" step="any" value={rec[k]} onChange={(e) => setRec({ ...rec, [k]: e.target.value === "" ? null : Number(e.target.value) })} />}</Field>)}</div>
        <div style={{ marginTop: 14 }}><Button variant="primary" icon={Wand2} loading={busy} onClick={go}>Predict &amp; explain</Button></div></Card>
      <div className="stack">{!res ? <Card><Empty icon={Wand2} title="Your prediction appears here" text="Adjust the inputs and press Predict. You'll see the result, its confidence and why." /></Card> : <>
        <Card><p className="muted small">{schema.task === "regression" ? `Predicted ${schema.target}` : schema.task === "clustering" ? "Segment" : "Prediction"}</p>
          <div className="row" style={{ alignItems: "baseline" }}><span style={{ fontSize: "2.1rem", fontWeight: 750, color: "var(--ink)" }}>{schema.task === "regression" ? compact(p.prediction) : String(p.prediction)}</span>{p.confidence != null && <Badge tone="brand">{(p.confidence * 100).toFixed(1)}% confidence</Badge>}{p.segment && <Badge>{p.segment}</Badge>}</div>
          {p.probabilities && <div className="stack-sm" style={{ marginTop: 10 }}>{Object.entries(p.probabilities).map(([k, v]) => <div key={k}><div className="row between small"><span>{k}</span><b>{(v * 100).toFixed(1)}%</b></div><div className="progress"><div style={{ width: `${v * 100}%` }} /></div></div>)}</div>}</Card>
        {res.explanation && <ChartCard title="Why this prediction?" subtitle={`method: ${res.explanation.method} · red raises the prediction, teal lowers it`}><ContributionChart items={res.explanation.contributions} />
          <ul className="small" style={{ paddingLeft: 18 }}>{res.explanation.summary.map((s, i) => <li key={i}>{s}</li>)}</ul><p className="muted small">{res.explanation.note}</p></ChartCard>}</>}</div>
    </div>
  );
}

function Batch({ model }) {
  const toast = useToast(); const ref = useRef(null); const [rows, setRows] = useState(null);
  const run = async (f) => { try { const recs = parseCSV(await f.text()).slice(0, 5000); const r = await api.post("/api/ml/predict", { model_id: model.id, records: recs });
    setRows(recs.map((x, i) => ({ ...x, prediction: r.predictions[i].prediction, ...(r.predictions[i].confidence != null ? { confidence: +r.predictions[i].confidence.toFixed(4) } : {}) }))); } catch (e) { toast.error(e.message); } };
  const dl = () => { const cols = Object.keys(rows[0]); const csv = [cols.join(","), ...rows.map((r) => cols.map((c) => JSON.stringify(r[c] ?? "")).join(","))].join("\n"); const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" })); a.download = "predictions.csv"; a.click(); };
  return <div className="stack"><Alert tone="info">Upload a CSV containing the model's input columns (up to 5,000 rows).</Alert><input ref={ref} type="file" accept=".csv" hidden onChange={(e) => e.target.files[0] && run(e.target.files[0])} />
    <div><Button onClick={() => ref.current.click()}>Choose CSV and score</Button> {rows && <Button onClick={dl}>Download results</Button>}</div>{rows && <DataTable rows={rows.slice(0, 200)} />}</div>;
}

export default function Predictions() {
  const { active } = useDatasets(); const { canWrite } = useAuth(); const [sel, setSel] = useState(null); const [horizon, setHorizon] = useState(6); const [fc, setFc] = useState(null);
  const [feat, setFeat] = useState(""); const toast = useToast();
  const models = useAsync(() => api.get("/api/ml/models", { dataset_id: active.id }), [active.id]);
  const mid = sel ?? models.data?.[0]?.id;
  const model = models.data?.find((m) => m.id === Number(mid));
  const schema = useAsync(() => (mid ? api.get(`/api/ml/models/${mid}/schema`) : null), [mid]);
  const explain = useAsync(() => (model && ["classification", "regression"].includes(model.task_type) ? api.get(`/api/ml/${mid}/explain`, { method: "permutation", feature: feat || undefined }) : null), [mid, feat]);
  const exp = useAsync(() => (model?.task_type === "forecasting" ? api.get(`/api/ml/experiments/${model.experiment_id}`) : null), [mid]);
  const predHist = useAsync(() => (mid ? api.get("/api/ml/predictions", { model_id: mid, limit: 50 }) : []), [mid, fc]);
  if (models.loading) return <Loading />;
  if (!models.data?.length) return <div className="stack"><PageHeader title="Predictions" /><Card><Empty icon={Wand2} title="No trained models yet" text="Train a model in ML Studio first." /></Card></div>;
  const forecast = async () => { try { setFc((await api.post("/api/ml/predict", { model_id: model.id, horizon: +horizon })).forecast); predHist.reload(); } catch (e) { toast.error(e.message); } };
  const pdp = explain.data?.partial_dependence;
  return (
    <div className="stack" style={{ gap: 18 }}>
      <PageHeader title="Predictions" subtitle="Score single records, batches or forecast the future — with an explanation for every prediction and logged prediction history." />
      {!canWrite && <Alert tone="info">Read-only Viewer mode: you can review model explanations and past prediction history. Analyst access is required to run new predictions.</Alert>}
      <Card><div className="row wrap"><div style={{ minWidth: 340 }}><Field label="Model"><Select value={mid} onChange={(v) => { setSel(Number(v)); setFc(null); setFeat(""); }} options={models.data.map((m) => ({ value: m.id, label: `#${m.id} · ${m.name} · v${m.version} · ${m.stage}` }))} /></Field></div>{model && <Badge tone={model.stage}>{model.stage}</Badge>}</div>
        {model?.stage !== "production" && <Alert tone="warn"><span>This model is <b>{model?.stage}</b> — not yet approved for production use.</span></Alert>}</Card>
      {schema.loading || !schema.data ? <Loading /> : schema.data.task === "forecasting" ? (
        <Card>{canWrite && <div className="row wrap" style={{ marginBottom: 12 }}><div style={{ width: 160 }}><Field label="Periods ahead"><Input type="number" min={1} max={36} value={horizon} onChange={(e) => setHorizon(e.target.value)} /></Field></div><Button variant="primary" onClick={forecast} style={{ marginTop: 20 }}>Generate forecast</Button></div>}
          {fc && exp.data && <><ForecastChart history={exp.data.metrics.history} forecast={fc} label={title(schema.data.target)} /><DataTable rows={fc.map((r) => ({ period: r.date, forecast: Math.round(r.forecast), lower: Math.round(r.lower), upper: Math.round(r.upper) }))} /></>}
          {predHist.data?.length > 0 && <div style={{ marginTop: 14 }}><h4 style={{ marginBottom: 8 }}>Recent Forecast Runs</h4><DataTable rows={predHist.data.map((h) => ({ id: `#${h.id}`, when: timeAgo(h.created_at), output: h.output }))} /></div>}</Card>
      ) : <Tabs tabs={[
        ...(canWrite ? [
          { id: "s", label: "What-If / Single Record", content: <SingleForm key={mid} model={model} schema={schema.data} /> },
          { id: "b", label: "Batch (CSV)", content: <Batch model={model} /> },
        ] : []),
        { id: "h", label: `Prediction History (${predHist.data?.length || 0})`, content: predHist.loading ? <Loading /> : <DataTable rows={(predHist.data || []).map((h) => ({ id: `#${h.id}`, when: timeAgo(h.created_at), input: h.input?.[0] || h.input, output: h.output?.[0] || h.output }))} empty="No predictions logged for this model yet." /> },
      ]} />}
      {explain.data && <Card><h3 style={{ marginBottom: 4 }}>Global explanation</h3><p className="muted small" style={{ marginBottom: 10 }}>{explain.data.importance_method}</p>
        <div className="grid g2"><ImportanceChart items={explain.data.importance || []} />
          <div><Field label="Partial dependence for"><Select value={feat} onChange={setFeat} placeholder="Choose a feature…" options={schema.data?.features || []} /></Field>
            {pdp && <div style={{ marginTop: 10 }}><AutoChart spec={{ id: "pdp", type: pdp.kind === "numeric" ? "line" : "bar", title: `Effect of ${title(pdp.feature)}`, subtitle: `average ${pdp.output} while varying one feature`, x: "x", series: ["y"], data: pdp.grid.map((g, i) => ({ x: typeof g === "number" ? +g.toPrecision(4) : g, y: pdp.average_prediction[i] })) }} /></div>}</div></div></Card>}
    </div>
  );
}
