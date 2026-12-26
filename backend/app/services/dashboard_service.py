"""Auto-dashboard: derives a set of ready-to-render charts from the dataset schema and profile.

The chart specs are plain JSON so any frontend can draw them. Chart choice is rule-based on semantic types
(measure, date, categorical, binary), never hard-coded to a particular dataset.
"""
import re

import numpy as np
import pandas as pd

from app.services.analytics_service import date_column, main_measure

AVG_HINT = re.compile(r"(price|rate|discount|age|tenure|score|ratio|pct)")
PREFERRED = re.compile(r"(region|category|segment|type|country|channel|status|contract|plan|product|city|state|gender|payment|service)", re.I)


TARGETLIKE = re.compile(r"(churn|fraud|default|target|label|attrition|cancel|convert|return|outcome|survived|risk)", re.I)


def _agg_for(measure: str) -> str:
    return "mean" if AVG_HINT.search(measure) else "sum"


def _cats(schema, df) -> tuple[list[str], list[str], list[str]]:
    """(low-cardinality categoricals, binary categoricals, high-cardinality categoricals)"""
    low, binary, high = [], [], []
    for c in schema:
        if c["semantic_type"] not in ("categorical", "boolean"):
            continue
        n = c["unique"]
        if n == 2:
            binary.append(c["name"])
        elif 3 <= n <= 25:
            low.append(c["name"])
        elif 25 < n <= 5000:
            high.append(c["name"])
    key = lambda n: (0 if PREFERRED.search(n) else 1, df[n].nunique())  # noqa: E731
    bkey = lambda n: (0 if TARGETLIKE.search(n) else 1, n)  # noqa: E731  outcome-like flags (churn, fraud...) first
    return sorted(low, key=key), sorted(binary, key=bkey), sorted(high, key=key)


def _pct(a, b):
    return None if not b else 100.0 * (a - b) / abs(b)


