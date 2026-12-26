import { useState } from "react";
import { Lightbulb, Sparkles } from "lucide-react";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useDatasets } from "../context/DatasetContext";
import { useToast } from "../context/ToastContext";
import useAsync from "../lib/useAsync";
import { Alert, Badge, Button, Card, Empty, Loading, PageHeader, SeverityBadge } from "../components/ui";

export default function Recommendations() {
  const { active } = useDatasets(); const { canWrite } = useAuth(); const toast = useToast();
  const recs = useAsync(() => api.get("/api/recommendations", { dataset_id: active.id }), [active.id]);
  const [busy, setBusy] = useState(false); const [narr, setNarr] = useState(null); const [flt, setFlt] = useState("all");
  const gen = async () => { setBusy(true); try { const r = await api.post("/api/recommendations/generate", null, { dataset_id: active.id }); setNarr(r.narrative); toast.success(`${r.count} recommendations generated.`); recs.reload(); } catch (e) { toast.error(e.message); } finally { setBusy(false); } };
  const review = async (id, status) => { try { await api.patch(`/api/recommendations/${id}`, { status }); recs.reload(); } catch (e) { toast.error(e.message); } };
  const list = (recs.data || []).filter((r) => flt === "all" || r.status === flt);
  return (
    <div className="stack" style={{ gap: 18 }}>
      <PageHeader title="Recommendations" subtitle="Every suggestion is built from measured evidence (statistics, models, anomalies, drift). An LLM may only rephrase that evidence. You decide what to act on."
        actions={canWrite && <Button variant="primary" icon={Sparkles} loading={busy} onClick={gen}>Generate / refresh</Button>} />
      {narr && <Alert tone="info" icon={Sparkles}>{narr}</Alert>}
      <div className="chips">{["all", "pending", "accepted", "rejected"].map((s) => <button key={s} className="chip" onClick={() => setFlt(s)} style={flt === s ? { background: "var(--brand)", color: "#fff" } : {}}>{s}</button>)}</div>
      {recs.loading ? <Loading /> : list.length === 0 ? <Card><Empty icon={Lightbulb} title="No recommendations" text="Generate them to turn analytics into suggested actions." /></Card> :
        list.map((r) => <Card key={r.id}><div className="row between wrap"><div className="row"><SeverityBadge s={r.priority} /><h3>{r.title}</h3></div><div className="row"><Badge>{r.category.replace("_", " ")}</Badge><Badge tone={r.status}>{r.status}</Badge></div></div>
          <p style={{ margin: "8px 0" }}>{r.observation}</p><b className="small">Suggested actions</b><ol style={{ margin: "4px 0 8px", paddingLeft: 20 }}>{(r.actions || []).map((a, i) => <li key={i}>{a}</li>)}</ol>
          <details><summary className="small muted" style={{ cursor: "pointer" }}>Evidence</summary><pre className="code">{JSON.stringify(r.evidence, null, 1)}</pre></details>
          <p className="small muted" style={{ marginTop: 6 }}>⚠ {r.caveat}</p>
          {canWrite && <div className="row" style={{ marginTop: 10 }}><Button size="sm" onClick={() => review(r.id, "accepted")}>Accept</Button><Button size="sm" onClick={() => review(r.id, "rejected")}>Reject</Button></div>}</Card>)}
    </div>
  );
}
