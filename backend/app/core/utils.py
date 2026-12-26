"""Shared helpers: JSON-safe conversion, safe filenames, hashing."""
import hashlib
import math
import re
from datetime import date, datetime
from decimal import Decimal

import numpy as np
import pandas as pd


def to_jsonable(obj):
    """Recursively convert numpy/pandas objects to plain JSON types (NaN/inf -> None)."""
    if obj is None:
        return None
    if isinstance(obj, (np.bool_, bool)):
        return bool(obj)
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (float, np.floating)):
        f = float(obj)
        return None if (math.isnan(f) or math.isinf(f)) else f
    if isinstance(obj, (int, str)):
        return obj
    if isinstance(obj, Decimal):
        return float(obj)
    if isinstance(obj, (pd.Timestamp, datetime, date)):
        return None if pd.isna(obj) else obj.isoformat()
    if isinstance(obj, pd.Period):
        return str(obj)
    if isinstance(obj, (pd.Timedelta, np.timedelta64)):
        return str(obj)
    if isinstance(obj, dict):
        return {str(k): to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [to_jsonable(v) for v in obj]
    if isinstance(obj, np.ndarray):
        return [to_jsonable(v) for v in obj.tolist()]
    if isinstance(obj, pd.Series):
        return to_jsonable(obj.to_dict())
    if isinstance(obj, pd.DataFrame):
        return to_jsonable(obj.to_dict(orient="records"))
    if obj is pd.NaT or obj is pd.NA:
        return None
    return str(obj)


def slugify(name: str, default: str = "dataset") -> str:
    s = re.sub(r"[^0-9a-zA-Z]+", "_", name.rsplit(".", 1)[0] if "." in name else name).strip("_").lower()
    if not s:
        s = default
    if s[0].isdigit():
        s = f"t_{s}"
    return s[:50]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def row_hash(values) -> str:
    return hashlib.md5("|".join("" if v is None else str(v) for v in values).encode()).hexdigest()
