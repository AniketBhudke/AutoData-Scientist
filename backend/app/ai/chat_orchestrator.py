"""Chatbot brain: intent routing -> (RAG | Text-to-SQL | analytics tool | model explanation | anomalies) -> grounded answer."""
import re

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import analytics_tools, prompt_templates as P, rag_pipeline
from app.ai.llm_service import get_llm, safe_complete
from app.ai.sql_validator import SQLValidationError
from app.ai.text_to_sql import _col_score, _tokens, answer_with_sql
from app.core.utils import to_jsonable
from app.models import Anomaly, Dataset, Experiment

INTENTS = [
    ("anomalies", r"\b(unusual|anomal\w*|suspicious|fraud\w*|abnormal)\b"),
    ("forecast", r"\b(predict|forecast|projection|project|next (month|week|quarter|year|period))\b"),
    ("model_explain", r"\b(important features?|feature importance|affect\w* the prediction|drivers?|which features?|why .*(churn|predict|model))"),
    ("explain_change", r"\bwhy\b.*\b(decreas\w*|declin\w*|drop\w*|fell|fall\w*|down|increas\w*|grew|growth|change\w*|lower|higher)\b"),
    ("correlation", r"\b(correlat\w*|relationship between|related to)\b"),
    ("missing", r"\b(missing|duplicate\w*|null|data quality|dirty|clean)\b"),
    ("describe", r"\b(summar\w*|describe|overview|tell me about|what is in|what's in|about this dataset)\b"),
    ("outliers", r"\b(outliers?|extreme values?)\b"),
    ("rag", r"\b(what does .* mean|definition|data dictionary|columns?|fields?|schema|what data)\b"),
]


def classify(question: str) -> str:
    ql = question.lower()
    for name, pat in INTENTS:
        if re.search(pat, ql):
            if name == "rag" and re.search(r"\b(total|sum|average|highest|lowest|how many|count)\b", ql):
                continue
            return name
    return "sql"


def _rows(df: pd.DataFrame, n=200) -> tuple[list[str], list[dict]]:
    return list(df.columns), to_jsonable(df.head(n).to_dict(orient="records"))


def _chart_for(df: pd.DataFrame) -> dict | None:
    if df is None or df.empty or df.shape[1] < 2 or len(df) < 2:
        return None
    first = df.columns[0]
    nums = [c for c in df.columns[1:] if pd.api.types.is_numeric_dtype(df[c])]
    if not nums:
        return None
    is_time = first in ("month", "year", "day", "week") or bool(re.match(r"^\d{4}(-\d{2})?", str(df[first].iloc[0])))
    return {"type": "line" if is_time else "bar", "x": first, "y": nums[0], "title": f"{nums[0]} by {first}"}


def _template_answer(question: str, df: pd.DataFrame) -> str:
    if df.empty:
        return "The query returned no rows - the filters may be too strict."
    cols = list(df.columns)
    if len(df) == 1 and len(cols) == 1:
        v = df.iloc[0, 0]
        return f"{cols[0].replace('_', ' ').capitalize()}: {v:,.2f}" if isinstance(v, (int, float)) and not isinstance(v, bool) else f"{cols[0]}: {v}"
    num = next((c for c in cols if pd.api.types.is_numeric_dtype(df[c])), None)
    if cols[0] in ("month", "year", "day", "week") and num:
        hi, lo = df.loc[df[num].idxmax()], df.loc[df[num].idxmin()]
        ch = f" The latest period changed {100 * (df[num].iloc[-1] - df[num].iloc[-2]) / df[num].iloc[-2]:+.1f}% versus the previous one." if len(df) > 1 and df[num].iloc[-2] else ""
        return f"{num.replace('_', ' ').capitalize()} peaks in {hi[cols[0]]} ({hi[num]:,.0f}) and is lowest in {lo[cols[0]]} ({lo[num]:,.0f}).{ch}"
    if num and len(df) >= 1:
        top = df.iloc[0]
        s = f"{top[cols[0]]} ranks first with {num.replace('_', ' ')} of {top[num]:,.2f}."
        if len(df) > 1:
            tot = df[num].sum()
            s += f" It represents {100 * top[num] / tot:.1f}% of the {len(df)} listed groups." if tot else ""
        return s
    return f"Returned {len(df)} rows."


def _llm_answer(question: str, sql: str, df: pd.DataFrame, chunks: list[dict]) -> str | None:
    if get_llm().is_offline:
        return None
    ctx = "\n".join(rag_pipeline.sanitize_chunk(c["content"], 300) for c in chunks[:3])
    return safe_complete(P.ANSWER_SYSTEM, P.ANSWER_USER.format(question=question, sql=sql, result=df.head(25).to_csv(index=False), context=ctx))


