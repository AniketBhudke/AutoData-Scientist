"""Intelligent data ingestion: files, REST APIs and databases -> clean typed DataFrame + schema."""
import io
import ipaddress
import json
import re
import socket
from urllib.parse import urlparse

import httpx
import numpy as np
import pandas as pd
from fastapi import HTTPException
from sqlalchemy import create_engine, text

from app.core.config import settings

ID_NAME_RE = re.compile(r"(^|_)(id|uuid|guid|key|code|no|num|number|invoice|sku|index)$|^(id|uuid)_")
MEASURE_HINT_RE = re.compile(r"(revenue|sales|amount|total|price|profit|income|cost|charge|spend|value)", re.I)
NONNEG_HINT_RE = re.compile(r"(quantity|qty|price|amount|sales|revenue|age|tenure|charge|cost)", re.I)


# ---------------------------------------------------------------------------- helpers
def sanitize_columns(cols) -> list[str]:
    seen: dict[str, int] = {}
    out = []
    for c in cols:
        s = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", str(c).strip())
        s = re.sub(r"[^0-9a-zA-Z]+", "_", s).strip("_").lower() or "column"
        if s[0].isdigit():
            s = f"c_{s}"
        n = seen.get(s, 0)
        seen[s] = n + 1
        out.append(s if n == 0 else f"{s}_{n + 1}")
    return out


def _is_text(s: pd.Series) -> bool:
    return pd.api.types.is_string_dtype(s) or pd.api.types.is_object_dtype(s)


def coerce_types(df: pd.DataFrame) -> pd.DataFrame:
    """Convert numeric-looking and date-looking text columns to proper dtypes."""
    df = df.copy()
    for c in df.columns:
        s = df[c]
        if pd.api.types.is_bool_dtype(s) or not _is_text(s):
            continue
        non_null = s.dropna()
        if non_null.empty:
            continue
        sample = non_null.astype(str).str.strip()
        num = pd.to_numeric(sample.str.replace(",", "", regex=False), errors="coerce")
        if num.notna().mean() >= 0.97:
            conv = pd.to_numeric(s.astype("string").str.strip().str.replace(",", "", regex=False), errors="coerce")
            conv = conv.astype("float64")
            if conv.notna().all() and (conv % 1 == 0).all():
                conv = conv.astype("int64")
            df[c] = conv
            continue
        sample = sample.head(500)
        if sample.str.contains(r"\d").mean() > 0.9 and sample.str.contains(r"[-/:]").mean() > 0.9:
            parsed = pd.to_datetime(sample, errors="coerce", format="mixed", dayfirst=False)
            if parsed.notna().mean() >= 0.9:
                df[c] = pd.to_datetime(s, errors="coerce", format="mixed", dayfirst=False)
                continue
    return df


def _normalise_object_columns(df: pd.DataFrame) -> pd.DataFrame:
    for c in df.columns:
        if _is_text(df[c]) and not pd.api.types.is_datetime64_any_dtype(df[c]):
            df[c] = df[c].astype("string")
    return df


# ---------------------------------------------------------------------------- readers
def read_upload(filename: str, content: bytes) -> pd.DataFrame:
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in settings.allowed_extensions:
        raise HTTPException(400, f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(settings.allowed_extensions))}")
    if len(content) > settings.MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(413, f"File exceeds {settings.MAX_UPLOAD_MB} MB limit")
    nrows = settings.MAX_ROWS + 1
    try:
        if ext in (".csv", ".tsv"):
            sep = "\t" if ext == ".tsv" else ","
            try:
                df = pd.read_csv(io.BytesIO(content), sep=sep, nrows=nrows, low_memory=False, encoding="utf-8")
            except UnicodeDecodeError:
                df = pd.read_csv(io.BytesIO(content), sep=sep, nrows=nrows, low_memory=False, encoding="latin-1")
        elif ext in (".xlsx", ".xls"):
            df = pd.read_excel(io.BytesIO(content), nrows=nrows)
        else:
            data = json.loads(content.decode("utf-8"))
            df = _json_to_df(data)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(400, f"Could not parse file: {exc}")
    return _finalise(df)


