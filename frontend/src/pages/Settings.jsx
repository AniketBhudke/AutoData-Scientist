import { useState } from "react";
import { KeyRound } from "lucide-react";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import useAsync from "../lib/useAsync";
import { Alert, Badge, Button, Card, Field, Input, Loading, PageHeader } from "../components/ui";
import { ApiKeysCard, TwoFactorCard, WorkspaceInvitesCard } from "../components/SecurityExtras";
import { timeAgo } from "../lib/format";

export default function Settings() {
  const { user, refreshUser, isViewer } = useAuth();
  const toast = useToast();
  const sessions = useAsync(() => api.get("/api/auth/sessions"), []);
  const [name, setName] = useState(user.name);
  const [pw, setPw] = useState({ current_password: "", new_password: "", confirm: "" });
  const [saving, setSaving] = useState(false);

  const updateProfile = async (e) => {
    e.preventDefault();
    setSaving(true);
    try {
      await api.patch("/api/auth/me", { name });
      await refreshUser();
      toast.success("Profile updated.");
    } catch (err) {
      toast.error(err.message);
    } finally {
      setSaving(false);
    }
  };

  const changePassword = async (e) => {
    e.preventDefault();
    if (pw.new_password !== pw.confirm) {
      toast.error("New passwords do not match.");
      return;
    }
    try {
      await api.post("/api/auth/change-password", {
        current_password: pw.current_password,
        new_password: pw.new_password,
      });
      setPw({ current_password: "", new_password: "", confirm: "" });
      toast.success("Password updated.");
    } catch (err) {
      toast.error(err.message);
    }
  };

  const revokeSession = async (id) => {
    try {
      await api.post(`/api/auth/sessions/${id}/revoke`);
      sessions.reload();
      toast.success("Session revoked.");
    } catch (err) {
      toast.error(err.message);
    }
  };

  return (
    <div className="stack" style={{ gap: 18 }}>
      <PageHeader title="Account Settings" subtitle="Manage your profile, password and active sessions." />
      {isViewer && <Alert tone="info">Your account has read-only Viewer permissions. Contact your administrator if you need Analyst access to upload datasets or train models.</Alert>}
      <div className="grid g2" style={{ alignItems: "start" }}>
        <Card>
          <div className="row" style={{ gap: 12, marginBottom: 16 }}>
            <span className="avatar" style={{ width: 46, height: 46 }}>{user.name[0]}</span>
            <div>
              <h3>{user.name}</h3>
              <p className="muted small">{user.email} · <Badge tone="brand">{user.role}</Badge></p>
            </div>
          </div>
          <form onSubmit={updateProfile} className="stack">
            <Field label="Display name"><Input value={name} onChange={(e) => setName(e.target.value)} minLength={2} required /></Field>
            <Field label="Email"><Input value={user.email} disabled /></Field>
            <div><Button type="submit" variant="primary" loading={saving}>Save changes</Button></div>
          </form>
        </Card>
        <Card>
          <h3 style={{ marginBottom: 12 }}><KeyRound size={16} style={{ verticalAlign: -2 }} /> Change Password</h3>
          <form onSubmit={changePassword} className="stack">
            <Field label="Current password"><Input type="password" value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} required /></Field>
            <Field label="New password" hint="At least 8 characters with letters and digits."><Input type="password" value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} required minLength={8} /></Field>
            <Field label="Confirm password"><Input type="password" value={pw.confirm} onChange={(e) => setPw({ ...pw, confirm: e.target.value })} required minLength={8} /></Field>
            <div><Button type="submit" variant="primary">Update password</Button></div>
          </form>
        </Card>
      </div>
      <TwoFactorCard />
      <ApiKeysCard />
      <WorkspaceInvitesCard />
      <Card pad={false}>
        <div className="card-head"><h3>Active Sessions</h3></div>
        <div className="card-body">
          {sessions.loading ? <Loading /> : (
            <div className="table-wrap"><table>
              <thead><tr><th>Session</th><th>IP</th><th>Created</th><th>Expires</th><th /></tr></thead>
              <tbody>{(sessions.data || []).map((s) => (
                <tr key={s.id}>
                  <td>#{s.id} {s.is_current && <Badge tone="ok">Current</Badge>}</td>
                  <td className="mono">{s.ip || "–"}</td>
                  <td className="small muted">{timeAgo(s.created_at)}</td>
                  <td className="small muted">{new Date(s.expires_at).toLocaleString()}</td>
                  <td style={{ textAlign: "right" }}>
                    {!s.is_current && <Button size="sm" variant="danger" onClick={() => revokeSession(s.id)}>Revoke</Button>}
                  </td>
                </tr>
              ))}</tbody>
            </table></div>
          )}
        </div>
      </Card>
    </div>
  );
}
