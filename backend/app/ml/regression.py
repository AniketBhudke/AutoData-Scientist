"""AutoML regression with RMSE-based, stability-aware model selection."""
import time
import warnings

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import KFold, train_test_split
from sklearn.pipeline import Pipeline

from app.ml.features import build_preprocessor, feature_defaults
from app.ml.model_selection import evaluate_candidates, get_params_safe, tune_pipeline

try:
    from xgboost import XGBRegressor
except Exception:  # pragma: no cover
    XGBRegressor = None

TREE_MODELS = {"Random Forest", "XGBoost", "Gradient Boosting"}

PARAM_GRIDS = {
    "Ridge Regression": {"alpha": [0.01, 0.1, 1, 10, 100]},
    "Random Forest": {"n_estimators": [100, 200, 300], "max_depth": [None, 8, 14], "min_samples_leaf": [1, 3, 8]},
    "Gradient Boosting": {"learning_rate": [0.03, 0.06, 0.1, 0.2], "max_depth": [None, 3, 6], "l2_regularization": [0, 0.1, 1.0]},
    "XGBoost": {"n_estimators": [150, 300, 500], "max_depth": [3, 4, 6], "learning_rate": [0.03, 0.06, 0.1], "subsample": [0.7, 0.9, 1.0]},
}


def regression_metrics(y_true, y_pred) -> dict:
    y_true, y_pred = np.asarray(y_true, float), np.asarray(y_pred, float)
    m = {"mae": float(mean_absolute_error(y_true, y_pred)),
         "rmse": float(np.sqrt(mean_squared_error(y_true, y_pred))), "r2": float(r2_score(y_true, y_pred))}
    nz = np.abs(y_true) > 1e-9
    m["mape"] = float(np.mean(np.abs((y_true[nz] - y_pred[nz]) / y_true[nz])) * 100) if nz.mean() > 0.95 else None
    return m


def train_regression(df: pd.DataFrame, target: str, features: list[str], test_size=0.2, tune=True, seed=42) -> dict:
    from app.core.config import settings
    from app.ml.explainability import permutation_importance_raw

    t0 = time.time()
    data = df[features + [target]].dropna(subset=[target])
    if len(data) > settings.MAX_TRAIN_ROWS:
        data = data.sample(settings.MAX_TRAIN_ROWS, random_state=seed)
    if len(data) < 30:
        raise ValueError("At least 30 labelled rows are required for regression")
    X, y = data[features], data[target].astype(float)
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=test_size, random_state=seed)
    cv = KFold(n_splits=5 if len(X_tr) >= 200 else 3, shuffle=True, random_state=seed)
    scoring = {"rmse": "neg_root_mean_squared_error", "mae": "neg_mean_absolute_error", "r2": "r2"}

    cands = {"Baseline (mean)": DummyRegressor(strategy="mean"), "Linear Regression": LinearRegression(),
             "Ridge Regression": Ridge(alpha=1.0),
             "Random Forest": RandomForestRegressor(n_estimators=80, min_samples_leaf=3, n_jobs=-1, random_state=seed),
             "Gradient Boosting": HistGradientBoostingRegressor(random_state=seed)}
    if XGBRegressor is not None:
        cands["XGBoost"] = XGBRegressor(n_estimators=150, max_depth=4, learning_rate=0.08, subsample=0.9, colsample_bytree=0.9,
                                        n_jobs=2, random_state=seed, verbosity=0)

    def selection(row):  # lower RMSE and lower fold variance are better -> negate to rank descending
        rm, sd = row.get("cv_rmse"), row.get("cv_rmse_std") or 0
        return None if rm is None else -(abs(rm) + 0.5 * sd) / (abs(y_tr.std()) + 1e-9)

    def make_pipe(est):
        pre, *_ = build_preprocessor(X_tr)
        return Pipeline([("pre", pre), ("model", est)])

    lb = evaluate_candidates(cands, make_pipe, X_tr, y_tr, scoring, cv, selection, baseline_names=("Baseline (mean)",))
    for r in lb:  # sklearn reports negated errors
        for k in ("cv_rmse", "cv_mae"):
            if r.get(k) is not None:
                r[k] = abs(r[k])
    ok = [r for r in lb if r["status"] == "ok" and not r["baseline"]]
    if not ok:
        raise ValueError("No candidate model could be trained on this data")
    best_name = ok[0]["model"]
    best_pipe = make_pipe(cands[best_name])
    notes = []
    if tune and best_name in PARAM_GRIDS and len(X_tr) >= 200:
        tp, tscore, tparams = tune_pipeline(make_pipe(cands[best_name]), PARAM_GRIDS[best_name], X_tr, y_tr,
                                            "neg_root_mean_squared_error", cv, n_iter=4)
        if tp is not None and tscore is not None and -tscore < ok[0]["cv_rmse"] * 0.999:
            best_pipe = tp
            notes.append(f"Hyper-parameter tuning improved CV RMSE {ok[0]['cv_rmse']:.2f} -> {-tscore:.2f} ({tparams}).")
        else:
            notes.append("Hyper-parameter tuning did not beat the default configuration; defaults kept.")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        best_pipe.fit(X_tr, y_tr)
    pred = best_pipe.predict(X_te)
    holdout = regression_metrics(y_te, pred)
    holdout.update(n_train=int(len(X_tr)), n_test=int(len(X_te)), train_r2=float(r2_score(y_tr, best_pipe.predict(X_tr))))
    base = next((r for r in lb if r["baseline"]), None)
    base_rmse = float(np.sqrt(np.mean((y_te - y_tr.mean()) ** 2)))
    holdout["baseline_rmse"] = base_rmse
    holdout["improvement_over_baseline_pct"] = float(100 * (1 - holdout["rmse"] / base_rmse))
    holdout["residual_sample"] = [{"actual": float(a), "predicted": float(p)} for a, p in zip(y_te.iloc[:300], pred[:300])]
    if holdout["r2"] < 0.3:
        notes.append("Low R2: the available features explain little of the target's variation.")
    if holdout["train_r2"] - holdout["r2"] > 0.2:
        notes.append("Overfitting signal: training R2 is much higher than holdout R2.")
    importance = permutation_importance_raw(best_pipe, X_te, y_te, scoring="neg_root_mean_squared_error")
    final = clone(best_pipe)
    final.fit(X, y)
    ref = X.sample(min(len(X), 2000), random_state=seed)
    bundle = {"task": "regression", "pipeline": final, "features": features, "target": target, "model_name": best_name,
              "defaults": feature_defaults(X), "reference": ref, "reference_target": data.loc[ref.index, target],
              "tree_based": best_name in TREE_MODELS, "metrics": holdout}
    return {"bundle": bundle, "model_name": best_name, "metrics": holdout, "leaderboard": lb, "importance": importance,
            "parameters": get_params_safe(final.named_steps["model"]), "notes": notes, "duration": time.time() - t0}
