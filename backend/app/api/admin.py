import csv
import io
import time
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db, utcnow
from app.core.deps import ROLE_PERMISSIONS, audit, get_model_for_governance, require_permission
from app.core.metrics import request_metrics
from app.models import (Anomaly, AuditLog, Dataset, DriftReport, Experiment, ModelDeploymentRequest,
                        ModelRegistry, PasswordResetToken, Prediction, User, UserSession,
                        Workspace, WorkspaceMember)
from app.schemas.user import (DeploymentDecision, MemberAdd, PlatformSettingsUpdate, UserOut,
                              UserUpdate, WorkspaceCreate, WorkspaceUpdate)
from app.services import notification_service, platform_settings_service

router = APIRouter(prefix="/api/admin", tags=["admin"])
admin_only = require_permission("users.manage")


def _parse_iso_date(val: str | None) -> datetime | None:
    if not val:
        return None
    try:
        return datetime.fromisoformat(val.replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return None


def _dir_size(path) -> int:
    if not path.exists():
        return 0
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


@router.get("/users")
def users(search: str | None = None, role: str | None = None, status: str | None = None,
          limit: int = Query(default=200, ge=1, le=500), offset: int = Query(default=0, ge=0),
          _: User = Depends(admin_only), db: Session = Depends(get_db)):
    query = select(User)
    if search:
        term = f"%{search.lower()}%"
        query = query.where(func.lower(User.name).like(term) | func.lower(User.email).like(term))
    if role:
        query = query.where(User.role == role)
    if status in ("active", "inactive"):
        query = query.where(User.is_active.is_(status == "active"))
    rows = list(db.scalars(query.order_by(User.id).offset(offset).limit(limit)))
    now = utcnow()
    out = []
    for u in rows:
        last_login = db.scalar(select(AuditLog.created_at).where(
            AuditLog.user_id == u.id,
            AuditLog.action == "auth.login",
        ).order_by(AuditLog.id.desc()).limit(1))
        active_sessions = db.scalar(select(func.count(UserSession.id)).where(
            UserSession.user_id == u.id,
            UserSession.revoked.is_(False),
            UserSession.expires_at >= now,
        )) or 0
        ws_count = db.scalar(select(func.count(WorkspaceMember.id)).where(
            WorkspaceMember.user_id == u.id,
            WorkspaceMember.is_active.is_(True),
        )) or 0
        owned_count = db.scalar(select(func.count(Workspace.id)).where(Workspace.owner_id == u.id)) or 0
        item = UserOut.model_validate(u).model_dump(mode="json")
        item.update({
            "last_login_at": last_login.isoformat() if last_login else None,
            "active_sessions": active_sessions,
            "workspaces_count": ws_count + owned_count,
        })
        out.append(item)
    return out


@router.get("/permissions")
def permissions(_: User = Depends(admin_only)):
    return {role: sorted(perms) for role, perms in ROLE_PERMISSIONS.items()}


@router.get("/users/{user_id}")
def user_detail(user_id: int, _: User = Depends(admin_only), db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(404, "User not found")
    memberships = []
    for membership in db.scalars(select(WorkspaceMember).where(WorkspaceMember.user_id == user.id)):
        workspace = db.get(Workspace, membership.workspace_id)
        memberships.append({
            "workspace_id": membership.workspace_id,
            "workspace": workspace.name if workspace else "Unknown",
            "role": membership.role,
            "is_active": membership.is_active,
        })
    owned_ws = [{
        "workspace_id": ws.id, "workspace": ws.name, "status": ws.status,
    } for ws in db.scalars(select(Workspace).where(Workspace.owner_id == user.id))]
    activity = db.scalars(select(AuditLog).where(AuditLog.user_id == user.id)
                          .order_by(AuditLog.id.desc()).limit(30))
    last_login = db.scalar(select(AuditLog.created_at).where(
        AuditLog.user_id == user.id,
        AuditLog.action == "auth.login",
    ).order_by(AuditLog.id.desc()).limit(1))
    active_sessions = db.scalar(select(func.count(UserSession.id)).where(
        UserSession.user_id == user.id,
        UserSession.revoked.is_(False),
        UserSession.expires_at >= utcnow(),
    ))
    return {
        "profile": UserOut.model_validate(user).model_dump(mode="json"),
        "permissions": sorted(ROLE_PERMISSIONS.get(user.role, set())),
        "memberships": memberships,
        "owned_workspaces": owned_ws,
        "active_sessions": active_sessions,
        "last_login_at": last_login.isoformat() if last_login else None,
        "activity": [{
            "action": row.action,
            "resource": row.resource,
            "ip": row.ip,
            "created_at": row.created_at.isoformat(),
        } for row in activity],
    }


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(user_id: int, body: UserUpdate, request: Request, admin: User = Depends(admin_only), db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "User not found")
    if u.id == admin.id and (body.role not in (None, "admin") or body.is_active is False):
        raise HTTPException(400, "You cannot demote or disable yourself")
    old_role, old_active = u.role, u.is_active
    if body.role:
        u.role = body.role
    if body.is_active is not None:
        u.is_active = body.is_active
        if not body.is_active:
            for s in db.scalars(select(UserSession).where(UserSession.user_id == u.id)):
                s.revoked = True
    db.commit()
    action = "admin.role_changed" if (body.role and body.role != old_role) else "admin.update_user"
    if body.is_active is not None and body.is_active != old_active and not (body.role and body.role != old_role):
        action = "admin.status_changed"
    audit(db, admin, action, f"user:{u.id}", {"old_role": old_role, "old_active": old_active, **body.model_dump(exclude_none=True)}, request=request)
    return u


@router.delete("/users/{user_id}")
def delete_user(user_id: int, request: Request, admin: User = Depends(admin_only), db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "User not found")
    if u.id == admin.id:
        raise HTTPException(400, "You cannot delete your own administrator account")
    owned = list(db.scalars(select(Workspace).where(Workspace.owner_id == u.id)))
    # Transfer ownership of owned workspaces with datasets only when blocking deletion.
    for ws in owned:
        ds_count = db.scalar(select(func.count(Dataset.id)).where(Dataset.workspace_id == ws.id)) or 0
        if ds_count > 0:
            raise HTTPException(409, f"Transfer ownership of workspace '{ws.name}' before deleting this user (contains {ds_count} dataset(s)).")
    # Clean up empty owned workspaces and memberships/sessions/tokens.
    for ws in owned:
        db.execute(delete(WorkspaceMember).where(WorkspaceMember.workspace_id == ws.id))
        db.delete(ws)
    db.execute(delete(UserSession).where(UserSession.user_id == u.id))
    db.execute(delete(PasswordResetToken).where(PasswordResetToken.user_id == u.id))
    db.execute(delete(WorkspaceMember).where(WorkspaceMember.user_id == u.id))
    # Preserve immutable audit logs by detaching user_id -> NULL.
    db.query(AuditLog).filter(AuditLog.user_id == u.id).update({"user_id": None}, synchronize_session=False)
    email = u.email
    db.delete(u)
    db.commit()
    audit(db, admin, "admin.delete_user", f"user:{user_id}", {"email": email}, request=request)
    return {"ok": True, "deleted_email": email}


@router.post("/users/{user_id}/sessions/revoke")
def revoke_user_sessions(user_id: int, request: Request, admin: User = Depends(admin_only), db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(404, "User not found")
    count = db.query(UserSession).filter(
        UserSession.user_id == user.id,
        UserSession.revoked.is_(False),
    ).update({"revoked": True}, synchronize_session=False)
    db.commit()
    audit(db, admin, "admin.revoke_sessions", f"user:{user.id}", {"revoked": count}, request=request)
    return {"revoked": count}


@router.get("/workspaces")
def workspaces(_: User = Depends(require_permission("workspaces.manage")), db: Session = Depends(get_db)):
    result = []
    for workspace in db.scalars(select(Workspace).order_by(Workspace.id)):
        owner = db.get(User, workspace.owner_id)
        ds_ids = list(db.scalars(select(Dataset.id).where(Dataset.workspace_id == workspace.id)))
        total_rows = db.scalar(select(func.coalesce(func.sum(Dataset.row_count), 0)).where(
            Dataset.workspace_id == workspace.id,
        )) or 0
        experiments = db.scalar(select(func.count(Experiment.id)).where(
            Experiment.dataset_id.in_(ds_ids)
        )) if ds_ids else 0
        result.append({
            "id": workspace.id,
            "name": workspace.name,
            "owner_id": workspace.owner_id,
            "owner_email": owner.email if owner else None,
            "owner_name": owner.name if owner else None,
            "status": workspace.status,
            "created_at": workspace.created_at.isoformat(),
            "members": db.scalar(select(func.count(WorkspaceMember.id)).where(
                WorkspaceMember.workspace_id == workspace.id,
            )) or 0,
            "datasets": len(ds_ids),
            "experiments": experiments or 0,
            "models": db.scalar(select(func.count(ModelRegistry.id)).join(Dataset).where(
                Dataset.workspace_id == workspace.id,
            )) or 0,
            "total_rows": int(total_rows),
        })
    return result


@router.post("/workspaces", status_code=201)
def create_workspace(body: WorkspaceCreate, request: Request, admin: User = Depends(require_permission("workspaces.manage")), db: Session = Depends(get_db)):
    owner = db.scalar(select(User).where(func.lower(User.email) == body.owner_email.lower()))
    if not owner:
        raise HTTPException(404, "Owner user not found")
    workspace = Workspace(name=body.name, owner_id=owner.id)
    db.add(workspace)
    db.commit()
    db.add(WorkspaceMember(workspace_id=workspace.id, user_id=owner.id, role="owner"))
    db.commit()
    audit(db, admin, "admin.create_workspace", f"workspace:{workspace.id}", {"name": workspace.name, "owner": owner.email}, request=request)
    return {"id": workspace.id, "name": workspace.name, "owner_id": workspace.owner_id, "status": workspace.status}


@router.patch("/workspaces/{ws_id}")
def update_workspace(ws_id: int, body: WorkspaceUpdate, request: Request, admin: User = Depends(require_permission("workspaces.manage")),
                     db: Session = Depends(get_db)):
    workspace = db.get(Workspace, ws_id)
    if not workspace:
        raise HTTPException(404, "Workspace not found")
    if body.owner_id is not None:
        if not db.get(User, body.owner_id):
            raise HTTPException(404, "Owner user not found")
        old_owner = workspace.owner_id
        workspace.owner_id = body.owner_id
        old_member = db.scalar(select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == ws_id,
            WorkspaceMember.user_id == old_owner,
        ))
        if old_member:
            old_member.role = "manager"
        new_member = db.scalar(select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == ws_id,
            WorkspaceMember.user_id == body.owner_id,
        ))
        if new_member:
            new_member.role, new_member.is_active = "owner", True
        else:
            db.add(WorkspaceMember(workspace_id=ws_id, user_id=body.owner_id, role="owner"))
    if body.name is not None:
        workspace.name = body.name
    if body.status is not None:
        workspace.status = body.status
    db.commit()
    audit(db, admin, "admin.update_workspace", f"workspace:{workspace.id}", body.model_dump(exclude_none=True), request=request)
    return {"id": workspace.id, "name": workspace.name, "owner_id": workspace.owner_id, "status": workspace.status}


@router.post("/workspaces/{ws_id}/members")
def add_member(ws_id: int, body: MemberAdd, request: Request, admin: User = Depends(require_permission("workspaces.manage")), db: Session = Depends(get_db)):
    ws, u = db.get(Workspace, ws_id), db.scalar(select(User).where(func.lower(User.email) == body.email.lower()))
    if not ws or not u:
        raise HTTPException(404, "Workspace or user not found")
    member = db.scalar(select(WorkspaceMember).where(
        WorkspaceMember.workspace_id == ws_id,
        WorkspaceMember.user_id == u.id,
    ))
    if member:
        member.role, member.is_active = body.role, True
    else:
        db.add(WorkspaceMember(workspace_id=ws_id, user_id=u.id, role=body.role))
    db.commit()
    audit(db, admin, "admin.workspace_member_updated", f"workspace:{ws_id}", {"user": u.email, "role": body.role}, request=request)
    return {"ok": True}


@router.get("/workspaces/{ws_id}/members")
def workspace_members(ws_id: int, _: User = Depends(require_permission("workspaces.manage")), db: Session = Depends(get_db)):
    if not db.get(Workspace, ws_id):
        raise HTTPException(404, "Workspace not found")
    rows = []
    for member in db.scalars(select(WorkspaceMember).where(WorkspaceMember.workspace_id == ws_id)):
        user = db.get(User, member.user_id)
        rows.append({
            "user_id": member.user_id,
            "name": user.name if user else "Unknown",
            "email": user.email if user else None,
            "role": member.role,
            "is_active": member.is_active,
        })
    return rows


@router.get("/workspaces/{ws_id}/activity")
def workspace_activity(ws_id: int, _: User = Depends(require_permission("workspaces.manage")), db: Session = Depends(get_db)):
    if not db.get(Workspace, ws_id):
        raise HTTPException(404, "Workspace not found")
    ds_ids = [f"dataset:{d}" for d in db.scalars(select(Dataset.id).where(Dataset.workspace_id == ws_id))]
    targets = [f"workspace:{ws_id}", *ds_ids]
    rows = db.scalars(select(AuditLog).where(AuditLog.resource.in_(targets)).order_by(AuditLog.id.desc()).limit(40))
    return [{
        "id": r.id, "user_id": r.user_id, "action": r.action,
        "resource": r.resource, "detail": r.detail, "created_at": r.created_at.isoformat(),
    } for r in rows]


@router.delete("/workspaces/{ws_id}/members/{user_id}")
def remove_member(ws_id: int, user_id: int, request: Request, admin: User = Depends(require_permission("workspaces.manage")),
                  db: Session = Depends(get_db)):
    workspace = db.get(Workspace, ws_id)
    if not workspace:
        raise HTTPException(404, "Workspace not found")
    if workspace.owner_id == user_id:
        raise HTTPException(400, "The workspace owner cannot be removed")
    member = db.scalar(select(WorkspaceMember).where(
        WorkspaceMember.workspace_id == ws_id,
        WorkspaceMember.user_id == user_id,
    ))
    if not member:
        raise HTTPException(404, "Workspace member not found")
    db.delete(member)
    db.commit()
    audit(db, admin, "admin.remove_member", f"workspace:{ws_id}", {"user_id": user_id}, request=request)
    return {"ok": True}


# --- Model Governance --------------------------------------------------------

@router.get("/models")
def governance_models(stage: str | None = None, _: User = Depends(require_permission("models.approve")), db: Session = Depends(get_db)):
    query = select(ModelRegistry).order_by(ModelRegistry.id.desc())
    if stage:
        query = query.where(ModelRegistry.stage == stage)
    out = []
    for m in db.scalars(query):
        exp = db.get(Experiment, m.experiment_id)
        ds = db.get(Dataset, m.dataset_id)
        ws = db.get(Workspace, ds.workspace_id) if ds else None
        owner = db.get(User, exp.created_by) if (exp and exp.created_by) else None
        approver = db.get(User, m.approved_by) if m.approved_by else None
        latest_drift = db.scalar(select(DriftReport).where(DriftReport.model_id == m.id).order_by(DriftReport.id.desc()).limit(1))
        pending_req = db.scalar(select(ModelDeploymentRequest).where(
            ModelDeploymentRequest.model_id == m.id,
            ModelDeploymentRequest.status == "pending",
        ).order_by(ModelDeploymentRequest.id.desc()).limit(1))
        out.append({
            "id": m.id,
            "name": m.name,
            "version": m.version,
            "task_type": m.task_type,
            "target": m.target,
            "stage": m.stage,
            "metrics": m.metrics or {},
            "dataset_name": ds.name if ds else f"Dataset #{m.dataset_id}",
            "workspace_name": ws.name if ws else "Unknown",
            "owner_name": owner.name if owner else "Unknown",
            "owner_email": owner.email if owner else None,
            "approved_by_email": approver.email if approver else None,
            "drift_alert": bool(latest_drift.alert) if latest_drift else False,
            "last_drift_check": latest_drift.created_at.isoformat() if latest_drift else None,
            "pending_request_id": pending_req.id if pending_req else None,
            "created_at": m.created_at.isoformat(),
        })
    return out


@router.get("/deployment-requests")
def deployment_requests(status: str | None = None, _: User = Depends(require_permission("models.approve")), db: Session = Depends(get_db)):
    query = select(ModelDeploymentRequest).order_by(ModelDeploymentRequest.id.desc())
    if status:
        query = query.where(ModelDeploymentRequest.status == status)
    out = []
    for req in db.scalars(query):
        m = db.get(ModelRegistry, req.model_id)
        ds = db.get(Dataset, req.dataset_id)
        requester = db.get(User, req.requested_by) if req.requested_by else None
        reviewer = db.get(User, req.reviewed_by) if req.reviewed_by else None
        out.append({
            "id": req.id,
            "model_id": req.model_id,
            "model_name": m.name if m else f"Model #{req.model_id}",
            "model_version": m.version if m else None,
            "task_type": m.task_type if m else None,
            "stage": m.stage if m else None,
            "metrics": m.metrics if m else {},
            "dataset_name": ds.name if ds else f"Dataset #{req.dataset_id}",
            "requested_by_name": requester.name if requester else "Unknown",
            "requested_by_email": requester.email if requester else None,
            "reviewed_by_email": reviewer.email if reviewer else None,
            "status": req.status,
            "notes": req.notes,
            "review_comment": req.review_comment,
            "created_at": req.created_at.isoformat(),
            "reviewed_at": req.reviewed_at.isoformat() if req.reviewed_at else None,
        })
    return out


@router.post("/deployment-requests/{req_id}/approve")
def approve_deployment(req_id: int, body: DeploymentDecision, request: Request,
                       admin: User = Depends(require_permission("models.approve")), db: Session = Depends(get_db)):
    req = db.get(ModelDeploymentRequest, req_id)
    if not req:
        raise HTTPException(404, "Deployment request not found")
    if req.status != "pending":
        raise HTTPException(400, f"Request is already {req.status}")
    m = get_model_for_governance(db, req.model_id)
    for other in db.scalars(select(ModelRegistry).where(
        ModelRegistry.dataset_id == m.dataset_id,
        ModelRegistry.task_type == m.task_type,
        ModelRegistry.target == m.target,
        ModelRegistry.stage == "production",
        ModelRegistry.id != m.id,
    )):
        other.stage = "archived"
    m.stage, m.approved_by = "production", admin.id
    req.status, req.reviewed_by, req.review_comment, req.reviewed_at = "approved", admin.id, body.comment, utcnow()
    db.commit()
    audit(db, admin, "ml.approve_deployment", f"model:{m.id}", {"request_id": req.id, "comment": body.comment}, request=request)
    notification_service.notify_user(
        db, req.requested_by, "Model Approved for Production",
        f"'{m.name}' (v{m.version}) was approved and promoted to production.",
        "success", link="/monitor",
    )
    return {"ok": True, "model_id": m.id, "stage": m.stage}


@router.post("/deployment-requests/{req_id}/reject")
def reject_deployment(req_id: int, body: DeploymentDecision, request: Request,
                      admin: User = Depends(require_permission("models.approve")), db: Session = Depends(get_db)):
    req = db.get(ModelDeploymentRequest, req_id)
    if not req:
        raise HTTPException(404, "Deployment request not found")
    if req.status != "pending":
        raise HTTPException(400, f"Request is already {req.status}")
    req.status, req.reviewed_by, req.review_comment, req.reviewed_at = "rejected", admin.id, body.comment, utcnow()
    db.commit()
    audit(db, admin, "ml.reject_deployment", f"model:{req.model_id}", {"request_id": req.id, "comment": body.comment}, request=request)
    notification_service.notify_user(
        db, req.requested_by, "Model Deployment Rejected",
        f"Deployment request #{req.id} was rejected. {body.comment or ''}".strip(),
        "warn", link="/monitor",
    )
    return {"ok": True, "status": req.status}


@router.post("/models/{model_id}/archive")
def governance_archive_model(model_id: int, request: Request, admin: User = Depends(require_permission("models.approve")), db: Session = Depends(get_db)):
    m = get_model_for_governance(db, model_id)
    m.stage = "archived"
    db.commit()
    audit(db, admin, "ml.archive", f"model:{m.id}", request=request)
    return {"ok": True, "model_id": m.id, "stage": m.stage}


@router.get("/drift-alerts")
def drift_alerts(limit: int = 50, _: User = Depends(require_permission("models.approve")), db: Session = Depends(get_db)):
    rows = db.scalars(select(DriftReport).where(DriftReport.alert == 1).order_by(DriftReport.id.desc()).limit(min(limit, 200)))
    out = []
    for d in rows:
        m = db.get(ModelRegistry, d.model_id)
        ds = db.get(Dataset, d.dataset_id)
        out.append({
            "id": d.id,
            "model_id": d.model_id,
            "model_name": m.name if m else f"Model #{d.model_id}",
            "dataset_name": ds.name if ds else f"Dataset #{d.dataset_id}",
            "alerts": (d.result or {}).get("alerts", []),
            "drifted_features": ((d.result or {}).get("drift") or {}).get("drifted_features", 0),
            "created_at": d.created_at.isoformat(),
        })
    return out


@router.get("/approval-history")
def approval_history(limit: int = 100, _: User = Depends(require_permission("models.approve")), db: Session = Depends(get_db)):
    actions = ("ml.promote", "ml.approve_deployment", "ml.reject_deployment", "ml.archive", "ml.request_approval")
    rows = db.scalars(select(AuditLog).where(AuditLog.action.in_(actions)).order_by(AuditLog.id.desc()).limit(min(limit, 500)))
    return [{
        "id": r.id, "user_id": r.user_id, "action": r.action,
        "resource": r.resource, "detail": r.detail, "created_at": r.created_at.isoformat(),
    } for r in rows]


# --- Security & Audit Logs ---------------------------------------------------

def _filtered_audit_query(search: str | None, action: str | None, user_id: int | None,
                          date_from: str | None, date_to: str | None):
    q = select(AuditLog)
    if search:
        term = f"%{search.lower()}%"
        q = q.where(func.lower(AuditLog.action).like(term) | func.lower(func.coalesce(AuditLog.resource, "")).like(term) | func.lower(func.coalesce(AuditLog.ip, "")).like(term))
    if action:
        q = q.where(AuditLog.action == action)
    if user_id is not None:
        q = q.where(AuditLog.user_id == user_id)
    start_dt = _parse_iso_date(date_from)
    if start_dt:
        q = q.where(AuditLog.created_at >= start_dt)
    end_dt = _parse_iso_date(date_to)
    if end_dt:
        if len(date_to or "") == 10:
            end_dt = end_dt + timedelta(days=1)
        q = q.where(AuditLog.created_at < end_dt)
    return q


@router.get("/audit-logs")
def audit_logs(limit: int = Query(default=200, ge=1, le=1000), search: str | None = None,
               action: str | None = None, user_id: int | None = None,
               date_from: str | None = None, date_to: str | None = None,
               _: User = Depends(require_permission("audit.view")), db: Session = Depends(get_db)):
    q = _filtered_audit_query(search, action, user_id, date_from, date_to)
    rows = list(db.scalars(q.order_by(AuditLog.id.desc()).limit(limit)))
    user_map = {u.id: u.email for u in db.scalars(select(User))}
    return [{
        "id": r.id, "user_id": r.user_id,
        "user_email": user_map.get(r.user_id) if r.user_id else None,
        "action": r.action, "resource": r.resource, "detail": r.detail,
        "ip": r.ip, "created_at": r.created_at.isoformat(),
    } for r in rows]


@router.get("/audit-logs/export")
def export_audit_logs(format: str = Query(default="csv", pattern="^(csv|json)$"),
                      search: str | None = None, action: str | None = None,
                      user_id: int | None = None, date_from: str | None = None, date_to: str | None = None,
                      _: User = Depends(require_permission("audit.view")), db: Session = Depends(get_db)):
    q = _filtered_audit_query(search, action, user_id, date_from, date_to)
    rows = list(db.scalars(q.order_by(AuditLog.id.desc()).limit(5000)))
    user_map = {u.id: u.email for u in db.scalars(select(User))}
    data = [{
        "id": r.id, "created_at": r.created_at.isoformat(),
        "user_email": user_map.get(r.user_id) or "", "action": r.action,
        "resource": r.resource or "", "ip": r.ip or "", "detail": r.detail or {},
    } for r in rows]
    if format == "json":
        return JSONResponse(content=data, headers={"Content-Disposition": "attachment; filename=audit_logs.json"})
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=["id", "created_at", "user_email", "action", "resource", "ip", "detail"])
    writer.writeheader()
    writer.writerows(data)
    buf.seek(0)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=audit_logs.csv"})