def build_dashboard(df: pd.DataFrame, schema: list[dict], profile: dict, name: str) -> dict:
    measure, dcol = main_measure(schema), date_column(schema)
    ov, q = profile["overview"], profile["quality"]
    agg = _agg_for(measure) if measure else None
    low, binary, high = _cats(schema, df)
    numeric_cols = [c["name"] for c in schema if c["semantic_type"] == "numeric"]
    charts: list[dict] = []
    kpis = [{"label": "Records", "value": ov["rows"], "format": "int"},
            {"label": "Features", "value": ov["columns"], "format": "int"},
            {"label": "Data quality", "value": q["quality_score"], "format": "score", "hint": f"{q['missing_pct']}% missing · {q['duplicate_rows']:,} duplicates"}]
    if measure:
        s = df[measure].dropna()
        kpis.append({"label": f"{'Average' if agg == 'mean' else 'Total'} {measure.replace('_', ' ')}", "value": float(s.mean() if agg == "mean" else s.sum()), "format": "compact"})
        kpis.append({"label": f"Median {measure.replace('_', ' ')}", "value": float(s.median()), "format": "compact"})

    ts = profile.get("time_series") or []
    if dcol and measure and len(ts) >= 3:
        vals = [t["value"] for t in ts]
        peak = ts[int(np.argmax(vals))]
        chg = _pct(vals[-1], vals[-2])
        if chg is not None:
            kpis.append({"label": "Latest period change", "value": chg, "format": "percent", "hint": f"{ts[-1]['period']} vs {ts[-2]['period']}"})
        charts.append({"id": "trend", "type": "area", "title": f"{measure.replace('_', ' ').title()} over time", "subtitle": f"{agg} per period", "x": "period", "series": ["value"],
                       "data": [{"period": t["period"], "value": t["value"]} for t in ts], "insight": f"Peak in {peak['period']} ({peak['value']:,.0f})." + (f" Latest period {chg:+.1f}% vs previous." if chg is not None else ""), "span": 2})
        charts.append({"id": "volume", "type": "bar", "title": "Records per period", "subtitle": "activity volume", "x": "period", "series": ["count"],
                       "data": [{"period": t["period"], "count": t["count"]} for t in ts], "insight": None})
        if low:
            cat = low[0]
            top = df.groupby(cat, observed=True)[measure].sum().nlargest(5).index
            sub = df[df[cat].isin(top)].dropna(subset=[dcol])
            if not sub.empty:
                span = (sub[dcol].max() - sub[dcol].min()).days
                freq = "MS" if span >= 180 else "W"
                piv = sub.groupby([pd.Grouper(key=dcol, freq=freq), cat], observed=True)[measure].sum().unstack(fill_value=0)
                piv.index = [str(i.date()) for i in piv.index]
                charts.append({"id": "trend_by_cat", "type": "line", "title": f"{measure.replace('_', ' ').title()} by {cat.replace('_', ' ')} over time", "subtitle": "top 5 segments",
                               "x": "period", "series": [str(c) for c in piv.columns], "data": [{"period": i, **{str(c): float(v) for c, v in row.items()}} for i, row in piv.iterrows()],
                               "insight": None, "span": 2})
        span_days = (df[dcol].max() - df[dcol].min()).days if df[dcol].notna().any() else 0
        if span_days >= 365:
            m = df.dropna(subset=[dcol]).set_index(dcol)[measure].resample("MS").sum()
            seas = m.groupby(m.index.month).mean()
            names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
            top_m = names[int(seas.idxmax()) - 1]
            charts.append({"id": "seasonality", "type": "bar", "title": "Seasonality", "subtitle": f"average monthly {measure.replace('_', ' ')}", "x": "month", "series": ["value"],
                           "data": [{"month": names[int(k) - 1], "value": float(v)} for k, v in seas.items()], "insight": f"{top_m} is the strongest month on average."})

    for i, cat in enumerate(low[:3]):
        if measure:
            g = df.groupby(cat, observed=True)[measure].agg(agg).sort_values(ascending=False).head(10)
            total = g.sum()
            lead = g.index[0]
            charts.append({"id": f"by_{cat}", "type": "bar", "title": f"{measure.replace('_', ' ').title()} by {cat.replace('_', ' ')}", "subtitle": f"{agg} · top {len(g)}", "x": "category", "series": ["value"],
                           "data": [{"category": str(k), "value": float(v)} for k, v in g.items()],
                           "insight": f"{lead} leads" + (f" with {100 * g.iloc[0] / total:.0f}% of the shown total." if agg == "sum" and total else ".")})
        else:
            g = df[cat].value_counts().head(10)
            charts.append({"id": f"count_{cat}", "type": "bar", "title": f"Records by {cat.replace('_', ' ')}", "x": "category", "series": ["value"],
                           "data": [{"category": str(k), "value": int(v)} for k, v in g.items()], "insight": f"{g.index[0]} is the largest group ({100 * g.iloc[0] / len(df):.0f}%)."})
    if low:
        cat = low[0]
        g = (df.groupby(cat, observed=True)[measure].sum() if measure and agg == "sum" else df[cat].value_counts()).sort_values(ascending=False)
        top, rest = g.head(6), g.iloc[6:].sum()
        data = [{"name": str(k), "value": float(v)} for k, v in top.items()] + ([{"name": "Other", "value": float(rest)}] if rest > 0 else [])
        charts.append({"id": "share", "type": "donut", "title": f"Share by {cat.replace('_', ' ')}", "subtitle": "contribution to total", "x": "name", "series": ["value"], "data": data, "insight": None})

    for b in binary[:2]:
        vc = df[b].value_counts()
        label = vc.index[-1]  # minority value = class of interest (e.g. churn = Yes)
        base = float((df[b] == label).mean())
        for cat in [c for c in low if c != b][:2]:
            rate = df.groupby(cat, observed=True)[b].apply(lambda s: float((s == label).mean())).sort_values(ascending=False)
            charts.append({"id": f"rate_{b}_{cat}", "type": "bar", "title": f"Share of '{label}' in {b.replace('_', ' ')} by {cat.replace('_', ' ')}", "subtitle": f"overall rate {100 * base:.1f}%",
                           "x": "category", "series": ["value"], "format": "percent", "data": [{"category": str(k), "value": v} for k, v in rate.items()],
                           "insight": f"Highest in {rate.index[0]} ({100 * rate.iloc[0]:.1f}%) vs lowest in {rate.index[-1]} ({100 * rate.iloc[-1]:.1f}%)."})

    for hc in high[:1]:
        g = (df.groupby(hc, observed=True)[measure].agg(agg).nlargest(10) if measure else df[hc].value_counts().head(10))
        charts.append({"id": f"top_{hc}", "type": "hbar", "title": f"Top {len(g)} {hc.replace('_', ' ')}", "subtitle": f"by {measure.replace('_', ' ') if measure else 'count'}", "x": "category", "series": ["value"],
                       "data": [{"category": str(k)[:42], "value": float(v)} for k, v in g.items()], "insight": None, "span": 2})

    nums = {n["column"]: n for n in profile["numeric"] if "hist" in n}
    order = ([measure] if measure in nums else []) + [c for c in numeric_cols if c in nums and c != measure]
    for col in order[:3]:
        n = nums[col]
        e, c = n["hist"]["edges"], n["hist"]["counts"]
        charts.append({"id": f"hist_{col}", "type": "histogram", "title": f"Distribution of {col.replace('_', ' ')}", "subtitle": f"mean {n['mean']:,.2f} · median {n['median']:,.2f}", "x": "label", "series": ["count"],
                       "data": [{"label": f"{(e[i] + e[i + 1]) / 2:,.4g}", "start": e[i], "end": e[i + 1], "count": c[i]} for i in range(len(c))],
                       "insight": (f"Right-skewed (skew {n['skew']:.1f}); {n['outlier_pct']}% outliers." if n["skew"] > 1 else f"{n['outlier_pct']}% of values are statistical outliers.")})

    pairs = profile["correlations"]["top_pairs"]
    if pairs and abs(pairs[0]["r"]) >= 0.2:
        a, b = pairs[0]["a"], pairs[0]["b"]
        samp = df[[a, b]].dropna().sample(min(400, len(df)), random_state=0)
        charts.append({"id": "scatter", "type": "scatter", "title": f"{a.replace('_', ' ')} vs {b.replace('_', ' ')}", "subtitle": f"strongest linear relationship, r = {pairs[0]['r']:.2f}", "x": a, "y": b,
                       "data": [{"x": float(x), "y": float(y)} for x, y in zip(samp[a], samp[b])], "insight": "Correlation does not imply causation."})
    cm = profile["correlations"]
    if len(cm["columns"]) >= 3:
        k = min(len(cm["columns"]), 10)
        charts.append({"id": "heatmap", "type": "heatmap", "title": "Correlation matrix", "subtitle": "Pearson, numeric columns", "labels": cm["columns"][:k],
                       "data": [row[:k] for row in cm["matrix"][:k]], "insight": None, "span": 2})
    miss = sorted(q["columns_with_missing"], key=lambda c: -c["missing_pct"])[:10]
    if miss:
        charts.append({"id": "missing", "type": "hbar", "title": "Missing values by column", "subtitle": "% of rows", "x": "category", "series": ["value"], "format": "percent_raw", "tone": "warn",
                       "data": [{"category": m["column"], "value": m["missing_pct"]} for m in miss], "insight": f"{len(q['columns_with_missing'])} column(s) need attention."})
    return {"dataset": name, "kpis": kpis, "charts": charts, "insights": profile["insights"][:6], "measure": measure, "date_column": dcol}


