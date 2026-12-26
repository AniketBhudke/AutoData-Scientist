import { useMemo, useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import {
  Activity, Building2, ChevronDown, ClipboardList, KeyRound, LayoutDashboard,
  LogOut, Menu, Moon, Radar, Settings, ShieldCheck, Sun, UserCircle, Users, X,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useTheme } from "../context/ThemeContext";
import CommandPalette from "./CommandPalette";
import NotificationBell from "./NotificationBell";

const ADMIN_NAV = [
  ["Administration", [
    ["/admin/dashboard", "Overview", LayoutDashboard],
    ["/admin/users", "User Management", Users],
    ["/admin/workspaces", "Workspace Management", Building2],
    ["/admin/permissions", "Role & Permissions", KeyRound],
  ]],
  ["Governance", [
    ["/admin/governance", "Model Governance", ClipboardList],
    ["/admin/audit", "Security & Audit Logs", ShieldCheck],
  ]],
  ["System Management", [
    ["/admin/health", "System Health", Activity],
    ["/admin/settings", "Platform Settings", Settings],
  ]],
];

export default function AdminLayout() {
  const { user, logout } = useAuth();
  const { toggle: toggleTheme, isDark } = useTheme();
  const [menu, setMenu] = useState(false);
  const [drawer, setDrawer] = useState(false);
  const navigate = useNavigate();

  const paletteItems = useMemo(() => [
    ...ADMIN_NAV.flatMap(([group, items]) => items.map(([to, label, icon]) => ({ to, label, group, icon }))),
    { to: "/admin/profile", label: "My Profile & 2FA", group: "Account", icon: UserCircle },
    { to: "/status", label: "Public System Status", group: "System Management", icon: Activity },
  ], []);

  const handleLogout = async () => {
    await logout();
    navigate("/", { replace: true });
  };

  return (
    <div className="shell shell-admin">
      {drawer && <div className="drawer-backdrop" onClick={() => setDrawer(false)} />}
      <aside className={`sidebar sidebar-admin ${drawer ? "open" : ""}`} aria-label="Admin navigation">
        <div className="brand row between">
          <div className="row" style={{ gap: 10 }}>
            <div className="brand-mark"><Radar size={19} color="#fff" /></div>
            <div>
              <div style={{ lineHeight: 1.1 }}>IntelliPulse AI</div>
              <div className="brand-sub">Admin Console</div>
            </div>
          </div>
          <button className="icon-btn mobile-only" onClick={() => setDrawer(false)} aria-label="Close navigation"><X size={18} /></button>
        </div>
        {ADMIN_NAV.map(([group, items]) => (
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
        <NavLink to="/admin/profile" onClick={() => setDrawer(false)} className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
          <UserCircle size={17} />My Profile
        </NavLink>
        <button className="nav-link nav-btn" onClick={handleLogout}>
          <LogOut size={17} />Logout
        </button>
        <div className="side-foot"><ShieldCheck size={14} style={{ verticalAlign: -2 }} /> Enterprise Administration</div>
      </aside>
      <div className="main">
        <header className="topbar topbar-admin">
          <button className="icon-btn mobile-only" onClick={() => setDrawer(true)} aria-label="Open navigation"><Menu size={20} /></button>
          <div className="row" style={{ gap: 10 }}>
            <span className="badge admin-pill"><ShieldCheck size={13} /> Admin Control Center</span>
            <span className="muted small hide-sm">Platform administration &amp; governance</span>
          </div>
          <div className="grow" />
          <CommandPalette items={paletteItems} extraHint="Jump to admin pages, governance, audit logs…" />
          <button className="btn btn-ghost btn-sm" onClick={toggleTheme} aria-label="Toggle theme" title="Toggle light/dark mode">
            {isDark ? <Sun size={18} /> : <Moon size={18} />}
          </button>
          <NotificationBell />
          <div style={{ position: "relative" }}>
            <button className="row btn btn-ghost" onClick={() => setMenu(!menu)} aria-haspopup="menu" aria-expanded={menu}>
              <span className="avatar avatar-admin">{user.name.slice(0, 1).toUpperCase()}</span>
              <span style={{ textAlign: "left", lineHeight: 1.2 }} className="hide-sm">
                <b style={{ display: "block", fontSize: ".88rem" }}>{user.name}</b>
                <span className="muted small">Administrator</span>
              </span>
              <ChevronDown size={15} />
            </button>
            {menu && <div className="menu" role="menu">
              <div className="small muted" style={{ padding: "6px 10px", borderBottom: "1px solid var(--line)", marginBottom: 4 }}>{user.email}</div>
              <button onClick={() => { setMenu(false); navigate("/admin/profile"); }}><UserCircle size={15} />My Profile</button>
              <button onClick={() => { setMenu(false); navigate("/admin/settings"); }}><Settings size={15} />Platform Settings</button>
              <button onClick={handleLogout}><LogOut size={15} />Sign out</button>
            </div>}
          </div>
        </header>
        <main className="content"><Outlet /></main>
      </div>
    </div>
  );
}