def handle(db: Session, ds: Dataset, df: pd.DataFrame, question: str, profile: dict | None = None) -> dict:
    schema = ds.schema_json or []
    intent = classify(question)
    chunks = rag_pipeline.retrieve(db, ds, question, k=4)
    sources = [{"title": c["title"], "kind": c["kind"], "score": round(c["score"], 3)} for c in chunks]
    out = {"intent": intent, "sources": sources, "sql": None, "columns": [], "rows": [], "chart": None, "answer": ""}
    toks = _tokens(question)
    nums = [c["name"] for c in schema if c["semantic_type"] == "numeric"]
    try:
        if intent == "sql":
            r = answer_with_sql(question, df, schema, ds.table_name, chunks)
            res = r["df"]
            out["sql"], out["reasoning"], out["sql_mode"] = r["sql"], r["reasoning"], r["mode"]
            out["columns"], out["rows"] = _rows(res)
            out["chart"] = _chart_for(res)
            out["answer"] = _llm_answer(question, r["sql"], res, chunks) or _template_answer(question, res)
            if r["attempts"]:
                out["self_corrected"] = True
        elif intent in analytics_tools.TOOLS:
            kw = {}
            hits = sorted(((_col_score(c, toks), c) for c in nums), reverse=True)
            picked = [c for s, c in hits if s >= 1.5]
            if intent == "correlation" and len(picked) >= 2:
                kw = {"a": picked[0], "b": picked[1]}
            if intent in ("trend", "forecast", "explain_change") and picked:
                kw["metric"] = picked[0]
            if intent == "forecast" and re.search(r"year|quarter", question.lower()):
                kw["horizon"] = 4 if "quarter" in question.lower() else 12
            if intent == "describe":
                kw["profile"] = profile
            res = analytics_tools.TOOLS[intent](df, schema, **kw)
            out["answer"] = res["text"]
            tbl = res.get("chart_rows") or res.get("table")
            if tbl:
                tdf = pd.DataFrame(tbl)
                out["columns"], out["rows"] = _rows(tdf)
            out["chart"] = res.get("chart")
        elif intent == "anomalies":
            rows = list(db.scalars(select(Anomaly).where(Anomaly.dataset_id == ds.id).order_by(Anomaly.created_at.desc(), Anomaly.anomaly_score.desc()).limit(10)))
            if rows:
                out["answer"] = (f"The latest anomaly run flagged records for review. Top item: row {rows[0].record_id} "
                                 f"({rows[0].severity}) - {rows[0].explanation['reasons'][0].get('text', '')} Anomalies are unusual, not necessarily fraud.")
                t = pd.DataFrame([{"row": a.record_id, "severity": a.severity, "score": round(a.anomaly_score, 3), "status": a.status,
                                   "why": a.explanation["reasons"][0].get("text", "")[:120]} for a in rows])
                out["columns"], out["rows"] = _rows(t)
            else:
                from app.services import anomaly_service
                r = anomaly_service.detect(df, schema, ["isolation_forest", "robust_zscore"], 0.01)
                top = r["anomalies"][:5]
                out["answer"] = (f"Quick scan (not saved): {len(r['anomalies'])} unusual records among {r['records_scanned']:,}. "
                                 f"Run a full detection in the Anomaly Center to review and give feedback.")
                t = pd.DataFrame([{"row": a["record_id"], "severity": a["severity"], "why": a["explanation"]["reasons"][0].get("text", "")[:120]} for a in top])
                out["columns"], out["rows"] = _rows(t)
        elif intent == "model_explain":
            exp = db.scalars(select(Experiment).where(Experiment.dataset_id == ds.id, Experiment.importance.isnot(None))
                             .order_by(Experiment.id.desc()).limit(1)).first()
            if not exp or not exp.importance:
                out["answer"] = "No trained supervised model with explanations exists yet. Train one in ML Studio first."
            else:
                imp = exp.importance[:6]
                out["answer"] = (f"For the {exp.model_type} model predicting '{exp.target}', the most influential features are "
                                 + ", ".join(f"{i['feature']} ({100 * i['share']:.0f}%)" for i in imp[:4])
                                 + ". These show what the model relies on (permutation importance on held-out data), not causal effects.")
                t = pd.DataFrame([{"feature": i["feature"], "importance_share": round(i["share"], 4)} for i in imp])
                out["columns"], out["rows"] = _rows(t)
                out["chart"] = {"type": "bar", "x": "feature", "y": "importance_share", "title": f"Feature importance for {exp.target}"}
        else:  # rag
            if chunks:
                out["answer"] = "Here is what I know about the dataset:\n" + "\n".join(f"- {rag_pipeline.sanitize_chunk(c['content'], 300)}" for c in chunks[:4])
            else:
                out["answer"] = "I could not find relevant documentation for that question."
            llm = None if get_llm().is_offline else safe_complete(P.ANSWER_SYSTEM, f"Question: {question}\n<context>\n" + "\n".join(rag_pipeline.sanitize_chunk(c['content']) for c in chunks) + "\n</context>")
            out["answer"] = llm or out["answer"]
    except SQLValidationError as exc:
        out["answer"] = f"I could not answer that safely: {exc}"
        out["error"] = True
    except ValueError as exc:
        out["answer"] = f"That analysis is not possible on this dataset: {exc}"
        out["error"] = True
    out["followups"] = _followups(schema, intent)
    return to_jsonable(out)


def _followups(schema, intent) -> list[str]:
    cats = [c["name"] for c in schema if c["semantic_type"] == "categorical" and 2 <= c["unique"] <= 30]
    nums = [c["name"] for c in schema if c["semantic_type"] == "numeric"]
    f = []
    if nums and cats:
        f.append(f"What is the total {nums[0]} by {cats[0]}?")
    if any(c["semantic_type"] == "datetime" for c in schema) and nums:
        f += [f"Show monthly {nums[0]} trend", f"Forecast next month's {nums[0]}"]
    f.append("Identify unusual transactions")
    return f[:4]
