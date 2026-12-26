from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import rag_pipeline
from app.core.config import settings
from app.core.database import get_db
from app.core.deps import (accessible_workspace_ids, audit, default_workspace, get_current_user,
                           get_dataset_for_user, require_permission, workspace_allows_write)
from app.core.utils import to_jsonable
from app.ml.task_detection import suggest_tasks
from app.models import Dataset, DatasetVersion, Experiment, ModelRegistry, User
from app.schemas.dataset import ApiImport, DatabaseImport, DatasetOut, DocumentIn, PreprocessOptions
from app.services import dashboard_service, dataset_service, ingestion_service, preprocessing_service

router = APIRouter(prefix="/api/datasets", tags=["datasets"])
writer = require_permission("datasets.write")


def _resolve_workspace(db, user, workspace_id):
    if workspace_id is None:
        return default_workspace(db, user).id
    if workspace_id not in accessible_workspace_ids(db, user):
        raise HTTPException(404, "Workspace not found")
    if not workspace_allows_write(db, user, workspace_id):
        raise HTTPException(403, "Your workspace role is read-only")
    return workspace_id


@router.post("/upload", response_model=DatasetOut, status_code=201)
async def upload(request: Request, file: UploadFile = File(...), name: str | None = Form(None), description: str | None = Form(None),
                 workspace_id: int | None = Form(None), user: User = Depends(require_permission("datasets.upload")), db: Session = Depends(get_db)):
    content = await file.read(settings.MAX_UPLOAD_MB * 1024 * 1024 + 1)
    df = ingestion_service.read_upload(file.filename or "upload.csv", content)
    ds, _ = dataset_service.create_dataset(db, user, _resolve_workspace(db, user, workspace_id), name or (file.filename or "dataset").rsplit(".", 1)[0],
                                           file.filename or "upload", df, "file", description)
    audit(db, user, "dataset.upload", f"dataset:{ds.id}", {"rows": len(df), "file": file.filename}, request)
    return ds


@router.post("/import/api", response_model=DatasetOut, status_code=201)
def import_api(body: ApiImport, request: Request, user: User = Depends(require_permission("datasets.upload")), db: Session = Depends(get_db)):
    df = ingestion_service.read_rest_api(body.url, body.headers, body.json_path)
    ds, _ = dataset_service.create_dataset(db, user, default_workspace(db, user).id, body.name or "api_dataset", body.url[:250], df, "api")
    audit(db, user, "dataset.import_api", f"dataset:{ds.id}", {"host": body.url.split('/')[2] if '//' in body.url else ''}, request)
    return ds


@router.post("/import/database", response_model=DatasetOut, status_code=201)
def import_db(body: DatabaseImport, request: Request, user: User = Depends(require_permission("datasets.upload")), db: Session = Depends(get_db)):
    df = ingestion_service.read_database(body.connection_url, body.table, body.query)
    ds, _ = dataset_service.create_dataset(db, user, default_workspace(db, user).id, body.name or body.table or "db_query", body.table or "custom query", df, "database")
    audit(db, user, "dataset.import_db", f"dataset:{ds.id}", {"table": body.table}, request)  # credentials are never logged
    return ds


@router.get("", response_model=list[DatasetOut])
def list_datasets(workspace_id: int | None = None, user: User = Depends(require_permission("datasets.read")), db: Session = Depends(get_db)):
    ws_ids = accessible_workspace_ids(db, user)
    if workspace_id is not None:
        ws_ids = [workspace_id] if workspace_id in ws_ids else []
    if not ws_ids:
        return []
    return list(db.scalars(select(Dataset).where(Dataset.workspace_id.in_(ws_ids)).order_by(Dataset.id.desc())))


@router.get("/{dataset_id}")
def get_dataset(dataset_id: int, user: User = Depends(require_permission("datasets.read")), db: Session = Depends(get_db)):
    ds = get_dataset_for_user(db, user, dataset_id)
    out = DatasetOut.model_validate(ds).model_dump(mode="json")
    out["schema"] = ds.schema_json
    return out


