"""Helper to create persistent in-app notifications cleanly without breaking caller flows."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Notification, User


def notify_user(db: Session, user_id: int | None, title: str, message: str,
                kind: str = "info", link: str | None = None) -> None:
    if not user_id:
        return
    try:
        db.add(Notification(user_id=user_id, kind=kind, title=title, message=message, link=link))
        db.commit()
    except Exception:
        db.rollback()


def notify_admins(db: Session, title: str, message: str,
                  kind: str = "info", link: str | None = None) -> None:
    try:
        admins = list(db.scalars(select(User.id).where(User.role == "admin", User.is_active.is_(True))))
        for aid in admins:
            db.add(Notification(user_id=aid, kind=kind, title=title, message=message, link=link))
        db.commit()
    except Exception:
        db.rollback()