# --- System Health -----------------------------------------------------------

@router.get("/health")
def system_health(days: int = Query(default=30, ge=1, le=90),
                  _: User = Depends(require_permission("system.monitor")), db: Session = Depends(get_db)):
    t0 = time.perf_counter()
    db_ok = True
    db_error = None
    try:
        from sqlalchemy import text
        db.execute(text("SELECT 1"))
    except Exception as exc:
        db_ok = False
        db_error = str(exc)
    db_latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    api_metrics = request_metrics(days)
    root = settings.storage_path
    datasets_bytes = _dir_size(root / "datasets")
    models_bytes = _dir_size(root / "models")
    reports_bytes = _dir_size(root / "reports")
    total_bytes = _dir_size(root)
    other_bytes = max(0, total_bytes - datasets_bytes - models_bytes - reports_bytes)
    maintenance = bool(platform_settings_service.get_setting(db, "maintenance_mode", False))

    services = [
        {"name": "FastAPI Backend", "status": "maintenance" if maintenance else "healthy", "detail": f"Uptime {api_metrics['uptime_seconds']}s"},
        {"name": "Database", "status": "healthy" if db_ok else "degraded", "detail": f"{'PostgreSQL' if settings.is_postgres else 'SQLite'} · {db_latency_ms} ms" if db_ok else db_error},
        {"name": "Artifact Storage", "status": "healthy" if root.exists() else "degraded", "detail": f"{total_bytes:,} bytes used"},
        {"name": "AI Provider", "status": "healthy", "detail": f"{settings.LLM_PROVIDER} ({settings.EMBEDDING_BACKEND})"},
    ]
    return {
        "status": "healthy" if db_ok and api_metrics["status_5xx"] == 0 else "degraded",
        "database": {"connected": db_ok, "engine": "postgresql" if settings.is_postgres else "sqlite", "latency_ms": db_latency_ms, "error": db_error},
        "api": api_metrics,
        "storage": {
            "total_bytes": total_bytes,
            "datasets_bytes": datasets_bytes,
            "models_bytes": models_bytes,
            "reports_bytes": reports_bytes,
            "other_bytes": other_bytes,
        },
        "maintenance_mode": maintenance,
        "env": settings.ENV,
        "services": services,
    }


