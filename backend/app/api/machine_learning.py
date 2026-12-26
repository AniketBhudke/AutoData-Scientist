from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import (accessible_workspace_ids, audit, get_dataset_for_user,
                           get_model_for_governance, get_model_for_user, require_permission)
from app.core.utils import to_jsonable
from app.ml import explainability
from app.models import Experiment, ModelDeploymentRequest, ModelRegistry, User
from app.schemas.prediction import ExplainInstanceRequest, TrainRequest
from app.schemas.user import DeploymentRequestCreate
from app.services import ml_service, notification_service

router = APIRouter(prefix="/api/ml", tags=["machine-learning"])


def _exp_out(e: Experiment, full=False) -> dict:
    d = {"id": e.id, "dataset_id": e.dataset_id, "version_id": e.version_id, "task_type": e.task_type, "target": e.target,
         "model_type": e.model_type, "metrics": e.metrics, "notes": e.notes, "duration_seconds": e.duration_seconds,
         "created_at": e.created_at.isoformat()}
    if full:
        d.update(features=e.features, parameters=e.parameters, leaderboard=e.leaderboard, importance=e.importance)
    else:
        d["metrics"] = {k: v for k, v in (e.metrics or {}).items() if isinstance(v, (int, float, str, type(None)))}
    return d


def _model_out(m: ModelRegistry) -> dict:
    return {"id": m.id, "name": m.name, "version": m.version, "task_type": m.task_type, "target": m.target, "stage": m.stage,
            "metrics": m.metrics, "experiment_id": m.experiment_id, "dataset_id": m.dataset_id, "approved_by": m.approved_by,
            "created_at": m.created_at.isoformat()}


@router.post("/train", status_code=201)
def train(body: TrainRequest, request: Request, user: User = Depends(require_permission("models.train")), db: Session = Depends(get_db)):
    ds = get_dataset_for_user(db, user, body.dataset_id, write=True)
    exp, reg = ml_service.run_training(db, user, ds, body)
    audit(db, user, "ml.train", f"experiment:{exp.id}", {"task": exp.task_type, "model": exp.model_type}, request)
    return {"experiment": _exp_out(exp, full=True), "model": _model_out(reg)}


@router.get("/experiments")
def experiments(dataset_id: int | None = None, user: User = Depends(require_permission("models.view")), db: Session = Depends(get_db)):
    q = select(Experiment).where(Experiment.dataset_id.in_(
        [d for d in _dataset_ids(db, user)] if dataset_id is None else [get_dataset_for_user(db, user, dataset_id).id]))
    return [_exp_out(e) for e in db.scalars(q.order_by(Experiment.id.desc()).limit(100))]


def _dataset_ids(db, user):
    from app.models import Dataset
    return list(db.scalars(select(Dataset.id).where(Dataset.workspace_id.in_(accessible_workspace_ids(db, user)))))


@router.get("/experiments/{exp_id}")
def experiment(exp_id: int, user: User = Depends(require_permission("models.view")), db: Session = Depends(get_db)):
    e = db.get(Experiment, exp_id)
    if not e:
        raise HTTPException(404, "Experiment not found")
    get_dataset_for_user(db, user, e.dataset_id)
    return _exp_out(e, full=True)


@router.get("/models")
def models(dataset_id: int | None = None, user: User = Depends(require_permission("models.view")), db: Session = Depends(get_db)):
    ids = _dataset_ids(db, user) if dataset_id is None else [get_dataset_for_user(db, user, dataset_id).id]
    rows = list(db.scalars(select(ModelRegistry).where(ModelRegistry.dataset_id.in_(ids)).order_by(ModelRegistry.id.desc())))
    out = []
    for m in rows:
        item = _model_out(m)
        latest_req = db.scalar(select(ModelDeploymentRequest).where(
            ModelDeploymentRequest.model_id == m.id
        ).order_by(ModelDeploymentRequest.id.desc()).limit(1))
        item["deployment_request_status"] = latest_req.status if latest_req else None
        out.append(item)
    return out


@router.post("/models/{model_id}/request-approval", status_code=201)
def request_approval(model_id: int, body: DeploymentRequestCreate, request: Request,
                     user: User = Depends(require_permission("models.train")), db: Session = Depends(get_db)):
    """Analysts request administrator approval to promote a trained model to production."""
    m = get_model_for_user(db, user, model_id, write=True)
    if m.stage == "production":
        raise HTTPException(400, "Model is already in production")
    existing = db.scalar(select(ModelDeploymentRequest).where(
        ModelDeploymentRequest.model_id == m.id,
        ModelDeploymentRequest.status == "pending",
    ))
    if existing:
        raise HTTPException(409, "A deployment approval request is already pending for this model")
    req = ModelDeploymentRequest(model_id=m.id, dataset_id=m.dataset_id, requested_by=user.id, notes=body.notes)
    db.add(req)
    db.commit()
    audit(db, user, "ml.request_approval", f"model:{m.id}", {"request_id": req.id}, request)
    notification_service.notify_admins(
        db, "Model Approval Requested",
        f"{user.name} requested production deployment for '{m.name}' (v{m.version}).",
        "warn", link="/admin/governance",
    )
    return {"id": req.id, "model_id": m.id, "status": req.status, "created_at": req.created_at.isoformat()}


