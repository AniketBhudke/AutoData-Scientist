from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, get_model_for_user, require_permission
from app.core.utils import to_jsonable
from app.ml import explainability
from app.models import Prediction, User
from app.schemas.prediction import PredictRequest
from app.services import ml_service

router = APIRouter(prefix="/api/ml", tags=["predictions"])


@router.post("/predict")
def predict(body: PredictRequest, user: User = Depends(require_permission("predictions.create")), db: Session = Depends(get_db)):
    m = get_model_for_user(db, user, body.model_id)
    bundle = ml_service.load_bundle(m)
    result = ml_service.predict(bundle, body.records, body.horizon)
    if body.explain and bundle["task"] in ("classification", "regression") and len(body.records) == 1:
        result["explanation"] = explainability.local_explanation(bundle, body.records[0])
    # prediction log feeds drift monitoring and audit
    db.add(Prediction(model_id=m.id, input_data=to_jsonable(body.records[:200]), output_data=to_jsonable(
        result.get("predictions") or result.get("forecast"))[:200], created_by=user.id))
    db.commit()
    return to_jsonable({**result, "model_id": m.id, "stage": m.stage})


@router.get("/predictions")
def history(model_id: int, limit: int = 50, user: User = Depends(require_permission("predictions.view")), db: Session = Depends(get_db)):
    get_model_for_user(db, user, model_id)
    rows = db.scalars(select(Prediction).where(Prediction.model_id == model_id).order_by(Prediction.id.desc()).limit(min(limit, 500)))
    return [{"id": p.id, "input": p.input_data, "output": p.output_data, "created_at": p.created_at.isoformat()} for p in rows]
