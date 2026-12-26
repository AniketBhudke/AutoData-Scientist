"""Enterprise SaaS endpoints: notifications, pinned boards, schedules, API keys, invites, workspaces, status."""
import hashlib
import secrets
import time
from datetime import timedelta

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db, utcnow
from app.core.deps import (accessible_workspace_ids, audit, get_current_user,
                           get_dataset_for_user, get_model_for_user, require_permission,
                           workspace_allows_write)
from app.core.metrics import request_metrics
from app.core.totp import generate_totp_secret, otpauth_uri, verify_totp
from app.core.utils import to_jsonable
from app.models import (ApiKey, Dataset, DriftReport, Experiment, ModelRegistry, Notification,
                        PinnedChart, Report, ScheduledJob, User, Workspace, WorkspaceInvite,
                        WorkspaceMember)
from app.monitoring import model_monitor
from app.services import dataset_service, ml_service, notification_service, report_service, storage
from app.services.platform_settings_service import get_setting

router = APIRouter(tags=["enterprise"])


def _hash(val: str) -> str:
    return hashlib.sha256(val.encode()).hexdigest()


# --- Schemas -----------------------------------------------------------------

class PinCreate(BaseModel):
    dataset_id: int | None = None
    title: str = Field(min_length=2, max_length=200)
    chart_spec: dict


class ScheduleCreate(BaseModel):
    dataset_id: int
    model_id: int | None = None
    name: str = Field(min_length=2, max_length=160)
    job_type: str = Field(pattern="^(report_pdf|report_xlsx|drift_check)$")
    cadence: str = Field(default="weekly", pattern="^(daily|weekly)$")


class ApiKeyCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    scopes: list[str] = Field(default_factory=lambda: ["datasets.read", "analytics.view"])


class InviteCreate(BaseModel):
    workspace_id: int
    email: EmailStr
    role: str = Field(default="viewer", pattern="^(manager|analyst|viewer)$")


class InviteAccept(BaseModel):
    token: str = Field(min_length=16)


class TotpVerify(BaseModel):
    code: str = Field(min_length=6, max_length=8)


class ThemeUpdate(BaseModel):
    theme: str = Field(pattern="^(light|dark)$")


# --- Public System Status ----------------------------------------------------

@router.get("/api/status")
def public_status(db: Session = Depends(get_db)):
    t0 = time.perf_counter()
    db_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_ok = False
    db_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    m = request_metrics(1)
    maintenance = bool(get_setting(db, "maintenance_mode", False))
    return {
        "status": "maintenance" if maintenance else ("operational" if db_ok else "degraded"),
        "app": settings.APP_NAME,
        "uptime_seconds": m["uptime_seconds"],
        "api_success_rate": m["success_rate"],
        "api_avg_latency_ms": m["avg_latency_ms"],
        "components": [
            {"name": "Web API", "status": "maintenance" if maintenance else "operational"},
            {"name": "Database", "status": "operational" if db_ok else "degraded", "latency_ms": db_ms},
            {"name": "ML Engine", "status": "operational"},
            {"name": "AI Assistant", "status": "operational", "provider": settings.LLM_PROVIDER},
        ],
        "maintenance_message": str(get_setting(db, "maintenance_message", "")) if maintenance else None,
        "checked_at": utcnow().isoformat(),
    }


# --- User Workspaces List (for top-bar switcher) -----------------------------