@router.get("/deployment-requests")
def my_deployment_requests(dataset_id: int | None = None, user: User = Depends(require_permission("models.view")), db: Session = Depends(get_db)):
    ids = _dataset_ids(db, user) if dataset_id is None else [get_dataset_for_user(db, user, dataset_id).id]
    rows = db.scalars(select(ModelDeploymentRequest).where(
        ModelDeploymentRequest.dataset_id.in_(ids)
    ).order_by(ModelDeploymentRequest.id.desc()).limit(100))
    return [{
        "id": r.id, "model_id": r.model_id, "dataset_id": r.dataset_id,
        "status": r.status, "notes": r.notes, "review_comment": r.review_comment,
        "created_at": r.created_at.isoformat(),
        "reviewed_at": r.reviewed_at.isoformat() if r.reviewed_at else None,
    } for r in rows]


@router.post("/experiments/compare")
def compare_experiments(experiment_ids: list[int], user: User = Depends(require_permission("models.view")), db: Session = Depends(get_db)):
    if not experiment_ids or len(experiment_ids) > 6:
        raise HTTPException(422, "Select between 1 and 6 experiments to compare")
    out = []
    for eid in experiment_ids:
        e = db.get(Experiment, eid)
        if not e:
            continue
        get_dataset_for_user(db, user, e.dataset_id)
        out.append(_exp_out(e, full=False))
    return out


@router.post("/models/{model_id}/promote")
def promote(model_id: int, request: Request, user: User = Depends(require_permission("models.approve")), db: Session = Depends(get_db)):
    """Human-approved promotion to production. The previous production model is archived, never silently replaced."""
    m = get_model_for_governance(db, model_id)
    for other in db.scalars(select(ModelRegistry).where(ModelRegistry.dataset_id == m.dataset_id, ModelRegistry.task_type == m.task_type,
                                                        ModelRegistry.target == m.target, ModelRegistry.stage == "production")):
        other.stage = "archived"
    m.stage, m.approved_by = "production", user.id
    db.commit()
    audit(db, user, "ml.promote", f"model:{m.id}", request=request)
    return _model_out(m)


@router.post("/models/{model_id}/archive")
def archive(model_id: int, user: User = Depends(require_permission("models.approve")), db: Session = Depends(get_db)):
    m = get_model_for_governance(db, model_id)
    m.stage = "archived"
    db.commit()
    return _model_out(m)


@router.get("/models/{model_id}/schema")
def model_schema(model_id: int, user: User = Depends(require_permission("models.view")), db: Session = Depends(get_db)):
    m = get_model_for_user(db, user, model_id)
    b = ml_service.load_bundle(m)
    return {"task": b["task"], "features": b["features"], "defaults": to_jsonable(b["defaults"]), "classes": b.get("classes"),
            "target": b.get("target"), "model_name": b["model_name"]}


@router.get("/{model_id:int}/explain")
def explain(model_id: int, method: str = "permutation", feature: str | None = None, user: User = Depends(require_permission("models.view")), db: Session = Depends(get_db)):
    m = get_model_for_user(db, user, model_id)
    b = ml_service.load_bundle(m)
    exp = db.get(Experiment, m.experiment_id)
    out = {"model_id": m.id, "task": b["task"], "model_name": b["model_name"], "target": b.get("target"), "importance": exp.importance,
           "importance_method": "permutation importance on held-out data"}
    if b["task"] == "clustering":
        out["profiles"] = b["profiles"]
    if b["task"] in ("classification", "regression"):
        if method == "shap":
            sg = explainability.shap_global(b, b["reference"])
            out["shap"] = sg
            if sg is None:
                out["shap_note"] = "SHAP is available only for tree-based models with the 'shap' package installed."
        if feature:
            if feature not in b["features"]:
                raise HTTPException(404, "Unknown feature")
            out["partial_dependence"] = explainability.partial_dependence(b, feature)
    return to_jsonable(out)


@router.post("/{model_id:int}/explain-instance")
def explain_instance(model_id: int, body: ExplainInstanceRequest, user: User = Depends(require_permission("models.view")), db: Session = Depends(get_db)):
    m = get_model_for_user(db, user, model_id)
    b = ml_service.load_bundle(m)
    if b["task"] not in ("classification", "regression"):
        raise HTTPException(400, "Instance explanations are available for classification and regression models")
    return to_jsonable(explainability.local_explanation(b, body.record, body.method, body.top_n))
