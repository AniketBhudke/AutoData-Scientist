import { useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { CloudUpload, Database, FileSpreadsheet, RefreshCw, Trash2 } from "lucide-react";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useDatasets } from "../context/DatasetContext";
import { useToast } from "../context/ToastContext";
import useAsync from "../lib/useAsync";
import { Alert, Badge, Button, Card, CardHeader, DataTable, Field, Input, Loading, PageHeader, Tabs, Textarea } from "../components/ui";
import { int, timeAgo } from "../lib/format";

function UploadZone({ onDone }) {
  const [file, setFile] = useState(null); const [name, setName] = useState(""); const [desc, setDesc] = useState("");
  const [over, setOver] = useState(false); const [stage, setStage] = useState(null);
  const inp = useRef(null); const toast = useToast();
  const pick = (f) => { if (f) { setFile(f); setName(f.name.replace(/\.[^.]+$/, "")); } };
  const go = async () => {
    setStage("Uploading and validating…");
    try { const t = setTimeout(() => setStage("Profiling columns, building charts and the chatbot knowledge base…"), 1200);
      const ds = await api.upload("/api/datasets/upload", file, { name, description: desc }); clearTimeout(t);
      toast.success(`“${ds.name}” is ready — ${int(ds.row_count)} rows × ${ds.col_count} columns.`); onDone(ds);
    } catch (e) { toast.error(e.message); } finally { setStage(null); }
  };
  return (
    <div className="stack">
      <div className={`dropzone ${over ? "over" : ""}`} role="button" tabIndex={0} aria-label="Choose a file to upload" onClick={() => inp.current.click()} onKeyDown={(e) => e.key === "Enter" && inp.current.click()}
        onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={(e) => { e.preventDefault(); setOver(false); pick(e.dataTransfer.files[0]); }}>
        <input ref={inp} type="file" hidden accept=".csv,.tsv,.xlsx,.xls,.json" data-testid="file-input" onChange={(e) => pick(e.target.files[0])} />
        {file ? <><FileSpreadsheet size={34} color="#0f8b8d" /><h3 style={{ marginTop: 8 }}>{file.name}</h3><p className="muted small">{(file.size / 1024).toFixed(0)} KB · click to choose another file</p></>
          : <><CloudUpload size={38} color="#0f8b8d" /><h3 style={{ marginTop: 8 }}>Drop a CSV, Excel or JSON file here</h3><p className="muted small">or click to browse · up to 50 MB · a full dashboard is generated automatically</p></>}
      </div>
      {file && <div className="grid g2"><Field label="Dataset name"><Input value={name} onChange={(e) => setName(e.target.value)} /></Field>
        <Field label="Description (helps the chatbot)"><Textarea rows={1} value={desc} onChange={(e) => setDesc(e.target.value)} placeholder="e.g. Monthly company sales, INR" /></Field></div>}
      {stage && <Alert tone="info"><span className="spinner" /> {stage}</Alert>}
      <div><Button variant="primary" icon={CloudUpload} disabled={!file || !name || !!stage} onClick={go}>Upload &amp; analyse</Button></div>
    </div>
  );
}

function Importers({ onDone }) {
  const toast = useToast();
  const [a, setA] = useState({ url: "", json_path: "", name: "" }); const [d, setD] = useState({ connection_url: "", table: "", query: "", name: "" }); const [busy, setBusy] = useState("");
  const run = async (kind) => {
    setBusy(kind);
    try { const body = kind === "api" ? { url: a.url, json_path: a.json_path || null, name: a.name || null } : { connection_url: d.connection_url, table: d.table || null, query: d.query || null, name: d.name || null };
      const ds = await api.post(`/api/datasets/import/${kind === "api" ? "api" : "database"}`, body); toast.success("Imported."); onDone(ds); } catch (e) { toast.error(e.message); } finally { setBusy(""); }
  };
  return (
    <Tabs tabs={[
      { id: "api", label: "REST API", content: <div className="stack"><Field label="JSON endpoint (https)"><Input value={a.url} onChange={(e) => setA({ ...a, url: e.target.value })} placeholder="https://api.example.com/orders" /></Field>
        <div className="grid g2"><Field label="Path to records (optional)"><Input value={a.json_path} onChange={(e) => setA({ ...a, json_path: e.target.value })} placeholder="data.items" /></Field><Field label="Name"><Input value={a.name} onChange={(e) => setA({ ...a, name: e.target.value })} /></Field></div>
        <Alert tone="info">Private and local network addresses are blocked to prevent server-side request forgery.</Alert><div><Button variant="primary" loading={busy === "api"} disabled={!a.url} onClick={() => run("api")}>Import</Button></div></div> },
      { id: "db", label: "Database", content: <div className="stack"><Field label="Connection URL"><Input type="password" value={d.connection_url} onChange={(e) => setD({ ...d, connection_url: e.target.value })} placeholder="postgresql+psycopg2://user:pass@host:5432/db" /></Field>
        <div className="grid g2"><Field label="Table"><Input value={d.table} onChange={(e) => setD({ ...d, table: e.target.value })} /></Field><Field label="…or read-only SELECT"><Input value={d.query} onChange={(e) => setD({ ...d, query: e.target.value })} /></Field></div>
        <Field label="Name"><Input value={d.name} onChange={(e) => setD({ ...d, name: e.target.value })} /></Field><div><Button variant="primary" loading={busy === "db"} disabled={!d.connection_url} onClick={() => run("db")}>Import</Button></div></div> },
    ]} />
  );
}

