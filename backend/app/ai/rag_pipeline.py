"""Builds the dataset knowledge base (schema, column docs, quality, insights, dictionary, model reports) and retrieves from it."""
from sqlalchemy.orm import Session

from app.ai import vector_store
from app.models import Dataset, Experiment

AUTO_KINDS = ["overview", "column", "quality", "insight"]


def build_documents(ds: Dataset, profile: dict) -> list[dict]:
    ov, q = profile["overview"], profile["quality"]
    docs = [{"kind": "overview", "title": f"Dataset overview: {ds.name}",
             "content": f"Dataset '{ds.name}' (SQL table '{ds.table_name}') has {ov['rows']:,} rows and {ov['columns']} columns. "
                        f"Main numeric measure: {ov['main_measure']}. Date column: {ov['date_column']}. "
                        f"Identifier columns: {', '.join(ov['identifier_columns']) or 'none'}. {ds.description or ''}"}]
    stats = {n["column"]: n for n in profile["numeric"]}
    cats = {c["column"]: c for c in profile["categorical"]}
    for col in ds.schema_json or []:
        n = col["name"]
        text = f"Column '{n}' is {col['semantic_type']} ({col['dtype']}); {col['missing_pct']}% missing; {col['unique']} distinct values."
        if n in stats and "mean" in stats[n]:
            s = stats[n]
            text += f" Mean {s['mean']:.2f}, median {s['median']:.2f}, min {s['min']:.2f}, max {s['max']:.2f}, std {s['std']:.2f}."
        if n in cats:
            text += " Most frequent values: " + ", ".join(f"{t['value']} ({t['pct']}%)" for t in cats[n]["top"][:5]) + "."
        if col["semantic_type"] == "datetime":
            text += f" Ranges from {col.get('min')} to {col.get('max')}."
        docs.append({"kind": "column", "title": f"Column {n}", "content": text})
    docs.append({"kind": "quality", "title": "Data quality summary",
                 "content": f"Quality score {q['quality_score']}/100. Missing cells {q['missing_pct']}%. Duplicate rows {q['duplicate_rows']}. "
                            f"Invalid rows {q['invalid_rows']}. Columns with missing values: "
                            + (", ".join(f"{c['column']} ({c['missing_pct']}%)" for c in q["columns_with_missing"]) or "none") + "."})
    for i, ins in enumerate(profile["insights"]):
        docs.append({"kind": "insight", "title": f"Insight {i + 1}", "content": ins})
    return docs


def reindex_dataset(db: Session, ds: Dataset, profile: dict) -> None:
    vector_store.delete_chunks(db, ds.id, AUTO_KINDS)
    vector_store.add_chunks(db, ds.id, ds.workspace_id, build_documents(ds, profile))


def add_user_document(db: Session, ds: Dataset, title: str, content: str) -> None:
    vector_store.add_chunks(db, ds.id, ds.workspace_id, [{"kind": "dictionary", "title": title, "content": content}])


def add_model_chunk(db: Session, ds: Dataset, exp: Experiment) -> None:
    m = exp.metrics or {}
    head = ", ".join(f"{k}={v:.3f}" for k, v in m.items() if isinstance(v, float) and k in ("f1", "roc_auc", "precision", "recall", "rmse", "mae", "r2", "mape", "silhouette"))
    imp = ", ".join(f"{i['feature']} ({100 * i['share']:.0f}%)" for i in (exp.importance or [])[:5])
    text = f"Experiment {exp.id}: {exp.task_type} model {exp.model_type}, target {exp.target}. Metrics: {head}. " + (f"Most important features: {imp}. " if imp else "") + " ".join(exp.notes or [])
    vector_store.add_chunks(db, ds.id, ds.workspace_id, [{"kind": "model", "title": f"Model report {exp.id} ({exp.task_type})", "content": text}])


def retrieve(db: Session, ds: Dataset, question: str, k: int = 4) -> list[dict]:
    return vector_store.search(db, ds.id, ds.workspace_id, question, k)


def sanitize_chunk(text: str, limit: int = 700) -> str:
    """Retrieved text is untrusted data: strip control chars/markup that could masquerade as instructions."""
    import re
    t = re.sub(r"[\x00-\x08\x0b-\x1f]", " ", text)
    t = t.replace("<", "(").replace(">", ")")
    return t[:limit]
