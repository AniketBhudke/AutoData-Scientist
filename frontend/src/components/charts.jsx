import { Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, ComposedChart, Legend, Line, LineChart, Pie, PieChart, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis } from "recharts";
import { Lightbulb } from "lucide-react";
import { Card, CardHeader } from "./ui";
import { compact, title as titleCase } from "../lib/format";

export const PALETTE = ["#0f8b8d", "#4f46e5", "#f59e0b", "#ef6a4c", "#16a34a", "#8b5cf6", "#06b6d4", "#64748b"];
const AX = { stroke: "#9fb1bd", fontSize: 11, tickLine: false };
const GRID = <CartesianGrid stroke="#e8eef2" strokeDasharray="3 3" vertical={false} />;
const tipStyle = { borderRadius: 10, border: "1px solid #dde5ea", boxShadow: "0 8px 24px -8px rgba(14,27,42,.25)", fontSize: 12.5 };

const fmtFor = (format) => (format === "percent" ? (v) => `${(v * 100).toFixed(1)}%` : format === "percent_raw" ? (v) => `${Number(v).toFixed(1)}%` : (v) => compact(v));
const shorten = (s, n = 12) => (String(s).length > n ? String(s).slice(0, n - 1) + "…" : s);

export function ChartCard({ title, subtitle, insight, children, className = "", right }) {
  return (
    <Card pad={false} className={`chart-card ${className}`}>
      <CardHeader title={title} subtitle={subtitle} right={right} />
      <div className="card-body">
        {children}
        {insight && <div className="insight-line"><Lightbulb size={14} style={{ flex: "none", marginTop: 2, color: "#d97706" }} /><span>{insight}</span></div>}
      </div>
    </Card>
  );
}

const H = 270;

export function Heatmap({ labels, data }) {
  const color = (v) => (v >= 0 ? `rgba(15,139,141,${0.12 + 0.88 * Math.min(1, v)})` : `rgba(239,106,76,${0.12 + 0.88 * Math.min(1, -v)})`);
  return (
    <div className="heat" style={{ gridTemplateColumns: `minmax(70px,110px) repeat(${labels.length}, minmax(0,1fr))` }} role="img" aria-label="Correlation heatmap">
      <div />
      {labels.map((l) => <div key={l} className="lab" style={{ justifyContent: "center" }} title={l}>{shorten(l, 7)}</div>)}
      {data.map((row, i) => (
        <div key={labels[i]} style={{ display: "contents" }}>
          <div className="lab" title={labels[i]}>{shorten(labels[i], 14)}</div>
          {row.map((v, j) => <div key={j} className="cell" style={{ background: color(v) }} title={`${labels[i]} × ${labels[j]}: ${v.toFixed(2)}`}>{v.toFixed(2)}</div>)}
        </div>
      ))}
    </div>
  );
}

