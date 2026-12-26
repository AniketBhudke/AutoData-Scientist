"""Automated EDA: statistics, distributions, correlations, outliers, relationships, insights."""
import warnings

import numpy as np
import pandas as pd
from scipy import stats

from app.services.ingestion_service import MEASURE_HINT_RE, validate_data


def _numeric_cols(schema, include_ids=False):
    return [c["name"] for c in schema if c["semantic_type"] == "numeric" or (include_ids and c["semantic_type"] == "identifier"
            and c["dtype"].startswith(("int", "float", "Int", "Float", "uint")))]


def _cat_cols(schema, max_unique=30):
    return [c["name"] for c in schema if c["semantic_type"] in ("categorical", "boolean") and 2 <= c["unique"] <= max_unique]


def main_measure(schema) -> str | None:
    nums = _numeric_cols(schema)
    for pat in ("revenue", "sales", "amount", "profit", "total", "income", "spend", "charge", "cost", "price", "value"):
        for c in nums:
            if pat in c.lower():
                return c
    return nums[0] if nums else None


def date_column(schema) -> str | None:
    for c in schema:
        if c["semantic_type"] == "datetime":
            return c["name"]
    return None


def numeric_summary(df: pd.DataFrame, col: str) -> dict:
    s = df[col].dropna().astype(float)
    if s.empty:
        return {"column": col}
    q1, q3 = s.quantile(0.25), s.quantile(0.75)
    iqr = q3 - q1
    lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    n_out = int(((s < lo) | (s > hi)).sum()) if iqr > 0 else 0
    mode = s.mode()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        skew = float(stats.skew(s)) if len(s) > 2 and s.std() > 0 else 0.0
        kurt = float(stats.kurtosis(s)) if len(s) > 3 and s.std() > 0 else 0.0
        sample = s.sample(min(len(s), 5000), random_state=0)
        normal_p = float(stats.shapiro(sample)[1]) if len(sample) >= 8 and sample.std() > 0 else None
    counts, edges = np.histogram(s, bins=min(25, max(5, int(np.sqrt(len(s))))))
    return {
        "column": col, "count": int(s.size), "mean": float(s.mean()), "median": float(s.median()),
        "mode": float(mode.iloc[0]) if len(mode) else None, "std": float(s.std()) if len(s) > 1 else 0.0,
        "min": float(s.min()), "q1": float(q1), "q3": float(q3), "max": float(s.max()),
        "skew": skew, "kurtosis": kurt, "normality_p": normal_p,
        "outliers_iqr": n_out, "outlier_pct": round(100 * n_out / len(s), 3),
        "outlier_bounds": [float(lo), float(hi)],
        "hist": {"counts": counts.tolist(), "edges": edges.tolist()},
    }


def correlations(df: pd.DataFrame, cols: list[str], max_cols=30) -> dict:
    if len(cols) < 2:
        return {"columns": cols, "matrix": [], "top_pairs": []}
    if len(cols) > max_cols:
        cols = list(df[cols].var().sort_values(ascending=False).index[:max_cols])
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        corr = df[cols].corr(numeric_only=True)
    pairs = []
    for i, a in enumerate(cols):
        for b in cols[i + 1:]:
            r = corr.loc[a, b]
            if pd.notna(r):
                pairs.append({"a": a, "b": b, "r": float(r)})
    pairs.sort(key=lambda p: -abs(p["r"]))
    return {"columns": cols, "matrix": corr.fillna(0).values.round(4).tolist(), "top_pairs": pairs[:15]}


def grouping_strength(df: pd.DataFrame, cat: str, num: str) -> float:
    """Eta-squared: share of variance in `num` explained by groups of `cat`."""
    sub = df[[cat, num]].dropna()
    if len(sub) < 10:
        return 0.0
    total = ((sub[num] - sub[num].mean()) ** 2).sum()
    if total == 0:
        return 0.0
    g = sub.groupby(cat, observed=True)[num]
    between = (g.count() * (g.mean() - sub[num].mean()) ** 2).sum()
    return float(between / total)


def time_series_overview(df: pd.DataFrame, date_col: str, measure: str) -> list[dict]:
    s = df[[date_col, measure]].dropna()
    if s.empty:
        return []
    span = (s[date_col].max() - s[date_col].min()).days
    freq = "MS" if span >= 180 else ("W" if span >= 45 else "D")
    ts = s.set_index(date_col)[measure].resample(freq).agg(["sum", "count"])
    return [{"period": str(i.date()), "value": float(r["sum"]), "count": int(r["count"])} for i, r in ts.iterrows()]