@router.delete("/{dataset_id}")
def delete_dataset(dataset_id: int, request: Request, user: User = Depends(require_permission("datasets.delete")), db: Session = Depends(get_db)):
    ds = get_dataset_for_user(db, user, dataset_id, write=True)
    import shutil
    from app.services.storage import dataset_dir
    for m in db.scalars(select(ModelRegistry).where(ModelRegistry.dataset_id == ds.id)):
        try:
            import os
            os.remove(m.model_path)
        except OSError:
            pass
    shutil.rmtree(dataset_dir(ds.id), ignore_errors=True)
    # explicit child cleanup (SQLite does not enforce ON DELETE CASCADE by default)
    from sqlalchemy import delete
    from app.models import (Anomaly, Conversation, DataProfile, DocumentChunk, DriftReport, Message, Prediction, Recommendation, Report)
    conv_ids = list(db.scalars(select(Conversation.id).where(Conversation.dataset_id == ds.id)))
    model_ids = list(db.scalars(select(ModelRegistry.id).where(ModelRegistry.dataset_id == ds.id)))
    if conv_ids:
        db.execute(delete(Message).where(Message.conversation_id.in_(conv_ids)))
    if model_ids:
        db.execute(delete(Prediction).where(Prediction.model_id.in_(model_ids)))
        db.execute(delete(DriftReport).where(DriftReport.model_id.in_(model_ids)))
    for M in (Conversation, Anomaly, Recommendation, Report, DocumentChunk, DataProfile, ModelRegistry, Experiment, DatasetVersion):
        db.execute(delete(M).where(M.dataset_id == ds.id))
    db.delete(ds)
    db.commit()
    audit(db, user, "dataset.delete", f"dataset:{dataset_id}", request=request)
    return {"ok": True}


@router.get("/{dataset_id}/preview")
def preview(dataset_id: int, rows: int = 50, version_id: int | None = None, user: User = Depends(require_permission("datasets.read")), db: Session = Depends(get_db)):
    ds = get_dataset_for_user(db, user, dataset_id)
    df, ver = dataset_service.load_df(db, ds, version_id)
    return {"version": ver.version, "total_rows": len(df), "columns": list(df.columns), "rows": to_jsonable(df.head(min(rows, 500)))}


@router.get("/{dataset_id}/profile")
def profile(dataset_id: int, version_id: int | None = None, user: User = Depends(require_permission("analytics.view")), db: Session = Depends(get_db)):
    ds = get_dataset_for_user(db, user, dataset_id)
    ver = dataset_service.latest_version(db, ds, version_id)
    p = dataset_service.ensure_profile(db, ds, ver)
    return {"overview": p["overview"], "quality": p["quality"], "schema": ds.schema_json, "version": ver.version, "insights": p["insights"]}


@router.get("/{dataset_id}/eda")
def eda(dataset_id: int, version_id: int | None = None, user: User = Depends(require_permission("analytics.view")), db: Session = Depends(get_db)):
    ds = get_dataset_for_user(db, user, dataset_id)
    ver = dataset_service.latest_version(db, ds, version_id)
    return dataset_service.ensure_profile(db, ds, ver)


@router.get("/{dataset_id}/suggestions")
def suggestions(dataset_id: int, user: User = Depends(require_permission("analytics.view")), db: Session = Depends(get_db)):
    ds = get_dataset_for_user(db, user, dataset_id)
    df, _ = dataset_service.load_df(db, ds)
    return suggest_tasks(df, ds.schema_json or [])


@router.post("/{dataset_id}/preprocess")
def preprocess(dataset_id: int, opts: PreprocessOptions, request: Request, user: User = Depends(require_permission("datasets.clean")), db: Session = Depends(get_db)):
    ds = get_dataset_for_user(db, user, dataset_id, write=True)
    df, src = dataset_service.load_df(db, ds)
    cleaned, log = preprocessing_service.preprocess(df, ds.schema_json or [], opts.model_dump())
    ver = dataset_service.add_version(db, ds, cleaned, user, kind="cleaned", pipeline={"source_version": src.version, "options": opts.model_dump(), "steps": log})
    dataset_service.ensure_profile(db, ds, ver, cleaned)
    audit(db, user, "dataset.preprocess", f"dataset:{ds.id}", {"version": ver.version}, request)
    return {"version_id": ver.id, "version": ver.version, "rows_before": len(df), "rows_after": len(cleaned), "steps": log}