def _json_to_df(data, json_path: str | None = None) -> pd.DataFrame:
    if json_path:
        for part in json_path.split("."):
            data = data[part] if isinstance(data, dict) else data[int(part)]
    if isinstance(data, dict):
        lists = [v for v in data.values() if isinstance(v, list) and v and isinstance(v[0], dict)]
        data = lists[0] if lists else [data]
    return pd.json_normalize(data, sep="_")


def _finalise(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty or df.shape[1] == 0:
        raise HTTPException(400, "The dataset is empty")
    if len(df) > settings.MAX_ROWS:
        raise HTTPException(413, f"Dataset exceeds the {settings.MAX_ROWS:,} row limit")
    if df.shape[1] > settings.MAX_COLUMNS:
        raise HTTPException(413, f"Dataset exceeds the {settings.MAX_COLUMNS} column limit")
    df = df.copy()
    df.columns = sanitize_columns(df.columns)
    df = df.dropna(axis=1, how="all")
    df = coerce_types(df)
    return _normalise_object_columns(df).reset_index(drop=True)


# ---- SSRF protection for external sources -----------------------------------
def assert_public_host(host: str) -> None:
    if settings.ALLOW_LOCAL_SOURCES:
        return
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        raise HTTPException(400, f"Cannot resolve host '{host}'")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise HTTPException(400, "Connections to private or local network addresses are blocked")


def read_rest_api(url: str, headers: dict | None, json_path: str | None) -> pd.DataFrame:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise HTTPException(400, "Only http(s) URLs are supported")
    assert_public_host(parsed.hostname)
    try:
        with httpx.Client(timeout=settings.EXTERNAL_FETCH_TIMEOUT, follow_redirects=False) as client:
            resp = client.get(url, headers=headers or {})
            resp.raise_for_status()
            if len(resp.content) > settings.MAX_UPLOAD_MB * 1024 * 1024:
                raise HTTPException(413, "API response too large")
            data = resp.json()
        return _finalise(_json_to_df(data, json_path))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(400, f"API import failed: {exc}")


def read_database(connection_url: str, table: str | None, query: str | None) -> pd.DataFrame:
    from app.ai.sql_validator import validate_select_only

    parsed = urlparse(connection_url)
    scheme = parsed.scheme.split("+")[0]
    allowed = {"postgresql", "mysql"} | ({"sqlite"} if settings.ALLOW_LOCAL_SOURCES else set())
    if scheme not in allowed:
        raise HTTPException(400, f"Unsupported database type '{scheme}'")
    if parsed.hostname:
        assert_public_host(parsed.hostname)
    if bool(table) == bool(query):
        raise HTTPException(400, "Provide either 'table' or 'query'")
    if table:
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*", table):
            raise HTTPException(400, "Invalid table name")
        sql = f"SELECT * FROM {table}"
    else:
        try:
            sql = validate_select_only(query)
        except ValueError as exc:
            raise HTTPException(400, f"Query rejected: {exc}")
    try:
        engine = create_engine(connection_url, connect_args={"connect_timeout": 10} if scheme == "postgresql" else {})
        with engine.connect() as conn:
            df = pd.read_sql(text(f"SELECT * FROM ({sql.rstrip(';')}) AS src LIMIT {settings.MAX_ROWS + 1}"), conn)
        engine.dispose()
    except Exception as exc:
        raise HTTPException(400, f"Database import failed: {str(exc)[:300]}")
    return _finalise(df)


# ---------------------------------------------------------------------------- schema
def infer_schema(df: pd.DataFrame) -> list[dict]:
    n = len(df)
    schema = []
    for c in df.columns:
        s = df[c]
        nunique = int(s.nunique(dropna=True))
        missing = int(s.isna().sum())
        uniq_ratio = nunique / max(n - missing, 1)
        is_id_name = bool(ID_NAME_RE.search(c))
        entry = {
            "name": c, "dtype": str(s.dtype), "missing": missing,
            "missing_pct": round(100 * missing / max(n, 1), 3), "unique": nunique,
            "unique_pct": round(100 * uniq_ratio, 3),
            "examples": [str(v) for v in s.dropna().unique()[:5]],
        }
        if pd.api.types.is_bool_dtype(s):
            sem = "boolean"
        elif pd.api.types.is_datetime64_any_dtype(s):
            sem = "datetime"
            entry["min"], entry["max"] = str(s.min()), str(s.max())
        elif pd.api.types.is_numeric_dtype(s):
            is_int = pd.api.types.is_integer_dtype(s) or bool((s.dropna() % 1 == 0).all())
            if is_id_name and is_int or (is_int and uniq_ratio > 0.95 and n >= 50 and not MEASURE_HINT_RE.search(c)):
                sem = "identifier"
            else:
                sem = "numeric"
                entry["min"], entry["max"] = float(s.min()), float(s.max())
        else:
            avg_len = float(s.dropna().astype(str).str.len().mean()) if nunique else 0.0
            if is_id_name or (uniq_ratio > 0.9 and n >= 50 and avg_len < 40):
                sem = "identifier"
            elif avg_len > 40 and uniq_ratio > 0.5:
                sem = "text"
            else:
                sem = "categorical"
        entry["semantic_type"] = sem
        schema.append(entry)
    return schema


def validate_data(df: pd.DataFrame, schema: list[dict]) -> dict:
    """Data-validation findings: duplicates, missing, invalid/suspicious records."""
    n = len(df)
    dup = int(df.duplicated().sum())
    empty_rows = int(df.isna().all(axis=1).sum())
    mostly_missing = int((df.isna().mean(axis=1) > 0.5).sum())
    issues = []
    invalid_mask = pd.Series(False, index=df.index)
    for col in schema:
        c, sem = col["name"], col["semantic_type"]
        s = df[c]
        if sem == "numeric":
            inf = int(np.isinf(s.astype(float)).sum())
            if inf:
                issues.append({"column": c, "type": "infinite_values", "count": inf})
                invalid_mask |= np.isinf(s.astype(float))
            if NONNEG_HINT_RE.search(c):
                neg = int((s < 0).sum())
                if neg:
                    issues.append({"column": c, "type": "negative_values", "count": neg,
                                   "note": "Negative values can be legitimate (returns/refunds) - review before modelling."})
        elif sem == "datetime":
            bad = int(((s < "1900-01-01") | (s > "2100-01-01")).sum())
            if bad:
                issues.append({"column": c, "type": "implausible_dates", "count": bad})
                invalid_mask |= (s < "1900-01-01") | (s > "2100-01-01")
        if sem in ("categorical", "text") and _is_text(s):
            blank = int((s.astype("string").str.strip() == "").sum())
            if blank:
                issues.append({"column": c, "type": "blank_strings", "count": blank})
        if col["unique"] <= 1 and n > 1:
            issues.append({"column": c, "type": "constant_column", "count": n})
    invalid_mask |= df.isna().all(axis=1)
    total_cells = max(n * df.shape[1], 1)
    missing_cells = int(df.isna().sum().sum())
    completeness = 1 - missing_cells / total_cells
    uniqueness = 1 - dup / max(n, 1)
    validity = 1 - int(invalid_mask.sum()) / max(n, 1)
    return {
        "rows": n, "columns": df.shape[1], "duplicate_rows": dup, "duplicate_pct": round(100 * dup / max(n, 1), 3),
        "missing_cells": missing_cells, "missing_pct": round(100 * missing_cells / total_cells, 3),
        "empty_rows": empty_rows, "mostly_missing_rows": mostly_missing,
        "invalid_rows": int(invalid_mask.sum()), "issues": issues,
        "quality_score": round(100 * (0.5 * completeness + 0.25 * uniqueness + 0.25 * validity), 1),
        "columns_with_missing": [{"column": c["name"], "missing": c["missing"], "missing_pct": c["missing_pct"]}
                                 for c in schema if c["missing"] > 0],
    }
