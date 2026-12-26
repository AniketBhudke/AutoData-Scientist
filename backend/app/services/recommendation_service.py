"""Evidence-based recommendation engine (rules + analytics + ML outputs). LLM only phrases the evidence."""
import numpy as np
import pandas as pd

from app.services.analytics_service import date_column, main_measure

CAVEAT = "Based on observed associations in the data; this does not prove causation. Validate before acting."


def _rec(category, priority, title, observation, actions, evidence, caveat=CAVEAT):
    return {"category": category, "priority": priority, "title": title, "recommendation": observation,
            "actions": actions, "evidence": evidence, "caveat": caveat}


def segment_declines(s: pd.DataFrame, dcol: str, measure: str, monthly: pd.Series, min_share=0.02, min_drop=0.15) -> list[dict]:
    """Segments (value of a categorical column) whose measure fell sharply between the last two 3-month windows."""
    cut, start = monthly.index[-3], monthly.index[-6]
    out = []
    total_prior = float(s[(s[dcol] < cut) & (s[dcol] >= start)][measure].sum())
    for c in [c for c in s.columns if c not in (dcol, measure)]:
        rec = s[s[dcol] >= cut].groupby(c, observed=True)[measure].sum()
        pri = s[(s[dcol] < cut) & (s[dcol] >= start)].groupby(c, observed=True)[measure].sum()
        for k, prior_v in pri.items():
            now = float(rec.get(k, 0.0))
            if total_prior > 0 and prior_v / total_prior >= min_share and prior_v > 0 and (now - prior_v) / prior_v <= -min_drop:
                out.append({"dimension": c, "segment": str(k), "change": float(now - prior_v), "change_pct": float(100 * (now - prior_v) / prior_v),
                            "previous_3_months": float(prior_v), "last_3_months": now})
    out.sort(key=lambda d: d["change_pct"])
    return out


def trend_recommendations(df: pd.DataFrame, schema: list[dict]) -> list[dict]:
    dcol, measure = date_column(schema), main_measure(schema)
    if not dcol or not measure:
        return []
    s = df[[dcol, measure] + [c["name"] for c in schema if c["semantic_type"] == "categorical" and 2 <= c["unique"] <= 25]].dropna(subset=[dcol, measure])
    if s.empty:
        return []
    s[measure] = s[measure].clip(upper=s[measure].quantile(0.99))  # cap extreme values so a few huge records do not drive the trend
    monthly = s.set_index(dcol)[measure].resample("MS").sum()
    if len(monthly) < 8:
        return []
    monthly = monthly.iloc[:-1] if s[dcol].max().day < 25 else monthly  # skip a partial last month
    recent, prior = monthly.iloc[-3:].sum(), monthly.iloc[-6:-3].sum()
    out = []
    if prior > 0 and (recent - prior) / prior <= -0.10:
        chg = 100 * (recent - prior) / prior
        ev = {"measure": measure, "last_3_months": float(recent), "previous_3_months": float(prior), "change_pct": float(chg),
              "period_end": str(monthly.index[-1].date())}
        drivers = []
        cut = monthly.index[-3]
        for c in [c for c in s.columns if c not in (dcol, measure)]:
            g_rec = s[s[dcol] >= cut].groupby(c, observed=True)[measure].sum()
            g_pri = s[(s[dcol] < cut) & (s[dcol] >= monthly.index[-6])].groupby(c, observed=True)[measure].sum()
            delta = (g_rec.sub(g_pri, fill_value=0)).sort_values()
            for k, v in delta.head(2).items():
                if v < 0:
                    drivers.append({"dimension": c, "segment": str(k), "change": float(v),
                                    "share_of_total_decline": float(v / (recent - prior)) if recent != prior else None})
        drivers.sort(key=lambda d: d["change"])
        ev["largest_declines"] = drivers[:5]
        top = drivers[0] if drivers else None
        txt = f"{measure} fell {abs(chg):.1f}% over the last three months compared with the previous three."
        if top:
            txt += f" The largest drop is in {top['dimension']} = '{top['segment']}' ({top['change']:,.0f})."
        out.append(_rec("trend", "high", f"{measure} is declining", txt, [
            f"Review pricing and discounting for {top['segment']}." if top else "Review pricing and discounts for affected segments.",
            "Analyse customer purchase patterns and repeat-purchase rates.", "Compare performance across regions/segments.",
            "Check inventory availability and stock-outs."], ev))
    seg = segment_declines(s, dcol, measure, monthly)
    if seg and not out:
        top = seg[0]
        out.append(_rec("trend", "high", f"{measure} is declining in specific segments",
                        f"Although overall {measure} is {'stable' if prior <= 0 or abs((recent - prior) / prior) < 0.10 else 'moving'}, "
                        f"{top['dimension']} = '{top['segment']}' fell {abs(top['change_pct']):.0f}% over the last three months versus the previous three "
                        f"({len(seg)} segment(s) show drops of 15% or more).",
                        [f"Review pricing and discounts for {top['segment']}.", "Analyse customer purchase patterns for the affected segment.",
                         "Compare performance across regions.", "Check inventory availability and stock-outs."],
                        {"measure": measure, "largest_declines": seg[:5], "period_end": str(monthly.index[-1].date())}))
    if out:
        pass
    elif prior > 0 and (recent - prior) / prior >= 0.15:
        out.append(_rec("trend", "low", f"{measure} is growing", f"{measure} grew {100 * (recent - prior) / prior:.1f}% over the last three months.",
                        ["Identify which segments drive the growth and ensure capacity/inventory can support it."],
                        {"last_3_months": float(recent), "previous_3_months": float(prior)}))
    return out


