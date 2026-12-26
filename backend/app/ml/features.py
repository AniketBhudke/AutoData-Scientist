"""Feature selection and reproducible sklearn preprocessing (imputation, encoding, scaling, date features)."""
import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler


class FrameCleaner(BaseEstimator, TransformerMixin):
    """Casts dtypes consistently at train and predict time and expands datetime columns into calendar features."""

    def __init__(self, datetime_cols=None, categorical_cols=None, numeric_cols=None):
        self.datetime_cols = datetime_cols
        self.categorical_cols = categorical_cols
        self.numeric_cols = numeric_cols

    def fit(self, X, y=None):
        return self

    def transform(self, X):
        X = pd.DataFrame(X).copy()
        for c in self.datetime_cols or []:
            if c in X:
                d = pd.to_datetime(X[c], errors="coerce")
                X[f"{c}_year"] = d.dt.year.astype("float64")
                X[f"{c}_month"] = d.dt.month.astype("float64")
                X[f"{c}_dayofweek"] = d.dt.dayofweek.astype("float64")
                X = X.drop(columns=c)
        for c in self.numeric_cols or []:
            if c in X:
                X[c] = pd.to_numeric(X[c], errors="coerce").astype("float64")
        for c in self.categorical_cols or []:
            if c in X:
                col = X[c]
                X[c] = col.astype("object").where(col.notna(), np.nan).map(lambda v: v if (v is np.nan or isinstance(v, float)) else str(v))
        return X


def select_features(df: pd.DataFrame, schema: list[dict], target: str | None, requested: list[str] | None = None):
    """Returns (features, dropped{col: reason}, warnings)."""
    sem = {c["name"]: c for c in schema}
    candidates = requested or [c for c in df.columns if c != target]
    feats, dropped, warns = [], {}, []
    for c in candidates:
        if c not in df.columns or c == target:
            continue
        info = sem.get(c, {})
        s = df[c]
        if info.get("semantic_type") == "identifier" and not requested:
            dropped[c] = "identifier column"
        elif info.get("semantic_type") == "text":
            dropped[c] = "free text"
        elif s.isna().mean() > 0.6:
            dropped[c] = "more than 60% missing"
        elif s.nunique(dropna=True) <= 1:
            dropped[c] = "constant"
        else:
            feats.append(c)
    # simple leakage guard: near-perfect linear copy of a numeric target
    if target and pd.api.types.is_numeric_dtype(df[target]):
        for c in list(feats):
            if pd.api.types.is_numeric_dtype(df[c]):
                r = df[[c, target]].dropna().corr().iloc[0, 1]
                if pd.notna(r) and abs(r) >= 0.999:
                    feats.remove(c)
                    dropped[c] = f"possible target leakage (|r|={abs(r):.4f})"
                    warns.append(f"'{c}' was excluded because it is almost identical to the target.")
    if not feats:
        raise ValueError("No usable features remain after automatic selection")
    return feats, dropped, warns


def build_preprocessor(X: pd.DataFrame, scale: bool = True):
    """Returns (Pipeline[FrameCleaner -> ColumnTransformer], numeric_cols, categorical_cols, datetime_cols)."""
    dt_cols = [c for c in X.columns if pd.api.types.is_datetime64_any_dtype(X[c])]
    num_cols = [c for c in X.columns if c not in dt_cols and pd.api.types.is_numeric_dtype(X[c]) and not pd.api.types.is_bool_dtype(X[c])]
    cat_cols = [c for c in X.columns if c not in dt_cols and c not in num_cols]
    derived = [f"{c}_{p}" for c in dt_cols for p in ("year", "month", "dayofweek")]
    all_num = num_cols + derived
    cleaner = FrameCleaner(datetime_cols=dt_cols, categorical_cols=cat_cols, numeric_cols=num_cols)
    num_steps = [("imputer", SimpleImputer(strategy="median", keep_empty_features=True))]
    if scale:
        num_steps.append(("scaler", StandardScaler()))
    ct = ColumnTransformer([
        ("num", Pipeline(num_steps), all_num),
        ("cat", Pipeline([
            ("imputer", SimpleImputer(strategy="most_frequent", keep_empty_features=True)),
            ("onehot", OneHotEncoder(handle_unknown="infrequent_if_exist", max_categories=25, sparse_output=False)),
        ]), cat_cols),
    ], remainder="drop", verbose_feature_names_out=True)
    return Pipeline([("clean", cleaner), ("prep", ct)]), all_num, cat_cols, dt_cols


def feature_defaults(X: pd.DataFrame) -> dict:
    """Metadata used by the UI to render prediction forms and by occlusion explanations as baselines."""
    out = {}
    for c in X.columns:
        s = X[c]
        if pd.api.types.is_datetime64_any_dtype(s):
            out[c] = {"type": "datetime", "min": str(s.min()), "max": str(s.max()), "default": str(s.median())}
        elif pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s):
            out[c] = {"type": "numeric", "min": float(s.min()), "max": float(s.max()), "default": float(s.median()),
                      "integer": bool((s.dropna() % 1 == 0).all())}
        else:
            vc = s.astype(str).value_counts()
            out[c] = {"type": "categorical", "options": vc.index[:50].tolist(), "default": vc.index[0] if len(vc) else ""}
    return out
