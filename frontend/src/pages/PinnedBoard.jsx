import { Link } from "react-router-dom";
import { LayoutDashboard, Pin, Trash2 } from "lucide-react";
import { api } from "../api/client";
import { useConfirm } from "../context/ConfirmContext";
import { useToast } from "../context/ToastContext";
import useAsync from "../lib/useAsync";
import { AutoChart } from "../components/charts";
import { Alert, Button, Card, Empty, Loading, PageHeader } from "../components/ui";
import { timeAgo } from "../lib/format";

export default function PinnedBoard() {
  const toast = useToast();
  const confirm = useConfirm();
  const pins = useAsync(() => api.get("/api/pins"), []);

  const remove = async (pin) => {
    const ok = await confirm({ title: "Unpin chart", message: `Remove "${pin.title}" from your pinned board?`, confirmLabel: "Unpin" });
    if (!ok) return;
    try {
      await api.del(`/api/pins/${pin.id}`);
      pins.reload();
      toast.success("Chart removed from board.");
    } catch (e) {
      toast.error(e.message);
    }
  };

  return (
    <div className="stack" style={{ gap: 18 }}>
      <PageHeader
        title="Pinned Board"
        subtitle="Your curated collection of pinned chart snapshots across datasets."
        actions={<Link className="btn" to="/dataset-dashboard"><LayoutDashboard size={16} /> Browse Dataset Charts</Link>}
      />
      {pins.loading ? <Loading /> : pins.error ? <Alert tone="danger">{pins.error.message}</Alert> : !(pins.data || []).length ? (
        <Card>
          <Empty
            icon={Pin}
            title="No pinned charts yet"
            text="Open any Dataset Dashboard and click the pin icon on a chart to save a snapshot here."
            action={<Link className="btn btn-primary" to="/dataset-dashboard">Open Dataset Dashboard</Link>}
          />
        </Card>
      ) : (
        <div className="grid g2">
          {pins.data.map((p) => (
            <div key={p.id} style={{ position: "relative" }}>
              <AutoChart spec={p.chart_spec} />
              <div className="row" style={{ position: "absolute", top: 12, right: 12, gap: 6 }}>
                <span className="muted small" style={{ background: "var(--card)", padding: "2px 6px", borderRadius: 6 }}>{timeAgo(p.created_at)}</span>
                <Button size="sm" variant="danger" icon={Trash2} aria-label={`Remove ${p.title}`} onClick={() => remove(p)} />
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
