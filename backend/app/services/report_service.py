"""Automated report generation: PDF (ReportLab), Excel (OpenPyXL via pandas) and CSV."""
import io
from datetime import datetime, timezone

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from reportlab.lib import colors  # noqa: E402
from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet  # noqa: E402
from reportlab.lib.units import cm  # noqa: E402
from reportlab.platypus import Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle  # noqa: E402
from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.models import Anomaly, Dataset, Experiment, Recommendation  # noqa: E402
from app.services import dataset_service  # noqa: E402

INK, TEAL = "#12263A", "#0F8B8D"


def gather(db: Session, ds: Dataset) -> dict:
    df, ver = dataset_service.load_df(db, ds)
    profile = dataset_service.ensure_profile(db, ds, ver, df)
    exps = list(db.scalars(select(Experiment).where(Experiment.dataset_id == ds.id).order_by(Experiment.id.desc()).limit(10)))
    anoms = list(db.scalars(select(Anomaly).where(Anomaly.dataset_id == ds.id).order_by(Anomaly.anomaly_score.desc()).limit(200)))
    recs = list(db.scalars(select(Recommendation).where(Recommendation.dataset_id == ds.id, Recommendation.status != "rejected")))
    return {"ds": ds, "df": df, "profile": profile, "experiments": exps, "anomalies": anoms, "recs": recs, "version": ver}


def _fig_bytes(fig) -> io.BytesIO:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return buf


def _chart_missing(profile):
    cols = sorted(profile["quality"]["columns_with_missing"], key=lambda c: -c["missing_pct"])[:12]
    if not cols:
        return None
    fig, ax = plt.subplots(figsize=(6.5, 2.8))
    ax.barh([c["column"] for c in cols][::-1], [c["missing_pct"] for c in cols][::-1], color=TEAL)
    ax.set_xlabel("% missing"); ax.set_title("Missing values by column", color=INK)
    return _fig_bytes(fig)


def _chart_corr(profile):
    c = profile["correlations"]
    if len(c["columns"]) < 2:
        return None
    fig, ax = plt.subplots(figsize=(5, 4))
    im = ax.imshow(c["matrix"], cmap="RdBu_r", vmin=-1, vmax=1)
    ax.set_xticks(range(len(c["columns"]))); ax.set_xticklabels(c["columns"], rotation=60, ha="right", fontsize=7)
    ax.set_yticks(range(len(c["columns"]))); ax.set_yticklabels(c["columns"], fontsize=7)
    fig.colorbar(im, ax=ax, shrink=0.8); ax.set_title("Correlation matrix", color=INK)
    return _fig_bytes(fig)


def _chart_trend(profile):
    ts = profile.get("time_series") or []
    if len(ts) < 3:
        return None
    fig, ax = plt.subplots(figsize=(6.5, 2.8))
    ax.plot([t["period"] for t in ts], [t["value"] for t in ts], color=TEAL, lw=2)
    ax.set_title(f"{profile['overview']['main_measure']} over time", color=INK)
    step = max(1, len(ts) // 8)
    ax.set_xticks(range(0, len(ts), step)); ax.set_xticklabels([ts[i]["period"] for i in range(0, len(ts), step)], rotation=45, ha="right", fontsize=7)
    return _fig_bytes(fig)


def _chart_importance(exp):
    imp = (exp.importance or [])[:10]
    if not imp:
        return None
    fig, ax = plt.subplots(figsize=(6.5, 2.8))
    ax.barh([i["feature"] for i in imp][::-1], [i["importance"] for i in imp][::-1], color=INK)
    ax.set_title(f"Feature importance - {exp.target}", color=INK)
    return _fig_bytes(fig)


def executive_summary(ctx: dict) -> list[str]:
    p, ds = ctx["profile"], ctx["ds"]
    lines = [f"Dataset '{ds.name}' contains {p['overview']['rows']:,} records and {p['overview']['columns']} features "
             f"with a data-quality score of {p['quality']['quality_score']}/100."]
    lines += p["insights"][1:4]
    if ctx["experiments"]:
        e = ctx["experiments"][0]
        head = ", ".join(f"{k}={v:.3f}" for k, v in (e.metrics or {}).items() if isinstance(v, float) and k in ("f1", "roc_auc", "rmse", "r2", "mae", "silhouette", "mape"))
        lines.append(f"Latest model: {e.model_type} ({e.task_type}{', target ' + e.target if e.target else ''}) - {head}.")
    if ctx["anomalies"]:
        lines.append(f"{len(ctx['anomalies'])} anomalous records are under review.")
    if ctx["recs"]:
        lines.append(f"{len(ctx['recs'])} evidence-based recommendations were generated.")
    return lines


def _table(data, widths=None, header=True):
    t = Table(data, colWidths=widths, repeatRows=1 if header else 0)
    st = [("FONTSIZE", (0, 0), (-1, -1), 8), ("VALIGN", (0, 0), (-1, -1), "TOP"),
          ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#C9D3D8"))]
    if header:
        st += [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(INK)), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white)]
    t.setStyle(TableStyle(st))
    return t