def build_recommendations(df, schema, profile, experiments=None, anomalies_summary=None, drift_alerts=None) -> list[dict]:
    recs = []
    q = profile["quality"]
    heavy = [c for c in q["columns_with_missing"] if c["missing_pct"] > 5]
    if heavy:
        recs.append(_rec("data_quality", "high" if any(c["missing_pct"] > 20 for c in heavy) else "medium",
                         "Resolve missing data", f"{len(heavy)} column(s) have more than 5% missing values.",
                         ["Investigate why values are missing at source.", "Impute (median/mode) or drop low-value columns via the preprocessing step."],
                         {"columns": heavy}, "Imputation can bias results if values are not missing at random."))
    if q["duplicate_pct"] > 1:
        recs.append(_rec("data_quality", "medium", "Remove duplicate records", f"{q['duplicate_rows']:,} duplicate rows ({q['duplicate_pct']}%).",
                         ["Enable duplicate removal in preprocessing and fix the upstream export."], {"duplicate_rows": q["duplicate_rows"]}))
    outl = [n for n in profile["numeric"] if n.get("outlier_pct", 0) > 2]
    if outl:
        recs.append(_rec("data_quality", "low", "Review outliers", "Several numeric columns contain many extreme values.",
                         ["Run the Anomaly Center to inspect individual records.", "Use robust models or winsorisation before modelling."],
                         {"columns": [{"column": n["column"], "outlier_pct": n["outlier_pct"]} for n in outl[:5]]}))
    recs += trend_recommendations(df, schema)
    for cat in profile["categorical"][:6]:
        if cat["unique"] >= 3 and cat["top"] and cat["top"][0]["pct"] >= 50:
            recs.append(_rec("concentration", "medium", f"High concentration in {cat['column']}",
                             f"'{cat['top'][0]['value']}' accounts for {cat['top'][0]['pct']}% of records.",
                             ["Assess dependency risk and growth opportunities in the remaining segments."], {"column": cat["column"], "top": cat["top"][:3]}))
            break
    for e in (experiments or []):
        if e["task_type"] == "classification" and e.get("importance"):
            top = [i["feature"] for i in e["importance"][:3] if i["importance"] > 0]
            if top:
                recs.append(_rec("model_insight", "high", f"Key drivers of '{e['target']}'",
                                 f"The {e['model_type']} model (F1 {e['metrics'].get('f1', 0):.2f}) relies most on: {', '.join(top)}.",
                                 [f"Prioritise interventions on {top[0]} and monitor {', '.join(top[1:]) or 'related factors'}.",
                                  "Use the explanation view to target individual at-risk records."],
                                 {"model_id": e["id"], "importance": e["importance"][:5]},
                                 "Feature importance shows what the model uses, not what causes the outcome."))
            if (e["metrics"].get("f1") or 1) < 0.5:
                recs.append(_rec("model_quality", "medium", f"Improve model for '{e['target']}'", "Predictive performance is weak.",
                                 ["Collect additional predictive features.", "Check label quality and class balance."], {"f1": e["metrics"].get("f1")}))
        if e["task_type"] == "regression" and (e["metrics"].get("r2") or 1) < 0.3:
            recs.append(_rec("model_quality", "medium", f"Weak regression model for '{e['target']}'", f"R2 is only {e['metrics']['r2']:.2f}.",
                             ["Add explanatory features or aggregate to a more predictable level."], {"r2": e["metrics"].get("r2")}))
    if anomalies_summary and (anomalies_summary.get("critical", 0) + anomalies_summary.get("high", 0)) > 0:
        n = anomalies_summary["critical"] + anomalies_summary["high"]
        recs.append(_rec("anomaly", "high", "Investigate high-severity anomalies", f"{n} record(s) were flagged as critical/high severity.",
                         ["Review the flagged records in the Anomaly Center and mark confirmed vs false positives.",
                          "Confirm whether they are data-entry errors, genuine events or suspicious activity."], anomalies_summary,
                         "Anomalies are statistically unusual records, not proof of fraud."))
    for a in drift_alerts or []:
        recs.append(_rec("monitoring", "high", "Model drift alert", a, ["Retrain and validate a challenger model before promoting."], {"alert": a},
                         "Drift indicates changed data, which may or may not hurt accuracy."))
    order = {"high": 0, "medium": 1, "low": 2}
    recs.sort(key=lambda r: order[r["priority"]])
    return recs
