from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class UserLogin(BaseModel):
    email: EmailStr
    password: str
    totp_code: str | None = None


class ForgotPassword(BaseModel):
    email: EmailStr


class ResetPassword(BaseModel):
    token: str = Field(min_length=32, max_length=128)
    password: str = Field(min_length=8, max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    email: EmailStr
    role: str
    is_active: bool
    totp_enabled: bool = False
    theme_preference: str = "light"
    created_at: datetime


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    user: UserOut


class UserUpdate(BaseModel):
    role: str | None = Field(default=None, pattern="^(admin|analyst|viewer)$")
    is_active: bool | None = None


class MemberAdd(BaseModel):
    email: EmailStr
    role: str = Field(default="analyst", pattern="^(owner|manager|analyst|viewer)$")


class WorkspaceCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    owner_email: EmailStr


class WorkspaceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    owner_id: int | None = None
    status: str | None = Field(default=None, pattern="^(active|suspended)$")


class ProfileUpdate(BaseModel):
    name: str = Field(min_length=2, max_length=120)


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1)
    new_password: str = Field(min_length=8, max_length=128)


class DeploymentRequestCreate(BaseModel):
    notes: str | None = Field(default=None, max_length=1000)


class DeploymentDecision(BaseModel):
    comment: str | None = Field(default=None, max_length=1000)


class PlatformSettingsUpdate(BaseModel):
    settings: dict
