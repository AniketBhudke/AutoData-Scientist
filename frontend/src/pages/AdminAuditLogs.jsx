import { useState } from "react";
import { Download, RefreshCw, ShieldCheck } from "lucide-react";
import { api, getToken } from "../api/client";
import { useToast } from "../context/ToastContext";
import useAsync from "../lib/useAsync";
import { Alert, Badge, Button, Card, Field, Input, Loading, PageHeader, Select } from "../components/ui";

const ACTION_OPTIONS = [
  "auth.login", "auth.login_failed", "auth.user_login_failed", "auth.admin_login_failed",
  "auth.logout", "auth.change_password", "auth.reset_password",
  "admin.role_changed", "admin.status_changed", "admin.update_user", "admin.delete_user",
  "admin.revoke_sessions", "admin.create_workspace", "admin.update_workspace",
  "admin.workspace_member_updated", "admin.remove_member", "admin.update_settings",
  "ml.request_approval", "ml.approve_deployment", "ml.reject_deployment", "ml.promote", "ml.archive",
  "dataset.upload", "dataset.delete",
];

function toneForAction(action = "") {
  if (action.includes("failed") || action.includes("delete") || action.includes("reject")) return "critical";
  if (action.includes("revoke") || action.includes("status") || action.includes("role") || action.includes("settings")) return "high";
  if (action.includes("approve") || action.includes("promote") || action === "auth.login") return "ok";
  return "";
}

export default function AdminAuditLogs() {
  const toast = useToast();
  const [filters, setFilters] = useState({ search: "", action: "", date_from: "", date_to: "" });
  const logs = useAsync(() => api.get("/api/admin/audit-logs", {
    limit: 300,
    search: filters.search || undefined,
    action: filters.action || undefined,
    date_from: filters.date_from || undefined,
    date_to: filters.date_to || undefined,
  }), [filters.search, filters.action, filters.date_from, filters.date_to]);

  const exportFile = async (format) => {
    try {
      const qs = new URLSearchParams(Object.entries({ format, ...filters }).filter(([, v]) => v)).toString();
      const base = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");
      const res = await fetch(`${base}/api/admin/audit-logs/export?${qs}`, {
        headers: { Authorization: `Bearer ${getToken()}` },
      });
      if (!res.ok) throw new Error("Export failed");
      const blob = await res.blob();
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = `audit_logs.${format}`;
      a.click();
      toast.success(`Exported audit logs as ${format.toUpperCase()}.`);
    } catch (e) {
      toast.error(e.message);
    }
  };

  return (
    <div className="stack" style={{ gap: 18 }}>
      <PageHeader
        title="Security & Audit Logs"
        subtitle="Immutable chronological record of authentication, RBAC changes, dataset lifecycle, governance and configuration events."
        actions={<>
          <Button icon={RefreshCw} onClick={logs.reload}>Refresh</Button>
          <Button icon={Download} onClick={() => exportFile("csv")}>Export CSV</Button>
          <Button icon={Download} onClick={() => exportFile("json")}>Export JSON</Button>
        </>}
      />

      <Alert tone="info" icon={ShieldCheck}>Audit records are append-only and cannot be edited or deleted through the platform UI or API.</Alert>

      <Card>
        <div className="grid g4">
          <Field label="Search action / resource / IP"><Input value={filters.search} onChange={(e) => setFilters({ ...filters, search: e.target.value })} placeholder="e.g. user:5 or 127.0.0.1" /></Field>
          <Field label="Event type"><Select value={filters.action} onChange={(v) => setFilters({ ...filters, action: v })} placeholder="All events" options={ACTION_OPTIONS} /></Field>
          <Field label="From date"><Input type="date" value={filters.date_from} onChange={(e) => setFilters({ ...filters, date_from: e.target.value })} /></Field>
          <Field label="To date"><Input type="date" value={filters.date_to} onChange={(e) => setFilters({ ...filters, date_to: e.target.value })} /></Field>
        </div>
      </Card>

      <Card pad={false}>
        <div className="card-head">
          <h3>Audit Events</h3>
          <span className="muted small">{(logs.data || []).length} event(s)</span>
        </div>
        <div className="card-body">
          {logs.loading ? <Loading /> : logs.error ? <Alert tone="danger">{logs.error.message}</Alert> : (
            <div className="table-wrap" style={{ maxHeight: 560 }}>
              <table>
                <thead><tr><th>Timestamp (UTC)</th><th>Event</th><th>Actor</th><th>Resource</th><th>IP</th><th>Details</th></tr></thead>
                <tbody>{(logs.data || []).length === 0 ? (
                  <tr><td colSpan={6} className="muted">No audit events match your current filters.</td></tr>
                ) : logs.data.map((r) => (
                  <tr key={r.id}>
                    <td className="small muted">{new Date(r.created_at).toLocaleString()}</td>
                    <td><Badge tone={toneForAction(r.action)}>{r.action}</Badge></td>
                    <td className="small">{r.user_email || (r.user_id ? `user #${r.user_id}` : "system / anonymous")}</td>
                    <td className="mono">{r.resource || "–"}</td>
                    <td className="mono muted">{r.ip || "–"}</td>
                    <td className="small mono muted" style={{ maxWidth: 280, overflow: "hidden", textOverflow: "ellipsis" }}>
                      {r.detail ? JSON.stringify(r.detail) : "–"}
                    </td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
          )}
        </div>
      </Card>
    </div>
  );
}
