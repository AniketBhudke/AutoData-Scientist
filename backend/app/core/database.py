"""SQLAlchemy engine/session and schema bootstrap."""
import logging
from datetime import datetime, timezone

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import settings

log = logging.getLogger("intellipulse.db")

_connect_args = {"check_same_thread": False} if settings.DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(settings.DATABASE_URL, connect_args=_connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def utcnow() -> datetime:
    """Naive UTC timestamp (consistent across SQLite and PostgreSQL)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    from app import models  # noqa: F401  (register tables)

    Base.metadata.create_all(bind=engine)
    if settings.is_postgres:
        _init_pgvector()


def _init_pgvector() -> None:
    """Enable pgvector and add an indexed vector column. Silently degrades to NumPy search."""
    try:
        with engine.begin() as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
            conn.execute(
                text(f"ALTER TABLE document_chunks ADD COLUMN IF NOT EXISTS embedding_vec vector({settings.EMBEDDING_DIM})")
            )
    except Exception as exc:  # pragma: no cover - depends on server capabilities
        log.warning("pgvector unavailable, falling back to NumPy similarity search: %s", exc)
