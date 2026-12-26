from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.ai.llm_service import get_llm, safe_complete
from app.core.database import get_db
from app.core.deps import audit, get_current_user, get_dataset_for_user, require_permission
from app.core.utils import to_jsonable
from app.models import Anomaly, DriftReport, Experiment, ModelRegistry, Recommendation, User
from app.schemas.prediction import RecommendationStatus
from app.services import dataset_service, recommendation_service

router = APIRouter(prefix="/api/recommendations", tags=["recommendations"])


def _out(r: Recommendation) -> dict:
    return {"id": r.id, "category": r.category, "priority": r.priority, "title": r.title, "observation": r.recommendation,
            "actions": r.actions, "evidence": r.evidence, "caveat": r.caveat, "status": r.status, "created_at": r.created_at.isoformat()}


@router.get("")
def list_recs(dataset_id: int, user: User = Depends(require_permission("recommendations.view")), db: Session = Depends(get_db)):
    ds = get_dataset_for_user(db, user, dataset_id)
    return [_out(r) for r in db.scalars(select(Recommendation).where(Recommendation.dataset_id == ds.id).order_by(Recommendation.id))]


@router.post("/generate", status_code=201)
def generate(dataset_id: int, user: User = Depends(require_permission("recommendations.manage")), db: Session = Depends(get_db)):
    ds = get_dataset_for_user(db, user, dataset_id, write=True)
    df, ver = dataset_service.load_df(db, ds)
    profile = dataset_service.ensure_profile(db, ds, ver, df)
    exps = {}
    for e in db.scalars(select(Experiment).where(Experiment.dataset_id == ds.id).order_by(Experiment.id)):
        exps[(e.task_type, e.target)] = {"id": e.id, "task_type": e.task_type, "target": e.target, "model_type": e.model_type, "metrics": e.metrics or {}, "importance": e.importance}
    latest_run = db.scalar(select(Anomaly.run_id).where(Anomaly.dataset_id == ds.id).order_by(Anomaly.id.desc()).limit(1))
    summary = None
    if latest_run:
        rows = list(db.scalars(select(Anomaly).where(Anomaly.run_id == latest_run, Anomaly.status != "false_positive")))
        summary = {s: sum(r.severity == s for r in rows) for s in ("critical", "high", "medium", "low")}
    drift = [d.result.get("alerts", [None])[0] for d in db.scalars(select(DriftReport).where(DriftReport.dataset_id == ds.id, DriftReport.alert == 1).order_by(DriftReport.id.desc()).limit(2))]
    recs = recommendation_service.build_recommendations(df, ds.schema_json or [], profile, list(exps.values()), summary, [d for d in drift if d])
    # human-in-the-loop: keep reviewed items, regenerate the pending ones
    db.execute(delete(Recommendation).where(Recommendation.dataset_id == ds.id, Recommendation.status == "pending"))
    kept = {r.title for r in db.scalars(select(Recommendation).where(Recommendation.dataset_id == ds.id))}
    narrative = None
    for r in recs:
        if r["title"] in kept:
            continue
        db.add(Recommendation(dataset_id=ds.id, category=r["category"], priority=r["priority"], title=r["title"], recommendation=r["recommendation"],
                              actions=r["actions"], evidence=to_jsonable(r["evidence"]), caveat=r["caveat"]))
    db.commit()
    if recs and not get_llm().is_offline:  # LLM only rephrases measured evidence
        narrative = safe_complete("Summarise these analytics findings for an executive in 3 sentences. Use only the facts given; do not add causes or numbers.",
                                  "\n".join(f"- [{r['priority']}] {r['title']}: {r['recommendation']}" for r in recs[:8]))
    audit(db, user, "recommendations.generate", f"dataset:{ds.id}", {"count": len(recs)})
    return {"count": len(recs), "narrative": narrative}


@router.patch("/{rec_id}")
def review(rec_id: int, body: RecommendationStatus, user: User = Depends(require_permission("recommendations.manage")), db: Session = Depends(get_db)):
    r = db.get(Recommendation, rec_id)
    if not r:
        raise HTTPException(404, "Recommendation not found")
    get_dataset_for_user(db, user, r.dataset_id, write=True)
    r.status, r.reviewed_by = body.status, user.id
    db.commit()
    audit(db, user, "recommendations.review", f"recommendation:{r.id}", {"status": body.status})
    return _out(r)
