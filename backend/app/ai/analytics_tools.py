"""Controlled analytics tool registry for the chatbot. No arbitrary code execution - only these vetted functions."""
import numpy as np
import pandas as pd

from app.ml import forecasting
from app.services import analytics_service as an
from app.services.recommendation_service import CAVEAT


def _col(schema, name, kinds=("numeric",)):
    cols = [c["name"] for c in schema if c["semantic_type"] in kinds]
    return name if name in cols else None


def tool_describe(df, schema, profile=None, **_):
    p = profile or an.build_profile(df, schema)
    ov, q = p["overview"], p["quality"]
    text = (f"I identified {ov['rows']:,} records and {ov['columns']} columns ({ov['numeric_columns']} numeric, "
            f"{ov['categorical_columns']} categorical). Quality score {q['quality_score']}/100. "
            + (f"Missing values appear in {len(q['columns_with_missing'])} column(s). " if q["columns_with_missing"] else "No missing values. ")
            + ((f"Potential outliers in: {', '.join(n['column'] for n in p['numeric'] if n.get('outlier_pct', 0) > 1)}. ")
               if any(n.get("outlier_pct", 0) > 1 for n in p["numeric"]) else ""))
    return {"text": text + " ".join(p["insights"][2:5]), "table": None, "chart": None}


def tool_correlation(df, schema, a=None, b=None, **_):
    nums = [c["name"] for c in schema if c["semantic_type"] == "numeric"]
    if a in nums and b in nums:
        r = float(df[[a, b]].corr().iloc[0, 1])
        strength = "strong" if abs(r) >= .6 else "moderate" if abs(r) >= .3 else "weak"
        return {"text": f"{a} and {b} have a {strength} {'positive' if r > 0 else 'negative'} correlation (r = {r:.2f}). Correlation does not imply causation.",
                "table": [{"a": a, "b": b, "r": r}], "chart": {"type": "scatter", "x": a, "y": b, "title": f"{a} vs {b}"}}
    pairs = an.correlations(df, nums)["top_pairs"][:8]
    return {"text": "Strongest linear relationships: " + "; ".join(f"{p['a']}–{p['b']} (r={p['r']:.2f})" for p in pairs[:3]) + ". Correlation does not imply causation.",
            "table": pairs, "chart": {"type": "bar", "x": "pair", "y": "r"} if False else None}


def tool_trend(df, schema, metric=None, **_):
    dcol, m = an.date_column(schema), metric or an.main_measure(schema)
    if not dcol or not m:
        return {"text": "A trend needs a date column and a numeric measure.", "table": None, "chart": None}
    ts = an.time_series_overview(df, dcol, m)
    if len(ts) < 2:
        return {"text": "Not enough time periods for a trend.", "table": None, "chart": None}
    last, prev = ts[-1]["value"], ts[-2]["value"]
    ch = 100 * (last - prev) / prev if prev else 0
    return {"text": f"{m} over {len(ts)} periods: latest {last:,.0f} vs {prev:,.0f} previously ({ch:+.1f}%).",
            "table": [{"period": t["period"], m: t["value"]} for t in ts], "chart": {"type": "line", "x": "period", "y": m, "title": f"{m} over time"}}


def tool_outliers(df, schema, **_):
    rows = [{"column": n["column"], "outliers": n["outliers_iqr"], "outlier_pct": n["outlier_pct"], "lower_bound": n["outlier_bounds"][0], "upper_bound": n["outlier_bounds"][1]}
            for n in an.build_profile(df, schema)["numeric"] if n.get("outliers_iqr")]
    rows.sort(key=lambda r: -r["outliers"])
    return {"text": ("Columns with the most statistical outliers (IQR rule): " + ", ".join(f"{r['column']} ({r['outliers']})" for r in rows[:4]) +
                     ". Run the Anomaly Center for record-level review.") if rows else "No statistical outliers were found.", "table": rows, "chart": None}


def tool_explain_change(df, schema, metric=None, **_):
    dcol, m = an.date_column(schema), metric or an.main_measure(schema)
    if not dcol or not m:
        return {"text": "Explaining a change needs a date column and a numeric measure.", "table": None, "chart": None}
    from app.services.recommendation_service import trend_recommendations
    rec = trend_recommendations(df, schema)
    ev = rec[0]["evidence"] if rec else None
    ts = an.time_series_overview(df, dcol, m)
    if not ev or "largest_declines" not in ev:
        return {"text": f"{m} has not declined materially over the last three months versus the previous three, and no segment dropped sharply. " + CAVEAT, "table": None, "chart": None}
    d = ev["largest_declines"]
    head = (f"{m} changed {ev['change_pct']:.1f}% (last 3 months {ev['last_3_months']:,.0f} vs {ev['previous_3_months']:,.0f}). " if "change_pct" in ev
            else f"Overall {m} is roughly stable, but some segments fell sharply. ")
    text = (head + "Biggest contributors to the decline: " + "; ".join(f"{x['dimension']} = {x['segment']} ({x['change']:,.0f})" for x in d[:3]) + ". " + CAVEAT)
    return {"text": text, "table": d, "chart": {"type": "line", "x": "period", "y": m, "title": f"{m} over time"} if ts else None, "chart_rows": [{"period": t["period"], m: t["value"]} for t in ts]}


def tool_forecast(df, schema, metric=None, horizon=3, **_):
    dcol, m = an.date_column(schema), metric or an.main_measure(schema)
    if not dcol or not m:
        return {"text": "Forecasting needs a date column and a numeric measure.", "table": None, "chart": None}
    res = forecasting.train_forecasting(df, dcol, m, horizon=horizon)
    fc, met = res["metrics"]["forecast"], res["metrics"]
    nxt = fc[0]
    text = (f"Using a chronological backtest I compared {len(res['leaderboard'])} models; best is {res['model_name']} (backtest RMSE {met['rmse']:,.0f}"
            + (f", MAPE {met['mape']:.1f}%" if met.get("mape") else "") + f"). Forecast for {nxt['date']}: {nxt['forecast']:,.0f} (95% range {nxt['lower']:,.0f} – {nxt['upper']:,.0f}). " + " ".join(res["notes"]))
    hist = [{"period": h["date"], m: h["value"], "type": "actual"} for h in met["history"][-24:]]
    rows = hist + [{"period": f["date"], m: f["forecast"], "type": "forecast"} for f in fc]
    return {"text": text, "table": fc, "chart": {"type": "line", "x": "period", "y": m, "color": "type", "title": f"{m}: history and forecast"}, "chart_rows": rows}


def tool_missing(df, schema, **_):
    rows = [{"column": c["name"], "missing": c["missing"], "missing_pct": c["missing_pct"]} for c in schema if c["missing"] > 0]
    dup = int(df.duplicated().sum())
    return {"text": (f"{len(rows)} column(s) have missing values; {dup:,} duplicate rows." if rows or dup else "No missing values or duplicates were found."), "table": rows, "chart": None}


TOOLS = {"describe": tool_describe, "correlation": tool_correlation, "trend": tool_trend, "outliers": tool_outliers,
         "explain_change": tool_explain_change, "forecast": tool_forecast, "missing": tool_missing}