def build_profile(df: pd.DataFrame, schema: list[dict]) -> dict:
    quality = validate_data(df, schema)
    num_cols = _numeric_cols(schema)
    numeric = [numeric_summary(df, c) for c in num_cols]
    categorical = []
    for c in schema:
        if c["semantic_type"] in ("categorical", "boolean") and c["unique"] > 0:
            vc = df[c["name"]].value_counts(dropna=True).head(10)
            categorical.append({
                "column": c["name"], "unique": c["unique"],
                "top": [{"value": str(k), "count": int(v), "pct": round(100 * v / len(df), 2)} for k, v in vc.items()],
            })
    corr = correlations(df, num_cols)
    measure = main_measure(schema)
    relationships = []
    for cat in _cat_cols(schema):
        for num in ([measure] if measure else []):
            relationships.append({"category": cat, "measure": num, "eta_squared": grouping_strength(df, cat, num)})
    relationships.sort(key=lambda r: -r["eta_squared"])
    dcol = date_column(schema)
    ts = time_series_overview(df, dcol, measure) if dcol and measure else []

    profile = {
        "overview": {
            "rows": len(df), "columns": df.shape[1],
            "numeric_columns": len(num_cols), "categorical_columns": len(_cat_cols(schema, 10**6)),
            "datetime_columns": [c["name"] for c in schema if c["semantic_type"] == "datetime"],
            "identifier_columns": [c["name"] for c in schema if c["semantic_type"] == "identifier"],
            "memory_mb": round(df.memory_usage(deep=True).sum() / 1e6, 2),
            "main_measure": measure, "date_column": dcol,
        },
        "quality": quality, "numeric": numeric, "categorical": categorical, "correlations": corr,
        "relationships": relationships[:10], "time_series": ts,
    }
    profile["insights"] = generate_insights(profile)
    return profile


def generate_insights(p: dict) -> list[str]:
    ins = []
    q = p["quality"]
    ov = p["overview"]
    ins.append(f"The dataset has {ov['rows']:,} records and {ov['columns']} features; overall data-quality score is {q['quality_score']}/100.")
    if q["missing_pct"] > 0:
        worst = sorted(q["columns_with_missing"], key=lambda x: -x["missing_pct"])[:3]
        ins.append(f"{len(q['columns_with_missing'])} columns contain missing values ({q['missing_pct']}% of all cells); "
                   f"highest: " + ", ".join(f"{w['column']} ({w['missing_pct']}%)" for w in worst) + ".")
    if q["duplicate_rows"]:
        ins.append(f"{q['duplicate_rows']:,} duplicate records were found ({q['duplicate_pct']}%).")
    outl = [n for n in p["numeric"] if n.get("outlier_pct", 0) > 1]
    if outl:
        ins.append("Potential outliers (IQR rule, >1% of values) in: " +
                   ", ".join(f"{n['column']} ({n['outlier_pct']}%)" for n in outl[:5]) + ".")
    skewed = [n["column"] for n in p["numeric"] if abs(n.get("skew", 0)) > 1.5]
    if skewed:
        ins.append("Strongly skewed distributions (consider log-transforms for linear models): " + ", ".join(skewed[:5]) + ".")
    for pair in p["correlations"]["top_pairs"][:3]:
        if abs(pair["r"]) >= 0.5:
            kind = "positive" if pair["r"] > 0 else "negative"
            ins.append(f"{pair['a']} and {pair['b']} have a strong {kind} linear relationship (r = {pair['r']:.2f}). "
                       "Correlation does not imply causation.")
    if p["relationships"]:
        r = p["relationships"][0]
        if r["eta_squared"] >= 0.01:
            ins.append(f"'{r['category']}' is the strongest grouping variable for '{r['measure']}' "
                       f"(explains {100 * r['eta_squared']:.1f}% of its variance).")
    for c in p["categorical"]:
        if c["top"] and c["top"][0]["pct"] >= 80 and c["unique"] > 1:
            ins.append(f"'{c['column']}' is dominated by one value ('{c['top'][0]['value']}', {c['top'][0]['pct']}%).")
    if ov["date_column"] and p["time_series"]:
        ins.append(f"Time coverage of '{ov['date_column']}': {p['time_series'][0]['period']} to {p['time_series'][-1]['period']}.")
    for iss in q["issues"]:
        if iss["type"] == "constant_column":
            ins.append(f"'{iss['column']}' is constant and carries no information.")
    return ins
