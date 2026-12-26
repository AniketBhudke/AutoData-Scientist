"""Clustering: KMeans / Agglomerative / DBSCAN compared by silhouette; interpretable cluster profiles."""
import time
import warnings

import numpy as np
import pandas as pd
from sklearn.cluster import DBSCAN, AgglomerativeClustering, KMeans
from sklearn.metrics import calinski_harabasz_score, davies_bouldin_score, silhouette_score
from sklearn.neighbors import NearestCentroid, NearestNeighbors
from sklearn.pipeline import Pipeline

from app.ml.features import build_preprocessor, feature_defaults


def _score(Xt, labels):
    mask = labels != -1
    if mask.sum() < 10 or len(set(labels[mask])) < 2:
        return None
    n = min(5000, mask.sum())
    return float(silhouette_score(Xt[mask], labels[mask], sample_size=n, random_state=42))


def train_clustering(df: pd.DataFrame, features: list[str], max_clusters=8, seed=42) -> dict:
    t0 = time.time()
    data = df[features].copy()
    if len(data) > 100_000:
        data = data.sample(100_000, random_state=seed)
    pre, num_cols, cat_cols, dt_cols = build_preprocessor(data)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        Xt = pre.fit_transform(data)
    rng = np.random.default_rng(seed)
    sub_idx = rng.choice(len(Xt), min(len(Xt), 4000), replace=False)
    Xs = Xt[sub_idx]
    board = []
    best = None
    for k in range(2, max_clusters + 1):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            km = KMeans(n_clusters=k, n_init=10, random_state=seed).fit(Xt)
        sc = _score(Xt, km.labels_)
        row = {"model": f"KMeans (k={k})", "n_clusters": k, "silhouette": sc,
               "davies_bouldin": float(davies_bouldin_score(Xt, km.labels_)),
               "calinski_harabasz": float(calinski_harabasz_score(Xt, km.labels_)), "algo": "kmeans"}
        board.append(row)
        if sc is not None and (best is None or sc > best["silhouette"]):
            best = {**row, "labels": km.labels_, "model_obj": km}
        if k <= 6:
            agg = AgglomerativeClustering(n_clusters=k).fit(Xs)
            sa = _score(Xs, agg.labels_)
            row2 = {"model": f"Hierarchical (k={k})", "n_clusters": k, "silhouette": sa, "algo": "hierarchical"}
            board.append(row2)
            if sa is not None and (best is None or sa > best["silhouette"] + 0.02):  # prefer KMeans unless clearly better
                best = {**row2, "labels_sub": agg.labels_}
    nn = NearestNeighbors(n_neighbors=min(10, len(Xs) - 1)).fit(Xs)
    kd = np.sort(nn.kneighbors(Xs)[0][:, -1])
    eps = float(np.percentile(kd, 90))
    db = DBSCAN(eps=eps, min_samples=max(5, int(0.005 * len(Xs)))).fit(Xs)
    sd = _score(Xs, db.labels_)
    board.append({"model": f"DBSCAN (eps={eps:.2f})", "n_clusters": int(len(set(db.labels_) - {-1})), "silhouette": sd,
                  "noise_pct": float(100 * (db.labels_ == -1).mean()), "algo": "dbscan"})
    if sd is not None and best is not None and sd > best["silhouette"] + 0.05 and board[-1]["n_clusters"] >= 2:
        best = {**board[-1], "labels_sub": db.labels_}
    if best is None:
        raise ValueError("Could not find a meaningful cluster structure")

    if "model_obj" in best:
        assigner, labels = best["model_obj"], best["labels"]
    else:  # hierarchical/DBSCAN cannot score new points -> nearest centroid on their labels
        lab_sub = best["labels_sub"]
        keep = lab_sub != -1
        assigner = NearestCentroid().fit(Xs[keep], lab_sub[keep])
        labels = assigner.predict(Xt)
    for r in board:
        r["selected"] = r["model"] == best["model"]
    board.sort(key=lambda r: -(r["silhouette"] if r["silhouette"] is not None else -2))

    profile = cluster_profiles(data, labels, num_cols)
    metrics = {"silhouette": best["silhouette"], "n_clusters": int(len(set(labels))), "n_rows": int(len(data)),
               "davies_bouldin": best.get("davies_bouldin")}
    bundle = {"task": "clustering", "pre": pre, "assigner": assigner, "features": features, "target": None,
              "model_name": best["model"], "defaults": feature_defaults(data), "reference": data.sample(min(len(data), 2000), random_state=seed),
              "profiles": profile, "metrics": metrics, "tree_based": False}
    sizes = pd.Series(labels).value_counts().sort_index()
    return {"bundle": bundle, "model_name": best["model"], "metrics": {**metrics, "profiles": profile,
            "assignments_sample": [{"cluster": int(c)} for c in labels[:0]]}, "leaderboard": board, "importance": None,
            "parameters": {"n_clusters": metrics["n_clusters"]}, "notes": [
                f"Selected by silhouette score ({best['silhouette']:.3f}). Silhouette > 0.5 = strong structure, 0.25-0.5 = reasonable, < 0.25 = weak."],
            "duration": time.time() - t0}


def cluster_profiles(data: pd.DataFrame, labels, num_cols: list[str]) -> list[dict]:
    d = data.reset_index(drop=True).copy()
    d["_cluster"] = labels
    real_num = [c for c in num_cols if c in d.columns]
    overall_mean, overall_std = d[real_num].mean(), d[real_num].std().replace(0, 1)
    out = []
    for cl, g in d.groupby("_cluster"):
        means = g[real_num].mean()
        z = ((means - overall_mean) / overall_std).sort_values(key=abs, ascending=False)
        traits = [f"{'high' if v > 0 else 'low'} {k}" for k, v in z.head(3).items() if abs(v) > 0.3]
        cats = {}
        for c in d.columns:
            if c not in real_num and c != "_cluster" and not pd.api.types.is_datetime64_any_dtype(d[c]):
                m = g[c].mode()
                if len(m):
                    cats[c] = str(m.iloc[0])
        out.append({"cluster": int(cl), "size": int(len(g)), "pct": round(100 * len(g) / len(d), 2),
                    "label": ", ".join(traits) if traits else "average profile",
                    "means": {k: float(v) for k, v in means.items()},
                    "z_scores": {k: float(v) for k, v in ((means - overall_mean) / overall_std).items()},
                    "top_categories": cats})
    return out