def build_pdf(ctx: dict, path: str) -> None:
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=styles["Heading1"], textColor=colors.HexColor(INK))
    h2 = ParagraphStyle("h2", parent=styles["Heading2"], textColor=colors.HexColor(TEAL))
    body = ParagraphStyle("b", parent=styles["BodyText"], fontSize=9, leading=13)
    small = ParagraphStyle("s", parent=body, fontSize=8, textColor=colors.grey)
    doc = SimpleDocTemplate(path, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=1.8 * cm, bottomMargin=1.8 * cm,
                            title=f"IntelliPulse AI report - {ctx['ds'].name}")
    p, ds, S = ctx["profile"], ctx["ds"], []

    def sec(title, n):
        S.append(Paragraph(f"{n}. {title}", h2))

    S += [Paragraph("IntelliPulse AI", h1), Paragraph(f"Analytical report: {ds.name}", styles["Heading3"]),
          Paragraph(f"Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC · dataset version {ctx['version'].version}", small), Spacer(1, 10)]
    sec("Executive summary", 1)
    S += [Paragraph("• " + l, body) for l in executive_summary(ctx)]
    sec("Dataset overview", 2)
    ov = p["overview"]
    S.append(_table([["Records", f"{ov['rows']:,}"], ["Features", ov["columns"]], ["Numeric / categorical", f"{ov['numeric_columns']} / {ov['categorical_columns']}"],
                     ["Date columns", ", ".join(ov["datetime_columns"]) or "-"], ["Identifier columns", ", ".join(ov["identifier_columns"]) or "-"]],
                    [5 * cm, 11 * cm], header=False))
    sec("Data quality assessment", 3)
    q = p["quality"]
    S.append(_table([["Quality score", f"{q['quality_score']}/100"], ["Missing cells", f"{q['missing_cells']:,} ({q['missing_pct']}%)"],
                     ["Duplicate rows", f"{q['duplicate_rows']:,} ({q['duplicate_pct']}%)"], ["Invalid rows", q["invalid_rows"]]], [5 * cm, 11 * cm], header=False))
    img = _chart_missing(p)
    if img:
        S += [Spacer(1, 6), Image(img, width=14 * cm, height=6 * cm)]
    for i in q["issues"][:8]:
        S.append(Paragraph(f"• {i['column']}: {i['type'].replace('_', ' ')} ({i['count']:,})" + (f" - {i['note']}" if i.get("note") else ""), body))
    S.append(PageBreak())
    sec("Exploratory data analysis", 4)
    for i in p["insights"]:
        S.append(Paragraph("• " + i, body))
    for fn in (_chart_trend, _chart_corr):
        img = fn(p)
        if img:
            S += [Spacer(1, 6), Image(img, width=13 * cm if fn is _chart_corr else 14 * cm, height=10 * cm if fn is _chart_corr else 6 * cm)]
    sec("Statistical findings", 5)
    rows = [["Column", "Mean", "Median", "Std", "Min", "Max", "Outliers %"]] + [
        [n["column"], f"{n['mean']:,.2f}", f"{n['median']:,.2f}", f"{n['std']:,.2f}", f"{n['min']:,.2f}", f"{n['max']:,.2f}", n["outlier_pct"]]
        for n in p["numeric"][:15] if "mean" in n]
    if len(rows) > 1:
        S.append(_table(rows))
    S.append(PageBreak())
    sec("Machine learning performance", 6)
    if not ctx["experiments"]:
        S.append(Paragraph("No models have been trained yet.", body))
    for e in ctx["experiments"][:3]:
        S.append(Paragraph(f"<b>{e.task_type.title()}</b> · {e.model_type} · target: {e.target or 'n/a'}", body))
        lb = [[r["model"], *(f"{r.get(k):.3f}" if isinstance(r.get(k), (int, float)) else "-" for k in
              (("cv_f1", "cv_roc_auc") if e.task_type == "classification" else ("cv_rmse", "cv_r2") if e.task_type == "regression"
               else ("rmse", "mape") if e.task_type == "forecasting" else ("silhouette", "n_clusters")))] for r in (e.leaderboard or [])[:7]]
        hdr = {"classification": ["Model", "CV F1", "CV ROC-AUC"], "regression": ["Model", "CV RMSE", "CV R2"],
               "forecasting": ["Model", "RMSE", "MAPE %"], "clustering": ["Model", "Silhouette", "Clusters"]}[e.task_type]
        S.append(_table([hdr] + lb))
        img = _chart_importance(e)
        if img:
            S += [Spacer(1, 4), Image(img, width=13 * cm, height=5.6 * cm)]
        for n in (e.notes or [])[:3]:
            S.append(Paragraph("• " + n, small))
    sec("Prediction results", 7)
    fc = next((e for e in ctx["experiments"] if e.task_type == "forecasting"), None)
    if fc and fc.metrics.get("forecast"):
        S.append(_table([["Period", "Forecast", "Lower", "Upper"]] + [[f["date"], f"{f['forecast']:,.0f}", f"{f['lower']:,.0f}", f"{f['upper']:,.0f}"] for f in fc.metrics["forecast"]]))
    else:
        S.append(Paragraph("See the Predictions page for individual and batch predictions.", body))
    sec("Anomaly detection findings", 8)
    if ctx["anomalies"]:
        S.append(_table([["Row", "Severity", "Score", "Why flagged"]] + [
            [a.record_id, a.severity, f"{a.anomaly_score:.3f}", Paragraph(a.explanation["reasons"][0].get("text", "")[:140], small)] for a in ctx["anomalies"][:10]],
            [1.5 * cm, 2 * cm, 1.8 * cm, 11.5 * cm]))
    else:
        S.append(Paragraph("No anomaly run has been executed.", body))
    sec("AI recommendations", 9)
    for r in ctx["recs"][:10]:
        S.append(Paragraph(f"<b>[{r.priority.upper()}] {r.title}</b> - {r.recommendation}", body))
        S += [Paragraph("&nbsp;&nbsp;– " + a, small) for a in (r.actions or [])[:4]]
        S.append(Paragraph(f"<i>{r.caveat}</i>", small))
    doc.build(S)


