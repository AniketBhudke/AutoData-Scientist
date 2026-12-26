import { useState } from "react";
import { Link } from "react-router-dom";
import {
  Activity, ArrowRight, Building2, ClipboardCheck, ShieldCheck, Settings, Users,
} from "lucide-react";
import {
  Bar, BarChart, CartesianGrid, Cell, Line, LineChart, Pie, PieChart,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { api } from "../api/client";
import { Alert, Badge, Card, DataTable, Loading, PageHeader, Select, Stat } from "../components/ui";
import useAsync from "../lib/useAsync";
import { timeAgo } from "../lib/format";

const ROLE_COLORS = { admin: "#0f8b8d", analyst: "#4f46e5", viewer: "#d97706" };

const bytes = (value) => {
  if (!value) return "0 B";
  const units = ["B", "KB", "MB", "GB"];
  const index = Math.min(Math.floor(Math.log(value) / Math.log(1024)), units.length - 1);
  return `${(value / 1024 ** index).toFixed(index ? 1 : 0)} ${units[index]}`;
};

export default function AdminConsole() {
  const [days, setDays] = useState(30);
  const stats = useAsync(() => api.get("/api/admin/stats", { days }), [days]);
  const data = stats.data;

  const userActivityData = (data?.trends?.users || []).map((row, index) => ({
    date: row.date.slice(5),
    registrations: row.count,
    active_users: data.trends.active_users?.[index]?.count || 0,
    logins: data.trends.logins?.[index]?.count || 0,
  }));

  const platformGrowthData = (data?.trends?.workspaces || []).map((row, index) => ({
    date: row.date.slice(5),
    workspaces: row.count,
    datasets: data.trends.datasets?.[index]?.count || 0,
    experiments: data.trends.experiments?.[index]?.count || 0,
  }));

  return (
    <div className="stack" style={{ gap: 20 }}>
      <PageHeader
        title="Platform Overview"
        subtitle="Real-time administrative metrics, user activity, governance queue and infrastructure health."
        actions={
          <div style={{ width: 160 }}>
            <Select
              aria-label="Dashboard date range"
              value={String(days)}
              onChange={(v) => setDays(Number(v))}
              options={[
                { value: 7, label: "Last 7 days" },
                { value: 30, label: "Last 30 days" },
                { value: 90, label: "Last 90 days" },
              ]}
            />
          </div>
        }
      />

      {stats.loading ? <Loading label="Loading platform telemetry…" /> : stats.error ? (
        <Alert tone="danger">Failed to load admin overview: {stats.error.message}</Alert>
      ) : data && (
        <>
          <div className="grid g4">
            <Stat label="Registered Users" value={data.users} hint={`${data.active_users} active · ${data.disabled_users} inactive`} />
            <Stat label="Active Users" value={data.active_users} hint="Enabled platform accounts" tone="up" />
            <Stat label="Inactive Users" value={data.disabled_users} hint="Deactivated accounts" tone={data.disabled_users ? "down" : ""} />
            <Stat label="Total Workspaces" value={data.workspaces} hint={`${data.datasets} datasets stored`} />
          </div>
          <div className="grid g4">
            <Stat label="Total Datasets" value={data.datasets} hint="Across all workspaces" />
            <Stat label="ML Experiments" value={data.experiments} hint="Training runs logged" />
            <Stat label="Registered Models" value={data.models} hint={`${data.pending_approvals} pending approval`} />
            <Stat label="Production Models" value={data.production_models} hint={`${data.drift_alerts} drift alerts`} tone={data.production_models ? "up" : ""} />
          </div>

          <Card>
            <div className="row between wrap" style={{ marginBottom: 12 }}>
              <div>
                <h3>Quick Administrative Actions</h3>
                <p className="muted small">Navigate directly to dedicated management modules.</p>
              </div>
            </div>
            <div className="row wrap">
              <Link className="btn btn-primary" to="/admin/users"><Users size={16} /> Manage Users</Link>
              <Link className="btn" to="/admin/workspaces"><Building2 size={16} /> Workspaces</Link>
              <Link className="btn" to="/admin/governance"><ClipboardCheck size={16} /> Model Approvals {data.pending_approvals > 0 && <Badge tone="medium">{data.pending_approvals}</Badge>}</Link>
              <Link className="btn" to="/admin/audit"><ShieldCheck size={16} /> Audit Logs</Link>
              <Link className="btn" to="/admin/health"><Activity size={16} /> System Health</Link>
              <Link className="btn" to="/admin/settings"><Settings size={16} /> Platform Settings</Link>
            </div>
          </Card>

          <div className="grid g3">
            <Card className="span2">
              <h3>User Analytics &amp; Login Activity</h3>
              <p className="muted small">New registrations, daily active accounts and successful logins.</p>
              <div style={{ height: 270, marginTop: 14 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={userActivityData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e6edf1" />
                    <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Line type="monotone" dataKey="logins" stroke="#0f8b8d" strokeWidth={2} name="Logins" dot={false} />
                    <Line type="monotone" dataKey="active_users" stroke="#4f46e5" strokeWidth={2} name="Active Users" dot={false} />
                    <Line type="monotone" dataKey="registrations" stroke="#d97706" strokeWidth={2} name="New Users" dot={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </Card>
            <Card>
              <h3>Role Distribution</h3>
              <p className="muted small">Platform account breakdown by role.</p>
              <div style={{ height: 200, marginTop: 10 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie data={data.role_distribution} dataKey="count" nameKey="role" innerRadius={50} outerRadius={78} paddingAngle={3}>
                      {data.role_distribution.map((entry) => (
                        <Cell key={entry.role} fill={ROLE_COLORS[entry.role] || "#64748b"} />
                      ))}
                    </Pie>
                    <Tooltip />
                  </PieChart>
                </ResponsiveContainer>
              </div>
              <div className="row wrap" style={{ justifyContent: "center", gap: 14, marginTop: 6 }}>
                {data.role_distribution.map((entry) => (
                  <span key={entry.role} className="small row" style={{ gap: 6 }}>
                    <span style={{ width: 9, height: 9, borderRadius: "50%", background: ROLE_COLORS[entry.role] || "#64748b" }} />
                    <span style={{ textTransform: "capitalize" }}>{entry.role}: <b>{entry.count}</b></span>
                  </span>
                ))}
              </div>
            </Card>
          </div>

          <div className="grid g2">
            <Card>
              <h3>Platform Creation Activity</h3>
              <p className="muted small">Daily workspace, dataset and ML experiment volume.</p>
              <div style={{ height: 250, marginTop: 14 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={platformGrowthData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e6edf1" />
                    <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Bar dataKey="workspaces" fill="#0f8b8d" name="Workspaces" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="datasets" fill="#4f46e5" name="Datasets" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="experiments" fill="#d97706" name="Experiments" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>
            <Card>
              <div className="row between" style={{ marginBottom: 12 }}>
                <div>
                  <h3>System Overview &amp; Alerts</h3>
                  <p className="muted small">Live backend status and operational signals.</p>
                </div>
                <Link to="/admin/health" className="small row" style={{ gap: 4 }}>Details <ArrowRight size={13} /></Link>
              </div>
              <div className="grid g2" style={{ gap: 10, marginBottom: 14 }}>
                <div className="mini-stat"><span className="muted small">Backend</span><b>Online {data.system.maintenance_mode ? "(Maintenance)" : ""}</b></div>
                <div className="mini-stat"><span className="muted small">Database</span><b style={{ textTransform: "capitalize" }}>{data.system.database}</b></div>
                <div className="mini-stat"><span className="muted small">API Success Rate</span><b>{data.api.success_rate}%</b></div>
                <div className="mini-stat"><span className="muted small">Failed Requests</span><b style={{ color: data.api.failed_requests ? "var(--danger)" : "inherit" }}>{data.api.failed_requests}</b></div>
                <div className="mini-stat"><span className="muted small">Storage Used</span><b>{bytes(data.storage_bytes)}</b></div>
                <div className="mini-stat"><span className="muted small">Avg Latency</span><b>{data.api.avg_latency_ms} ms</b></div>
              </div>
              <div className="stack-sm">
                {data.alerts.length ? data.alerts.map((alert, index) => (
                  <Alert key={index} tone={alert.tone}><b>{alert.title}:</b> {alert.detail}</Alert>
                )) : <Alert tone="success">No critical alerts detected in the selected period.</Alert>}
              </div>
            </Card>
          </div>

          <div className="grid g2">
            <Card pad={false}>
              <div className="card-head">
                <div><h3>Recent Registrations</h3><p className="muted small">Newest accounts added to the platform.</p></div>
                <Link to="/admin/users" className="small">View all</Link>
              </div>
              <div className="card-body">
                <DataTable rows={data.recent_registrations.map((u) => ({
                  name: u.name, email: u.email, role: u.role, joined: timeAgo(u.created_at),
                }))} empty="No recent registrations." />
              </div>
            </Card>
            <Card pad={false}>
              <div className="card-head">
                <div><h3>Recent Workspaces</h3><p className="muted small">Latest tenant workspaces provisioned.</p></div>
                <Link to="/admin/workspaces" className="small">View all</Link>
              </div>
              <div className="card-body">
                <DataTable rows={data.recent_workspaces.map((w) => ({
                  name: w.name, status: w.status, created: timeAgo(w.created_at),
                }))} empty="No workspaces yet." />
              </div>
            </Card>
          </div>

          <Card pad={false}>
            <div className="card-head">
              <div><h3>Recent Administrative Actions</h3><p className="muted small">Immutable audit trail snapshot.</p></div>
              <Link to="/admin/audit" className="small">Open full audit log</Link>
            </div>
            <div className="card-body">
              <DataTable rows={data.recent_activity.map((row) => ({
                when: timeAgo(row.created_at), user_id: row.user_id ?? "system",
                action: row.action, resource: row.resource || "–", ip: row.ip || "–",
              }))} empty="No administrative activity recorded yet." />
            </div>
          </Card>
        </>
      )}
    </div>
  );
}
