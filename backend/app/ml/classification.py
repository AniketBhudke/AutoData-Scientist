"""AutoML classification: imbalance-aware candidates, balanced selection score, tuning, holdout evaluation."""
import time
import warnings

import numpy as np
import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (accuracy_score, confusion_matrix, f1_score, make_scorer, precision_score,
                             recall_score, roc_auc_score)
from sklearn.model_selection import StratifiedKFold, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.svm import SVC
from sklearn.tree import DecisionTreeClassifier

from app.ml.features import build_preprocessor, feature_defaults
from app.ml.model_selection import evaluate_candidates, get_params_safe, tune_pipeline

try:
    from xgboost import XGBClassifier
except Exception:  # pragma: no cover
    XGBClassifier = None

TREE_MODELS = {"Random Forest", "Decision Tree", "XGBoost", "Gradient Boosting"}


def encode_target(y: pd.Series):
    """Binary: minority class -> 1 (so F1/recall/AUC describe the class of interest). Multiclass: sorted labels."""
    y = y.astype(str)
    vc = y.value_counts()
    classes = [vc.index[0], vc.index[1]] if len(vc) == 2 else sorted(vc.index)  # binary: [majority, minority]
    mapping = {c: i for i, c in enumerate(classes)}
    return y.map(mapping).astype(int), classes


def _candidates(n_rows, n_classes, pos_weight):
    c = {
        "Baseline (most frequent)": DummyClassifier(strategy="most_frequent"),
        "Logistic Regression": LogisticRegression(max_iter=1000, class_weight="balanced"),
        "Decision Tree": DecisionTreeClassifier(max_depth=6, class_weight="balanced", random_state=42),
        "Random Forest": RandomForestClassifier(n_estimators=100, min_samples_leaf=2, class_weight="balanced_subsample",
                                                n_jobs=-1, random_state=42),
        "Gradient Boosting": HistGradientBoostingClassifier(random_state=42, class_weight="balanced"),
    }
    if XGBClassifier is not None:
        kw = {"scale_pos_weight": pos_weight} if n_classes == 2 else {}
        c["XGBoost"] = XGBClassifier(n_estimators=200, max_depth=4, learning_rate=0.08, subsample=0.9, colsample_bytree=0.9,
                                     eval_metric="logloss", n_jobs=2, random_state=42, verbosity=0, **kw)
    if n_rows <= 6000:
        c["Support Vector Machine"] = SVC(probability=True, class_weight="balanced", random_state=42)
    return c


PARAM_GRIDS = {
    "Logistic Regression": {"C": [0.01, 0.1, 1, 10, 100]},
    "Decision Tree": {"max_depth": [3, 4, 6, 8, 12], "min_samples_leaf": [1, 5, 20, 50]},
    "Random Forest": {"n_estimators": [100, 200, 300], "max_depth": [None, 6, 10, 16], "min_samples_leaf": [1, 2, 5, 10]},
    "Gradient Boosting": {"learning_rate": [0.03, 0.06, 0.1, 0.2], "max_depth": [None, 3, 6], "l2_regularization": [0, 0.1, 1.0]},
    "XGBoost": {"n_estimators": [100, 200, 400], "max_depth": [3, 4, 6], "learning_rate": [0.03, 0.06, 0.1], "subsample": [0.7, 0.9, 1.0]},
    "Support Vector Machine": {"C": [0.3, 1, 3, 10]},
}


def metrics_for(y_true, y_pred, y_proba, classes) -> dict:
    binary = len(classes) == 2
    avg = "binary" if binary else "macro"
    kw = {"pos_label": 1} if binary else {}
    m = {
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "precision": float(precision_score(y_true, y_pred, average=avg, zero_division=0, **kw)),
        "recall": float(recall_score(y_true, y_pred, average=avg, zero_division=0, **kw)),
        "f1": float(f1_score(y_true, y_pred, average=avg, zero_division=0, **kw)),
        "confusion_matrix": confusion_matrix(y_true, y_pred, labels=list(range(len(classes)))).tolist(),
        "classes": classes, "positive_class": classes[1] if binary else None,
    }
    try:
        if y_proba is not None:
            m["roc_auc"] = float(roc_auc_score(y_true, y_proba[:, 1])) if binary else float(
                roc_auc_score(y_true, y_proba, multi_class="ovr", average="macro", labels=list(range(len(classes)))))
    except Exception:
        m["roc_auc"] = None
    return m