def build_excel(ctx: dict, path: str) -> None:
    p = ctx["profile"]
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        pd.DataFrame([{"metric": k, "value": str(v)} for k, v in {**p["overview"], **{k: v for k, v in p["quality"].items() if not isinstance(v, (list, dict))}}.items()]).to_excel(xw, sheet_name="Overview", index=False)
        pd.DataFrame(ctx["ds"].schema_json or []).drop(columns=["examples"], errors="ignore").to_excel(xw, sheet_name="Schema", index=False)
        pd.DataFrame(p["quality"]["columns_with_missing"]).to_excel(xw, sheet_name="Missing values", index=False)
        pd.DataFrame([{k: v for k, v in n.items() if k not in ("hist", "outlier_bounds")} for n in p["numeric"]]).to_excel(xw, sheet_name="Numeric stats", index=False)
        pd.DataFrame(p["correlations"]["top_pairs"]).to_excel(xw, sheet_name="Correlations", index=False)
        pd.DataFrame([{"experiment": e.id, "task": e.task_type, "target": e.target, "model": e.model_type,
                       **{k: v for k, v in (e.metrics or {}).items() if isinstance(v, (int, float))}} for e in ctx["experiments"]]).to_excel(xw, sheet_name="Models", index=False)
        pd.DataFrame([{"row": a.record_id, "severity": a.severity, "score": a.anomaly_score, "status": a.status,
                       "reason": a.explanation["reasons"][0].get("text", "")} for a in ctx["anomalies"]]).to_excel(xw, sheet_name="Anomalies", index=False)
        pd.DataFrame([{"priority": r.priority, "title": r.title, "observation": r.recommendation, "actions": " | ".join(r.actions or []),
                       "status": r.status} for r in ctx["recs"]]).to_excel(xw, sheet_name="Recommendations", index=False)


def build_csv(ctx: dict, path: str, section: str) -> None:
    p = ctx["profile"]
    if section == "schema":
        df = pd.DataFrame(ctx["ds"].schema_json or []).drop(columns=["examples"], errors="ignore")
    elif section == "anomalies":
        df = pd.DataFrame([{"row": a.record_id, "severity": a.severity, "score": a.anomaly_score, "status": a.status, **(a.row_data or {})} for a in ctx["anomalies"]])
    elif section == "recommendations":
        df = pd.DataFrame([{"priority": r.priority, "title": r.title, "observation": r.recommendation, "actions": " | ".join(r.actions or [])} for r in ctx["recs"]])
    elif section == "data":
        df = ctx["df"]
    else:
        df = pd.DataFrame([{k: v for k, v in n.items() if k not in ("hist", "outlier_bounds")} for n in p["numeric"]])
    df.to_csv(path, index=False)
