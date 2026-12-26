"""Suggests suitable ML approaches from the schema and infers the task for a chosen target."""
import pandas as pd

from app.services.analytics_service import date_column, main_measure


def infer_task(df: pd.DataFrame, target: str) -> str:
    s = df[target].dropna()
    if pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s):
        nun = s.nunique()
        is_int = bool((s % 1 == 0).all())
        if is_int and nun <= 10 and nun / max(len(s), 1) < 0.05:
            return "classification"
        return "regression"
    return "classification"


def suggest_tasks(df: pd.DataFrame, schema: list[dict]) -> list[dict]:
    out = []
    for c in schema:
        n, sem = c["name"], c["semantic_type"]
        if sem in ("categorical", "boolean") and 2 <= c["unique"] <= 10:
            counts = df[n].value_counts(normalize=True)
            note = f"{c['unique']} classes; smallest class is {100 * counts.min():.1f}% of records"
            out.append({"task": "classification", "target": n, "reason": note,
                        "priority": 1 if c["unique"] == 2 else 2})
        elif sem == "numeric" and c["unique"] > 10:
            out.append({"task": "regression", "target": n, "reason": f"continuous target with {c['unique']} distinct values",
                        "priority": 1 if n == main_measure(schema) else 3})
        elif sem == "numeric" and 2 <= c["unique"] <= 10:
            out.append({"task": "classification", "target": n, "reason": f"low-cardinality numeric ({c['unique']} values)", "priority": 3})
    dcol, measure = date_column(schema), main_measure(schema)
    if dcol and measure:
        out.append({"task": "forecasting", "target": measure, "date_column": dcol,
                    "reason": f"time column '{dcol}' with numeric measure '{measure}'", "priority": 1})
    nums = [c for c in schema if c["semantic_type"] == "numeric"]
    if len(nums) >= 2:
        out.append({"task": "clustering", "target": None, "reason": f"{len(nums)} numeric features available for segmentation", "priority": 2})
    out.sort(key=lambda r: r["priority"])
    return out
