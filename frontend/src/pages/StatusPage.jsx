import { Link } from "react-router-dom";
import { Activity, ArrowLeft, CheckCircle2, Radar, RefreshCw } from "lucide-react";
import { api } from "../api/client";
import useAsync from "../lib/useAsync";
import { Alert, Badge, Button, Card, Loading } from "../components/ui";

const fmtUptime = (sec = 0) => {
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  return h ? `${h}h ${m}m` : `${m}m ${sec % 60}s`;
};

export default function StatusPage() {
  const st = useAsync(() => api.get("/api/status"), []);
  const d = st.data;

  return (
    <div style={{ maxWidth: 860, margin: "0 auto", padding: "36px 20px" }} className="stack">
      <div className="row between wrap">
        <div className="row" style={{ gap: 10 }}>
          <div className="brand-mark"><Radar size={19} color="#fff" /></div>
          <div>
            <h2>IntelliPulse AI Status</h2>
            <p className="muted small">Live operational health of platform services</p>
          </div>
        </div>
        <div className="row" style={{ gap: 8 }}>
          <Button size="sm" icon={RefreshCw} onClick={st.reload}>Refresh</Button>
          <Link to="/" className="btn btn-sm"><ArrowLeft size={14} /> Back</Link>
        </div>
      </div>

      {st.loading ? <Loading /> : st.error ? <Alert tone="danger">Status endpoint unavailable: {st.error.message}</Alert> : d && (
        <>
          <Alert tone={d.status === "operational" ? "success" : d.status === "maintenance" ? "warn" : "danger"} icon={d.status === "operational" ? CheckCircle2 : Activity}>
            <b style={{ textTransform: "uppercase" }}>All systems {d.status}</b>
            {d.maintenance_message && <div className="small">{d.maintenance_message}</div>}
          </Alert>
          <div className="grid g3">
            <div className="card stat"><div className="label">Uptime</div><div className="value">{fmtUptime(d.uptime_seconds)}</div></div>
            <div className="card stat"><div className="label">API Success Rate</div><div className="value">{d.api_success_rate}%</div></div>
            <div className="card stat"><div className="label">Avg Response</div><div className="value">{d.api_avg_latency_ms} ms</div></div>
          </div>
          <Card>
            <h3 style={{ marginBottom: 12 }}>Components</h3>
            <div className="stack-sm">
              {d.components.map((c) => (
                <div className="row between mini-stat" key={c.name}>
                  <div><b>{c.name}</b>{c.latency_ms != null && <span className="muted small"> · {c.latency_ms} ms</span>}{c.provider && <span className="muted small"> · {c.provider}</span>}</div>
                  <Badge tone={c.status === "operational" ? "ok" : c.status === "maintenance" ? "medium" : "critical"}>{c.status}</Badge>
                </div>
              ))}
            </div>
          </Card>
          <p className="muted small" style={{ textAlign: "center" }}>Last checked: {new Date(d.checked_at).toLocaleString()}</p>
        </>
      )}
    </div>
  );
}
