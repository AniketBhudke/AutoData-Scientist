import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { CornerDownLeft, Moon, Search, Sun } from "lucide-react";
import { useTheme } from "../context/ThemeContext";

export default function CommandPalette({ items = [], extraHint = "Type to jump to any page or action…" }) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [idx, setIdx] = useState(0);
  const inputRef = useRef(null);
  const navigate = useNavigate();
  const { toggle, isDark } = useTheme();

  useEffect(() => {
    const onKey = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setOpen((v) => !v);
        setQuery("");
        setIdx(0);
      } else if (e.key === "Escape") {
        setOpen(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  useEffect(() => {
    if (open) setTimeout(() => inputRef.current?.focus(), 20);
  }, [open]);

  const all = useMemo(() => [
    ...items,
    { id: "toggle-theme", label: isDark ? "Switch to Light Mode" : "Switch to Dark Mode", group: "Preferences", icon: isDark ? Sun : Moon, action: toggle },
  ], [items, isDark, toggle]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return all;
    return all.filter((i) => i.label.toLowerCase().includes(q) || (i.group || "").toLowerCase().includes(q));
  }, [all, query]);

  const run = (item) => {
    setOpen(false);
    if (item.action) item.action();
    else if (item.to) navigate(item.to);
  };

  const onKeyDown = (e) => {
    if (e.key === "ArrowDown") { e.preventDefault(); setIdx((i) => Math.min(filtered.length - 1, i + 1)); }
    if (e.key === "ArrowUp") { e.preventDefault(); setIdx((i) => Math.max(0, i - 1)); }
    if (e.key === "Enter" && filtered[idx]) { e.preventDefault(); run(filtered[idx]); }
  };

  return (
    <>
      <button className="btn btn-sm hide-sm" onClick={() => { setOpen(true); setQuery(""); setIdx(0); }} aria-label="Open command palette">
        <Search size={14} /> Search <span className="kbd">Ctrl+K</span>
      </button>
      {open && (
        <div className="modal-backdrop" onClick={() => setOpen(false)}>
          <div className="palette-card" onClick={(e) => e.stopPropagation()} role="dialog" aria-modal="true" aria-label="Command palette">
            <div className="palette-input">
              <Search size={17} className="muted" />
              <input ref={inputRef} value={query} onChange={(e) => { setQuery(e.target.value); setIdx(0); }} onKeyDown={onKeyDown} placeholder={extraHint} />
              <span className="kbd">Esc</span>
            </div>
            <div className="palette-list">
              {!filtered.length ? (
                <div className="muted small" style={{ padding: 18, textAlign: "center" }}>No matching commands.</div>
              ) : filtered.map((item, i) => {
                const Icon = item.icon;
                return (
                  <button key={item.id || item.to || item.label} className={`palette-item ${i === idx ? "active" : ""}`}
                    onMouseEnter={() => setIdx(i)} onClick={() => run(item)}>
                    <span className="row" style={{ gap: 10 }}>
                      {Icon && <Icon size={15} />}
                      <span>{item.label}</span>
                    </span>
                    <span className="row" style={{ gap: 8 }}>
                      <span className="muted small">{item.group}</span>
                      {i === idx && <CornerDownLeft size={13} className="muted" />}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      )}
    </>
  );
}
