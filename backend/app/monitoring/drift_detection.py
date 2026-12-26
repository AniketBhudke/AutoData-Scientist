"""Data drift: PSI + Kolmogorov-Smirnov (numeric) and PSI + chi-square (categorical)."""
import numpy as np
import pandas as pd
from scipy import stats


def psi_numeric(ref: pd.Series, cur: pd.Series, bins=10) -> float:
    ref, cur = ref.dropna().astype(float), cur.dropna().astype(float)
    if ref.empty or cur.empty or ref.nunique() < 2:
        return 0.0
    edges = np.unique(np.quantile(ref, np.linspace(0, 1, bins + 1)))
    if len(edges) < 3:
        return 0.0
    edges[0], edges[-1] = -np.inf, np.inf
    a = np.histogram(ref, edges)[0] / len(ref)
    b = np.histogram(cur, edges)[0] / len(cur)
    a, b = np.clip(a, 1e-4, None), np.clip(b, 1e-4, None)
    return float(np.sum((b - a) * np.log(b / a)))


def psi_categorical(ref: pd.Series, cur: pd.Series) -> tuple[float, float | None]:
    r = ref.astype(str).value_counts(normalize=True)
    c = cur.astype(str).value_counts(normalize=True)
    cats = r.index.union(c.index)
    a = np.clip(r.reindex(cats).fillna(0).values, 1e-4, None)
    b = np.clip(c.reindex(cats).fillna(0).values, 1e-4, None)
    psi = float(np.sum((b - a) * np.log(b / a)))
    try:
        table = np.vstack([ref.astype(str).value_counts().reindex(cats).fillna(0), cur.astype(str).value_counts().reindex(cats).fillna(0)])
        p = float(stats.chi2_contingency(table)[1])
    except Exception:
        p = None
    return psi, p


def detect_drift(reference: pd.DataFrame, current: pd.DataFrame, features: list[str], share_threshold=0.3) -> dict:
    rows = []
    for f in features:
        if f not in reference or f not in current:
            continue
        r, c = reference[f], current[f]
        if pd.api.types.is_numeric_dtype(r) and not pd.api.types.is_bool_dtype(r):
            psi = psi_numeric(r, c)
            ks = stats.ks_2samp(r.dropna().astype(float), pd.to_numeric(c, errors="coerce").dropna())
            drifted = psi >= 0.2 or (ks.pvalue < 0.01 and psi >= 0.1)
            rows.append({"feature": f, "type": "numeric", "psi": psi, "ks_stat": float(ks.statistic), "p_value": float(ks.pvalue),
                         "drifted": bool(drifted), "ref_mean": float(r.mean()), "cur_mean": float(pd.to_numeric(c, errors="coerce").mean())})
        elif pd.api.types.is_datetime64_any_dtype(r):
            continue
        else:
            psi, p = psi_categorical(r, c)
            rows.append({"feature": f, "type": "categorical", "psi": psi, "p_value": p,
                         "drifted": bool(psi >= 0.2 or (p is not None and p < 0.01 and psi >= 0.1))})
    share = sum(r["drifted"] for r in rows) / max(len(rows), 1)
    return {"features": sorted(rows, key=lambda r: -r["psi"]), "drifted_features": sum(r["drifted"] for r in rows),
            "n_features": len(rows), "drift_share": share, "dataset_drift": share >= share_threshold,
            "interpretation": "PSI < 0.1 stable, 0.1-0.2 moderate shift, > 0.2 significant shift."}
