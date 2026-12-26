"""Explainable AI: permutation importance, SHAP (tree models), baseline-occlusion local explanations, PDP."""
import warnings

import numpy as np
import pandas as pd
from sklearn.inspection import permutation_importance

try:
    import shap  # optional
except Exception:  # pragma: no cover
    shap = None


def permutation_importance_raw(pipe, X_te: pd.DataFrame, y_te, scoring: str, n_repeats=3, max_rows=2000) -> list[dict]:
    """Importance at the level of the *raw* input columns (works for any pipeline)."""
    if len(X_te) > max_rows:
        idx = X_te.sample(max_rows, random_state=0).index
        X_te, y_te = X_te.loc[idx], y_te.loc[idx]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        r = permutation_importance(pipe, X_te, y_te, scoring=scoring, n_repeats=n_repeats, random_state=0, n_jobs=1)
    total = np.clip(r.importances_mean, 0, None).sum() or 1.0
    rows = [{"feature": c, "importance": float(max(m, 0)), "std": float(s), "share": float(max(m, 0) / total)}
            for c, m, s in zip(X_te.columns, r.importances_mean, r.importances_std)]
    rows.sort(key=lambda x: -x["importance"])
    return rows


def _raw_name(transformed: str, raw_cols: list[str]) -> str:
    base = transformed.split("__", 1)[-1]
    for c in sorted(raw_cols, key=len, reverse=True):
        if base == c or base.startswith(c + "_"):
            return c
    return base


def shap_global(bundle: dict, X: pd.DataFrame, max_rows=500) -> list[dict] | None:
    """Mean |SHAP| aggregated back to raw features. Only for tree-based models."""
    if shap is None or not bundle.get("tree_based") or bundle["task"] not in ("classification", "regression"):
        return None
    pipe = bundle["pipeline"]
    Xs = X.sample(min(len(X), max_rows), random_state=0)
    try:
        pre, model = pipe.named_steps["pre"], pipe.named_steps["model"]
        Xt = pre.transform(Xs)
        names = list(pre.named_steps["prep"].get_feature_names_out())
        vals = shap.TreeExplainer(model).shap_values(Xt)
        arr = _positive_class(vals)
        imp = np.abs(arr).mean(axis=0)
        agg: dict[str, float] = {}
        for n, v in zip(names, imp):
            agg[_raw_name(n, bundle["features"])] = agg.get(_raw_name(n, bundle["features"]), 0) + float(v)
        total = sum(agg.values()) or 1
        return sorted([{"feature": k, "mean_abs_shap": v, "share": v / total} for k, v in agg.items()], key=lambda r: -r["mean_abs_shap"])
    except Exception:
        return None


def _positive_class(vals):
    if isinstance(vals, list):
        return np.asarray(vals[-1])
    vals = np.asarray(vals)
    return vals[:, :, -1] if vals.ndim == 3 else vals


def _predict_scalar(bundle, rows: pd.DataFrame, class_idx: int | None):
    pipe = bundle["pipeline"]
    if bundle["task"] == "classification":
        return pipe.predict_proba(rows)[:, class_idx]
    return pipe.predict(rows)


def local_explanation(bundle: dict, record: dict, method="auto", top_n=8) -> dict:
    feats = bundle["features"]
    row = pd.DataFrame([{f: record.get(f, np.nan) for f in feats}])
    for f in feats:  # coerce to training dtypes
        ref = bundle["reference"][f]
        if pd.api.types.is_numeric_dtype(ref):
            row[f] = pd.to_numeric(row[f], errors="coerce")
        elif pd.api.types.is_datetime64_any_dtype(ref):
            row[f] = pd.to_datetime(row[f], errors="coerce")
    pipe = bundle["pipeline"]
    class_idx = None
    if bundle["task"] == "classification":
        proba = pipe.predict_proba(row)[0]
        class_idx = int(np.argmax(proba))
    base_pred = float(_predict_scalar(bundle, row, class_idx)[0])
    use_shap = method in ("auto", "shap") and shap is not None and bundle.get("tree_based")
    contribs = None
    used = "baseline-occlusion"
    if use_shap:
        try:
            pre, model = pipe.named_steps["pre"], pipe.named_steps["model"]
            Xt = pre.transform(row)
            names = list(pre.named_steps["prep"].get_feature_names_out())
            vals = shap.TreeExplainer(model).shap_values(Xt)
            if isinstance(vals, list):
                arr = np.asarray(vals[class_idx])[0]
            else:
                vals = np.asarray(vals)
                arr = vals[0, :, class_idx] if vals.ndim == 3 else vals[0]
            agg: dict[str, float] = {}
            for n, v in zip(names, arr):
                k = _raw_name(n, feats)
                agg[k] = agg.get(k, 0.0) + float(v)
            contribs, used = agg, "shap"
        except Exception:
            contribs = None
    if contribs is None:  # model-agnostic: replace one feature at a time with its typical value
        ref = bundle["reference"]
        contribs = {}
        for f in feats:
            alt = row.copy()
            d = bundle["defaults"].get(f, {})
            alt[f] = d.get("default") if d.get("type") != "datetime" else pd.to_datetime(d.get("default"))
            if pd.api.types.is_numeric_dtype(ref[f]):
                alt[f] = pd.to_numeric(alt[f])
            contribs[f] = base_pred - float(_predict_scalar(bundle, alt, class_idx)[0])
    items = sorted(contribs.items(), key=lambda kv: -abs(kv[1]))[:top_n]
    unit = "probability" if bundle["task"] == "classification" else bundle.get("target", "value")
    out = []
    for f, v in items:
        val = row[f].iloc[0]
        out.append({"feature": f, "value": None if pd.isna(val) else (val.item() if hasattr(val, "item") else str(val)),
                    "contribution": float(v), "direction": "increases" if v > 0 else "decreases"})
    label = bundle["classes"][class_idx] if class_idx is not None else None
    summary = [f"{o['feature']} = {o['value']} {o['direction']} the {'probability of ' + str(label) if label else 'predicted ' + str(unit)} "
               f"by {abs(o['contribution']):.3f}" for o in out[:4]]
    return {"method": used, "prediction": base_pred, "explained_class": label, "contributions": out, "summary": summary,
            "note": "Explanations describe model behaviour (associations in the training data), not causal effects."}


def partial_dependence(bundle: dict, feature: str, n_points=15, max_rows=400) -> dict:
    ref = bundle["reference"]
    sample = ref.sample(min(len(ref), max_rows), random_state=0).copy()
    pipe = bundle["pipeline"]
    class_idx = 1 if bundle["task"] == "classification" and len(bundle["classes"]) >= 2 else None
    s = ref[feature]
    if pd.api.types.is_numeric_dtype(s):
        grid = np.unique(np.quantile(s.dropna(), np.linspace(0.02, 0.98, n_points)))
        kind = "numeric"
    else:
        grid = list(s.astype(str).value_counts().index[:10])
        kind = "categorical"
    ys = []
    for g in grid:
        tmp = sample.copy()
        tmp[feature] = g
        ys.append(float(np.mean(_predict_scalar(bundle, tmp, class_idx))))
    label = bundle["classes"][class_idx] if class_idx is not None else bundle.get("target")
    return {"feature": feature, "kind": kind, "grid": [g.item() if hasattr(g, "item") else g for g in grid], "average_prediction": ys,
            "output": f"P({label})" if class_idx is not None else str(label)}
