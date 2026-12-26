import os
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db, utcnow
from app.core.deps import audit, get_current_user, get_dataset_for_user, require_permission
from app.models import Report, User
from app.schemas.prediction import ReportRequest
from app.services import report_service, storage

router = APIRouter(prefix="/api/reports", tags=["reports"])
MEDIA = {"pdf": "application/pdf", "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "csv": "text/csv"}


@router.post("/generate", status_code=201)
def generate(body: ReportRequest, request: Request, user: User = Depends(require_permission("reports.export")), db: Session = Depends(get_db)):
    ds = get_dataset_for_user(db, user, body.dataset_id, write=True)
    ctx = report_service.gather(db, ds)
    stamp = utcnow().strftime("%Y%m%d_%H%M%S")
    path = storage.artifacts_dir("reports") / f"report_{ds.id}_{stamp}.{body.format}"
    if body.format == "pdf":
        report_service.build_pdf(ctx, str(path))
    elif body.format == "xlsx":
        report_service.build_excel(ctx, str(path))
    else:
        report_service.build_csv(ctx, str(path), body.csv_section)
    rep = Report(dataset_id=ds.id, report_path=str(path), format=body.format, created_by=user.id)
    db.add(rep)
    db.commit()
    audit(db, user, "report.generate", f"report:{rep.id}", {"format": body.format}, request)
    return {"id": rep.id, "format": rep.format, "created_at": rep.created_at.isoformat()}


@router.get("")
def list_reports(dataset_id: int, user: User = Depends(require_permission("reports.view")), db: Session = Depends(get_db)):
    ds = get_dataset_for_user(db, user, dataset_id)
    return [{"id": r.id, "format": r.format, "created_at": r.created_at.isoformat(), "filename": Path(r.report_path).name}
            for r in db.scalars(select(Report).where(Report.dataset_id == ds.id).order_by(Report.id.desc()))]


@router.get("/{report_id}/download")
def download(report_id: int, user: User = Depends(require_permission("reports.view")), db: Session = Depends(get_db)):
    r = db.get(Report, report_id)
    if not r:
        raise HTTPException(404, "Report not found")
    get_dataset_for_user(db, user, r.dataset_id)
    p = os.path.realpath(r.report_path)
    if str(settings.storage_path.resolve()) not in p or not os.path.exists(p):
        raise HTTPException(404, "File not available")
    return FileResponse(p, media_type=MEDIA[r.format], filename=Path(p).name)