# --- Platform Settings -------------------------------------------------------

@router.get("/settings")
def get_platform_settings(_: User = Depends(require_permission("settings.manage")), db: Session = Depends(get_db)):
    return platform_settings_service.get_all_settings(db, mask_sensitive=True)


@router.patch("/settings")
def update_platform_settings(body: PlatformSettingsUpdate, request: Request,
                             admin: User = Depends(require_permission("settings.manage")), db: Session = Depends(get_db)):
    try:
        changed = platform_settings_service.update_settings(db, body.settings, admin)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    audit(db, admin, "admin.update_settings", "platform_settings", {"keys": sorted(changed.keys())}, request=request)
    return platform_settings_service.get_all_settings(db, mask_sensitive=True)


# --- Admin Overview Stats ----------------------------------------------------

@router.get("/stats")
def stats(days: int = Query(default=30, ge=7, le=90),
          _: User = Depends(require_permission("system.monitor")), db: Session = Depends(get_db)):
    c = lambda m: db.scalar(select(func.count(m.id))) or 0  # noqa: E731
    start = utcnow() - timedelta(days=days)
    active_users = db.scalar(select(func.count(User.id)).where(User.is_active.is_(True))) or 0
    disabled_users = db.scalar(select(func.count(User.id)).where(User.is_active.is_(False))) or 0
    api_metrics = request_metrics(days)
    storage_bytes = _dir_size(settings.storage_path)

    def trend_from_dates(dates):
        counts = {}
        for value in dates:
            key = value.date().isoformat()
            counts[key] = counts.get(key, 0) + 1
        return [
            {"date": (start + timedelta(days=offset)).date().isoformat(),
             "count": counts.get((start + timedelta(days=offset)).date().isoformat(), 0)}
            for offset in range(days)
        ]

    def trend(field):
        return trend_from_dates(db.scalars(select(field).where(field >= start).order_by(field)))

    login_dates = list(db.scalars(select(AuditLog.created_at).where(
        AuditLog.action == "auth.login", AuditLog.created_at >= start
    ).order_by(AuditLog.created_at)))
    failed_login_dates = list(db.scalars(select(AuditLog.created_at).where(
        AuditLog.action.in_(("auth.login_failed", "auth.user_login_failed", "auth.admin_login_failed")),
        AuditLog.created_at >= start,
    ).order_by(AuditLog.created_at)))
    active_user_rows = db.execute(select(AuditLog.created_at, AuditLog.user_id).where(
        AuditLog.user_id.is_not(None), AuditLog.created_at >= start
    )).all()
    active_by_day = {}
    for dt, uid in active_user_rows:
        active_by_day.setdefault(dt.date().isoformat(), set()).add(uid)
    active_trend = [
        {"date": (start + timedelta(days=offset)).date().isoformat(),
         "count": len(active_by_day.get((start + timedelta(days=offset)).date().isoformat(), set()))}
        for offset in range(days)
    ]

    role_counts = {role: db.scalar(select(func.count(User.id)).where(User.role == role)) or 0
                   for role in ("admin", "analyst", "viewer")}

    recent = db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(12))
    recent_registrations = [{
        "id": u.id, "name": u.name, "email": u.email, "role": u.role, "created_at": u.created_at.isoformat(),
    } for u in db.scalars(select(User).order_by(User.id.desc()).limit(6))]
    recent_workspaces = [{
        "id": w.id, "name": w.name, "status": w.status, "created_at": w.created_at.isoformat(),
    } for w in db.scalars(select(Workspace).order_by(Workspace.id.desc()).limit(6))]
    pending_approvals = db.scalar(select(func.count(ModelDeploymentRequest.id)).where(
        ModelDeploymentRequest.status == "pending"
    )) or 0
    drift_alert_count = db.scalar(select(func.count(DriftReport.id)).where(DriftReport.alert == 1)) or 0

    alerts = []
    if api_metrics["failed_requests"]:
        alerts.append({"tone": "danger", "title": "API failures detected", "detail": f"{api_metrics['failed_requests']} failed requests in the selected period."})
    if pending_approvals:
        alerts.append({"tone": "warn", "title": "Pending model approvals", "detail": f"{pending_approvals} deployment request(s) awaiting administrator review."})
    if drift_alert_count:
        alerts.append({"tone": "warn", "title": "Model drift alerts", "detail": f"{drift_alert_count} drift alert report(s) recorded."})
    if disabled_users:
        alerts.append({"tone": "info", "title": "Inactive accounts", "detail": f"{disabled_users} account(s) are currently deactivated."})

    return {
        "users": c(User), "active_users": active_users, "disabled_users": disabled_users,
        "workspaces": c(Workspace), "datasets": c(Dataset), "experiments": c(Experiment),
        "models": c(ModelRegistry), "predictions": c(Prediction), "anomalies": c(Anomaly),
        "production_models": db.scalar(select(func.count(ModelRegistry.id)).where(ModelRegistry.stage == "production")) or 0,
        "pending_approvals": pending_approvals,
        "drift_alerts": drift_alert_count,
        "role_distribution": [{"role": k, "count": v} for k, v in role_counts.items()],
        "api": api_metrics, "storage_bytes": storage_bytes,
        "trends": {
            "users": trend(User.created_at),
            "active_users": active_trend,
            "logins": trend_from_dates(login_dates),
            "failed_logins": trend_from_dates(failed_login_dates),
            "workspaces": trend(Workspace.created_at),
            "datasets": trend(Dataset.created_at),
            "experiments": trend(Experiment.created_at),
        },
        "recent_activity": [{
            "id": row.id, "user_id": row.user_id, "action": row.action,
            "resource": row.resource, "ip": row.ip, "created_at": row.created_at.isoformat(),
        } for row in recent],
        "recent_registrations": recent_registrations,
        "recent_workspaces": recent_workspaces,
        "alerts": alerts,
        "system": {
            "llm_provider": settings.LLM_PROVIDER,
            "llm_model": settings.LLM_MODEL if settings.LLM_PROVIDER != "offline" else None,
            "embedding_backend": settings.EMBEDDING_BACKEND,
            "vector_backend": settings.VECTOR_BACKEND,
            "database": "postgresql" if settings.is_postgres else "sqlite",
            "env": settings.ENV,
            "maintenance_mode": bool(platform_settings_service.get_setting(db, "maintenance_mode", False)),
        },
    }
