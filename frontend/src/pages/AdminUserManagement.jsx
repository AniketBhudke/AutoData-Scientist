import { useState } from "react";
import { ShieldAlert, Trash2, UserPlus, X } from "lucide-react";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import useAsync from "../lib/useAsync";
import { Alert, Badge, Button, Card, Field, Input, Loading, PageHeader, Select } from "../components/ui";
import { timeAgo } from "../lib/format";

export default function AdminUserManagement() {
  const toast = useToast();
  const { user: currentUser } = useAuth();
  const users = useAsync(() => api.get("/api/admin/users"), []);
  const workspaces = useAsync(() => api.get("/api/admin/workspaces"), []);
  const [search, setSearch] = useState("");
  const [role, setRole] = useState("");
  const [status, setStatus] = useState("");
  const [selectedId, setSelectedId] = useState(null);
  const [addWs, setAddWs] = useState({ workspace_id: "", role: "analyst" });
  const details = useAsync(() => selectedId ? api.get(`/api/admin/users/${selectedId}`) : null, [selectedId]);

  const updateUser = async (id, body) => {
    try {
      await api.patch(`/api/admin/users/${id}`, body);
      users.reload();
      if (selectedId === id) details.reload();
      toast.success("User account updated.");
    } catch (e) {
      toast.error(e.message);
    }
  };

  const revoke = async (id) => {
    if (!window.confirm("Revoke all active sessions for this account?")) return;
    try {
      const result = await api.post(`/api/admin/users/${id}/sessions/revoke`);
      users.reload();
      details.reload();
      toast.success(`${result.revoked} session(s) revoked.`);
    } catch (e) {
      toast.error(e.message);
    }
  };

  const deleteAccount = async (u) => {
    if (!window.confirm(`Permanently delete account "${u.email}"? This cannot be undone.`)) return;
    try {
      await api.del(`/api/admin/users/${u.id}`);
      if (selectedId === u.id) setSelectedId(null);
      users.reload();
      workspaces.reload();
      toast.success(`Deleted ${u.email}.`);
    } catch (e) {
      toast.error(e.message);
    }
  };

  const assignWorkspace = async () => {
    const email = details.data?.profile?.email;
    const wsId = addWs.workspace_id || workspaces.data?.[0]?.id;
    if (!email || !wsId) return;
    try {
      await api.post(`/api/admin/workspaces/${wsId}/members`, { email, role: addWs.role });
      details.reload();
      users.reload();
      workspaces.reload();
      toast.success("Workspace membership updated.");
    } catch (e) {
      toast.error(e.message);
    }
  };

  const removeMembership = async (wsId, uid) => {
    if (!window.confirm("Remove this user from the workspace?")) return;
    try {
      await api.del(`/api/admin/workspaces/${wsId}/members/${uid}`);
      details.reload();
      users.reload();
      workspaces.reload();
      toast.success("Membership removed.");
    } catch (e) {
      toast.error(e.message);
    }
  };

  const visible = (users.data || []).filter((u) => {
    const term = search.trim().toLowerCase();
    return (!term || u.name.toLowerCase().includes(term) || u.email.toLowerCase().includes(term))
      && (!role || u.role === role)
      && (!status || (status === "active" ? u.is_active : !u.is_active));
  });

  return (
    <div className="stack" style={{ gap: 18 }}>
      <PageHeader title="User Management" subtitle="Inspect registered accounts, assign platform roles, manage sessions, workspace memberships and account lifecycle." />
      <Card>
        <div className="grid g3">
          <Field label="Search"><Input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search by name or email…" /></Field>
          <Field label="Role"><Select value={role} onChange={setRole} placeholder="All roles" options={["admin", "analyst", "viewer"]} /></Field>
          <Field label="Account status"><Select value={status} onChange={setStatus} placeholder="All statuses" options={[{ value: "active", label: "Active" }, { value: "inactive", label: "Inactive" }]} /></Field>
        </div>
      </Card>
      <Card pad={false}>
        <div className="card-head">
          <h3>Registered users</h3>
          <span className="muted small">{visible.length} of {(users.data || []).length} accounts</span>
        </div>
        <div className="card-body">
          {users.loading ? <Loading /> : <div className="table-wrap"><table>
            <thead><tr><th>User</th><th>Email</th><th>Role</th><th>Status</th><th>Workspaces</th><th>Last login</th><th>Sessions</th><th /></tr></thead>
            <tbody>{visible.map((u) => <tr key={u.id} style={selectedId === u.id ? { background: "var(--brand-soft)" } : {}}>
              <td><button className="btn btn-ghost btn-sm" onClick={() => setSelectedId(u.id)}><b>{u.name}</b></button></td>
              <td>{u.email}</td>
              <td>
                <select className="select" style={{ width: 120, padding: "5px 8px" }} value={u.role} disabled={u.id === currentUser.id}
                  onChange={(e) => updateUser(u.id, { role: e.target.value })} aria-label={`Role for ${u.email}`}>
                  {["admin", "analyst", "viewer"].map((r) => <option key={r}>{r}</option>)}
                </select>
              </td>
              <td>
                <label className="row" style={{ gap: 6, cursor: u.id === currentUser.id ? "not-allowed" : "pointer" }}>
                  <input type="checkbox" checked={u.is_active} disabled={u.id === currentUser.id}
                    onChange={(e) => updateUser(u.id, { is_active: e.target.checked })} aria-label={`Active ${u.email}`} />
                  <Badge tone={u.is_active ? "ok" : "archived"}>{u.is_active ? "Active" : "Inactive"}</Badge>
                </label>
              </td>
              <td>{u.workspaces_count ?? "–"}</td>
              <td className="muted small">{u.last_login_at ? timeAgo(u.last_login_at) : "Never"}</td>
              <td><Badge tone={u.active_sessions > 0 ? "brand" : ""}>{u.active_sessions ?? 0}</Badge></td>
              <td style={{ textAlign: "right" }}>
                <div className="row" style={{ justifyContent: "flex-end", gap: 6 }}>
                  <Button size="sm" onClick={() => setSelectedId(u.id)}>Details</Button>
                  {u.id !== currentUser.id && <Button size="sm" variant="danger" icon={Trash2} aria-label={`Delete ${u.email}`} onClick={() => deleteAccount(u)} />}
                </div>
              </td>
            </tr>)}</tbody>
          </table></div>}
        </div>
      </Card>

      {selectedId && <Card>
        {details.loading ? <Loading /> : details.data ? <>
          <div className="row between wrap">
            <div className="row" style={{ gap: 12 }}>
              <span className="avatar" style={{ width: 42, height: 42 }}>{details.data.profile.name[0]}</span>
              <div><h3>{details.data.profile.name}</h3><p className="muted small">{details.data.profile.email}</p></div>
            </div>
            <div className="row wrap">
              <Badge tone="brand">{details.data.profile.role}</Badge>
              <Badge tone={details.data.profile.is_active ? "ok" : "archived"}>{details.data.profile.is_active ? "Active" : "Inactive"}</Badge>
              <button className="btn btn-ghost btn-sm" onClick={() => setSelectedId(null)} aria-label="Close detail"><X size={16} /></button>
            </div>
          </div>

          <div className="grid g4" style={{ marginTop: 16 }}>
            <div className="mini-stat"><span className="muted small">Active Sessions</span><b>{details.data.active_sessions}</b></div>
            <div className="mini-stat"><span className="muted small">Last Login</span><b>{details.data.last_login_at ? new Date(details.data.last_login_at).toLocaleString() : "Never"}</b></div>
            <div className="mini-stat"><span className="muted small">Member Workspaces</span><b>{details.data.memberships.length}</b></div>
            <div className="mini-stat"><span className="muted small">Owned Workspaces</span><b>{details.data.owned_workspaces?.length || 0}</b></div>
          </div>

          <div className="grid g2" style={{ marginTop: 18 }}>
            <div>
              <h3 style={{ marginBottom: 8 }}>Effective Permissions</h3>
              <div className="chips">{details.data.permissions.map((p) => <span className="chip mono" key={p}>{p}</span>)}</div>
            </div>
            <div>
              <h3 style={{ marginBottom: 8 }}>Workspace Memberships</h3>
              <div className="stack-sm">
                {details.data.memberships.length ? details.data.memberships.map((m) => (
                  <div className="row between mini-stat" key={m.workspace_id}>
                    <span><b>{m.workspace}</b> <Badge tone="brand">{m.role}</Badge></span>
                    <Button size="sm" variant="danger" onClick={() => removeMembership(m.workspace_id, selectedId)}>Remove</Button>
                  </div>
                )) : <p className="muted small">No shared workspace memberships.</p>}
                {workspaces.data?.length > 0 && (
                  <div className="row wrap" style={{ marginTop: 6 }}>
                    <div className="grow"><Select value={addWs.workspace_id || workspaces.data[0]?.id} onChange={(v) => setAddWs({ ...addWs, workspace_id: v })} options={workspaces.data.map((w) => ({ value: w.id, label: w.name }))} /></div>
                    <div style={{ width: 130 }}><Select value={addWs.role} onChange={(v) => setAddWs({ ...addWs, role: v })} options={["manager", "analyst", "viewer"]} /></div>
                    <Button size="sm" variant="primary" icon={UserPlus} onClick={assignWorkspace}>Assign</Button>
                  </div>
                )}
              </div>
            </div>
          </div>

          <h3 style={{ marginTop: 18, marginBottom: 8 }}>Account Activity History</h3>
          <div className="table-wrap" style={{ maxHeight: 240 }}>
            <table>
              <thead><tr><th>Action</th><th>Resource</th><th>IP</th><th>Timestamp</th></tr></thead>
              <tbody>{details.data.activity.length ? details.data.activity.map((a, i) => (
                <tr key={i}><td className="mono">{a.action}</td><td>{a.resource || "–"}</td><td>{a.ip || "–"}</td><td className="small muted">{new Date(a.created_at).toLocaleString()}</td></tr>
              )) : <tr><td colSpan={4} className="muted">No account activity recorded.</td></tr>}</tbody>
            </table>
          </div>

          <div className="row wrap" style={{ marginTop: 16, justifyContent: "space-between" }}>
            <Button variant="danger" icon={ShieldAlert} onClick={() => revoke(selectedId)}>Revoke active sessions</Button>
            {selectedId !== currentUser.id && (
              <Button variant="danger" icon={Trash2} onClick={() => deleteAccount(details.data.profile)}>Delete account</Button>
            )}
          </div>
        </> : <Alert tone="danger">Could not load user details.</Alert>}
      </Card>}
    </div>
  );
}
