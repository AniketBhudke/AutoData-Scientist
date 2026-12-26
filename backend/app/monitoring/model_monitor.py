"""Model health: drift + performance degradation on newly labelled data -> alerts and retraining advice."""
import numpy as np
import pandas as pd
from sklearn.metrics import f1_score, mean_squared_error

from app.core.config import settings
from app.monitoring.drift_detection import detect_drift


def evaluate_on_new_data(bundle: dict, df: pd.DataFrame) -> dict | None:
    task, target = bundle["task"], bundle.get("target")
    if task not in ("classification", "regression") or target not in df.columns:
        return None
    feats = bundle["features"]
    data = df.dropna(subset=[target])
    if len(data) < 20:
        return None
    X = data[feats].copy()
    for f in feats:
        ref = bundle["reference"][f]
        if pd.api.types.is_numeric_dtype(ref):
            X[f] = pd.to_numeric(X[f], errors="coerce")
    if task == "classification":
        classes = bundle["classes"]
        y = data[target].astype(str).map({c: i for i, c in enumerate(classes)})
        ok = y.notna()
        pred = bundle["pipeline"].predict(X[ok])
        binary = len(classes) == 2
        cur = float(f1_score(y[ok].astype(int), pred, average="binary" if binary else "macro", zero_division=0))
        base = bundle["metrics"]["f1"]
        return {"metric": "f1", "baseline": base, "current": cur, "relative_change": (cur - base) / max(base, 1e-9), "higher_is_better": True}
    pred = bundle["pipeline"].predict(X)
    cur = float(np.sqrt(mean_squared_error(data[target].astype(float), pred)))
    base = bundle["metrics"]["rmse"]
    return {"metric": "rmse", "baseline": base, "current": cur, "relative_change": (cur - base) / max(base, 1e-9), "higher_is_better": False}


def check_model(bundle: dict, current: pd.DataFrame, importance: list | None = None) -> dict:
    result = {"task": bundle["task"], "rows_checked": int(len(current))}
    ref = bundle.get("reference")
    if ref is not None:
        result["drift"] = detect_drift(ref, current, bundle["features"], settings.DRIFT_SHARE_THRESHOLD)
    perf = evaluate_on_new_data(bundle, current)
    result["performance"] = perf
    degraded = False
    if perf:
        worse = -perf["relative_change"] if perf["higher_is_better"] else perf["relative_change"]
        degraded = worse > settings.PERFORMANCE_DEGRADATION_THRESHOLD
        perf["degraded"] = bool(degraded)
    drift = result.get("drift", {}).get("dataset_drift", False)
    alerts, advice = [], []
    if importance and "drift" in result:
        key = {i["feature"] for i in importance[:3] if i["importance"] > 0}
        hit = [r["feature"] for r in result["drift"]["features"] if r["feature"] in key and r["drifted"]]
        result["drift"]["key_features_drifted"] = hit
        if hit and not drift:
            alerts.append(f"Drift in highly influential feature(s): {', '.join(hit)}.")
    if drift:
        top = ", ".join(r["feature"] for r in result["drift"]["features"][:3] if r["drifted"])
        alerts.append(f"Data drift detected ({result['drift']['drifted_features']}/{result['drift']['n_features']} features; e.g. {top}).")
    if degraded:
        alerts.append(f"Performance degradation: {perf['metric']} moved from {perf['baseline']:.3f} to {perf['current']:.3f}.")
    if alerts:
        advice = ["Review the drifted features and confirm the new data is valid.",
                  "Retrain a challenger model on recent data and compare it with the production model.",
                  "Promote the challenger only after validation and approval - models are never replaced automatically."]
    result.update(alert=bool(alerts), alerts=alerts, recommendations=advice)
    return result
