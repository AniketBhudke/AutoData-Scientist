import { useState } from "react";
import { Activity, RefreshCw } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api/client";
import useAsync from "../lib/useAsync";
import { Alert, Badge, Button, Card, Loading, PageHeader, Select, Stat } from "../components/ui";

const fmtBytes = (value) => {
  if (!value) return "0 B";
  const units = ["B", "KB", "MB", "GB"];
  const idx = Math.min(Math.floor(Math.log(value) / Math.log(1024)), units.length - 1);
  return `${(value / 1024 ** idx).toFixed(idx ? 1 : 0)} ${units[idx]}`;
};

const fmtUptime = (sec = 0) => {
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = sec % 60;
  return h ? `${h}h ${m}m` : m ? `${m}m ${s}s` : `${s}s`;
};

export default function AdminSystemHealth() {
  const [days, setDays] = useState(30);
  const health = useAsync(() => api.get("/api/admin/health", { days }), [days]);
  const d = health.data;

  const statusBuckets = d ? [
    { name: "2xx OK", count: d.api.status_2xx, color: "#16a34a" },
    { name: "3xx Redirect", count: d.api.status_3xx, color: "#0f8b8d" },
    { name: "4xx Client", count: d.api.status_4xx, color: "#d97706" },
    { name: "5xx Server", count: d.api.status_5xx, color: "#dc2f2f" },
  ] : [];

  const storageData = d ? [
    { name: "Datasets", bytes: d.storage.datasets_bytes, color: "#0f8b8d" },
    { name: "Models", bytes: d.storage.models_bytes, color: "#4f46e5" },
    { name: "Reports", bytes: d.storage.reports_bytes, color: "#d97706" },
    { name: "Other", bytes: d.storage.other_bytes, color: "#64748b" },
  ] : [];

  return (
    <div className="stack" style={{ gap: 18 }}>
      <PageHeader
        title="System Health"
        subtitle="Measured backend telemetry, database connectivity, HTTP response latency, error volume and artifact storage."
        actions={<>
          <div style={{ width: 145 }}>
            <Select value={String(days)} onChange={(v) => setDays(Number(v))} options={[
              { value: 1, label: "Last 24 hours" },
              { value: 7, label: "Last 7 days" },
              { value: 30, label: "Last 30 days" },
            ]} />
          </div>
          <Button icon={RefreshCw} onClick={health.reload}>Refresh</Button>
        </>}
      />

      {health.loading ? <Loading label="Probing backend services…" /> : health.error ? (
        <Alert tone="danger">Health probe failed: {health.error.message}</Alert>
      ) : d && (
        <>
          <Alert tone={d.status === "healthy" ? "success" : "warn"} icon={Activity}>
            Overall status: <b style={{ textTransform: "uppercase" }}>{d.status}</b> · Environment: <b>{d.env}</b>
            {d.maintenance_mode ? " · Maintenance mode is ON" : ""}
          </Alert>

          <div className="grid g4">
            <Stat label="DB Latency" value={`${d.database.latency_ms} ms`} hint={d.database.engine} tone={d.database.connected ? "up" : "down"} />
            <Stat label="API Avg Latency" value={`${d.api.avg_latency_ms} ms`} hint={`p95: ${d.api.p95_latency_ms} ms`} />
            <Stat label="Request Volume" value={d.api.requests} hint={`${d.api.success_rate}% success rate`} />
            <Stat label="Backend Uptime" value={fmtUptime(d.api.uptime_seconds)} hint="Current server process" />
          </div>

          <div className="grid g4">
            <Stat label="Total Errors" value={d.api.failed_requests} hint="4xx + 5xx responses" tone={d.api.failed_requests ? "down" : ""} />
            <Stat label="Upload Failures" value={d.api.upload_failures} hint="Failed /upload requests" tone={d.api.upload_failures ? "down" : ""} />
            <Stat label="ML Job Failures" value={d.api.ml_failures} hint="Failed /api/ml/train" tone={d.api.ml_failures ? "down" : ""} />
            <Stat label="Storage Used" value={fmtBytes(d.storage.total_bytes)} hint="Measured on disk" />
          </div>

          <Card>
            <h3 style={{ marginBottom: 12 }}>Service Status</h3>
            <div className="grid g2">
              {d.services.map((s) => (
                <div className="row between mini-stat" key={s.name}>
                  <div><b>{s.name}</b><div className="small muted">{s.detail}</div></div>
                  <Badge tone={s.status === "healthy" ? "ok" : s.status === "maintenance" ? "medium" : "critical"}>{s.status}</Badge>
                </div>
              ))}
            </div>
          </Card>

          <div className="grid g2">
            <Card>
              <h3>HTTP Status Distribution</h3>
              <p className="muted small">Measured in-memory request log for the selected window.</p>
              <div style={{ height: 240, marginTop: 12 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={statusBuckets}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e6edf1" />
                    <XAxis dataKey="name" />
                    <YAxis allowDecimals={false} />
                    <Tooltip />
                    <Bar dataKey="count" radius={[6, 6, 0, 0]}>
                      {statusBuckets.map((entry) => <Cell key={entry.name} fill={entry.color} />)}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>
            <Card>
              <h3>Storage Consumption</h3>
              <p className="muted small">Actual disk bytes across artifact directories.</p>
              <div style={{ height: 240, marginTop: 12 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={storageData} layout="vertical">
                    <CartesianGrid strokeDasharray="3 3" stroke="#e6edf1" />
                    <XAxis type="number" tickFormatter={fmtBytes} />
                    <YAxis type="category" dataKey="name" width={80} />
                    <Tooltip formatter={(v) => fmtBytes(v)} />
                    <Bar dataKey="bytes" radius={[0, 6, 6, 0]}>
                      {storageData.map((entry) => <Cell key={entry.name} fill={entry.color} />)}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>
          </div>
        </>
      )}
    </div>
  );
}
