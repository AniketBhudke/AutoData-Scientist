import { useMemo, useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import {
  Activity, BarChart3, CalendarClock, ChevronDown, Database, Eye, FileText, FlaskConical,
  Home, LayoutDashboard, Lightbulb, LogOut, Menu, MessageSquareText, Moon, Pin, Radar,
  Search, Settings, ShieldCheck, Siren, Sparkles, Sun, Wand2, X,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useDatasets } from "../context/DatasetContext";
import { useChat } from "../context/ChatContext";
import { useTheme } from "../context/ThemeContext";
import ChatWidget from "./ChatWidget";
import CommandPalette from "./CommandPalette";
import NotificationBell from "./NotificationBell";
import { Select } from "./ui";

const USER_NAV = [
  ["Workspace", [
    ["/dashboard", "Dashboard", Home],
    ["/datasets", "Datasets", Database],
    ["/dataset-dashboard", "Dataset Dashboard", LayoutDashboard],
    ["/boards", "Pinned Board", Pin],
  ]],
  ["Data Intelligence", [
    ["/quality", "Data Quality", ShieldCheck],
    ["/explore", "Exploration", Search],
  ]],
  ["Machine Learning", [
    ["/ml", "ML Studio", FlaskConical],
    ["/predictions", "Predictions", Wand2],
    ["/anomalies", "Anomaly Center", Siren],
    ["/monitor", "Model Monitor", Activity],
  ]],
  ["AI Intelligence", [
    ["/assistant", "AI Assistant", MessageSquareText],
    ["/recommendations", "Recommendations", Lightbulb],
  ]],
  ["Reporting", [
    ["/reports", "Reports", FileText],
    ["/schedules", "Schedules", CalendarClock],
  ]],
];

export default function UserLayout() {
  const { user, logout, isViewer } = useAuth();
  const { workspaces, workspaceId, selectWorkspace, datasets, activeId, select } = useDatasets();
  const { setOpen, open } = useChat();
  const { toggle: toggleTheme, isDark } = useTheme();
  const [menu, setMenu] = useState(false);
  const [drawer, setDrawer] = useState(false);
  const navigate = useNavigate();

  const paletteItems = useMemo(() => [
    ...USER_NAV.flatMap(([group, items]) => items.map(([to, label, icon]) => ({ to, label, group, icon }))),
    ...datasets.map((d) => ({ id: `ds-${d.id}`, label: `Switch dataset: ${d.name}`, group: "Datasets", icon: Database, action: () => { select(d.id); navigate("/dataset-dashboard"); } })),
    { to: "/settings", label: "Settings, 2FA & API Keys", group: "Account", icon: Settings },
  ], [datasets, select, navigate]);

  const handleLogout = async () => {
    await logout();
    navigate("/", { replace: true });
  };

  return (
    <div className="shell">
      {drawer && <div className="drawer-backdrop" onClick={() => setDrawer(false)} />}
      <aside className={`sidebar ${drawer ? "open" : ""}`} aria-label="Analytics navigation">
        <div className="brand row between">
          <div className="row" style={{ gap: 10 }}>
            <div className="brand-mark"><Radar size={19} color="#fff" /></div>
            <div>
              <div style={{ lineHeight: 1.1 }}>IntelliPulse AI</div>
              <div className="brand-sub">Analytics Studio</div>
            </div>
          </div>
          <button className="icon-btn mobile-only" onClick={() => setDrawer(false)} aria-label="Close navigation"><X size={18} /></button>
        </div>
        {USER_NAV.map(([group, items]) => (
          <div key={group}>
            <div className="nav-group">{group}</div>
            {items.map(([to, label, Icon]) => (
              <NavLink key={to} to={to} onClick={() => setDrawer(false)} className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
                <Icon size={17} />{label}
              </NavLink>
            ))}
          </div>
        ))}
        <div className="nav-group">Account</div>
        <NavLink to="/settings" onClick={() => setDrawer(false)} className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
          <Settings size={17} />Settings
        </NavLink>
        <button className="nav-link nav-btn" onClick={handleLogout}>
          <LogOut size={17} />Logout
        </button>
        <div className="side-foot"><BarChart3 size={14} style={{ verticalAlign: -2 }} /> Predictive analytics &amp; decision support</div>
      </aside>
      <div className="main">
        <header className="topbar">
          <button className="icon-btn mobile-only" onClick={() => setDrawer(true)} aria-label="Open navigation"><Menu size={20} /></button>
          {workspaces.length > 1 && (
            <div style={{ width: 170 }} className="hide-sm">
              <Select aria-label="Workspace filter" value={workspaceId ?? ""} onChange={selectWorkspace} placeholder="All workspaces" options={workspaces.map((w) => ({ value: w.id, label: w.name }))} />
            </div>
          )}
          <div style={{ width: 250, maxWidth: "42vw" }}>
            {datasets.length > 0
              ? <Select aria-label="Active dataset" value={activeId} onChange={(v) => select(Number(v))} options={datasets.map((d) => ({ value: d.id, label: `${d.name}  ·  ${d.row_count.toLocaleString("en-IN")} rows` }))} />
              : <span className="muted small">No dataset selected</span>}
          </div>
          {isViewer && <span className="badge medium hide-sm"><Eye size={12} /> Read-only</span>}
          <div className="grow" />
          <CommandPalette items={paletteItems} extraHint="Jump to pages, switch datasets, toggle theme…" />
          {datasets.length > 0 && <button className="btn btn-sm" onClick={() => setOpen(!open)}><Sparkles size={15} color="#0f8b8d" /><span className="hide-sm">Ask AI</span></button>}
          <button className="btn btn-ghost btn-sm" onClick={toggleTheme} aria-label="Toggle theme" title="Toggle light/dark mode">
            {isDark ? <Sun size={18} /> : <Moon size={18} />}
          </button>
          <NotificationBell />
          <div style={{ position: "relative" }}>
            <button className="row btn btn-ghost" onClick={() => setMenu(!menu)} aria-haspopup="menu" aria-expanded={menu}>
              <span className="avatar">{user.name.slice(0, 1).toUpperCase()}</span>
              <span style={{ textAlign: "left", lineHeight: 1.2 }} className="hide-sm">
                <b style={{ display: "block", fontSize: ".88rem" }}>{user.name}</b>
                <span className="muted small" style={{ textTransform: "capitalize" }}>{user.role}</span>
              </span>
              <ChevronDown size={15} />
            </button>
            {menu && <div className="menu" role="menu">
              <div className="small muted" style={{ padding: "6px 10px", borderBottom: "1px solid var(--line)", marginBottom: 4 }}>{user.email}</div>
              <button onClick={() => { setMenu(false); navigate("/settings"); }}><Settings size={15} />Settings</button>
              <button onClick={handleLogout}><LogOut size={15} />Sign out</button>
            </div>}
          </div>
        </header>
        <main className="content"><Outlet /></main>
      </div>
      <ChatWidget />
    </div>
  );
}
