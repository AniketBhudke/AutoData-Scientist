import { Link } from "react-router-dom";
import { Activity, ArrowRight, BarChart3, Bot, FlaskConical, Radar, ShieldCheck, Sparkles } from "lucide-react";

const FEATURES = [
  [BarChart3, "Instant Auto-Dashboards", "Upload any CSV, Excel, or JSON and get up to 19+ interactive charts, KPIs, and cross-filters automatically."],
  [FlaskConical, "AutoML & Explainable AI", "Cross-validated classification, regression, forecasting, and clustering with feature attribution and drift monitoring."],
  [Bot, "Validated Text-to-SQL AI", "Ask questions in plain English backed by RAG data dictionaries and strict read-only SQL validation."],
  [ShieldCheck, "Enterprise Governance", "Completely isolated Admin Control Center, RBAC permissions, model deployment approvals, 2FA, and audit logs."],
  [Sparkles, "Evidence-Based Insights", "Every anomaly alert and business recommendation cites measured statistics — zero hallucinated metrics."],
  [Activity, "Scheduled Automation", "Recurring PDF/Excel executive digests, drift checks, pinned chart boards, and scoped API keys."],
];

export default function LandingPage() {
  return (
    <div className="landing">
      <header className="landing-nav">
        <div className="row" style={{ gap: 10 }}>
          <div className="brand-mark"><Radar size={19} color="#fff" /></div>
          <b style={{ fontSize: "1.1rem", color: "var(--ink)" }}>IntelliPulse AI</b>
        </div>
        <div className="row" style={{ gap: 10 }}>
          <Link to="/status" className="btn btn-ghost btn-sm">System Status</Link>
          <Link to="/login" className="btn btn-primary btn-sm">Sign in <ArrowRight size={14} /></Link>
        </div>
      </header>

      <section className="landing-hero">
        <span className="badge brand">Enterprise AI Analytics Platform</span>
        <h1>Turn raw data into governed decisions you can trust.</h1>
        <p>One unified SaaS platform with an independent <b>Admin Control Center</b> for security &amp; governance and an <b>AI Analytics Studio</b> for teams, ML engineers, and executives.</p>
        <div className="row wrap" style={{ justifyContent: "center", gap: 12, marginTop: 10 }}>
          <Link to="/login" className="btn btn-primary" style={{ padding: "12px 22px" }}>Launch Workspace <ArrowRight size={16} /></Link>
          <Link to="/status" className="btn" style={{ padding: "12px 22px" }}>View Live Status</Link>
        </div>
      </section>

      <section className="landing-grid">
        {FEATURES.map(([Icon, title, desc]) => (
          <div className="card card-pad" key={title}>
            <div className="brand-mark" style={{ width: 38, height: 38, marginBottom: 12 }}><Icon size={18} color="#fff" /></div>
            <h3>{title}</h3>
            <p className="muted small" style={{ marginTop: 6 }}>{desc}</p>
          </div>
        ))}
      </section>

      <footer className="landing-foot">
        <span className="muted small">IntelliPulse AI · Enterprise Predictive Analytics &amp; Decision Support</span>
        <Link to="/status" className="small">Platform Status</Link>
      </footer>
    </div>
  );
}
