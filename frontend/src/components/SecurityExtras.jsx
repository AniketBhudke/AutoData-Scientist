import { useState } from "react";
import { Copy, Key, Mail, ShieldCheck, Trash2 } from "lucide-react";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useConfirm } from "../context/ConfirmContext";
import { useToast } from "../context/ToastContext";
import useAsync from "../lib/useAsync";
import { Alert, Badge, Button, Card, Field, Input, Loading, Select } from "./ui";
import { timeAgo } from "../lib/format";

export function TwoFactorCard() {
  const toast = useToast();
  const status = useAsync(() => api.get("/api/auth/2fa/status"), []);
  const [setup, setSetup] = useState(null);
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);

  const startSetup = async () => {
    try { setSetup(await api.post("/api/auth/2fa/setup")); }
    catch (e) { toast.error(e.message); }
  };

  const enable = async () => {
    setBusy(true);
    try {
      await api.post("/api/auth/2fa/enable", { code });
      setSetup(null); setCode(""); status.reload();
      toast.success("Two-factor authentication enabled.");
    } catch (e) { toast.error(e.message); } finally { setBusy(false); }
  };

  const disable = async () => {
    setBusy(true);
    try {
      await api.post("/api/auth/2fa/disable", { code });
      setCode(""); status.reload();
      toast.success("Two-factor authentication disabled.");
    } catch (e) { toast.error(e.message); } finally { setBusy(false); }
  };

  return (
    <Card>
      <div className="row between" style={{ marginBottom: 12 }}>
        <h3><ShieldCheck size={16} style={{ verticalAlign: -2 }} /> Two-Factor Authentication (TOTP)</h3>
        <Badge tone={status.data?.enabled ? "ok" : "archived"}>{status.data?.enabled ? "Enabled" : "Off"}</Badge>
      </div>
      {status.loading ? <Loading /> : status.data?.enabled ? (
        <div className="stack">
          <p className="muted small">Your account requires a 6-digit authenticator code on sign in. Enter a current code to disable 2FA.</p>
          <div className="row wrap">
            <div style={{ width: 180 }}><Input value={code} onChange={(e) => setCode(e.target.value)} placeholder="123456" maxLength={6} /></div>
            <Button variant="danger" loading={busy} disabled={code.length < 6} onClick={disable}>Disable 2FA</Button>
          </div>
        </div>
      ) : setup ? (
        <div className="stack">
          <Alert tone="info">Add this secret key to Google Authenticator, Authy, or 1Password, then enter the 6-digit code to activate.</Alert>
          <div className="mini-stat row between">
            <code className="mono">{setup.secret}</code>
            <Button size="sm" icon={Copy} onClick={() => { navigator.clipboard?.writeText(setup.secret); toast.success("Secret copied."); }}>Copy</Button>
          </div>
          <div className="row wrap">
            <div style={{ width: 180 }}><Input value={code} onChange={(e) => setCode(e.target.value)} placeholder="6-digit code" maxLength={6} /></div>
            <Button variant="primary" loading={busy} disabled={code.length < 6} onClick={enable}>Verify &amp; Enable</Button>
          </div>
        </div>
      ) : (
        <div className="row between wrap">
          <p className="muted small">Protect your account with time-based one-time codes (RFC 6238).</p>
          <Button variant="primary" onClick={startSetup}>Set up 2FA</Button>
        </div>
      )}
    </Card>
  );
}

export function ApiKeysCard() {
  const toast = useToast();
  const confirm = useConfirm();
  const keys = useAsync(() => api.get("/api/keys"), []);
  const [name, setName] = useState("");
  const [createdKey, setCreatedKey] = useState(null);

  const create = async () => {
    try {
      const res = await api.post("/api/keys", { name });
      setCreatedKey(res.api_key); setName(""); keys.reload();
      toast.success("API key generated. Copy it now — it won't be shown again.");
    } catch (e) { toast.error(e.message); }
  };

  const revoke = async (k) => {
    if (!await confirm({ title: "Revoke API key", message: `Revoke "${k.name}" (${k.key_prefix}…)?`, confirmLabel: "Revoke" })) return;
    try { await api.del(`/api/keys/${k.id}`); keys.reload(); toast.success("API key revoked."); }
    catch (e) { toast.error(e.message); }
  };

  return (
    <Card>
      <h3 style={{ marginBottom: 10 }}><Key size={16} style={{ verticalAlign: -2 }} /> Scoped API Keys</h3>
      <div className="row wrap" style={{ marginBottom: 12 }}>
        <div className="grow"><Input value={name} onChange={(e) => setName(e.target.value)} placeholder="Key label (e.g. BI Dashboard Export)" /></div>
        <Button variant="primary" disabled={name.length < 2} onClick={create}>Generate key</Button>
      </div>
      {createdKey && (
        <Alert tone="warn">
          <div className="row between wrap" style={{ gap: 10 }}>
            <span>Copy now: <code className="mono">{createdKey}</code></span>
            <Button size="sm" icon={Copy} onClick={() => { navigator.clipboard?.writeText(createdKey); toast.success("Key copied."); }}>Copy</Button>
          </div>
        </Alert>
      )}
      {keys.loading ? <Loading /> : (keys.data || []).length > 0 && (
        <div className="table-wrap" style={{ marginTop: 12 }}><table>
          <thead><tr><th>Name</th><th>Prefix</th><th>Status</th><th>Created</th><th /></tr></thead>
          <tbody>{keys.data.map((k) => (
            <tr key={k.id}>
              <td><b>{k.name}</b></td>
              <td className="mono">{k.key_prefix}…</td>
              <td><Badge tone={k.is_active ? "ok" : "archived"}>{k.is_active ? "Active" : "Revoked"}</Badge></td>
              <td className="small muted">{timeAgo(k.created_at)}</td>
              <td style={{ textAlign: "right" }}>{k.is_active && <Button size="sm" variant="danger" icon={Trash2} onClick={() => revoke(k)}>Revoke</Button>}</td>
            </tr>
          ))}</tbody>
        </table></div>
      )}
    </Card>
  );
}

