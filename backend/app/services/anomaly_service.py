"""Multi-method anomaly detection with severity, explanations and analyst feedback."""
import uuid
import warnings

import numpy as np
import pandas as pd
from scipy.stats import rankdata
from sklearn.cluster import DBSCAN
from sklearn.ensemble import IsolationForest
from sklearn.impute import SimpleImputer
from sklearn.neighbors import LocalOutlierFactor, NearestNeighbors
from sklearn.preprocessing import RobustScaler
from sklearn.svm import OneClassSVM

from app.core.utils import row_hash, to_jsonable

METHODS = {"isolation_forest", "lof", "robust_zscore", "ocsvm", "dbscan"}


def _score(method: str, Xs: np.ndarray, contamination: float) -> np.ndarray:
    """Return anomaly score (higher = more anomalous)."""
    n = len(Xs)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        if method == "isolation_forest":
            return -IsolationForest(n_estimators=200, contamination=contamination, random_state=42, n_jobs=1).fit(Xs).score_samples(Xs)
        if method == "lof":
            return -LocalOutlierFactor(n_neighbors=min(20, n - 1)).fit(Xs).negative_outlier_factor_ if n <= 50000 else np.zeros(n)
        if method == "robust_zscore":
            return np.abs(Xs).max(axis=1)  # features already robust-scaled (median/IQR)
        if method == "ocsvm":
            idx = np.random.default_rng(0).choice(n, min(n, 5000), replace=False)
            m = OneClassSVM(nu=min(max(contamination, 0.005), 0.3), gamma="scale").fit(Xs[idx])
            return -m.score_samples(Xs) if n <= 30000 else np.zeros(n)
        if method == "dbscan":
            k = min(10, n - 1)
            kd = np.sort(NearestNeighbors(n_neighbors=k).fit(Xs).kneighbors(Xs)[0][:, -1])
            eps = float(np.percentile(kd, 100 * (1 - contamination * 2)))
            lab = DBSCAN(eps=max(eps, 1e-6), min_samples=k).fit(Xs).labels_
            return (lab == -1).astype(float) + kd / (kd.max() + 1e-9) * 0.5
    raise ValueError(method)


def detect(df: pd.DataFrame, schema: list[dict], methods: list[str], contamination: float, features: list[str] | None = None,
           suppressed_hashes: set[str] | None = None, max_rows: int = 200_000) -> dict:
    methods = [m for m in methods if m in METHODS] or ["isolation_forest"]
    sem = {c["name"]: c["semantic_type"] for c in schema}
    feats = features or [c for c in df.columns if sem.get(c) == "numeric"]
    feats = [f for f in feats if f in df.columns and pd.api.types.is_numeric_dtype(df[f])]
    if not feats:
        raise ValueError("Anomaly detection needs at least one numeric column")
    d = df if len(df) <= max_rows else df.sample(max_rows, random_state=0)
    X = d[feats].astype(float).replace([np.inf, -np.inf], np.nan)
    Xs = RobustScaler().fit_transform(SimpleImputer(strategy="median", keep_empty_features=True).fit_transform(X))
    Xs = np.nan_to_num(Xs)
    n = len(Xs)
    k_flag = max(1, int(round(contamination * n)))
    ranks, votes = [], np.zeros(n)
    for m in methods:
        sc = _score(m, Xs, contamination)
        pct = rankdata(sc) / n
        ranks.append(pct)
        votes += (rankdata(-sc, method="ordinal") <= k_flag)
    combined = np.mean(ranks, axis=0)
    order = np.argsort(-(combined + 0.001 * votes))
    ratio = votes / len(methods)
    med, q1, q3 = X.median(), X.quantile(0.25), X.quantile(0.75)
    iqr = (q3 - q1).replace(0, np.nan)
    out = []
    for pos in order:
        if len(out) >= k_flag:
            break
        row = d.iloc[pos]
        h = row_hash(row.values)
        if suppressed_hashes and h in suppressed_hashes:  # analyst marked this exact record as a false positive before
            continue
        r = ratio[pos]
        sev = ("critical" if (r == 1 and combined[pos] >= 0.995) else "high" if r >= 0.66 else "medium" if r >= 0.33 else "low")
        z = ((X.iloc[pos] - med) / (iqr / 1.349)).fillna(0)
        top = z.abs().sort_values(ascending=False).head(3).index
        reasons = []
        for f in top:
            if abs(z[f]) < 2:
                continue
            pctl = float((X[f] <= X.iloc[pos][f]).mean() * 100)
            reasons.append({"feature": f, "value": float(X.iloc[pos][f]), "median": float(med[f]), "robust_z": float(z[f]),
                            "percentile": round(pctl, 2),
                            "text": f"{f} = {X.iloc[pos][f]:,.2f} is {abs(z[f]):.1f} robust standard deviations "
                                    f"{'above' if z[f] > 0 else 'below'} the typical value ({med[f]:,.2f}); {pctl:.1f}th percentile."})
        if not reasons:
            reasons = [{"text": "Unusual combination of values across several features (multivariate outlier)."}]
        out.append({"record_id": int(d.index[pos]), "row_hash": h, "anomaly_score": float(combined[pos]), "severity": sev,
                    "methods_flagged": int(votes[pos]), "explanation": {"reasons": reasons,
                    "note": "Flagged for human review - an anomaly is unusual, not necessarily fraud or an error."},
                    "row_data": to_jsonable(row.to_dict())})
    return {"run_id": uuid.uuid4().hex[:12], "methods": methods, "features": feats, "contamination": contamination,
            "records_scanned": int(n), "anomalies": out,
            "severity_counts": {s: sum(a["severity"] == s for a in out) for s in ("critical", "high", "medium", "low")}}