function Detail({ ds }) {
  const toast = useToast(); const { canWrite } = useAuth();
  const prev = useAsync(() => api.get(`/api/datasets/${ds.id}/preview`, { rows: 100 }), [ds.id]);
  const schema = useAsync(() => api.get(`/api/datasets/${ds.id}`), [ds.id]);
  const vers = useAsync(() => api.get(`/api/datasets/${ds.id}/versions`), [ds.id]);
  const [doc, setDoc] = useState({ title: "", content: "" }); const nv = useRef(null);
  const [cmp, setCmp] = useState({ v1: "", v2: "", result: null });
  const addDoc = async () => { try { await api.post(`/api/datasets/${ds.id}/documents`, doc); toast.success("Added to the chatbot's knowledge base."); setDoc({ title: "", content: "" }); } catch (e) { toast.error(e.message); } };
  const addVersion = async (f) => { try { await api.upload(`/api/datasets/${ds.id}/versions`, f); toast.success("New version stored."); vers.reload(); } catch (e) { toast.error(e.message); } };
  const compareVersions = async () => {
    const vList = vers.data || [];
    const a = cmp.v1 || vList[1]?.id;
    const b = cmp.v2 || vList[0]?.id;
    if (!a || !b) return;
    try {
      const res = await api.get(`/api/datasets/${ds.id}/versions/compare`, { v1: a, v2: b });
      setCmp((prevCmp) => ({ ...prevCmp, result: res }));
    } catch (e) { toast.error(e.message); }
  };
  return (
    <Tabs tabs={[
      { id: "p", label: "Preview", content: prev.loading ? <Loading /> : prev.data && <><p className="muted small" style={{ marginBottom: 8 }}>Version {prev.data.version} · showing 100 of {int(prev.data.total_rows)} rows</p><DataTable rows={prev.data.rows} columns={prev.data.columns} /></> },
      { id: "s", label: "Schema", content: schema.loading ? <Loading /> : schema.data && <DataTable rows={schema.data.schema.map(({ examples, ...r }) => ({ ...r, examples: examples?.slice(0, 3).join(", ") }))} columns={["name", "semantic_type", "dtype", "missing_pct", "unique", "examples"]} /> },
      { id: "v", label: "Versions", content: <div className="stack">{vers.loading ? <Loading /> : (vers.data || []).map((v) => (
        <Card key={v.id}><div className="row between"><div><b>v{v.version}</b> <Badge tone={v.kind === "raw" ? "" : "brand"}>{v.kind}</Badge> <span className="muted small"> · {int(v.rows)} rows · {timeAgo(v.created_at)}</span></div><span className="mono muted">{(v.checksum || "").slice(0, 10)}</span></div>
          {v.pipeline && <details><summary className="small muted">Reproducible preprocessing steps</summary><pre className="code">{JSON.stringify(v.pipeline.steps, null, 1)}</pre></details>}</Card>))}
        {(vers.data || []).length >= 2 && (
          <Card>
            <h4 style={{ marginBottom: 8 }}>Compare Versions</h4>
            <div className="row wrap" style={{ alignItems: "flex-end" }}>
              <div style={{ width: 180 }}><Field label="Base version"><Select value={cmp.v1 || vers.data[1]?.id} onChange={(v) => setCmp({ ...cmp, v1: v })} options={vers.data.map((v) => ({ value: v.id, label: `v${v.version} (${v.kind})` }))} /></Field></div>
              <div style={{ width: 180 }}><Field label="Compare to"><Select value={cmp.v2 || vers.data[0]?.id} onChange={(v) => setCmp({ ...cmp, v2: v })} options={vers.data.map((v) => ({ value: v.id, label: `v${v.version} (${v.kind})` }))} /></Field></div>
              <Button onClick={compareVersions}>Compare</Button>
            </div>
            {cmp.result && (
              <div className="grid g4" style={{ marginTop: 12 }}>
                <div className="mini-stat"><span className="muted small">Row Delta</span><b>{cmp.result.row_delta >= 0 ? "+" : ""}{cmp.result.row_delta}</b></div>
                <div className="mini-stat"><span className="muted small">Quality Delta</span><b>{cmp.result.quality_delta != null ? `${cmp.result.quality_delta >= 0 ? "+" : ""}${cmp.result.quality_delta}` : "–"}</b></div>
                <div className="mini-stat"><span className="muted small">Missing % Delta</span><b>{cmp.result.missing_delta_pct >= 0 ? "+" : ""}{cmp.result.missing_delta_pct}%</b></div>
                <div className="mini-stat"><span className="muted small">Duplicate Delta</span><b>{cmp.result.duplicate_delta >= 0 ? "+" : ""}{cmp.result.duplicate_delta}</b></div>
              </div>
            )}
          </Card>
        )}
        {canWrite && <div><input ref={nv} type="file" hidden onChange={(e) => e.target.files[0] && addVersion(e.target.files[0])} /><Button icon={RefreshCw} onClick={() => nv.current.click()}>Upload a newer version (for drift monitoring)</Button></div>}</div> },
      { id: "k", label: "Data dictionary", content: canWrite ? <div className="stack"><Alert tone="info">Business definitions you add here are indexed and retrieved by the AI assistant (RAG), so it answers with your terminology.</Alert>
        <Field label="Term"><Input value={doc.title} onChange={(e) => setDoc({ ...doc, title: e.target.value })} placeholder="Definition of profit" /></Field>
        <Field label="Definition"><Textarea value={doc.content} onChange={(e) => setDoc({ ...doc, content: e.target.value })} placeholder="Profit is sales minus cost of goods sold, before tax." /></Field>
        <div><Button variant="primary" disabled={doc.title.length < 2 || doc.content.length < 5} onClick={addDoc}>Add to knowledge base</Button></div></div> : <p className="muted">Read-only role.</p> },
    ]} />
  );
}