@router.get("/api/workspaces/mine")
def my_workspaces(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ids = accessible_workspace_ids(db, user)
    if not ids:
        return []
    out = []
    for ws in db.scalars(select(Workspace).where(Workspace.id.in_(ids)).order_by(Workspace.id)):
        ds_count = db.scalar(select(func.count(Dataset.id)).where(Dataset.workspace_id == ws.id)) or 0
        out.append({
            "id": ws.id,
            "name": ws.name,
            "is_owner": ws.owner_id == user.id,
            "can_write": workspace_allows_write(db, user, ws.id),
            "dataset_count": ds_count,
        })
    return out


# --- Theme Preference --------------------------------------------------------

@router.patch("/api/auth/theme")
def save_theme(body: ThemeUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    user.theme_preference = body.theme
    db.commit()
    return {"theme": user.theme_preference}


# --- Two-Factor Authentication (TOTP) ----------------------------------------

@router.get("/api/auth/2fa/status")
def totp_status(user: User = Depends(get_current_user)):
    return {"enabled": bool(user.totp_enabled)}


@router.post("/api/auth/2fa/setup")
def totp_setup(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    secret = generate_totp_secret()
    user.totp_secret = secret
    user.totp_enabled = False
    db.commit()
    return {
        "secret": secret,
        "otpauth_uri": otpauth_uri(secret, user.email),
    }


@router.post("/api/auth/2fa/enable")
def totp_enable(body: TotpVerify, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not user.totp_secret:
        raise HTTPException(400, "Run 2FA setup first")
    if not verify_totp(user.totp_secret, body.code):
        raise HTTPException(400, "Invalid 6-digit verification code")
    user.totp_enabled = True
    db.commit()
    audit(db, user, "auth.2fa_enabled", f"user:{user.id}", request=request)
    notification_service.notify_user(db, user.id, "2FA Enabled", "Two-factor authentication is now protecting your account.", "success")
    return {"enabled": True}


@router.post("/api/auth/2fa/disable")
def totp_disable(body: TotpVerify, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not user.totp_enabled or not user.totp_secret:
        raise HTTPException(400, "2FA is not currently enabled")
    if not verify_totp(user.totp_secret, body.code):
        raise HTTPException(400, "Invalid 6-digit verification code")
    user.totp_enabled = False
    user.totp_secret = None
    db.commit()
    audit(db, user, "auth.2fa_disabled", f"user:{user.id}", request=request)
    return {"enabled": False}


# --- In-App Notifications ----------------------------------------------------

@router.get("/api/notifications")
def list_notifications(limit: int = 30, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = list(db.scalars(
        select(Notification).where(Notification.user_id == user.id)
        .order_by(Notification.id.desc()).limit(min(limit, 100))
    ))
    unread = db.scalar(select(func.count(Notification.id)).where(
        Notification.user_id == user.id, Notification.is_read.is_(False),
    )) or 0
    return {
        "unread_count": unread,
        "items": [{
            "id": n.id, "kind": n.kind, "title": n.title, "message": n.message,
            "link": n.link, "is_read": n.is_read, "created_at": n.created_at.isoformat(),
        } for n in rows],
    }


@router.post("/api/notifications/{notif_id}/read")
def mark_read(notif_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    n = db.get(Notification, notif_id)
    if not n or n.user_id != user.id:
        raise HTTPException(404, "Notification not found")
    n.is_read = True
    db.commit()
    return {"ok": True}


@router.post("/api/notifications/read-all")
def mark_all_read(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.query(Notification).filter(Notification.user_id == user.id, Notification.is_read.is_(False)).update(
        {"is_read": True}, synchronize_session=False
    )
    db.commit()
    return {"ok": True}


# --- Pinned Custom Dashboard Board -------------------------------------------

@router.get("/api/pins")
def list_pins(user: User = Depends(require_permission("analytics.view")), db: Session = Depends(get_db)):
    rows = db.scalars(select(PinnedChart).where(PinnedChart.user_id == user.id).order_by(PinnedChart.id.desc()))
    return [{
        "id": p.id, "dataset_id": p.dataset_id, "title": p.title,
        "chart_spec": p.chart_spec, "created_at": p.created_at.isoformat(),
    } for p in rows]


@router.post("/api/pins", status_code=201)
def create_pin(body: PinCreate, user: User = Depends(require_permission("analytics.view")), db: Session = Depends(get_db)):
    if body.dataset_id is not None:
        get_dataset_for_user(db, user, body.dataset_id)
    p = PinnedChart(user_id=user.id, dataset_id=body.dataset_id, title=body.title, chart_spec=to_jsonable(body.chart_spec))
    db.add(p)
    db.commit()
    return {"id": p.id, "title": p.title, "created_at": p.created_at.isoformat()}


@router.delete("/api/pins/{pin_id}")
def delete_pin(pin_id: int, user: User = Depends(require_permission("analytics.view")), db: Session = Depends(get_db)):
    p = db.get(PinnedChart, pin_id)
    if not p or p.user_id != user.id:
        raise HTTPException(404, "Pinned chart not found")
    db.delete(p)
    db.commit()
    return {"ok": True}


# --- Scheduled Reports & Drift Checks ----------------------------------------

def _run_scheduled_job(db: Session, user: User, job: ScheduledJob) -> dict:
    ds = get_dataset_for_user(db, user, job.dataset_id)
    now = utcnow()
    try:
        if job.job_type in ("report_pdf", "report_xlsx"):
            fmt = "pdf" if job.job_type == "report_pdf" else "xlsx"
            ctx = report_service.gather(db, ds)
            stamp = now.strftime("%Y%m%d_%H%M%S")
            path = storage.artifacts_dir("reports") / f"scheduled_{ds.id}_{stamp}.{fmt}"
            if fmt == "pdf":
                report_service.build_pdf(ctx, str(path))
            else:
                report_service.build_excel(ctx, str(path))
            rep = Report(dataset_id=ds.id, report_path=str(path), format=fmt, created_by=user.id)
            db.add(rep)
            db.commit()
            msg = f"Generated scheduled {fmt.upper()} report (#{rep.id}) for {ds.name}."
            status_val = "success"
            link = "/reports"
        else:
            if not job.model_id:
                raise ValueError("No model linked to drift check schedule")
            m = get_model_for_user(db, user, job.model_id)
            bundle = ml_service.load_bundle(m)
            current, ver = dataset_service.load_df(db, ds)
            exp = db.get(Experiment, m.experiment_id)
            res = to_jsonable(model_monitor.check_model(bundle, current, exp.importance if exp else []))
            db.add(DriftReport(model_id=m.id, dataset_id=ds.id, version_id=ver.id, result=res, alert=1 if res["alert"] else 0))
            db.commit()
            msg = ("Drift alert detected!" if res["alert"] else "No significant drift detected.") + f" (model #{m.id})"
            status_val = "alert" if res["alert"] else "success"
            link = "/monitor"
    except Exception as exc:
        msg = f"Job failed: {exc}"
        status_val = "failed"
        link = "/schedules"

    job.last_run_at = now
    job.last_status = status_val
    job.last_message = msg
    job.next_run_at = now + timedelta(days=1 if job.cadence == "daily" else 7)
    db.commit()
    notification_service.notify_user(
        db, user.id, f"Schedule: {job.name}", msg,
        "danger" if status_val in ("failed", "alert") else "success", link=link,
    )
    return {"id": job.id, "last_status": status_val, "last_message": msg, "last_run_at": now.isoformat()}


@router.get("/api/schedules")
def list_schedules(user: User = Depends(require_permission("analytics.view")), db: Session = Depends(get_db)):
    rows = db.scalars(select(ScheduledJob).where(ScheduledJob.user_id == user.id).order_by(ScheduledJob.id.desc()))
    ds_map = {d.id: d.name for d in db.scalars(select(Dataset).where(Dataset.workspace_id.in_(accessible_workspace_ids(db, user))))}
    return [{
        "id": j.id, "name": j.name, "dataset_id": j.dataset_id, "dataset_name": ds_map.get(j.dataset_id, f"#{j.dataset_id}"),
        "model_id": j.model_id, "job_type": j.job_type, "cadence": j.cadence, "is_active": j.is_active,
        "last_run_at": j.last_run_at.isoformat() if j.last_run_at else None,
        "last_status": j.last_status, "last_message": j.last_message,
        "next_run_at": j.next_run_at.isoformat(), "created_at": j.created_at.isoformat(),
    } for j in rows]


@router.post("/api/schedules", status_code=201)
def create_schedule(body: ScheduleCreate, user: User = Depends(require_permission("reports.export")), db: Session = Depends(get_db)):
    get_dataset_for_user(db, user, body.dataset_id, write=True)
    if body.job_type == "drift_check":
        if not body.model_id:
            raise HTTPException(422, "Select a model for drift check schedules")
        get_model_for_user(db, user, body.model_id)
    job = ScheduledJob(
        user_id=user.id, dataset_id=body.dataset_id, model_id=body.model_id,
        name=body.name, job_type=body.job_type, cadence=body.cadence,
        next_run_at=utcnow() + timedelta(days=1 if body.cadence == "daily" else 7),
    )
    db.add(job)
    db.commit()
    return {"id": job.id, "name": job.name, "next_run_at": job.next_run_at.isoformat()}


@router.post("/api/schedules/{job_id}/run")
def run_schedule_now(job_id: int, user: User = Depends(require_permission("reports.export")), db: Session = Depends(get_db)):
    job = db.get(ScheduledJob, job_id)
    if not job or job.user_id != user.id:
        raise HTTPException(404, "Schedule not found")
    return _run_scheduled_job(db, user, job)


@router.patch("/api/schedules/{job_id}/toggle")
def toggle_schedule(job_id: int, user: User = Depends(require_permission("reports.export")), db: Session = Depends(get_db)):
    job = db.get(ScheduledJob, job_id)
    if not job or job.user_id != user.id:
        raise HTTPException(404, "Schedule not found")
    job.is_active = not job.is_active
    db.commit()
    return {"id": job.id, "is_active": job.is_active}


@router.delete("/api/schedules/{job_id}")
def delete_schedule(job_id: int, user: User = Depends(require_permission("reports.export")), db: Session = Depends(get_db)):
    job = db.get(ScheduledJob, job_id)
    if not job or job.user_id != user.id:
        raise HTTPException(404, "Schedule not found")
    db.delete(job)
    db.commit()
    return {"ok": True}


# --- Scoped API Keys ---------------------------------------------------------

@router.get("/api/keys")
def list_api_keys(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(ApiKey).where(ApiKey.user_id == user.id).order_by(ApiKey.id.desc()))
    return [{
        "id": k.id, "name": k.name, "key_prefix": k.key_prefix, "scopes": k.scopes,
        "is_active": k.is_active, "last_used_at": k.last_used_at.isoformat() if k.last_used_at else None,
        "created_at": k.created_at.isoformat(),
    } for k in rows]


@router.post("/api/keys", status_code=201)
def create_api_key(body: ApiKeyCreate, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    raw = f"ip_{secrets.token_urlsafe(24)}"
    k = ApiKey(user_id=user.id, name=body.name, key_prefix=raw[:11], key_hash=_hash(raw), scopes=body.scopes)
    db.add(k)
    db.commit()
    audit(db, user, "api_key.created", f"api_key:{k.id}", {"name": body.name}, request=request)
    return {"id": k.id, "name": k.name, "key_prefix": k.key_prefix, "api_key": raw, "scopes": k.scopes}


@router.delete("/api/keys/{key_id}")
def revoke_api_key(key_id: int, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    k = db.get(ApiKey, key_id)
    if not k or k.user_id != user.id:
        raise HTTPException(404, "API key not found")
    k.is_active = False
    db.commit()
    audit(db, user, "api_key.revoked", f"api_key:{k.id}", request=request)
    return {"ok": True}


# --- Workspace Invitations ---------------------------------------------------

@router.get("/api/invites")
def list_invites(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ws_ids = accessible_workspace_ids(db, user) if user.role != "admin" else list(db.scalars(select(Workspace.id)))
    if not ws_ids:
        return []
    rows = db.scalars(select(WorkspaceInvite).where(WorkspaceInvite.workspace_id.in_(ws_ids)).order_by(WorkspaceInvite.id.desc()))
    ws_map = {w.id: w.name for w in db.scalars(select(Workspace).where(Workspace.id.in_(ws_ids)))}
    return [{
        "id": i.id, "workspace_id": i.workspace_id, "workspace_name": ws_map.get(i.workspace_id, f"#{i.workspace_id}"),
        "email": i.email, "role": i.role, "accepted": i.accepted,
        "expires_at": i.expires_at.isoformat(), "created_at": i.created_at.isoformat(),
    } for i in rows]


@router.post("/api/invites", status_code=201)
def create_invite(body: InviteCreate, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ws = db.get(Workspace, body.workspace_id)
    if not ws:
        raise HTTPException(404, "Workspace not found")
    if user.role != "admin" and ws.owner_id != user.id:
        raise HTTPException(403, "Only workspace owners or admins can send invitations")
    token = secrets.token_urlsafe(24)
    inv = WorkspaceInvite(
        workspace_id=ws.id, email=body.email.lower(), role=body.role,
        token_hash=_hash(token), invited_by=user.id,
        expires_at=utcnow() + timedelta(days=7),
    )
    db.add(inv)
    db.commit()
    audit(db, user, "workspace.invite_sent", f"workspace:{ws.id}", {"email": body.email.lower(), "role": body.role}, request=request)
    # Notify existing user immediately if they already have an account
    target = db.scalar(select(User).where(func.lower(User.email) == body.email.lower()))
    if target:
        notification_service.notify_user(
            db, target.id, "Workspace Invitation",
            f"You were invited to join '{ws.name}' as {body.role}. Open Settings to accept.",
            "info", link="/settings",
        )
    return {"id": inv.id, "workspace_id": ws.id, "email": inv.email, "role": inv.role, "invite_token": token, "expires_at": inv.expires_at.isoformat()}


@router.post("/api/invites/accept")
def accept_invite(body: InviteAccept, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    inv = db.scalar(select(WorkspaceInvite).where(
        WorkspaceInvite.token_hash == _hash(body.token),
        WorkspaceInvite.accepted.is_(False),
    ))
    if not inv or inv.expires_at <= utcnow():
        raise HTTPException(400, "Invitation token is invalid or expired")
    if inv.email.lower() != user.email.lower():
        raise HTTPException(403, "This invitation was issued for a different email address")
    existing = db.scalar(select(WorkspaceMember).where(
        WorkspaceMember.workspace_id == inv.workspace_id,
        WorkspaceMember.user_id == user.id,
    ))
    if existing:
        existing.role, existing.is_active = inv.role, True
    else:
        db.add(WorkspaceMember(workspace_id=inv.workspace_id, user_id=user.id, role=inv.role))
    inv.accepted = True
    db.commit()
    audit(db, user, "workspace.invite_accepted", f"workspace:{inv.workspace_id}", {"user": user.email}, request=request)
    return {"ok": True, "workspace_id": inv.workspace_id, "role": inv.role}
