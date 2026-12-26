from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import audit, get_current_user, get_dataset_for_user, get_model_for_user, require_permission
from app.core.utils import to_jsonable
from app.models import DriftReport, Experiment, Prediction, User
from app.monitoring import model_monitor
from app.schemas.prediction import DriftCheckRequest
from app.services import dataset_service, ml_service

import pandas as pd

router = APIRouter(prefix="/api/monitoring", tags=["monitoring"])


@router.post("/check", status_code=201)
def check(body: DriftCheckRequest, request: Request, user: User = Depends(require_permission("models.monitor")), db: Session = Depends(get_db)):
    m = get_model_for_user(db, user, body.model_id, write=True)
    bundle = ml_service.load_bundle(m)
    ds = get_dataset_for_user(db, user, m.dataset_id)
    if bundle["task"] not in ("classification", "regression", "clustering"):
        raise HTTPException(400, "Drift monitoring supports classification, regression and clustering models")
    ver_id = None
    if body.source == "predictions":
        recs = []
        for p in db.scalars(select(Prediction).where(Prediction.model_id == m.id).order_by(Prediction.id.desc()).limit(200)):
            recs += p.input_data or []
        if len(recs) < 30:
            raise HTTPException(422, "At least 30 logged prediction inputs are needed")
        current = pd.DataFrame(recs)
    else:
        current, ver = dataset_service.load_df(db, ds, body.version_id)
        ver_id = ver.id
    res = to_jsonable(model_monitor.check_model(bundle, current, db.get(Experiment, m.experiment_id).importance))
    db.add(DriftReport(model_id=m.id, dataset_id=ds.id, version_id=ver_id, result=res, alert=1 if res["alert"] else 0))
    db.commit()
    audit(db, user, "monitoring.check", f"model:{m.id}", {"alert": res["alert"]}, request)
    return res


@router.get("/drift")
def history(model_id: int, limit: int = 20, user: User = Depends(require_permission("models.monitor")), db: Session = Depends(get_db)):
    m = get_model_for_user(db, user, model_id)
    rows = db.scalars(select(DriftReport).where(DriftReport.model_id == m.id).order_by(DriftReport.id.desc()).limit(min(limit, 100)))
    return [{"id": r.id, "created_at": r.created_at.isoformat(), "alert": bool(r.alert), "version_id": r.version_id, "result": r.result} for r in rows]
