"""Versioned dataset storage (Parquet files on controlled disk, never DB blobs)."""
import hashlib
from pathlib import Path

import pandas as pd

from app.core.config import settings


def dataset_dir(dataset_id: int) -> Path:
    p = settings.storage_path / "datasets" / str(dataset_id)
    p.mkdir(parents=True, exist_ok=True)
    return p


def save_dataframe(df: pd.DataFrame, dataset_id: int, version: int) -> tuple[str, str]:
    path = dataset_dir(dataset_id) / f"v{version}.parquet"
    df.to_parquet(path, index=False)
    checksum = hashlib.sha256(path.read_bytes()).hexdigest()
    return str(path), checksum


def load_dataframe(path: str) -> pd.DataFrame:
    p = Path(path).resolve()
    if settings.storage_path.resolve() not in p.parents:
        raise PermissionError("Path outside storage directory")
    return pd.read_parquet(p)


def artifacts_dir(kind: str) -> Path:
    p = settings.storage_path / kind
    p.mkdir(parents=True, exist_ok=True)
    return p
