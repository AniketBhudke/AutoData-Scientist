"""Dataset lifecycle: create/version/load/profile and keep the RAG index in sync."""
import pandas as pd
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import DataProfile, Dataset, DatasetVersion, User
from app.services import analytics_service, ingestion_service, storage
from app.core.utils import slugify, to_jsonable


def next_version_number(db: Session, dataset_id: int) -> int:
    last = db.scalar(select(DatasetVersion.version).where(DatasetVersion.dataset_id == dataset_id)
                     .order_by(DatasetVersion.version.desc()).limit(1))
    return (last or 0) + 1


def add_version(db: Session, ds: Dataset, df: pd.DataFrame, user: User, kind="raw", pipeline: dict | None = None) -> DatasetVersion:
    v = next_version_number(db, ds.id)
    path, checksum = storage.save_dataframe(df, ds.id, v)
    ver = DatasetVersion(dataset_id=ds.id, version=v, kind=kind, storage_path=path, row_count=len(df), checksum=checksum,
                         pipeline_json=to_jsonable(pipeline), created_by=user.id)
    db.add(ver)
    ds.row_count, ds.col_count = len(df), df.shape[1]
    ds.schema_json = to_jsonable(ingestion_service.infer_schema(df))
    db.commit()
    return ver


def create_dataset(db: Session, user: User, workspace_id: int, name: str, filename: str, df: pd.DataFrame,
                   source_type="file", description: str | None = None) -> tuple[Dataset, DatasetVersion]:
    ds = Dataset(workspace_id=workspace_id, name=name, filename=filename, table_name=slugify(name),
                 source_type=source_type, description=description, created_by=user.id, status="ready")
    db.add(ds)
    db.commit()
    ver = add_version(db, ds, df, user, kind="raw")
    ensure_profile(db, ds, ver, df)
    return ds, ver


def latest_version(db: Session, ds: Dataset, version_id: int | None = None) -> DatasetVersion:
    q = select(DatasetVersion).where(DatasetVersion.dataset_id == ds.id)
    q = q.where(DatasetVersion.id == version_id) if version_id else q.order_by(DatasetVersion.version.desc())
    ver = db.scalars(q.limit(1)).first()
    if ver is None:
        raise HTTPException(404, "Dataset version not found")
    return ver


def load_df(db: Session, ds: Dataset, version_id: int | None = None) -> tuple[pd.DataFrame, DatasetVersion]:
    ver = latest_version(db, ds, version_id)
    return storage.load_dataframe(ver.storage_path), ver


def ensure_profile(db: Session, ds: Dataset, ver: DatasetVersion, df: pd.DataFrame | None = None, force=False) -> dict:
    prof = db.scalar(select(DataProfile).where(DataProfile.version_id == ver.id))
    if prof and not force:
        return prof.profile_json
    df = df if df is not None else storage.load_dataframe(ver.storage_path)
    schema = ingestion_service.infer_schema(df)
    data = to_jsonable(analytics_service.build_profile(df, schema))
    if prof:
        prof.profile_json = data
    else:
        db.add(DataProfile(dataset_id=ds.id, version_id=ver.id, profile_json=data))
    db.commit()
    try:  # refresh the knowledge base used by the chatbot
        from app.ai import rag_pipeline
        rag_pipeline.reindex_dataset(db, ds, data)
    except Exception:  # never fail ingestion because of the AI layer
        pass
    return data
