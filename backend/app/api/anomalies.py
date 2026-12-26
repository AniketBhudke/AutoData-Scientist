from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import audit, get_current_user, get_dataset_for_user, require_permission
from app.models import Anomaly, User
from app.schemas.prediction import AnomalyFeedback, AnomalyRequest
from app.services import anomaly_service, dataset_service

router = APIRouter(prefix="/api/anomalies", tags=["anomalies"])


def _out(a: Anomaly) -> dict:
    return {"id": a.id, "record_id": a.record_id, "anomaly_score": a.anomaly_score, "severity": a.severity, "status": a.status,
            "explanation": a.explanation, "row_data": a.row_data, "run_id": a.run_id, "created_at": a.created_at.isoformat()}


@router.post("/detect", status_code=201)
def detect(body: AnomalyRequest, request: Request, user: User = Depends(require_permission("anomalies.analyze")), db: Session = Depends(get_db)):
    ds = get_dataset_for_user(db, user, body.dataset_id, write=True)
    df, ver = dataset_service.load_df(db, ds, body.version_id)
    # analyst feedback loop: records previously marked as false positives are suppressed
    fp = set(db.scalars(select(Anomaly.row_hash).where(Anomaly.dataset_id == ds.id, Anomaly.status == "false_positive")))
    try:
        res = anomaly_service.detect(df, ds.schema_json or [], body.methods, body.contamination, body.features, fp)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    for a in res["anomalies"]:
        db.add(Anomaly(dataset_id=ds.id, version_id=ver.id, run_id=res["run_id"], record_id=a["record_id"], row_hash=a["row_hash"],
                       anomaly_score=a["anomaly_score"], severity=a["severity"], methods=res["methods"], explanation=a["explanation"], row_data=a["row_data"]))
    db.commit()
    audit(db, user, "anomaly.detect", f"dataset:{ds.id}", {"run": res["run_id"], "found": len(res["anomalies"])}, request)
    return {"run_id": res["run_id"], "records_scanned": res["records_scanned"], "found": len(res["anomalies"]),
            "severity_counts": res["severity_counts"], "methods": res["methods"], "features": res["features"], "suppressed_false_positives": len(fp)}


@router.get("")
def list_anomalies(dataset_id: int, run_id: str | None = None, severity: str | None = None, status: str | None = None, limit: int = 500,
                   user: User = Depends(require_permission("anomalies.view")), db: Session = Depends(get_db)):
    ds = get_dataset_for_user(db, user, dataset_id)
    q = select(Anomaly).where(Anomaly.dataset_id == ds.id)
    if run_id is None:
        latest = db.scalar(select(Anomaly.run_id).where(Anomaly.dataset_id == ds.id).order_by(Anomaly.id.desc()).limit(1))
        run_id = latest
    if run_id:
        q = q.where(Anomaly.run_id == run_id)
    if severity:
        q = q.where(Anomaly.severity == severity)
    if status:
        q = q.where(Anomaly.status == status)
    rows = list(db.scalars(q.order_by(Anomaly.anomaly_score.desc()).limit(min(limit, 2000))))
    summary = {s: sum(r.severity == s for r in rows) for s in ("critical", "high", "medium", "low")}
    reviewed = [r for r in rows if r.status != "open"]
    precision = (sum(r.status == "confirmed" for r in reviewed) / len(reviewed)) if reviewed else None
    return {"run_id": run_id, "summary": summary, "reviewed": len(reviewed), "analyst_precision": precision, "items": [_out(r) for r in rows]}


@router.patch("/{anomaly_id}")
def feedback(anomaly_id: int, body: AnomalyFeedback, user: User = Depends(require_permission("anomalies.analyze")), db: Session = Depends(get_db)):
    a = db.get(Anomaly, anomaly_id)
    if not a:
        raise HTTPException(404, "Anomaly not found")
    get_dataset_for_user(db, user, a.dataset_id, write=True)
    a.status, a.reviewed_by = body.status, user.id
    db.commit()
    audit(db, user, "anomaly.review", f"anomaly:{a.id}", {"status": body.status})
    return _out(a)
