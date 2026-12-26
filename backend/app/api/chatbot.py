from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import chat_orchestrator
from app.core.database import get_db
from app.core.deps import audit, get_current_user, get_dataset_for_user, require_permission
from app.models import Conversation, Message, User
from app.schemas.prediction import ChatRequest
from app.services import dashboard_service, dataset_service

router = APIRouter(prefix="/api/chat", tags=["chatbot"])


@router.post("/ask")
def ask(body: ChatRequest, user: User = Depends(require_permission("analytics.view")), db: Session = Depends(get_db)):
    ds = get_dataset_for_user(db, user, body.dataset_id)  # authorization happens before any retrieval or SQL execution
    conv = db.get(Conversation, body.conversation_id) if body.conversation_id else None
    if conv and (conv.user_id != user.id or conv.dataset_id != ds.id):
        raise HTTPException(404, "Conversation not found")
    if conv is None:
        conv = Conversation(user_id=user.id, dataset_id=ds.id, title=body.question[:80])
        db.add(conv)
        db.commit()
    df, ver = dataset_service.load_df(db, ds)
    profile = dataset_service.ensure_profile(db, ds, ver, df)
    db.add(Message(conversation_id=conv.id, role="user", content=body.question))
    result = chat_orchestrator.handle(db, ds, df, body.question, profile)
    db.add(Message(conversation_id=conv.id, role="assistant", content=result["answer"],
                   meta={k: result.get(k) for k in ("intent", "sql", "columns", "rows", "chart", "sources", "reasoning", "sql_mode")}))
    db.commit()
    audit(db, user, "chat.ask", f"dataset:{ds.id}", {"intent": result["intent"], "sql": result.get("sql")})
    return {"conversation_id": conv.id, **result}


@router.get("/conversations")
def conversations(dataset_id: int | None = None, user: User = Depends(require_permission("analytics.view")), db: Session = Depends(get_db)):
    q = select(Conversation).where(Conversation.user_id == user.id)
    if dataset_id:
        q = q.where(Conversation.dataset_id == dataset_id)
    return [{"id": c.id, "title": c.title, "dataset_id": c.dataset_id, "created_at": c.created_at.isoformat()} for c in db.scalars(q.order_by(Conversation.id.desc()).limit(50))]


@router.get("/conversations/{conv_id}/messages")
def messages(conv_id: int, user: User = Depends(require_permission("analytics.view")), db: Session = Depends(get_db)):
    c = db.get(Conversation, conv_id)
    if not c or c.user_id != user.id:
        raise HTTPException(404, "Conversation not found")
    return [{"role": m.role, "content": m.content, "meta": m.meta, "created_at": m.created_at.isoformat()}
            for m in db.scalars(select(Message).where(Message.conversation_id == conv_id).order_by(Message.id))]


@router.get("/suggestions")
def suggestions(dataset_id: int, user: User = Depends(require_permission("analytics.view")), db: Session = Depends(get_db)):
    ds = get_dataset_for_user(db, user, dataset_id)
    df, _ = dataset_service.load_df(db, ds)
    return dashboard_service.suggest_questions(ds.schema_json or [], df)


@router.get("/knowledge")
def knowledge(dataset_id: int, user: User = Depends(require_permission("analytics.view")), db: Session = Depends(get_db)):
    """What the chatbot has indexed for this dataset (shown in the UI so users know what it is grounded on)."""
    from sqlalchemy import func
    from app.models import DocumentChunk
    ds = get_dataset_for_user(db, user, dataset_id)
    rows = db.execute(select(DocumentChunk.kind, func.count(DocumentChunk.id)).where(DocumentChunk.dataset_id == ds.id).group_by(DocumentChunk.kind)).all()
    from app.core.config import settings
    return {"by_kind": {k: n for k, n in rows}, "total": sum(n for _, n in rows), "llm_provider": settings.LLM_PROVIDER, "embedding_backend": settings.EMBEDDING_BACKEND}
