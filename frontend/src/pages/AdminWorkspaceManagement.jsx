import { useState } from "react";
import { Building2, UserPlus } from "lucide-react";
import { api } from "../api/client";
import { useToast } from "../context/ToastContext";
import useAsync from "../lib/useAsync";
import { Alert, Badge, Button, Card, DataTable, Field, Input, Loading, PageHeader, Select } from "../components/ui";
import { int, timeAgo } from "../lib/format";

export default function AdminWorkspaceManagement() {
  const toast = useToast();
  const workspaces = useAsync(() => api.get("/api/admin/workspaces"), []);
  const users = useAsync(() => api.get("/api/admin/users"), []);
  const [create, setCreate] = useState({ name: "", owner_email: "" });
  const [member, setMember] = useState({ workspace_id: "", email: "", role: "analyst" });
  const [selected, setSelected] = useState(null);
  const members = useAsync(() => selected ? api.get(`/api/admin/workspaces/${selected}/members`) : null, [selected]);
  const activity = useAsync(() => selected ? api.get(`/api/admin/workspaces/${selected}/activity`) : null, [selected]);

  const activeWs = (workspaces.data || []).find((w) => w.id === selected);

  const createWorkspace = async () => {
    try {
      await api.post("/api/admin/workspaces", create);
      setCreate({ name: "", owner_email: "" });
      workspaces.reload();
      toast.success("Workspace created.");
    } catch (e) {
      toast.error(e.message);
    }
  };

  const update = async (id, body) => {
    try {
      await api.patch(`/api/admin/workspaces/${id}`, body);
      workspaces.reload();
      if (selected === id) { members.reload(); activity.reload(); }
      toast.success("Workspace updated.");
    } catch (e) {
      toast.error(e.message);
    }
  };

  const addOrUpdateMember = async (wsId, email, role) => {
    try {
      await api.post(`/api/admin/workspaces/${wsId}/members`, { email, role });
      if (selected === Number(wsId)) { members.reload(); activity.reload(); }
      workspaces.reload();
      toast.success("Workspace member saved.");
    } catch (e) {
      toast.error(e.message);
    }
  };

  const removeMember = async (workspaceId, userId) => {
    if (!window.confirm("Remove this member from the workspace?")) return;
    try {
      await api.del(`/api/admin/workspaces/${workspaceId}/members/${userId}`);
      members.reload();
      workspaces.reload();
      activity.reload();
      toast.success("Member removed.");
    } catch (e) {
      toast.error(e.message);
    }
  };

  const totalDatasets = (workspaces.data || []).reduce((s, w) => s + (w.datasets || 0), 0);
  const totalModels = (workspaces.data || []).reduce((s, w) => s + (w.models || 0), 0);
  const totalRows = (workspaces.data || []).reduce((s, w) => s + (w.total_rows || 0), 0);

  return (
    <div className="stack" style={{ gap: 18 }}>
      <PageHeader title="Workspace Management" subtitle="Provision tenant workspaces, assign owners, control status, review resource usage and manage member permissions." />

      <div className="grid g4">
        <div className="card stat"><div className="label">Total Workspaces</div><div className="value">{(workspaces.data || []).length}</div></div>
        <div className="card stat"><div className="label">Total Datasets</div><div className="value">{totalDatasets}</div></div>
        <div className="card stat"><div className="label">Total Models</div><div className="value">{totalModels}</div></div>
        <div className="card stat"><div className="label">Indexed Rows</div><div className="value">{int(totalRows)}</div></div>
      </div>

      <Card>
        <h3 style={{ marginBottom: 12 }}>Create Workspace</h3>
        <div className="grid g3">
          <Field label="Workspace name"><Input value={create.name} onChange={(e) => setCreate({ ...create, name: e.target.value })} placeholder="e.g. Finance Analytics" /></Field>
          <Field label="Owner email"><Input type="email" value={create.owner_email} onChange={(e) => setCreate({ ...create, owner_email: e.target.value })} placeholder="owner@company.com" /></Field>
          <div style={{ alignSelf: "end" }}><Button variant="primary" icon={Building2} disabled={!create.name || !create.owner_email} onClick={createWorkspace}>Create workspace</Button></div>
        </div>
      </Card>

      <Card pad={false}>
        <div className="card-head"><h3>Platform Workspaces</h3></div>
        <div className="card-body">{workspaces.loading ? <Loading /> :
          <div className="table-wrap"><table>
            <thead><tr><th>Name</th><th>Owner</th><th>Status</th><th>Members</th><th>Datasets</th><th>Experiments</th><th>Models</th><th>Rows</th><th /></tr></thead>
            <tbody>{(workspaces.data || []).map((w) => <tr key={w.id} style={selected === w.id ? { background: "var(--brand-soft)" } : {}}>
              <td><Input defaultValue={w.name} onBlur={(e) => e.target.value.trim() && e.target.value !== w.name && update(w.id, { name: e.target.value.trim() })} aria-label={`Workspace name ${w.id}`} style={{ minWidth: 160 }} /></td>
              <td>
                <select className="select" style={{ minWidth: 170, padding: "5px 8px" }} value={w.owner_id}
                  onChange={(e) => update(w.id, { owner_id: Number(e.target.value) })} aria-label={`Owner for ${w.name}`}>
                  {(users.data || []).map((u) => <option key={u.id} value={u.id}>{u.email}</option>)}
                </select>
              </td>
              <td>
                <select className="select" style={{ width: 120, padding: "5px 8px" }} value={w.status}
                  onChange={(e) => update(w.id, { status: e.target.value })} aria-label={`Status ${w.name}`}>
                  <option value="active">active</option><option value="suspended">suspended</option>
                </select>
              </td>
              <td>{w.members}</td><td>{w.datasets}</td><td>{w.experiments ?? 0}</td><td>{w.models}</td><td>{int(w.total_rows || 0)}</td>
              <td><Button size="sm" onClick={() => setSelected(w.id)}>Inspect</Button></td>
            </tr>)}</tbody>
          </table></div>}</div>
      </Card>

      <Card>
        <h3 style={{ marginBottom: 12 }}>Add Workspace Member</h3>
        <div className="grid g3">
          <Field label="Workspace"><Select value={member.workspace_id || workspaces.data?.[0]?.id} onChange={(v) => setMember({ ...member, workspace_id: v })} options={(workspaces.data || []).map((w) => ({ value: w.id, label: w.name }))} /></Field>
          <Field label="Member email"><Input type="email" value={member.email} onChange={(e) => setMember({ ...member, email: e.target.value })} placeholder="analyst@company.com" /></Field>
          <Field label="Workspace role"><Select value={member.role} onChange={(v) => setMember({ ...member, role: v })} options={["manager", "analyst", "viewer"]} /></Field>
        </div>
        <div style={{ marginTop: 12 }}>
          <Button variant="primary" icon={UserPlus} disabled={!member.email} onClick={() => {
            const wsId = member.workspace_id || workspaces.data?.[0]?.id;
            if (wsId) addOrUpdateMember(wsId, member.email, member.role).then(() => setMember({ ...member, email: "" }));
          }}>Add member</Button>
        </div>
      </Card>

      {selected && activeWs && <div className="grid g2">
        <Card>
          <div className="row between" style={{ marginBottom: 10 }}>
            <h3>Members — {activeWs.name}</h3>
            <Badge tone={activeWs.status === "active" ? "ok" : "high"}>{activeWs.status}</Badge>
          </div>
          {members.loading ? <Loading /> : members.data?.length ? (
            <div className="table-wrap"><table>
              <thead><tr><th>Name</th><th>Email</th><th>Role</th><th /></tr></thead>
              <tbody>{members.data.map((m) => (
                <tr key={m.user_id}>
                  <td>{m.name}</td>
                  <td>{m.email}</td>
                  <td>
                    {m.user_id === activeWs.owner_id ? <Badge tone="brand">owner</Badge> : (
                      <select className="select" style={{ width: 110, padding: "4px 6px" }} value={m.role}
                        onChange={(e) => addOrUpdateMember(selected, m.email, e.target.value)}>
                        {["manager", "analyst", "viewer"].map((r) => <option key={r}>{r}</option>)}
                      </select>
                    )}
                  </td>
                  <td style={{ textAlign: "right" }}>
                    {m.user_id !== activeWs.owner_id && <Button size="sm" variant="danger" onClick={() => removeMember(selected, m.user_id)}>Remove</Button>}
                  </td>
                </tr>
              ))}</tbody>
            </table></div>
          ) : <Alert tone="info">No explicit members assigned yet (only the owner has access).</Alert>}
        </Card>
        <Card>
          <h3 style={{ marginBottom: 10 }}>Workspace Activity</h3>
          {activity.loading ? <Loading /> : (
            <DataTable rows={(activity.data || []).map((a) => ({
              when: timeAgo(a.created_at), action: a.action, resource: a.resource || "–",
            }))} empty="No recent workspace activity." />
          )}
        </Card>
      </div>}
      {users.error && <Alert tone="danger">{users.error.message}</Alert>}
    </div>
  );
}