export function WorkspaceInvitesCard() {
  const { user } = useAuth();
  const toast = useToast();
  const workspaces = useAsync(() => api.get(user.role === "admin" ? "/api/admin/workspaces" : "/api/workspaces/mine"), [user.role]);
  const invites = useAsync(() => api.get("/api/invites"), []);
  const [form, setForm] = useState({ workspace_id: "", email: "", role: "viewer" });
  const [acceptToken, setAcceptToken] = useState("");
  const [lastToken, setLastToken] = useState(null);

  const send = async () => {
    const wsId = form.workspace_id || workspaces.data?.[0]?.id;
    if (!wsId) return;
    try {
      const res = await api.post("/api/invites", { workspace_id: Number(wsId), email: form.email, role: form.role });
      setLastToken(res.invite_token);
      setForm({ ...form, email: "" });
      invites.reload();
      toast.success("Workspace invitation created.");
    } catch (e) { toast.error(e.message); }
  };

  const accept = async () => {
    try {
      await api.post("/api/invites/accept", { token: acceptToken.trim() });
      setAcceptToken("");
      invites.reload();
      toast.success("Invitation accepted! Refresh or switch workspace to see shared datasets.");
    } catch (e) { toast.error(e.message); }
  };

  return (
    <Card>
      <h3 style={{ marginBottom: 12 }}><Mail size={16} style={{ verticalAlign: -2 }} /> Workspace Invitations</h3>
      <div className="grid g3">
        <Field label="Workspace"><Select value={form.workspace_id || workspaces.data?.[0]?.id} onChange={(v) => setForm({ ...form, workspace_id: v })} options={(workspaces.data || []).map((w) => ({ value: w.id, label: w.name }))} /></Field>
        <Field label="Invitee email"><Input type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} placeholder="colleague@company.com" /></Field>
        <Field label="Role"><Select value={form.role} onChange={(v) => setForm({ ...form, role: v })} options={["manager", "analyst", "viewer"]} /></Field>
      </div>
      <div className="row wrap" style={{ marginTop: 10 }}>
        <Button variant="primary" disabled={!form.email} onClick={send}>Send invitation</Button>
      </div>
      {lastToken && <div style={{ marginTop: 10 }}><Alert tone="info">Shareable invite token: <code className="mono">{lastToken}</code></Alert></div>}
      <div className="row wrap" style={{ marginTop: 14, paddingTop: 12, borderTop: "1px solid var(--line)" }}>
        <div className="grow"><Input value={acceptToken} onChange={(e) => setAcceptToken(e.target.value)} placeholder="Paste an invite token you received to join a workspace…" /></div>
        <Button disabled={acceptToken.length < 16} onClick={accept}>Accept Invite</Button>
      </div>
      {(invites.data || []).length > 0 && (
        <div className="table-wrap" style={{ marginTop: 12 }}><table>
          <thead><tr><th>Workspace</th><th>Email</th><th>Role</th><th>Status</th><th>Expires</th></tr></thead>
          <tbody>{invites.data.map((i) => (
            <tr key={i.id}>
              <td>{i.workspace_name}</td><td>{i.email}</td><td><Badge>{i.role}</Badge></td>
              <td><Badge tone={i.accepted ? "ok" : "staging"}>{i.accepted ? "Accepted" : "Pending"}</Badge></td>
              <td className="small muted">{new Date(i.expires_at).toLocaleDateString()}</td>
            </tr>
          ))}</tbody>
        </table></div>
      )}
    </Card>
  );
}
