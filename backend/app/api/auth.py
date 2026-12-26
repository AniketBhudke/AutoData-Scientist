import hashlib
import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db, utcnow
from app.core.deps import audit, get_current_user
from app.core.security import create_access_token, hash_password, validate_password_strength, verify_password
from app.core.totp import verify_totp
from app.models import PasswordResetToken, User, UserSession, Workspace
from app.schemas.user import (ForgotPassword, PasswordChange, ProfileUpdate, ResetPassword, Token,
                              UserCreate, UserLogin, UserOut)
from fastapi.security import HTTPAuthorizationCredentials
from app.core.deps import bearer
from app.core.security import decode_token

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _reset_token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _issue_login(db: Session, user: User, request: Request, totp_code: str | None = None) -> Token:
    if user.totp_enabled and user.totp_secret:
        if not totp_code:
            raise HTTPException(401, "2FA verification code required")
        if not verify_totp(user.totp_secret, totp_code):
            audit(db, user, "auth.2fa_failed", request=request)
            raise HTTPException(401, "Invalid 2FA verification code")
    token, jti, exp = create_access_token(user.id, user.role)
    db.add(UserSession(user_id=user.id, jti=jti, expires_at=exp,
                       ip=request.client.host if request.client else None))
    db.commit()
    audit(db, user, "auth.login", request=request)
    return Token(access_token=token, expires_at=exp, user=user)


@router.post("/register", response_model=UserOut, status_code=201)
def register(body: UserCreate, request: Request, db: Session = Depends(get_db)):
    first = db.scalar(select(func.count(User.id))) == 0
    if not first and not settings.REGISTRATION_OPEN:
        raise HTTPException(403, "Registration is closed")
    try:
        validate_password_strength(body.password)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    if db.scalar(select(User).where(func.lower(User.email) == body.email.lower())):
        raise HTTPException(409, "Email already registered")
    # the very first account becomes the administrator; everyone else starts as analyst
    user = User(name=body.name, email=body.email.lower(), password_hash=hash_password(body.password), role="admin" if first else "analyst")
    db.add(user)
    db.commit()
    db.add(Workspace(name=f"{user.name}'s workspace", owner_id=user.id))
    db.commit()
    audit(db, user, "user.register", f"user:{user.id}", request=request)
    return user


@router.post("/login", response_model=Token)
def login(body: UserLogin, request: Request, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(func.lower(User.email) == body.email.lower()))
    if not user or not verify_password(body.password, user.password_hash) or not user.is_active:
        audit(db, None, "auth.login_failed", body.email, request=request)
        raise HTTPException(401, "Incorrect email or password")
    return _issue_login(db, user, request, body.totp_code)


@router.post("/login/user", response_model=Token)
def login_user(body: UserLogin, request: Request, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(func.lower(User.email) == body.email.lower()))
    if not user or not verify_password(body.password, user.password_hash) or not user.is_active:
        audit(db, None, "auth.user_login_failed", body.email, request=request)
        raise HTTPException(401, "Incorrect email or password")
    if user.role == "admin":
        raise HTTPException(403, "Administrator accounts must use Admin login")
    return _issue_login(db, user, request, body.totp_code)


@router.post("/login/admin", response_model=Token)
def login_admin(body: UserLogin, request: Request, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(func.lower(User.email) == body.email.lower()))
    if not user or not verify_password(body.password, user.password_hash) or not user.is_active:
        audit(db, None, "auth.admin_login_failed", body.email, request=request)
        raise HTTPException(401, "Incorrect email or password")
    if user.role != "admin":
        raise HTTPException(403, "This account is not an administrator")
    return _issue_login(db, user, request, body.totp_code)


@router.post("/forgot-password")
def forgot_password(body: ForgotPassword, request: Request, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(func.lower(User.email) == body.email.lower()))
    token = secrets.token_urlsafe(32)
    if user:
        db.query(PasswordResetToken).filter(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used.is_(False),
        ).delete(synchronize_session=False)
        db.add(PasswordResetToken(
            user_id=user.id,
            token_hash=_reset_token_hash(token),
            expires_at=utcnow() + timedelta(minutes=30),
        ))
        db.commit()
        audit(db, user, "auth.forgot_password", request=request)
    response = {"message": "If an account exists for that email, password reset instructions are available."}
    if settings.ENV == "development" and user:
        response["reset_token"] = token
    return response


@router.post("/reset-password")
def reset_password(body: ResetPassword, request: Request, db: Session = Depends(get_db)):
    try:
        validate_password_strength(body.password)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    reset = db.scalar(select(PasswordResetToken).where(
        PasswordResetToken.token_hash == _reset_token_hash(body.token),
        PasswordResetToken.used.is_(False),
    ))
    if not reset or reset.expires_at <= utcnow():
        raise HTTPException(400, "This password reset link is invalid or expired")
    user = db.get(User, reset.user_id)
    if not user:
        raise HTTPException(400, "This password reset link is invalid or expired")
    user.password_hash = hash_password(body.password)
    reset.used = True
    db.query(UserSession).filter(UserSession.user_id == user.id).update({"revoked": True})
    db.commit()
    audit(db, user, "auth.reset_password", request=request)
    return {"message": "Password updated. You can now sign in."}


@router.post("/logout")
def logout(creds: HTTPAuthorizationCredentials = Depends(bearer), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    jti = decode_token(creds.credentials)["jti"]
    sess = db.scalar(select(UserSession).where(UserSession.jti == jti))
    if sess:
        sess.revoked = True
        db.commit()
    audit(db, user, "auth.logout")
    return {"ok": True}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@router.patch("/me", response_model=UserOut)
def update_me(body: ProfileUpdate, request: Request, user: User = Depends(get_current_user),
              db: Session = Depends(get_db)):
    user.name = body.name.strip()
    db.commit()
    audit(db, user, "auth.update_profile", f"user:{user.id}", {"name": user.name}, request=request)
    return user


@router.post("/change-password")
def change_password(body: PasswordChange, request: Request, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(400, "Current password is incorrect")
    try:
        validate_password_strength(body.new_password)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    user.password_hash = hash_password(body.new_password)
    db.commit()
    audit(db, user, "auth.change_password", f"user:{user.id}", request=request)
    return {"message": "Password updated successfully."}


@router.get("/sessions")
def my_sessions(creds: HTTPAuthorizationCredentials = Depends(bearer),
                user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    current_jti = decode_token(creds.credentials).get("jti")
    rows = db.scalars(select(UserSession).where(
        UserSession.user_id == user.id,
        UserSession.revoked.is_(False),
        UserSession.expires_at >= utcnow(),
    ).order_by(UserSession.created_at.desc()))
    return [{
        "id": s.id,
        "ip": s.ip,
        "created_at": s.created_at.isoformat(),
        "expires_at": s.expires_at.isoformat(),
        "is_current": s.jti == current_jti,
    } for s in rows]


@router.post("/sessions/{session_id}/revoke")
def revoke_my_session(session_id: int, request: Request, user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)):
    sess = db.get(UserSession, session_id)
    if not sess or sess.user_id != user.id:
        raise HTTPException(404, "Session not found")
    sess.revoked = True
    db.commit()
    audit(db, user, "auth.revoke_own_session", f"session:{sess.id}", request=request)
    return {"ok": True}
