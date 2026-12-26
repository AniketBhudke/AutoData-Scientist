import { useEffect, useState } from "react";
import { Save, Shield } from "lucide-react";
import { api } from "../api/client";
import { useToast } from "../context/ToastContext";
import useAsync from "../lib/useAsync";
import { Alert, Badge, Button, Card, Field, Input, Loading, PageHeader, Textarea } from "../components/ui";

const CATEGORIES = [
  ["uploads", "Upload Limits & Allowed Extensions"],
  ["security", "Security, Password Policy & Sessions"],
  ["rate_limits", "API Rate Limiting"],
  ["application", "Application & Maintenance Mode"],
  ["ai", "AI Provider Configuration (Read-only Secrets Protected)"],
];

export default function AdminPlatformSettings() {
  const toast = useToast();
  const remote = useAsync(() => api.get("/api/admin/settings"), []);
  const [form, setForm] = useState({});
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!remote.data) return;
    const init = {};
    Object.entries(remote.data).forEach(([k, meta]) => {
      init[k] = meta.type === "list" && Array.isArray(meta.value) ? meta.value.join(", ") : meta.value;
    });
    setForm(init);
  }, [remote.data]);

  const save = async () => {
    setSaving(true);
    try {
      const payload = {};
      Object.entries(remote.data).forEach(([k, meta]) => {
        if (meta.is_sensitive || meta.category === "ai") return;
        payload[k] = meta.type === "number" ? Number(form[k]) : form[k];
      });
      await api.patch("/api/admin/settings", { settings: payload });
      remote.reload();
      toast.success("Platform settings saved & audited.");
    } catch (e) {
      toast.error(e.message);
    } finally {
      setSaving(false);
    }
  };

  if (remote.loading) return <Loading label="Loading platform configuration…" />;
  if (remote.error) return <Alert tone="danger">{remote.error.message}</Alert>;

  return (
    <div className="stack" style={{ gap: 18 }}>
      <PageHeader
        title="Platform Settings"
        subtitle="Manage persistent platform limits, security policies, rate limits and maintenance mode. Sensitive secrets remain protected."
        actions={<Button variant="primary" icon={Save} loading={saving} onClick={save}>Save settings</Button>}
      />

      {CATEGORIES.map(([catKey, catTitle]) => {
        const items = Object.values(remote.data || {}).filter((m) => m.category === catKey);
        if (!items.length) return null;
        return (
          <Card key={catKey}>
            <div className="row between" style={{ marginBottom: 14 }}>
              <h3>{catTitle}</h3>
              {catKey === "ai" && <Badge tone="brand"><Shield size={12} /> Protected</Badge>}
            </div>
            <div className="grid g2">
              {items.map((item) => {
                const disabled = item.is_sensitive || catKey === "ai";
                if (item.type === "boolean") {
                  return (
                    <label key={item.key} className="row between mini-stat" style={{ cursor: disabled ? "default" : "pointer" }}>
                      <div>
                        <b className="small" style={{ textTransform: "capitalize" }}>{item.key.replace(/_/g, " ")}</b>
                        <div className="muted small">{item.description}</div>
                      </div>
                      <input
                        type="checkbox"
                        checked={Boolean(form[item.key])}
                        disabled={disabled}
                        onChange={(e) => setForm({ ...form, [item.key]: e.target.checked })}
                      />
                    </label>
                  );
                }
                if (item.key === "maintenance_message") {
                  return (
                    <div className="span2" key={item.key}>
                      <Field label={item.key.replace(/_/g, " ")} hint={item.description}>
                        <Textarea value={form[item.key] ?? ""} onChange={(e) => setForm({ ...form, [item.key]: e.target.value })} />
                      </Field>
                    </div>
                  );
                }
                return (
                  <Field key={item.key} label={item.key.replace(/_/g, " ")} hint={item.description}>
                    <Input
                      type={item.type === "number" ? "number" : "text"}
                      min={item.min}
                      max={item.max}
                      disabled={disabled}
                      value={form[item.key] ?? ""}
                      onChange={(e) => setForm({ ...form, [item.key]: e.target.value })}
                    />
                  </Field>
                );
              })}
            </div>
          </Card>
        );
      })}
    </div>
  );
}