def train_classification(df: pd.DataFrame, target: str, features: list[str], test_size=0.2, tune=True, seed=42) -> dict:
    t0 = time.time()
    data = df[features + [target]].dropna(subset=[target])
    from app.core.config import settings
    if len(data) > settings.MAX_TRAIN_ROWS:
        data, _ = train_test_split(data, train_size=settings.MAX_TRAIN_ROWS, stratify=data[target], random_state=seed)
    y, classes = encode_target(data[target])
    X = data[features]
    if len(classes) < 2:
        raise ValueError("The target needs at least two classes")
    if len(classes) > 20:
        raise ValueError("Too many classes for classification; choose a regression task or a different target")
    counts = y.value_counts()
    strat = y if counts.min() >= 3 else None
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=test_size, stratify=strat, random_state=seed)
    n_splits = int(max(2, min(5, counts.min() // 2 if counts.min() >= 4 else 2)))
    cv = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=seed) if strat is not None else 3

    binary = len(classes) == 2
    scoring = {
        "f1": make_scorer(f1_score, pos_label=1, zero_division=0) if binary else make_scorer(f1_score, average="macro", zero_division=0),
        "precision": make_scorer(precision_score, pos_label=1, zero_division=0) if binary else make_scorer(precision_score, average="macro", zero_division=0),
        "recall": make_scorer(recall_score, pos_label=1, zero_division=0) if binary else make_scorer(recall_score, average="macro", zero_division=0),
        "roc_auc": "roc_auc" if binary else "roc_auc_ovr",
        "accuracy": "accuracy",
    }

    def selection(row):
        f1, auc, sd = row.get("cv_f1"), row.get("cv_roc_auc"), row.get("cv_f1_std") or 0
        if f1 is None:
            return None
        base = 0.6 * f1 + 0.4 * auc if auc is not None else f1
        return base - 0.5 * sd  # reward stability across folds; accuracy is deliberately NOT used

    pos_weight = float(counts.iloc[0] / max(counts.iloc[-1], 1)) if binary else 1.0
    cands = _candidates(len(X_tr), len(classes), pos_weight)
    pre0, num_cols, cat_cols, dt_cols = build_preprocessor(X_tr)

    def make_pipe(est):
        pre, *_ = build_preprocessor(X_tr)
        return Pipeline([("pre", pre), ("model", est)])

    # sklearn Pipeline with nested pipeline named "pre"; rename for tuning grid consistency
    leaderboard = evaluate_candidates(cands, make_pipe, X_tr, y_tr, scoring, cv, selection,
                                      baseline_names=("Baseline (most frequent)",))
    ok = [r for r in leaderboard if r["status"] == "ok" and not r["baseline"]]
    if not ok:
        raise ValueError("No candidate model could be trained on this data")
    best = ok[0]
    best_name = best["model"]
    best_pipe = make_pipe(cands[best_name])
    tuned_note = None
    if tune and best_name in PARAM_GRIDS and len(X_tr) >= 200:
        tp, tscore, tparams = tune_pipeline(make_pipe(cands[best_name]), PARAM_GRIDS[best_name], X_tr, y_tr,
                                            "f1" if binary else "f1_macro", cv, n_iter=5)
        if tp is not None and tscore is not None and tscore > (best.get("cv_f1") or 0) + 1e-4:
            best_pipe = tp
            tuned_note = f"Hyper-parameter tuning improved CV F1 {best['cv_f1']:.3f} -> {tscore:.3f} ({tparams})."
        else:
            tuned_note = "Hyper-parameter tuning did not beat the default configuration; defaults kept."
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        best_pipe.fit(X_tr, y_tr)
    proba = best_pipe.predict_proba(X_te) if hasattr(best_pipe, "predict_proba") else None
    pred = best_pipe.predict(X_te)
    holdout = metrics_for(y_te, pred, proba, classes)
    holdout["n_train"], holdout["n_test"] = int(len(X_tr)), int(len(X_te))
    holdout["class_distribution"] = {classes[i]: int(v) for i, v in counts.sort_index().items()}
    base_row = next((r for r in leaderboard if r["baseline"]), None)
    if base_row and base_row.get("cv_f1") is not None:
        holdout["baseline_f1_cv"] = base_row["cv_f1"]
    train_pred = best_pipe.predict(X_tr)
    holdout["train_f1"] = float(f1_score(y_tr, train_pred, average="binary" if binary else "macro", zero_division=0))
    holdout["overfit_gap"] = holdout["train_f1"] - holdout["f1"]

    notes = []
    if tuned_note:
        notes.append(tuned_note)
    if binary and counts.min() / counts.sum() < 0.15:
        notes.append(f"Imbalanced target ({100 * counts.min() / counts.sum():.1f}% minority). Class weights were used and "
                     "models were ranked on F1/ROC-AUC rather than accuracy.")
    if holdout["overfit_gap"] > 0.15:
        notes.append("The model fits the training data much better than the holdout - consider more data or simpler models.")
    if holdout["f1"] < 0.5:
        notes.append("Predictive power is limited with the available features.")

    # explainability data computed on holdout with the train-only model
    from app.ml.explainability import permutation_importance_raw
    importance = permutation_importance_raw(best_pipe, X_te, y_te, scoring="f1" if binary else "f1_macro")
    final = clone_pipeline(best_pipe)
    final.fit(X, y)  # refit on all data for deployment
    ref = X.sample(min(len(X), 2000), random_state=seed)
    bundle = {
        "task": "classification", "pipeline": final, "classes": classes, "features": features, "target": target,
        "model_name": best_name, "defaults": feature_defaults(X), "reference": ref,
        "reference_target": data.loc[ref.index, target],
        "tree_based": best_name in TREE_MODELS, "metrics": holdout,
    }
    return {"bundle": bundle, "model_name": best_name, "metrics": holdout, "leaderboard": leaderboard, "importance": importance,
            "parameters": get_params_safe(final.named_steps["model"]), "notes": notes, "duration": time.time() - t0}


def clone_pipeline(p):
    from sklearn.base import clone
    return clone(p)
