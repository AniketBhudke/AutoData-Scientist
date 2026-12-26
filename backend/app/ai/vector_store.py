"""Vector storage/search with workspace-level access filtering. pgvector on PostgreSQL, NumPy cosine otherwise."""
import numpy as np
from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from app.ai.embedding_service import embed_texts
from app.core.config import settings
from app.models import DocumentChunk


def _use_pgvector() -> bool:
    return settings.VECTOR_BACKEND == "pgvector" or (settings.VECTOR_BACKEND == "auto" and settings.is_postgres)


def add_chunks(db: Session, dataset_id: int, workspace_id: int, chunks: list[dict]) -> None:
    if not chunks:
        return
    vecs = embed_texts([f"{c['title']}. {c['content']}" for c in chunks])
    for c, v in zip(chunks, vecs):
        row = DocumentChunk(dataset_id=dataset_id, workspace_id=workspace_id, kind=c["kind"], title=c["title"][:200],
                            content=c["content"], embedding=v.tolist())
        db.add(row)
        db.flush()
        if _use_pgvector():
            try:
                db.execute(text("UPDATE document_chunks SET embedding_vec = CAST(:v AS vector) WHERE id = :i"),
                           {"v": "[" + ",".join(f"{x:.6f}" for x in v) + "]", "i": row.id})
            except Exception:
                db.rollback()
    db.commit()


def delete_chunks(db: Session, dataset_id: int, kinds: list[str]) -> None:
    db.execute(delete(DocumentChunk).where(DocumentChunk.dataset_id == dataset_id, DocumentChunk.kind.in_(kinds)))
    db.commit()


def search(db: Session, dataset_id: int, workspace_id: int, query: str, k: int = 4) -> list[dict]:
    qv = embed_texts([query])[0]
    if _use_pgvector():
        try:
            rows = db.execute(text(
                "SELECT id, kind, title, content, 1 - (embedding_vec <=> CAST(:q AS vector)) AS score FROM document_chunks "
                "WHERE dataset_id = :d AND workspace_id = :w AND embedding_vec IS NOT NULL "
                "ORDER BY (embedding_vec <=> CAST(:q AS vector)) - CASE WHEN kind = 'dictionary' THEN 0.15 ELSE 0 END LIMIT :k"),
                {"q": "[" + ",".join(f"{x:.6f}" for x in qv) + "]", "d": dataset_id, "w": workspace_id, "k": k}).all()
            return [{"id": r.id, "kind": r.kind, "title": r.title, "content": r.content, "score": float(r.score)} for r in rows]
        except Exception:
            db.rollback()
    chunks = list(db.scalars(select(DocumentChunk).where(DocumentChunk.dataset_id == dataset_id, DocumentChunk.workspace_id == workspace_id)))
    chunks = [c for c in chunks if c.embedding]
    if not chunks:
        return []
    mat = np.asarray([c.embedding for c in chunks], dtype="float32")
    sims = mat @ qv
    sims = sims + np.array([0.15 if c.kind == "dictionary" else 0.0 for c in chunks], dtype="float32") * (sims > 0)  # user-authored definitions are authoritative
    top = np.argsort(-sims)[:k]
    return [{"id": chunks[i].id, "kind": chunks[i].kind, "title": chunks[i].title, "content": chunks[i].content,
             "score": float(sims[i])} for i in top if sims[i] > 0]
