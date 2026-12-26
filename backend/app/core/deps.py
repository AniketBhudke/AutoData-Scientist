"""FastAPI dependencies: authentication, RBAC and workspace/dataset-level authorization."""
import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.database import get_db, utcnow
from app.core.security import decode_token
from app.models import AuditLog, Dataset, ModelRegistry, User, UserSession, Workspace, WorkspaceMember

bearer = HTTPBearer(auto_error=False)

WRITE_ROLES = ("analyst",)

ROLE_PERMISSIONS = {
    "admin": {
        "users.manage", "workspaces.manage", "audit.view", "system.monitor", "settings.manage",
        "models.approve",
    },
    "analyst": {
        "datasets.read", "datasets.upload", "datasets.write", "datasets.clean", "datasets.delete",
        "analytics.view", "models.train", "models.view", "models.monitor",
        "predictions.create", "predictions.view", "anomalies.analyze", "anomalies.view",
        "recommendations.manage", "recommendations.view", "reports.export", "reports.view",
    },
    "viewer": {
        "datasets.read", "analytics.view", "models.view", "predictions.view",
        "anomalies.view", "recommendations.view", "reports.view",
    },
}


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)
) -> User:
    exc = HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired credentials", headers={"WWW-Authenticate": "Bearer"})
    if creds is None:
        raise exc
    try:
        payload = decode_token(creds.credentials)
    except jwt.PyJWTError:
        raise exc
    sess = db.scalar(select(UserSession).where(UserSession.jti == payload.get("jti")))
    if sess is None or sess.revoked or sess.expires_at < utcnow():
        raise exc
    user = db.get(User, int(payload["sub"]))
    if user is None or not user.is_active:
        raise exc
    return user


def require_roles(*roles: str):
    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Requires role: {', '.join(roles)}")
        return user
    return checker


def require_permission(permission: str):
    def checker(user: User = Depends(get_current_user)) -> User:
        if permission not in ROLE_PERMISSIONS.get(user.role, set()):
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Missing permission: {permission}")
        return user
    return checker


def accessible_workspace_ids(db: Session, user: User) -> list[int]:
    """Return active workspaces the user owns or belongs to.

    Admin management privileges do NOT bypass private workspace dataset access.
    """
    owned = select(Workspace.id).where(Workspace.owner_id == user.id, Workspace.status == "active")
    member = select(WorkspaceMember.workspace_id).where(
        WorkspaceMember.user_id == user.id,
        WorkspaceMember.is_active.is_(True),
    )
    return list(db.scalars(select(Workspace.id).where(
        Workspace.status == "active",
        or_(Workspace.id.in_(owned), Workspace.id.in_(member)),
    )))


def default_workspace(db: Session, user: User) -> Workspace:
    ws = db.scalar(select(Workspace).where(Workspace.owner_id == user.id, Workspace.status == "active").order_by(Workspace.id))
    if ws is None:
        ws = Workspace(name=f"{user.name}'s workspace", owner_id=user.id)
        db.add(ws)
        db.commit()
    return ws


def get_dataset_for_user(db: Session, user: User, dataset_id: int, write: bool = False) -> Dataset:
    ds = db.get(Dataset, dataset_id)
    # 404 (not 403) so unauthorised users cannot probe which dataset ids exist
    if ds is None or ds.workspace_id not in accessible_workspace_ids(db, user):
        raise HTTPException(404, "Dataset not found")
    if write and (
        "datasets.write" not in ROLE_PERMISSIONS.get(user.role, set())
        or not workspace_allows_write(db, user, ds.workspace_id)
    ):
        raise HTTPException(403, "Your role is read-only")
    return ds


def workspace_allows_write(db: Session, user: User, workspace_id: int) -> bool:
    if db.scalar(select(Workspace.id).where(
        Workspace.id == workspace_id,
        Workspace.owner_id == user.id,
        Workspace.status == "active",
    )):
        return True
    member = db.scalar(select(WorkspaceMember).where(
        WorkspaceMember.workspace_id == workspace_id,
        WorkspaceMember.user_id == user.id,
        WorkspaceMember.is_active.is_(True),
    ))
    return member is not None and member.role in ("owner", "manager", "analyst")


def get_model_for_user(db: Session, user: User, model_id: int, write: bool = False) -> ModelRegistry:
    m = db.get(ModelRegistry, model_id)
    if m is None:
        raise HTTPException(404, "Model not found")
    get_dataset_for_user(db, user, m.dataset_id, write=write)
    return m


def get_model_for_governance(db: Session, model_id: int) -> ModelRegistry:
    """Retrieve a model for an admin-only governance action without exposing dataset rows."""
    m = db.get(ModelRegistry, model_id)
    if m is None:
        raise HTTPException(404, "Model not found")
    return m


def audit(db: Session, user: User | None, action: str, resource: str | None = None, detail: dict | None = None,
          request: Request | None = None) -> None:
    ip = request.client.host if request and request.client else None
    db.add(AuditLog(user_id=user.id if user else None, action=action, resource=resource, detail=detail, ip=ip,
                    created_at=utcnow()))
    db.commit()