@router.get("/{dataset_id}/versions/compare")
def compare_versions(dataset_id: int, v1: int, v2: int, user: User = Depends(require_permission("analytics.view")), db: Session = Depends(get_db)):
    ds = get_dataset_for_user(db, user, dataset_id)
    df1, ver1 = dataset_service.load_df(db, ds, v1)
    df2, ver2 = dataset_service.load_df(db, ds, v2)
    p1 = dataset_service.ensure_profile(db, ds, ver1, df1)
    p2 = dataset_service.ensure_profile(db, ds, ver2, df2)
    cols1, cols2 = set(df1.columns), set(df2.columns)
    q1 = (p1.get("quality") or {}).get("quality_score")
    q2 = (p2.get("quality") or {}).get("quality_score")
    return to_jsonable({
        "v1": {"id": ver1.id, "version": ver1.version, "kind": ver1.kind, "rows": len(df1), "columns": len(df1.columns), "quality_score": q1},
        "v2": {"id": ver2.id, "version": ver2.version, "kind": ver2.kind, "rows": len(df2), "columns": len(df2.columns), "quality_score": q2},
        "row_delta": len(df2) - len(df1),
        "quality_delta": round(q2 - q1, 2) if (q1 is not None and q2 is not None) else None,
        "added_columns": sorted(cols2 - cols1),
        "removed_columns": sorted(cols1 - cols2),
        "missing_delta_pct": round((p2.get("quality", {}).get("missing_pct", 0) - p1.get("quality", {}).get("missing_pct", 0)), 2),
        "duplicate_delta": (p2.get("quality", {}).get("duplicate_rows", 0) - p1.get("quality", {}).get("duplicate_rows", 0)),
    })


@router.get("/{dataset_id}/cleaning-suggestions")
def cleaning_suggestions(dataset_id: int, user: User = Depends(require_permission("analytics.view")), db: Session = Depends(get_db)):
    ds = get_dataset_for_user(db, user, dataset_id)
    ver = dataset_service.latest_version(db, ds)
    p = dataset_service.ensure_profile(db, ds, ver)
    q = p.get("quality") or {}
    suggestions = []
    if q.get("duplicate_rows", 0) > 0:
        suggestions.append({
            "severity": "high" if q.get("duplicate_pct", 0) >= 2 else "medium",
            "title": f"Remove {q['duplicate_rows']} duplicate rows ({q.get('duplicate_pct', 0)}%)",
            "reason": "Duplicate records skew aggregations and can leak between train and test splits.",
            "recommended_option": {"drop_duplicates": True},
        })
    for col in q.get("columns_with_missing", []):
        if col["missing_pct"] >= 50:
            suggestions.append({
                "severity": "high",
                "title": f"Consider dropping '{col['column']}' ({col['missing_pct']}% missing)",
                "reason": "Columns missing more than half of values add noise to ML models.",
                "recommended_option": {"drop_high_missing_threshold": 0.5},
            })
        elif col["missing_pct"] > 0:
            suggestions.append({
                "severity": "medium",
                "title": f"Impute missing values in '{col['column']}' ({col['missing_pct']}% missing)",
                "reason": "Use median for skewed numeric columns and mode for categorical columns.",
                "recommended_option": {"missing_numeric": "median", "missing_categorical": "mode"},
            })
    for iss in q.get("issues", []):
        if iss.get("type") == "outliers":
            suggestions.append({
                "severity": "low",
                "title": f"Cap extreme outliers in '{iss['column']}' ({iss['count']} rows)",
                "reason": "IQR clipping preserves rows while stabilizing regression and clustering models.",
                "recommended_option": {"outliers": "clip_iqr"},
            })
    return {"quality_score": q.get("quality_score"), "suggestions": suggestions}


@router.get("/{dataset_id}/versions")
def versions(dataset_id: int, user: User = Depends(require_permission("datasets.read")), db: Session = Depends(get_db)):
    ds = get_dataset_for_user(db, user, dataset_id)
    rows = db.scalars(select(DatasetVersion).where(DatasetVersion.dataset_id == ds.id).order_by(DatasetVersion.version.desc()))
    return [{"id": v.id, "version": v.version, "kind": v.kind, "rows": v.row_count, "checksum": v.checksum, "pipeline": v.pipeline_json,
             "created_at": v.created_at.isoformat()} for v in rows]


