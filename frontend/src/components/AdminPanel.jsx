import { useState } from "react";
import { api } from "../api/client";
import { useToast } from "../context/ToastContext";
import useAsync from "../lib/useAsync";
import { timeAgo } from "../lib/format";
import { Button, Card, DataTable, Field, Input, Loading, Select } from "./ui";

export default function AdminPanel() {
  const toast = useToast();
  const users = useAsync(() => api.get("/api/admin/users"), []);
  const workspaces = useAsync(() => api.get("/api/admin/workspaces"), []);
  const logs = useAsync(() => api.get("/api/admin/audit-logs", { limit: 150 }), []);
  const [member, setMember] = useState({ workspace: "", email: "" });

  const updateUser = async (id, body) => {
    try {
      await api.patch(`/api/admin/users/${id}`, body);
      users.reload();
      toast.success("User updated.");
    } catch (e) {
      toast.error(e.message);
    }
  };

  const addMember = async () => {
    try {
      const workspaceId = member.workspace || workspaces.data?.[0]?.id;
      if (!workspaceId) throw new Error("No workspace is available");
      await api.post(`/api/admin/workspaces/${workspaceId}/members`, { email: member.email });
      toast.success("Member added.");
      setMember({ ...member, email: "" });
    } catch (e) {
      toast.error(e.message);
    }
  };

  return (
    <div className="stack" style={{ gap: 18 }}>
      <Card pad={false} id="users">
        <div className="card-head"><h3>User roles &amp; access</h3></div>
        <div className="card-body">{users.loading ? <Loading /> :
          <div className="table-wrap"><table><thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Active</th></tr></thead>
            <tbody>{users.data.map((u) => <tr key={u.id}><td>{u.name}</td><td>{u.email}</td>
              <td><select className="select" style={{ width: 130 }} value={u.role} onChange={(e) => updateUser(u.id, { role: e.target.value })} aria-label={`Role for ${u.email}`}>
                {["admin", "analyst", "viewer"].map((role) => <option key={role}>{role}</option>)}
              </select></td>
              <td><input type="checkbox" checked={u.is_active} onChange={(e) => updateUser(u.id, { is_active: e.target.checked })} aria-label={`Active ${u.email}`} /></td>
            </tr>)}</tbody></table></div>}</div>
      </Card>

      <Card id="workspaces">
        <h3>Share a workspace</h3>
        <p className="muted small" style={{ margin: "4px 0 12px" }}>Dataset access follows workspace membership. Viewers receive read-only access.</p>
        <div className="row wrap" style={{ alignItems: "flex-end" }}>
          <div style={{ width: 280 }}><Field label="Workspace"><Select value={member.workspace || workspaces.data?.[0]?.id} onChange={(v) => setMember({ ...member, workspace: v })} options={(workspaces.data || []).map((w) => ({ value: w.id, label: w.name }))} /></Field></div>
          <div style={{ width: 280 }}><Field label="Member email"><Input type="email" value={member.email} onChange={(e) => setMember({ ...member, email: e.target.value })} /></Field></div>
          <Button variant="primary" disabled={!member.email} onClick={addMember}>Add member</Button>
        </div>
      </Card>

      <Card pad={false} id="audit">
        <div className="card-head"><h3>Audit log</h3></div>
        <div className="card-body">{logs.loading ? <Loading /> :
          <DataTable rows={logs.data.map((log) => ({ when: timeAgo(log.created_at), user: log.user_id, action: log.action, resource: log.resource, ip: log.ip }))} />}</div>
      </Card>
    </div>
  );
}
