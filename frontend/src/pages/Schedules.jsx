import { useState } from "react";
import { CalendarClock, Pause, Play, Plus, Trash2 } from "lucide-react";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useConfirm } from "../context/ConfirmContext";
import { useDatasets } from "../context/DatasetContext";
import { useToast } from "../context/ToastContext";
import useAsync from "../lib/useAsync";
import { Alert, Badge, Button, Card, Empty, Field, Input, Loading, PageHeader, Select } from "../components/ui";
import { timeAgo } from "../lib/format";

export default function Schedules() {
  const { datasets } = useDatasets();
  const { canWrite } = useAuth();
  const toast = useToast();
  const confirm = useConfirm();
  const jobs = useAsync(() => api.get("/api/schedules"), []);
  const [form, setForm] = useState({ name: "", dataset_id: "", model_id: "", job_type: "report_pdf", cadence: "weekly" });
  const [busyId, setBusyId] = useState(null);

  const selectedDs = form.dataset_id || datasets[0]?.id || "";
  const models = useAsync(() => (selectedDs ? api.get("/api/ml/models", { dataset_id: selectedDs }) : []), [selectedDs]);

  const create = async () => {
    try {
      await api.post("/api/schedules", {
        name: form.name,
        dataset_id: Number(selectedDs),
        model_id: form.job_type === "drift_check" && form.model_id ? Number(form.model_id) : null,
        job_type: form.job_type,
        cadence: form.cadence,
      });
      setForm({ ...form, name: "" });
      jobs.reload();
      toast.success("Schedule created.");
    } catch (e) { toast.error(e.message); }
  };

  const runNow = async (id) => {
    setBusyId(id);
    try {
      const res = await api.post(`/api/schedules/${id}/run`);
      jobs.reload();
      toast.success(res.last_message);
    } catch (e) { toast.error(e.message); } finally { setBusyId(null); }
  };

  const toggle = async (id) => {
    try {
      await api.patch(`/api/schedules/${id}/toggle`);
      jobs.reload();
    } catch (e) { toast.error(e.message); }
  };

  const remove = async (job) => {
    if (!await confirm({ title: "Delete schedule", message: `Delete "${job.name}"?`, confirmLabel: "Delete" })) return;
    try {
      await api.del(`/api/schedules/${job.id}`);
      jobs.reload();
      toast.success("Schedule deleted.");
    } catch (e) { toast.error(e.message); }
  };

  return (
    <div className="stack" style={{ gap: 18 }}>
      <PageHeader title="Automated Schedules" subtitle="Schedule recurring PDF/Excel executive reports and model drift checks with instant in-app notifications." />
      {canWrite && datasets.length > 0 && (
        <Card>
          <h3 style={{ marginBottom: 12 }}>Create Schedule</h3>
          <div className="grid g4">
            <Field label="Schedule name"><Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="Weekly Executive Digest" /></Field>
            <Field label="Dataset"><Select value={selectedDs} onChange={(v) => setForm({ ...form, dataset_id: v, model_id: "" })} options={datasets.map((d) => ({ value: d.id, label: d.name }))} /></Field>
            <Field label="Task type"><Select value={form.job_type} onChange={(v) => setForm({ ...form, job_type: v })} options={[
              { value: "report_pdf", label: "PDF Report" },
              { value: "report_xlsx", label: "Excel Report" },
              { value: "drift_check", label: "Model Drift Check" },
            ]} /></Field>
            <Field label="Cadence"><Select value={form.cadence} onChange={(v) => setForm({ ...form, cadence: v })} options={["daily", "weekly"]} /></Field>
          </div>
          {form.job_type === "drift_check" && (
            <div style={{ maxWidth: 360, marginTop: 12 }}>
              <Field label="Model to monitor"><Select value={form.model_id} onChange={(v) => setForm({ ...form, model_id: v })} placeholder="Select a model…" options={(models.data || []).filter((m) => m.task_type !== "forecasting").map((m) => ({ value: m.id, label: `#${m.id} ${m.name}` }))} /></Field>
            </div>
          )}
          <div style={{ marginTop: 14 }}>
            <Button variant="primary" icon={Plus} disabled={!form.name || !selectedDs || (form.job_type === "drift_check" && !form.model_id)} onClick={create}>Create schedule</Button>
          </div>
        </Card>
      )}
      {!canWrite && <Alert tone="info">Read-only Viewer mode: only Analysts can create or run automated schedules.</Alert>}
      <Card pad={false}>
        <div className="card-head"><h3>Active &amp; Paused Schedules</h3></div>
        <div className="card-body">
          {jobs.loading ? <Loading /> : !(jobs.data || []).length ? (
            <Empty icon={CalendarClock} title="No schedules yet" text="Create your first automated report or drift check above." />
          ) : (
            <div className="table-wrap"><table>
              <thead><tr><th>Name</th><th>Dataset</th><th>Type</th><th>Cadence</th><th>Status</th><th>Last Run</th><th>Result</th><th /></tr></thead>
              <tbody>{jobs.data.map((j) => (
                <tr key={j.id}>
                  <td><b>{j.name}</b></td>
                  <td>{j.dataset_name}</td>
                  <td><Badge>{j.job_type.replace("_", " ")}</Badge></td>
                  <td>{j.cadence}</td>
                  <td><Badge tone={j.is_active ? "ok" : "archived"}>{j.is_active ? "Active" : "Paused"}</Badge></td>
                  <td className="small muted">{j.last_run_at ? timeAgo(j.last_run_at) : "Never"}</td>
                  <td className="small">
                    {j.last_status ? <Badge tone={j.last_status === "success" ? "ok" : "high"}>{j.last_status}</Badge> : "–"}
                    {j.last_message && <div className="muted" style={{ fontSize: ".75rem" }}>{j.last_message}</div>}
                  </td>
                  <td style={{ textAlign: "right" }}>
                    {canWrite && <div className="row" style={{ gap: 6, justifyContent: "flex-end" }}>
                      <Button size="sm" variant="primary" icon={Play} loading={busyId === j.id} onClick={() => runNow(j.id)}>Run now</Button>
                      <Button size="sm" icon={Pause} onClick={() => toggle(j.id)} aria-label="Toggle pause" />
                      <Button size="sm" variant="danger" icon={Trash2} onClick={() => remove(j)} aria-label="Delete schedule" />
                    </div>}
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