@router.post("/{dataset_id}/versions", status_code=201)
async def upload_version(dataset_id: int, request: Request, file: UploadFile = File(...), user: User = Depends(require_permission("datasets.write")), db: Session = Depends(get_db)):
    ds = get_dataset_for_user(db, user, dataset_id, write=True)
    df = ingestion_service.read_upload(file.filename or "upload.csv", await file.read(settings.MAX_UPLOAD_MB * 1024 * 1024 + 1))
    existing = {c["name"] for c in ds.schema_json or []}
    if len(existing & set(df.columns)) < max(1, int(0.6 * len(existing))):
        raise HTTPException(422, "The new file does not match the dataset's columns")
    ver = dataset_service.add_version(db, ds, df, user, kind="upload")
    dataset_service.ensure_profile(db, ds, ver, df)
    audit(db, user, "dataset.new_version", f"dataset:{ds.id}", {"version": ver.version}, request)
    return {"version_id": ver.id, "version": ver.version, "rows": len(df)}


@router.post("/{dataset_id}/documents", status_code=201)
def add_document(dataset_id: int, body: DocumentIn, user: User = Depends(require_permission("datasets.write")), db: Session = Depends(get_db)):
    """Business definitions / data dictionary entries that the chatbot can retrieve (RAG)."""
    ds = get_dataset_for_user(db, user, dataset_id, write=True)
    rag_pipeline.add_user_document(db, ds, body.title, body.content)
    return {"ok": True}


@router.get("/{dataset_id}/dashboard")
def dashboard(dataset_id: int, version_id: int | None = None,
              date_from: str | None = None, date_to: str | None = None,
              filter_col: str | None = None, filter_val: str | None = None,
              user: User = Depends(require_permission("analytics.view")), db: Session = Depends(get_db)):
    """Auto-generated multi-chart dashboard with optional live cross-filters."""
    import pandas as pd
    from app.services import analytics_service
    ds = get_dataset_for_user(db, user, dataset_id)
    df, ver = dataset_service.load_df(db, ds, version_id)
    schema = ds.schema_json or []
    dcol = analytics_service.date_column(schema)
    cat_cols = [c["name"] for c in schema if c["semantic_type"] in ("categorical", "boolean") and 2 <= c["unique"] <= 25]
    filter_options = {
        "date_column": dcol,
        "date_min": str(df[dcol].dropna().min().date()) if dcol and dcol in df.columns and df[dcol].notna().any() else None,
        "date_max": str(df[dcol].dropna().max().date()) if dcol and dcol in df.columns and df[dcol].notna().any() else None,
        "categoricals": {c: sorted(str(v) for v in df[c].dropna().unique()[:25]) for c in cat_cols[:4]},
    }
    filtered = False
    sub = df
    if dcol and dcol in sub.columns and (date_from or date_to):
        dt = pd.to_datetime(sub[dcol], errors="coerce")
        if date_from:
            sub = sub[dt >= pd.to_datetime(date_from)]
            dt = pd.to_datetime(sub[dcol], errors="coerce")
            filtered = True
        if date_to:
            sub = sub[dt <= pd.to_datetime(date_to) + pd.Timedelta(days=1) - pd.Timedelta(seconds=1)]
            filtered = True
    if filter_col and filter_val and filter_col in sub.columns and filter_col in cat_cols:
        sub = sub[sub[filter_col].astype(str) == filter_val]
        filtered = True
    if filtered and len(sub) > 0:
        profile = analytics_service.build_profile(sub, schema)
        result = dashboard_service.build_dashboard(sub, schema, profile, ds.name)
    elif filtered and len(sub) == 0:
        result = {"dataset": ds.name, "kpis": [{"label": "Records", "value": 0, "format": "int"}], "charts": [], "insights": ["No rows match the active filters."], "measure": None, "date_column": dcol}
    else:
        profile = dataset_service.ensure_profile(db, ds, ver, df)
        result = dashboard_service.build_dashboard(df, schema, profile, ds.name)
    result["filter_options"] = filter_options
    result["filtered"] = filtered
    result["total_rows_unfiltered"] = len(df)
    return to_jsonable(result)


@router.post("/{dataset_id}/reindex")
def reindex(dataset_id: int, user: User = Depends(require_permission("datasets.write")), db: Session = Depends(get_db)):
    """Rebuild the chatbot knowledge base (profile + embeddings) for the latest dataset version."""
    ds = get_dataset_for_user(db, user, dataset_id, write=True)
    df, ver = dataset_service.load_df(db, ds)
    dataset_service.ensure_profile(db, ds, ver, df, force=True)
    from app.models import DocumentChunk
    from sqlalchemy import func
    return {"chunks": db.scalar(select(func.count(DocumentChunk.id)).where(DocumentChunk.dataset_id == ds.id))}