export default function Datasets() {
  const { datasets, active, refresh, select } = useDatasets(); const { canWrite } = useAuth(); const toast = useToast(); const nav = useNavigate();
  const done = async (ds) => { await refresh(ds.id); nav("/dataset-dashboard"); };
  const del = async (d) => { if (!window.confirm(`Delete “${d.name}” and all its models, reports and chats?`)) return; try { await api.del(`/api/datasets/${d.id}`); toast.success("Dataset deleted."); await refresh(); } catch (e) { toast.error(e.message); } };
  return (
    <div className="stack" style={{ gap: 20 }}>
      <PageHeader title="Datasets" subtitle="Upload a file and IntelliPulse validates it, profiles every column, builds a dashboard and teaches the AI analyst about it." />
      {canWrite ? <div className="grid g2" style={{ alignItems: "start" }}>
        <Card><h3 style={{ marginBottom: 12 }}>Upload a file</h3><UploadZone onDone={done} /></Card>
        <Card><h3 style={{ marginBottom: 12 }}>Connect a source</h3><Importers onDone={done} /></Card></div>
        : <Alert tone="info">Your role is read-only. Ask an administrator for analyst access to upload data.</Alert>}
      <Card pad={false}><CardHeader title="Your datasets" subtitle={`${datasets.length} available`} />
        <div className="card-body">{datasets.length === 0 ? <p className="muted">Nothing here yet.</p> : (
          <div className="table-wrap"><table><thead><tr><th>Name</th><th>Source</th><th>Rows</th><th>Columns</th><th>Created</th><th /></tr></thead><tbody>
            {datasets.map((d) => <tr key={d.id} style={d.id === active?.id ? { background: "var(--brand-soft)" } : {}}>
              <td><button className="btn btn-ghost btn-sm" onClick={() => select(d.id)}><Database size={14} /> <b>{d.name}</b></button></td><td><Badge>{d.source_type}</Badge></td>
              <td>{int(d.row_count)}</td><td>{d.col_count}</td><td>{timeAgo(d.created_at)}</td>
              <td style={{ textAlign: "right" }}>{canWrite && <Button size="sm" variant="danger" icon={Trash2} onClick={() => del(d)} aria-label={`Delete ${d.name}`} />}</td></tr>)}</tbody></table></div>)}</div></Card>
      {active && <Card><h3 style={{ marginBottom: 12 }}>Inspect: {active.name}</h3><Detail ds={active} key={active.id} /></Card>}
    </div>
  );
}
