"""Reproducible dataset cleaning. Every operation is logged so a cleaned version can be re-created."""
import numpy as np
import pandas as pd


def preprocess(df: pd.DataFrame, schema: list[dict], opts: dict) -> tuple[pd.DataFrame, list[dict]]:
    log: list[dict] = []
    out = df.copy()
    before = len(out)
    sem = {c["name"]: c["semantic_type"] for c in schema}

    drop = [c for c in opts.get("drop_columns", []) if c in out.columns]
    thr = opts.get("drop_high_missing_threshold")
    if thr:
        drop += [c for c in out.columns if out[c].isna().mean() > thr and c not in drop]
    if drop:
        out = out.drop(columns=drop)
        log.append({"step": "drop_columns", "columns": drop})

    if opts.get("drop_duplicates", True):
        out = out.drop_duplicates()
        log.append({"step": "drop_duplicates", "removed": before - len(out)})

    num_cols = [c for c in out.columns if sem.get(c) == "numeric"]
    cat_cols = [c for c in out.columns if sem.get(c) in ("categorical", "boolean", "text")]

    mn = opts.get("missing_numeric", "median")
    if mn != "none":
        affected = [c for c in num_cols if out[c].isna().any()]
        if mn == "drop":
            out = out.dropna(subset=affected)
        else:
            for c in affected:
                out[c] = out[c].fillna({"median": out[c].median(), "mean": out[c].mean(), "zero": 0}[mn])
        if affected:
            log.append({"step": f"impute_numeric_{mn}", "columns": affected})
    mc = opts.get("missing_categorical", "mode")
    if mc != "none":
        affected = [c for c in cat_cols if out[c].isna().any()]
        if mc == "drop":
            out = out.dropna(subset=affected)
        else:
            for c in affected:
                fill = "Unknown" if mc == "unknown" else (out[c].mode().iloc[0] if not out[c].mode().empty else "Unknown")
                out[c] = out[c].fillna(fill)
        if affected:
            log.append({"step": f"impute_categorical_{mc}", "columns": affected})

    om = opts.get("outliers", "none")
    if om != "none":
        skip = set(opts.get("exclude_columns_from_outliers", []))
        treated = []
        mask_keep = pd.Series(True, index=out.index)
        for c in num_cols:
            if c in skip or c not in out.columns or out[c].nunique() < 10:
                continue
            q1, q3 = out[c].quantile(0.25), out[c].quantile(0.75)
            iqr = q3 - q1
            if iqr == 0:
                continue
            lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
            n_out = int(((out[c] < lo) | (out[c] > hi)).sum())
            if not n_out:
                continue
            if om == "clip_iqr":
                out[c] = out[c].clip(lo, hi)
            elif om == "winsorize":
                out[c] = out[c].clip(out[c].quantile(0.01), out[c].quantile(0.99))
            elif om == "remove_iqr":
                mask_keep &= out[c].between(lo, hi) | out[c].isna()
            treated.append({"column": c, "outliers": n_out})
        if om == "remove_iqr":
            out = out[mask_keep]
        if treated:
            log.append({"step": f"outliers_{om}", "columns": treated})
    log.append({"step": "summary", "rows_before": before, "rows_after": len(out), "columns_after": out.shape[1]})
    return out.reset_index(drop=True), log
