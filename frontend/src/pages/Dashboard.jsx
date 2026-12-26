import { useState } from "react";
import { Link } from "react-router-dom";
import { FlaskConical, MessageSquareText, Pin, RotateCcw, Sparkles } from "lucide-react";
import { api } from "../api/client";
import { useDatasets } from "../context/DatasetContext";
import { useChat } from "../context/ChatContext";
import { useToast } from "../context/ToastContext";
import useAsync from "../lib/useAsync";
import { AutoChart } from "../components/charts";
import { Alert, Badge, Button, Card, Field, Input, Select, SkeletonGrid, Stat } from "../components/ui";
import { fmtValue, int } from "../lib/format";

const SECTION = (id) => (/^(trend|volume|seasonality)/.test(id) ? "Trends" : /^(hist_)/.test(id) ? "Distributions" : /^(scatter|heatmap)/.test(id) ? "Relationships" : /^missing/.test(id) ? "Data health" : "Segments");
const SECTIONS = ["All", "Trends", "Segments", "Distributions", "Relationships", "Data health"];

export default function Dashboard() {
  const { active } = useDatasets();
  const { setOpen } = useChat();
  const toast = useToast();
  const [section, setSection] = useState("All");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [filterCol, setFilterCol] = useState("");
  const [filterVal, setFilterVal] = useState("");

  const { data, error, loading } = useAsync(
    () => api.get(`/api/datasets/${active.id}/dashboard`, {
      date_from: dateFrom || undefined,
      date_to: dateTo || undefined,
      filter_col: filterCol && filterVal ? filterCol : undefined,
      filter_val: filterCol && filterVal ? filterVal : undefined,
    }),
    [active.id, dateFrom, dateTo, filterCol, filterVal],
  );

  const pinChart = async (spec) => {
    try {
      await api.post("/api/pins", { dataset_id: active.id, title: spec.title, chart_spec: spec });
      toast.success(`Pinned "${spec.title}" to your board.`);
    } catch (e) {
      toast.error(e.message);
    }
  };

  const resetFilters = () => { setDateFrom(""); setDateTo(""); setFilterCol(""); setFilterVal(""); };
  const opts = data?.filter_options;
  const catCols = opts ? Object.keys(opts.categoricals || {}) : [];
  const catVals = filterCol && opts?.categoricals?.[filterCol] ? opts.categoricals[filterCol] : [];

  if (error) return <Alert tone="danger">Could not build the dashboard: {error.message}</Alert>;
  const charts = (data?.charts || []).filter((c) => section === "All" || SECTION(c.id) === section);

  return (
    <div className="stack" style={{ gap: 20 }}>
      <div className="hero row between wrap">
        <div>
          <p className="small" style={{ letterSpacing: ".1em", textTransform: "uppercase", color: "#5eead4" }}>Auto-generated dashboard</p>
          <h1 style={{ margin: "4px 0" }}>{active.name}</h1>
          <p>
            {int(data?.filtered ? data?.kpis?.[0]?.value ?? 0 : active.row_count)}
            {data?.filtered ? ` of ${int(data.total_rows_unfiltered)} filtered` : ""} records · {active.col_count} columns · {data ? `${data.charts.length} charts` : "analysing…"}
          </p>
        </div>
        <div className="row wrap">
          <Link className="btn" to="/boards"><Pin size={16} /> Pinned Board</Link>
          <Link className="btn" to="/ml"><FlaskConical size={16} /> Train a model</Link>
          <Button variant="primary" icon={Sparkles} onClick={() => setOpen(true)}>Ask the AI analyst</Button>
        </div>
      </div>

      {opts && (opts.date_column || catCols.length > 0) && (
        <Card>
          <div className="row wrap" style={{ alignItems: "flex-end", gap: 12 }}>
            {opts.date_column && <>
              <div style={{ width: 160 }}><Field label="From date"><Input type="date" value={dateFrom} min={opts.date_min || undefined} max={opts.date_max || undefined} onChange={(e) => setDateFrom(e.target.value)} /></Field></div>
              <div style={{ width: 160 }}><Field label="To date"><Input type="date" value={dateTo} min={opts.date_min || undefined} max={opts.date_max || undefined} onChange={(e) => setDateTo(e.target.value)} /></Field></div>
            </>}
            {catCols.length > 0 && <>
              <div style={{ width: 170 }}><Field label="Segment column"><Select value={filterCol} onChange={(v) => { setFilterCol(v); setFilterVal(""); }} placeholder="All segments" options={catCols} /></Field></div>
              {filterCol && <div style={{ width: 170 }}><Field label="Value"><Select value={filterVal} onChange={setFilterVal} placeholder="Any value" options={catVals} /></Field></div>}
            </>}
            {(dateFrom || dateTo || filterCol) && <Button icon={RotateCcw} onClick={resetFilters}>Reset</Button>}
            {data?.filtered && <Badge tone="brand">Filtered</Badge>}
          </div>
        </Card>
      )}

      {loading ? <><div className="grid g5">{Array.from({ length: 5 }).map((_, i) => <div key={i} className="skeleton" style={{ height: 92 }} />)}</div><SkeletonGrid /></> : (
        <>
          <div className="grid g5" style={{ gridTemplateColumns: `repeat(${Math.min(data.kpis.length, 6)}, minmax(0,1fr))` }}>
            {data.kpis.map((k) => <Stat key={k.label} label={k.label} value={fmtValue(k.value, k.format)} hint={k.hint} tone={k.format === "percent" ? (k.value >= 0 ? "up" : "down") : ""} />)}
          </div>
          {data.insights?.length > 0 && (
            <Card>
              <div className="row between"><h3><Sparkles size={16} style={{ verticalAlign: -2, color: "#0f8b8d" }} /> What stands out</h3>
                <Link to="/assistant" className="small row" style={{ gap: 4 }}><MessageSquareText size={14} /> Ask a follow-up</Link></div>
              <div style={{ marginTop: 8 }}>{data.insights.map((t, i) => <div className="insight" key={i}><span className="badge brand">{i + 1}</span><span>{t}</span></div>)}</div>
            </Card>
          )}
          <div className="chips" role="tablist" aria-label="Chart sections">
            {SECTIONS.map((s) => <button key={s} className="chip" role="tab" aria-selected={section === s} onClick={() => setSection(s)} style={section === s ? { background: "var(--brand)", color: "#fff", borderColor: "var(--brand)" } : {}}>{s}</button>)}
          </div>
          <div className="grid g2">
            {charts.map((c) => (
              <div key={c.id} className={c.span === 2 ? "span2" : ""} style={{ position: "relative" }}>
                <AutoChart spec={c} />
                <button
                  type="button"
                  className="btn btn-ghost btn-sm pin-btn"
                  title="Pin chart to board"
                  aria-label={`Pin ${c.title}`}
                  onClick={() => pinChart(c)}
                >
                  <Pin size={14} />
                </button>
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
