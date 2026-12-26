export const nf = new Intl.NumberFormat("en-IN");
export function compact(v, digits = 1) {
  if (v === null || v === undefined || Number.isNaN(v)) return "–";
  const a = Math.abs(v);
  if (a >= 1e9) return (v / 1e9).toFixed(digits) + "B";
  if (a >= 1e7) return (v / 1e7).toFixed(digits) + "Cr";   // Indian numbering is friendlier for INR data
  if (a >= 1e6) return (v / 1e6).toFixed(digits) + "M";
  if (a >= 1e3) return (v / 1e3).toFixed(digits) + "K";
  return Number.isInteger(v) ? String(v) : v.toFixed(2);
}
export const int = (v) => (v === null || v === undefined ? "–" : nf.format(Math.round(v)));
export const pct = (v, d = 1) => (v === null || v === undefined ? "–" : `${v >= 0 ? "" : ""}${v.toFixed(d)}%`);
export const signed = (v, d = 1) => (v === null || v === undefined ? "–" : `${v >= 0 ? "+" : ""}${v.toFixed(d)}%`);
export const num = (v, d = 3) => (v === null || v === undefined ? "–" : Number(v).toFixed(d));
export const title = (s) => String(s || "").replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
export const fmtValue = (v, kind) => {
  switch (kind) {
    case "int": return int(v);
    case "score": return `${v}/100`;
    case "percent": return signed(v);
    case "compact": return compact(v);
    default: return typeof v === "number" ? compact(v) : String(v);
  }
};
export function timeAgo(iso) {
  const d = new Date(iso.endsWith("Z") ? iso : iso + "Z");
  const s = Math.max(1, Math.round((Date.now() - d.getTime()) / 1000));
  if (s < 60) return `${s}s ago`;
  if (s < 3600) return `${Math.round(s / 60)}m ago`;
  if (s < 86400) return `${Math.round(s / 3600)}h ago`;
  return d.toLocaleDateString();
}