/** Renders any chart spec returned by GET /api/datasets/{id}/dashboard. */
export function AutoChart({ spec }) {
  const fmt = fmtFor(spec.format);
  const colors = spec.tone === "warn" ? ["#d97706"] : PALETTE;
  let body = null;
  const common = { data: spec.data, margin: { top: 8, right: 12, left: 0, bottom: 0 } };
  const tip = <Tooltip contentStyle={tipStyle} formatter={(v, n) => [fmt(v), titleCase(n)]} />;
  switch (spec.type) {
    case "area":
      body = (
        <AreaChart {...common}>
          <defs><linearGradient id={`g-${spec.id}`} x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor={PALETTE[0]} stopOpacity={0.35} /><stop offset="100%" stopColor={PALETTE[0]} stopOpacity={0.02} /></linearGradient></defs>
          {GRID}<XAxis dataKey={spec.x} {...AX} minTickGap={28} /><YAxis {...AX} tickFormatter={fmt} width={52} />{tip}
          <Area type="monotone" dataKey={spec.series[0]} stroke={PALETTE[0]} strokeWidth={2.5} fill={`url(#g-${spec.id})`} />
        </AreaChart>);
      break;
    case "line":
      body = (
        <LineChart {...common}>
          {GRID}<XAxis dataKey={spec.x} {...AX} minTickGap={28} /><YAxis {...AX} tickFormatter={fmt} width={52} />{tip}<Legend iconType="circle" wrapperStyle={{ fontSize: 12 }} />
          {spec.series.map((s, i) => <Line key={s} type="monotone" dataKey={s} stroke={PALETTE[i % PALETTE.length]} strokeWidth={2} dot={false} />)}
        </LineChart>);
      break;
    case "bar": case "histogram":
      body = (
        <BarChart {...common} barCategoryGap={spec.type === "histogram" ? 1 : "22%"}>
          {GRID}<XAxis dataKey={spec.x} {...AX} interval="preserveStartEnd" minTickGap={16} tickFormatter={(v) => shorten(v, 10)} /><YAxis {...AX} tickFormatter={fmt} width={52} />{tip}
          <Bar dataKey={spec.series[0]} fill={colors[0]} radius={spec.type === "histogram" ? [2, 2, 0, 0] : [6, 6, 0, 0]} />
        </BarChart>);
      break;
    case "hbar":
      body = (
        <BarChart {...common} layout="vertical" margin={{ top: 4, right: 16, left: 0, bottom: 0 }} barCategoryGap="20%">
          <CartesianGrid stroke="#e8eef2" strokeDasharray="3 3" horizontal={false} /><XAxis type="number" {...AX} tickFormatter={fmt} /><YAxis type="category" dataKey={spec.x} {...AX} width={120} tickFormatter={(v) => shorten(v, 18)} />{tip}
          <Bar dataKey={spec.series[0]} fill={colors[0]} radius={[0, 6, 6, 0]} />
        </BarChart>);
      break;
    case "donut":
      body = (
        <PieChart>
          <Pie data={spec.data} dataKey="value" nameKey="name" innerRadius={62} outerRadius={98} paddingAngle={2} stroke="none">
            {spec.data.map((_, i) => <Cell key={i} fill={PALETTE[i % PALETTE.length]} />)}
          </Pie>
          <Tooltip contentStyle={tipStyle} formatter={(v) => compact(v)} /><Legend iconType="circle" layout="vertical" align="right" verticalAlign="middle" wrapperStyle={{ fontSize: 12 }} />
        </PieChart>);
      break;
    case "scatter":
      body = (
        <ScatterChart margin={{ top: 8, right: 12, left: 0, bottom: 4 }}>
          <CartesianGrid stroke="#e8eef2" strokeDasharray="3 3" /><XAxis type="number" dataKey="x" name={spec.x} {...AX} tickFormatter={compact} /><YAxis type="number" dataKey="y" name={spec.y} {...AX} tickFormatter={compact} width={52} />
          <Tooltip cursor={{ strokeDasharray: "3 3" }} contentStyle={tipStyle} /><Scatter data={spec.data} fill={PALETTE[1]} fillOpacity={0.55} />
        </ScatterChart>);
      break;
    case "heatmap":
      return <ChartCard title={spec.title} subtitle={spec.subtitle} insight={spec.insight} className={spec.span === 2 ? "span2" : ""}><Heatmap labels={spec.labels} data={spec.data} /></ChartCard>;
    default: return null;
  }
  return (
    <ChartCard title={spec.title} subtitle={spec.subtitle} insight={spec.insight} className={spec.span === 2 ? "span2" : ""}>
      <ResponsiveContainer width="100%" height={H}>{body}</ResponsiveContainer>
    </ChartCard>
  );
}

/** history + backtest + forecast with a prediction interval band */
export function ForecastChart({ history = [], backtest = [], forecast = [], height = 340, label = "Value" }) {
  const map = new Map();
  history.slice(-60).forEach((h) => map.set(h.date, { date: h.date, actual: h.value }));
  backtest.forEach((b) => { const r = map.get(b.date) || { date: b.date }; r.backtest = b.predicted; map.set(b.date, r); });
  forecast.forEach((f) => map.set(f.date, { date: f.date, forecast: f.forecast, band: [f.lower, f.upper] }));
  const data = [...map.values()].sort((a, b) => a.date.localeCompare(b.date));
  return (
    <ResponsiveContainer width="100%" height={height}>
      <ComposedChart data={data} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
        {GRID}<XAxis dataKey="date" {...AX} minTickGap={30} /><YAxis {...AX} tickFormatter={compact} width={56} />
        <Tooltip contentStyle={tipStyle} formatter={(v) => (Array.isArray(v) ? `${compact(v[0])} – ${compact(v[1])}` : compact(v))} /><Legend iconType="circle" wrapperStyle={{ fontSize: 12 }} />
        <Area dataKey="band" name="~95% interval" stroke="none" fill={PALETTE[0]} fillOpacity={0.15} />
        <Line dataKey="actual" name={`Actual ${label}`} stroke="#0e1b2a" strokeWidth={2} dot={false} connectNulls />
        <Line dataKey="backtest" name="Backtest prediction" stroke={PALETTE[2]} strokeDasharray="5 4" dot={false} strokeWidth={2} />
        <Line dataKey="forecast" name="Forecast" stroke={PALETTE[0]} strokeWidth={3} dot={{ r: 3 }} />
      </ComposedChart>
    </ResponsiveContainer>
  );
}

