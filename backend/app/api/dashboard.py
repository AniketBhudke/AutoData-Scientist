from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import accessible_workspace_ids, require_permission
from app.models import (AuditLog, DataProfile, Dataset, Experiment, ModelRegistry, Prediction,
                        Recommendation, Report, User)

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("")
def personal_dashboard(user: User = Depends(require_permission("analytics.view")), db: Session = Depends(get_db)):
    workspace_ids = accessible_workspace_ids(db, user)
    all_dataset_ids = list(db.scalars(select(Dataset.id).where(Dataset.workspace_id.in_(workspace_ids))))
    total_records = db.scalar(select(func.coalesce(func.sum(Dataset.row_count), 0)).where(
        Dataset.workspace_id.in_(workspace_ids)
    )) or 0
    datasets = list(db.scalars(
        select(Dataset).where(Dataset.workspace_id.in_(workspace_ids)).order_by(Dataset.created_at.desc()).limit(8)
    ))

    exp_filter = (Experiment.dataset_id.in_(all_dataset_ids)) if all_dataset_ids else False
    experiments = list(db.scalars(
        select(Experiment).where(exp_filter).order_by(Experiment.created_at.desc()).limit(8)
    )) if all_dataset_ids else []
    total_experiments = (db.scalar(select(func.count(Experiment.id)).where(
        Experiment.dataset_id.in_(all_dataset_ids)
    )) or 0) if all_dataset_ids else 0

    all_model_ids = list(db.scalars(
        select(ModelRegistry.id).where(ModelRegistry.dataset_id.in_(all_dataset_ids))
    )) if all_dataset_ids else []
    models = list(db.scalars(
        select(ModelRegistry).where(ModelRegistry.id.in_(all_model_ids)).order_by(ModelRegistry.created_at.desc()).limit(8)
    )) if all_model_ids else []
    production_models = sum(1 for m in models if m.stage == "production")

    predictions = list(db.scalars(
        select(Prediction).where(Prediction.model_id.in_(all_model_ids)).order_by(Prediction.created_at.desc()).limit(8)
    )) if all_model_ids else []
    total_predictions = (db.scalar(select(func.count(Prediction.id)).where(
        Prediction.model_id.in_(all_model_ids)
    )) or 0) if all_model_ids else 0

    reports = list(db.scalars(
        select(Report).where(Report.dataset_id.in_(all_dataset_ids)).order_by(Report.created_at.desc()).limit(8)
    )) if all_dataset_ids else []
    total_reports = (db.scalar(select(func.count(Report.id)).where(
        Report.dataset_id.in_(all_dataset_ids)
    )) or 0) if all_dataset_ids else 0

    recommendations = list(db.scalars(
        select(Recommendation).where(Recommendation.dataset_id.in_(all_dataset_ids))
        .order_by(Recommendation.created_at.desc()).limit(5)
    )) if all_dataset_ids else []

    activity = list(db.scalars(
        select(AuditLog).where(AuditLog.user_id == user.id).order_by(AuditLog.id.desc()).limit(12)
    ))

    quality = []
    for dataset in datasets:
        profile = db.scalar(select(DataProfile).where(DataProfile.dataset_id == dataset.id)
                            .order_by(DataProfile.id.desc()).limit(1))
        quality.append({
            "dataset_id": dataset.id,
            "name": dataset.name,
            "quality_score": (profile.profile_json or {}).get("quality", {}).get("quality_score")
            if profile else None,
        })
    scored = [q["quality_score"] for q in quality if q["quality_score"] is not None]
    avg_quality = round(sum(scored) / len(scored)) if scored else None

    return {
        "summary": {
            "total_datasets": len(all_dataset_ids),
            "total_records": int(total_records),
            "total_experiments": total_experiments,
            "total_models": len(all_model_ids),
            "production_models": production_models,
            "total_predictions": total_predictions,
            "total_reports": total_reports,
            "avg_quality_score": avg_quality,
        },
        "datasets": [{
            "id": d.id, "name": d.name, "row_count": d.row_count, "col_count": d.col_count,
            "created_at": d.created_at.isoformat(),
        } for d in datasets],
        "experiments": [{
            "id": e.id, "dataset_id": e.dataset_id, "task_type": e.task_type,
            "model_type": e.model_type, "metrics": e.metrics or {},
            "created_at": e.created_at.isoformat(),
        } for e in experiments],
        "models": [{
            "id": m.id, "name": m.name, "task_type": m.task_type, "stage": m.stage,
            "metrics": m.metrics or {}, "created_at": m.created_at.isoformat(),
        } for m in models],
        "predictions": [{
            "id": p.id, "model_id": p.model_id, "created_at": p.created_at.isoformat(),
        } for p in predictions],
        "reports": [{
            "id": r.id, "dataset_id": r.dataset_id, "format": r.format,
            "created_at": r.created_at.isoformat(),
        } for r in reports],
        "recommendations": [{
            "id": rec.id, "dataset_id": rec.dataset_id, "priority": rec.priority,
            "title": rec.title, "category": rec.category, "status": rec.status,
        } for rec in recommendations],
        "quality": quality,
        "recent_activity": [{
            "id": row.id, "action": row.action, "resource": row.resource,
            "created_at": row.created_at.isoformat(),
        } for row in activity],
    }
