import { Children, cloneElement, isValidElement, useId, useState } from "react";
import { Loader2 } from "lucide-react";

export function Card({ children, className = "", pad = true, ...p }) { return <div className={`card ${pad ? "card-pad" : ""} ${className}`} {...p}>{children}</div>; }
export function CardHeader({ title, subtitle, right }) {
  return <div className="card-head"><div><h3>{title}</h3>{subtitle && <p className="muted small">{subtitle}</p>}</div>{right}</div>;
}
export function PageHeader({ title, subtitle, actions }) {
  return <div className="page-head"><div><h1>{title}</h1>{subtitle && <p>{subtitle}</p>}</div>{actions && <div className="row wrap">{actions}</div>}</div>;
}
export function Stat({ label, value, hint, tone }) {
  return <div className={`card stat ${tone || ""}`}><div className="label">{label}</div><div className="value">{value}</div>{hint && <div className="hint">{hint}</div>}</div>;
}
export function Badge({ children, tone = "" }) { return <span className={`badge ${tone}`}>{children}</span>; }
export function Button({ children, variant = "", size = "", loading, icon: Icon, ...p }) {
  return (
    <button className={`btn ${variant ? "btn-" + variant : ""} ${size ? "btn-" + size : ""}`} disabled={loading || p.disabled} {...p}>
      {loading ? <Loader2 size={16} className="spin-ico" style={{ animation: "spin .8s linear infinite" }} /> : Icon && <Icon size={16} />}{children}
    </button>
  );
}
export const Spinner = () => <span className="spinner" aria-label="Loading" />;
export function Loading({ label = "Loading…" }) { return <div className="row muted" style={{ padding: 28, justifyContent: "center" }}><Spinner /> {label}</div>; }
export function SkeletonGrid({ n = 6, h = 300 }) { return <div className="grid g2">{Array.from({ length: n }).map((_, i) => <div key={i} className="skeleton" style={{ height: h }} />)}</div>; }
export function Empty({ icon: Icon, title, text, action }) {
  return <div className="empty">{Icon && <div className="ico"><Icon size={26} /></div>}<h3>{title}</h3><p>{text}</p>{action && <div style={{ marginTop: 16 }}>{action}</div>}</div>;
}
export function Alert({ tone = "info", icon: Icon, children }) { return <div className={`alert ${tone}`}>{Icon && <Icon size={18} style={{ flex: "none", marginTop: 2 }} />}<div>{children}</div></div>; }
export function Field({ label, children, hint }) {
  const id = useId();   // links the label to its control (accessibility + testability)
  const only = Children.count(children) === 1 && isValidElement(children);
  return <div className="field"><label htmlFor={id}>{label}</label>{only ? cloneElement(children, { id: children.props.id || id }) : children}{hint && <p className="muted small" style={{ marginTop: 4 }}>{hint}</p>}</div>;
}
export const Input = (p) => <input className="input" {...p} />;
export const Textarea = (p) => <textarea className="textarea" {...p} />;
export function Select({ options, value, onChange, placeholder, ...p }) {
  return (
    <select className="select" value={value ?? ""} onChange={(e) => onChange(e.target.value)} {...p}>
      {placeholder !== undefined && <option value="">{placeholder}</option>}
      {options.map((o) => { const v = typeof o === "object" ? o.value : o; const l = typeof o === "object" ? o.label : o; return <option key={v} value={v}>{l}</option>; })}
    </select>
  );
}
export function Tabs({ tabs, initial }) {
  const [cur, setCur] = useState(initial || tabs[0].id);
  const active = tabs.find((t) => t.id === cur) || tabs[0];
  return (
    <div>
      <div className="tabs" role="tablist">{tabs.map((t) => <button key={t.id} role="tab" aria-selected={t.id === cur} className={`tab ${t.id === cur ? "active" : ""}`} onClick={() => setCur(t.id)}>{t.label}</button>)}</div>
      <div>{active.content}</div>
    </div>
  );
}
export function DataTable({ columns, rows, empty = "No rows", maxCell = 36, searchable = false, pageSize = 25, exportName = "" }) {
  const [query, setQuery] = useState("");
  const [sortCol, setSortCol] = useState(null);
  const [sortDir, setSortDir] = useState("asc");
  const [page, setPage] = useState(0);

  if (!rows?.length) return <p className="muted" style={{ padding: 12 }}>{empty}</p>;
  const cols = columns || Object.keys(rows[0]);
  const show = (v) => (v === null || v === undefined ? <span className="muted">–</span> : typeof v === "number" ? (Number.isInteger(v) ? v.toLocaleString("en-IN") : v.toLocaleString("en-IN", { maximumFractionDigits: 4 })) : typeof v === "boolean" ? String(v) : typeof v === "object" ? JSON.stringify(v).slice(0, maxCell) : String(v).length > maxCell ? String(v).slice(0, maxCell) + "…" : String(v));

  const q = query.trim().toLowerCase();
  const filtered = q
    ? rows.filter((r) => cols.some((c) => String(r[c] ?? "").toLowerCase().includes(q)))
    : rows;

  const sorted = sortCol
    ? [...filtered].sort((a, b) => {
        const av = a[sortCol], bv = b[sortCol];
        if (av == null && bv == null) return 0;
        if (av == null) return 1;
        if (bv == null) return -1;
        if (typeof av === "number" && typeof bv === "number") return sortDir === "asc" ? av - bv : bv - av;
        return sortDir === "asc" ? String(av).localeCompare(String(bv)) : String(bv).localeCompare(String(av));
      })
    : filtered;

  const totalPages = Math.max(1, Math.ceil(sorted.length / pageSize));
  const safePage = Math.min(page, totalPages - 1);
  const paged = sorted.slice(safePage * pageSize, safePage * pageSize + pageSize);

  const toggleSort = (c) => {
    if (sortCol === c) setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    else { setSortCol(c); setSortDir("asc"); }
    setPage(0);
  };

  const exportCsv = () => {
    const csv = [
      cols.join(","),
      ...sorted.map((r) => cols.map((c) => JSON.stringify(r[c] ?? "")).join(",")),
    ].join("\n");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    a.download = `${exportName || "export"}.csv`;
    a.click();
  };

  const showToolbar = searchable || exportName || rows.length > 10;
  return (
    <div className="stack-sm">
      {showToolbar && (
        <div className="row between wrap" style={{ gap: 8 }}>
          <input
            className="input"
            style={{ maxWidth: 260, padding: "6px 10px", fontSize: ".84rem" }}
            placeholder="Filter table…"
            value={query}
            onChange={(e) => { setQuery(e.target.value); setPage(0); }}
            aria-label="Filter table rows"
          />
          <div className="row" style={{ gap: 8 }}>
            <span className="muted small">{sorted.length} row(s)</span>
            <button type="button" className="btn btn-sm" onClick={exportCsv}>Export CSV</button>
          </div>
        </div>
      )}
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              {cols.map((c) => (
                <th key={c} style={{ cursor: "pointer", userSelect: "none" }} onClick={() => toggleSort(c)}>
                  {String(c).replace(/_/g, " ")} {sortCol === c ? (sortDir === "asc" ? "▲" : "▼") : ""}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {paged.map((r, i) => <tr key={i}>{cols.map((c) => <td key={c}>{show(r[c])}</td>)}</tr>)}
          </tbody>
        </table>
      </div>
      {totalPages > 1 && (
        <div className="row between small muted">
          <span>Page {safePage + 1} of {totalPages}</span>
          <div className="row" style={{ gap: 6 }}>
            <button type="button" className="btn btn-sm" disabled={safePage === 0} onClick={() => setPage((p) => p - 1)}>Prev</button>
            <button type="button" className="btn btn-sm" disabled={safePage >= totalPages - 1} onClick={() => setPage((p) => p + 1)}>Next</button>
          </div>
        </div>
      )}
    </div>
  );
}
export function ProgressBar({ value }) { return <div className="progress"><div style={{ width: `${Math.max(0, Math.min(100, value))}%` }} /></div>; }
export function SeverityBadge({ s }) { return <Badge tone={s}>{String(s).toUpperCase()}</Badge>; }