def suggest_questions(schema: list[dict], df: pd.DataFrame) -> list[dict]:
    nums = [c["name"] for c in schema if c["semantic_type"] == "numeric"]
    cats = [c["name"] for c in schema if c["semantic_type"] == "categorical" and 2 <= c["unique"] <= 30]
    dcol, measure = date_column(schema), main_measure(schema)
    h = lambda s: s.replace("_", " ")  # noqa: E731
    out = [{"group": "Overview", "text": "Summarize the dataset"}, {"group": "Overview", "text": "Are there missing values or duplicates?"}]
    if measure:
        out.append({"group": "Numbers", "text": f"What is the total {h(measure)}?"})
    if measure and cats:
        out += [{"group": "Numbers", "text": f"Which {h(cats[0])} has the highest {h(measure)}?"}, {"group": "Numbers", "text": f"Show {h(measure)} by {h(cats[0])}"}]
        if len(cats) > 1:
            out.append({"group": "Numbers", "text": f"Top 5 {h(cats[1])} by {h(measure)}"})
    if dcol and measure:
        out += [{"group": "Trends", "text": f"Show monthly {h(measure)} trend"}, {"group": "Trends", "text": f"Why did {h(measure)} decrease?"},
                {"group": "Predict", "text": f"Predict next month's {h(measure)}"}]
    if len(nums) >= 2:
        out.append({"group": "Insights", "text": "Which variables are correlated?"})
    out += [{"group": "Insights", "text": "Identify unusual transactions"}, {"group": "Insights", "text": "What are the most important features affecting the prediction?"}]
    return out