export function ImportanceChart({ items = [], valueKey = "importance", height }) {
  const data = items.slice(0, 12).map((i) => ({ feature: i.feature, value: i[valueKey] }));
  return (
    <ResponsiveContainer width="100%" height={height || Math.max(200, data.length * 30 + 30)}>
      <BarChart data={data} layout="vertical" margin={{ top: 4, right: 16, left: 0, bottom: 0 }} barCategoryGap="22%">
        <CartesianGrid stroke="#e8eef2" strokeDasharray="3 3" horizontal={false} /><XAxis type="number" {...AX} tickFormatter={(v) => Number(v).toPrecision(2)} /><YAxis type="category" dataKey="feature" {...AX} width={130} tickFormatter={(v) => shorten(titleCase(v), 20)} />
        <Tooltip contentStyle={tipStyle} formatter={(v) => Number(v).toFixed(4)} /><Bar dataKey="value" fill={PALETTE[0]} radius={[0, 6, 6, 0]} />
      </BarChart>
    </ResponsiveContainer>
  );
}

export function ContributionChart({ items = [] }) {
  const data = items.map((i) => ({ label: `${i.feature} = ${String(i.value).slice(0, 14)}`, value: i.contribution }));
  return (
    <ResponsiveContainer width="100%" height={Math.max(180, data.length * 32 + 30)}>
      <BarChart data={data} layout="vertical" margin={{ top: 4, right: 16, left: 0, bottom: 0 }} barCategoryGap="22%">
        <CartesianGrid stroke="#e8eef2" strokeDasharray="3 3" horizontal={false} /><XAxis type="number" {...AX} /><YAxis type="category" dataKey="label" {...AX} width={170} />
        <Tooltip contentStyle={tipStyle} formatter={(v) => Number(v).toFixed(4)} />
        <Bar dataKey="value" radius={[4, 4, 4, 4]}>{data.map((d, i) => <Cell key={i} fill={d.value >= 0 ? "#ef6a4c" : "#0f8b8d"} />)}</Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

export function ConfusionMatrix({ matrix, classes }) {
  const max = Math.max(...matrix.flat(), 1);
  return (
    <div className="heat" style={{ gridTemplateColumns: `90px repeat(${classes.length}, minmax(60px, 1fr))`, maxWidth: 420 }}>
      <div />{classes.map((c) => <div key={c} className="lab" style={{ justifyContent: "center" }}>pred {shorten(c, 8)}</div>)}
      {matrix.map((row, i) => (
        <div key={i} style={{ display: "contents" }}>
          <div className="lab">actual {shorten(classes[i], 8)}</div>
          {row.map((v, j) => <div key={j} className="cell" style={{ background: i === j ? `rgba(15,139,141,${0.15 + 0.85 * v / max})` : `rgba(239,106,76,${0.08 + 0.7 * v / max})`, aspectRatio: "2.2", fontSize: "1rem", fontWeight: 650 }}>{v}</div>)}
        </div>
      ))}
    </div>
  );
}

/** Small chart used inside chatbot answers */
export function MiniChart({ spec, rows }) {
  if (!spec || !rows?.length || !(spec.x in rows[0]) || !(spec.y in rows[0])) return null;
  const isLine = spec.type === "line";
  const color = spec.color && spec.color in rows[0];
  if (spec.type === "scatter") return null;
  let data = rows;
  let series = [spec.y];
  if (color) {   // long -> wide so each group becomes a line
    const m = new Map(); const keys = new Set();
    rows.forEach((r) => { const k = String(r[spec.color]); keys.add(k); const o = m.get(r[spec.x]) || { [spec.x]: r[spec.x] }; o[k] = r[spec.y]; m.set(r[spec.x], o); });
    data = [...m.values()]; series = [...keys];
  }
  return (
    <ResponsiveContainer width="100%" height={200}>
      {isLine ? (
        <LineChart data={data} margin={{ top: 6, right: 8, left: 0, bottom: 0 }}>{GRID}<XAxis dataKey={spec.x} {...AX} minTickGap={24} /><YAxis {...AX} tickFormatter={compact} width={46} /><Tooltip contentStyle={tipStyle} formatter={(v) => compact(v)} />
          {color && <Legend iconType="circle" wrapperStyle={{ fontSize: 11 }} />}{series.map((s, i) => <Line key={s} dataKey={s} stroke={PALETTE[i % PALETTE.length]} strokeWidth={2} dot={false} connectNulls />)}</LineChart>
      ) : (
        <BarChart data={data} margin={{ top: 6, right: 8, left: 0, bottom: 0 }}>{GRID}<XAxis dataKey={spec.x} {...AX} tickFormatter={(v) => shorten(v, 9)} /><YAxis {...AX} tickFormatter={compact} width={46} /><Tooltip contentStyle={tipStyle} formatter={(v) => compact(v)} /><Bar dataKey={spec.y} fill={PALETTE[0]} radius={[5, 5, 0, 0]} /></BarChart>
      )}
    </ResponsiveContainer>
  );
}
