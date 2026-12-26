"""Orchestrates training, model registry, persistence and prediction."""
import logging
from functools import lru_cache

import joblib
import numpy as np
import pandas as pd
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.utils import to_jsonable
from app.ml import classification, clustering, forecasting, regression
from app.ml.features import select_features
from app.ml.task_detection import infer_task
from app.models import Dataset, Experiment, ModelRegistry, User
from app.schemas.prediction import TrainRequest
from app.services import dataset_service, storage

log = logging.getLogger("intellipulse.ml")


def run_training(db: Session, user: User, ds: Dataset, req: TrainRequest) -> tuple[Experiment, ModelRegistry]:
    df, ver = dataset_service.load_df(db, ds, req.version_id)
    schema = ds.schema_json or []
    task = req.task
    try:
        if task == "auto":
            if req.date_column and req.target:
                task = "forecasting"
            elif req.target:
                task = infer_task(df, req.target)
            else:
                task = "clustering"
        if task in ("classification", "regression"):
            if not req.target or req.target not in df.columns:
                raise HTTPException(400, "A valid target column is required")
            feats, dropped, warns = select_features(df, schema, req.target, req.features)
            fn = classification.train_classification if task == "classification" else regression.train_regression
            res = fn(df, req.target, feats, test_size=req.test_size, tune=req.tune)
            res["notes"] = warns + res["notes"] + ([f"Automatically excluded: {dropped}"] if dropped else [])
        elif task == "clustering":
            feats, dropped, _ = select_features(df, schema, None, req.features)
            res = clustering.train_clustering(df, feats, max_clusters=req.max_clusters)
        elif task == "forecasting":
            dcol = req.date_column or next((c["name"] for c in schema if c["semantic_type"] == "datetime"), None)
            if not dcol or not req.target:
                raise HTTPException(400, "Forecasting needs a date column and a numeric target")
            if not pd.api.types.is_datetime64_any_dtype(df[dcol]):
                df[dcol] = pd.to_datetime(df[dcol], errors="coerce")
            feats = [dcol]
            res = forecasting.train_forecasting(df, dcol, req.target, req.horizon, req.freq)
        else:
            raise HTTPException(400, f"Unknown task {task}")
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(422, str(exc))

    exp = Experiment(
        dataset_id=ds.id, version_id=ver.id, task_type=task, target=req.target, model_type=res["model_name"], features=feats,
        parameters=to_jsonable({"request": req.model_dump(), "model_params": res["parameters"]}),
        metrics=to_jsonable(res["metrics"]), leaderboard=to_jsonable(res["leaderboard"]), importance=to_jsonable(res["importance"]),
        notes=res["notes"], duration_seconds=round(res["duration"], 2), created_by=user.id)
    db.add(exp)
    db.commit()
    prev = db.scalar(select(func.max(ModelRegistry.version)).where(
        ModelRegistry.dataset_id == ds.id, ModelRegistry.task_type == task, ModelRegistry.target == req.target)) or 0
    path = storage.artifacts_dir("models") / f"model_{exp.id}.joblib"
    res["bundle"]["dataset_version_id"] = ver.id
    joblib.dump(res["bundle"], path)
    reg = ModelRegistry(experiment_id=exp.id, dataset_id=ds.id, name=f"{ds.name} · {task} · {req.target or 'segments'}",
                        version=prev + 1, task_type=task, target=req.target, model_path=str(path), stage="staging",
                        metrics=to_jsonable(_headline(task, res["metrics"])))
    db.add(reg)
    db.commit()
    _log_mlflow(ds, exp, reg, res)
    try:
        from app.ai import rag_pipeline
        rag_pipeline.add_model_chunk(db, ds, exp)
    except Exception:
        pass
    return exp, reg


def _headline(task: str, m: dict) -> dict:
    keys = {"classification": ["f1", "precision", "recall", "roc_auc", "accuracy"], "regression": ["rmse", "mae", "r2"],
            "forecasting": ["rmse", "mae", "mape"], "clustering": ["silhouette", "n_clusters"]}[task]
    return {k: m.get(k) for k in keys}


def _log_mlflow(ds, exp, reg, res) -> None:
    if not settings.MLFLOW_TRACKING_URI:
        return
    try:  # optional dependency
        import mlflow
        mlflow.set_tracking_uri(settings.MLFLOW_TRACKING_URI)
        mlflow.set_experiment(f"dataset-{ds.id}-{ds.name}")
        with mlflow.start_run(run_name=f"exp-{exp.id}-{exp.model_type}"):
            mlflow.log_params({"task": exp.task_type, "target": exp.target, "model": exp.model_type, "registry_version": reg.version})
            mlflow.log_metrics({k: v for k, v in _headline(exp.task_type, res["metrics"]).items() if isinstance(v, (int, float))})
    except Exception as exc:  # pragma: no cover
        log.warning("MLflow logging skipped: %s", exc)


@lru_cache(maxsize=8)
def _load_cached(path: str, mtime: float):
    return joblib.load(path)


def load_bundle(reg: ModelRegistry) -> dict:
    import os
    p = os.path.realpath(reg.model_path)
    if str(settings.storage_path.resolve()) not in p:
        raise HTTPException(403, "Model path outside storage")
    if not os.path.exists(p):
        raise HTTPException(410, "Model artifact missing")
    return _load_cached(p, os.path.getmtime(p))


def predict(bundle: dict, records: list[dict], horizon: int | None = None) -> dict:
    task = bundle["task"]
    if task == "forecasting":
        h = horizon or 6
        return {"task": task, "forecast": forecasting.forecast_from_bundle(bundle, h), "model": bundle["model_name"]}
    if not records:
        raise HTTPException(400, "Provide at least one record")
    if len(records) > 5000:
        raise HTTPException(413, "At most 5000 records per request")
    feats = bundle["features"]
    X = pd.DataFrame([{f: r.get(f, np.nan) for f in feats} for r in records])
    ref = bundle["reference"]
    for f in feats:
        if pd.api.types.is_datetime64_any_dtype(ref[f]):
            X[f] = pd.to_datetime(X[f], errors="coerce")
        elif pd.api.types.is_numeric_dtype(ref[f]):
            X[f] = pd.to_numeric(X[f], errors="coerce")
    if task == "classification":
        proba = bundle["pipeline"].predict_proba(X)
        idx = proba.argmax(axis=1)
        classes = bundle["classes"]
        out = [{"prediction": classes[i], "confidence": float(p[i]), "probabilities": {c: float(v) for c, v in zip(classes, p)}}
               for i, p in zip(idx, proba)]
    elif task == "regression":
        out = [{"prediction": float(v)} for v in bundle["pipeline"].predict(X)]
    else:
        Xt = bundle["pre"].transform(X)
        labels = bundle["assigner"].predict(Xt)
        prof = {p["cluster"]: p["label"] for p in bundle["profiles"]}
        out = [{"prediction": int(c), "segment": prof.get(int(c))} for c in labels]
    return {"task": task, "predictions": out, "model": bundle["model_name"]}
