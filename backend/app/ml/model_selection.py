"""Shared AutoML machinery: candidate evaluation, leaderboard, selection and light hyper-parameter tuning."""
import time
import warnings

import numpy as np
from sklearn.base import clone
from sklearn.model_selection import RandomizedSearchCV, cross_validate
from sklearn.pipeline import Pipeline


def evaluate_candidates(candidates: dict, make_pipe, X, y, scoring: dict, cv, selection_fn, baseline_names=()) -> list[dict]:
    """Cross-validates every candidate. Returns leaderboard rows sorted best-first (baselines flagged)."""
    rows = []
    for name, est in candidates.items():
        t0 = time.time()
        row = {"model": name, "baseline": name in baseline_names, "status": "ok"}
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                res = cross_validate(make_pipe(est), X, y, cv=cv, scoring=scoring, error_score=np.nan, n_jobs=1)
            for k in scoring:
                vals = res[f"test_{k}"]
                row[f"cv_{k}"] = float(np.nanmean(vals)) if not np.all(np.isnan(vals)) else None
                row[f"cv_{k}_std"] = float(np.nanstd(vals)) if not np.all(np.isnan(vals)) else None
            tr = res.get("train_" + next(iter(scoring)), None)
            row["train_primary"] = float(np.nanmean(tr)) if tr is not None else None
            row["selection_score"] = selection_fn(row)
            if row["selection_score"] is None or np.isnan(row["selection_score"]):
                row["status"] = "failed"
        except Exception as exc:  # a failing candidate must never break the whole experiment
            row.update(status="failed", error=str(exc)[:200], selection_score=None)
        row["fit_seconds"] = round(time.time() - t0, 2)
        rows.append(row)
    rows.sort(key=lambda r: (r["status"] != "ok", r["baseline"], -(r["selection_score"] or -1e18)))
    for i, r in enumerate([r for r in rows if r["status"] == "ok" and not r["baseline"]], 1):
        r["rank"] = i
    return rows


def tune_pipeline(pipe: Pipeline, param_grid: dict, X, y, scoring: str, cv, n_iter: int = 10, seed: int = 42):
    """Randomised search over the final-estimator hyper-parameters. Returns (best_pipeline, best_score, best_params)."""
    if not param_grid:
        return None, None, None
    grid = {f"model__{k}": v for k, v in param_grid.items()}
    search = RandomizedSearchCV(pipe, grid, n_iter=n_iter, scoring=scoring, cv=cv, random_state=seed, n_jobs=1,
                                refit=True, error_score=np.nan)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        search.fit(X, y)
    params = {k.replace("model__", ""): v for k, v in search.best_params_.items()}
    return search.best_estimator_, float(search.best_score_), params


def get_params_safe(est) -> dict:
    try:
        return {k: v for k, v in est.get_params().items() if isinstance(v, (int, float, str, bool, type(None)))}
    except Exception:
        return {}
