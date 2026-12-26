import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Bell, CheckCheck } from "lucide-react";
import { api } from "../api/client";
import { timeAgo } from "../lib/format";

export default function NotificationBell() {
  const [open, setOpen] = useState(false);
  const [data, setData] = useState({ unread_count: 0, items: [] });
  const ref = useRef(null);
  const navigate = useNavigate();

  const load = () => {
    api.get("/api/notifications", { limit: 20 }).then(setData).catch(() => {});
  };

  useEffect(() => {
    load();
    const id = setInterval(load, 30000);
    return () => clearInterval(id);
  }, []);

  useEffect(() => {
    const onDoc = (e) => {
      if (ref.current && !ref.current.contains(e.target)) setOpen(false);
    };
    document.addEventListener("mousedown", onDoc);
    return () => document.removeEventListener("mousedown", onDoc);
  }, []);

  const readAll = async () => {
    await api.post("/api/notifications/read-all").catch(() => {});
    load();
  };

  const clickItem = async (item) => {
    if (!item.is_read) {
      await api.post(`/api/notifications/${item.id}/read`).catch(() => {});
      load();
    }
    setOpen(false);
    if (item.link) navigate(item.link);
  };

  return (
    <div ref={ref} style={{ position: "relative" }}>
      <button className="btn btn-ghost btn-sm" onClick={() => { setOpen(!open); if (!open) load(); }} aria-label="Notifications" style={{ position: "relative" }}>
        <Bell size={18} />
        {data.unread_count > 0 && <span className="bell-dot">{data.unread_count > 9 ? "9+" : data.unread_count}</span>}
      </button>
      {open && (
        <div className="notif-panel" role="menu">
          <div className="row between" style={{ padding: "10px 12px", borderBottom: "1px solid var(--line)" }}>
            <b className="small">Notifications ({data.unread_count} unread)</b>
            {data.unread_count > 0 && (
              <button className="btn btn-ghost btn-sm" onClick={readAll} style={{ padding: "2px 6px", fontSize: ".75rem" }}>
                <CheckCheck size={13} /> Mark all read
              </button>
            )}
          </div>
          <div style={{ maxHeight: 340, overflowY: "auto" }}>
            {!data.items.length ? (
              <div className="muted small" style={{ padding: 20, textAlign: "center" }}>You&apos;re all caught up.</div>
            ) : data.items.map((n) => (
              <button key={n.id} className={`notif-item ${n.is_read ? "" : "unread"}`} onClick={() => clickItem(n)}>
                <div className="row between" style={{ width: "100%", gap: 8 }}>
                  <b className="small">{n.title}</b>
                  <span className="muted" style={{ fontSize: ".7rem" }}>{timeAgo(n.created_at)}</span>
                </div>
                <span className="muted small" style={{ textAlign: "left" }}>{n.message}</span>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
