"""Database-backed platform configuration with safe defaults and secret masking."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import utcnow
from app.models import PlatformSetting, User

# Single source of truth for configurable platform settings and safe defaults.
DEFAULT_PLATFORM_SETTINGS: dict[str, dict] = {
    "max_upload_mb": {
        "value": settings.MAX_UPLOAD_MB,
        "description": "Maximum allowed upload file size in MB.",
        "is_sensitive": False,
        "category": "uploads",
        "type": "number",
        "min": 1,
        "max": 500,
    },
    "allowed_extensions": {
        "value": sorted(settings.allowed_extensions),
        "description": "Allowed dataset upload file extensions.",
        "is_sensitive": False,
        "category": "uploads",
        "type": "list",
    },
    "password_min_length": {
        "value": 8,
        "description": "Minimum password length for new and reset passwords.",
        "is_sensitive": False,
        "category": "security",
        "type": "number",
        "min": 8,
        "max": 64,
    },
    "password_require_special": {
        "value": False,
        "description": "Require at least one special character in passwords.",
        "is_sensitive": False,
        "category": "security",
        "type": "boolean",
    },
    "session_expire_minutes": {
        "value": settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        "description": "Access token / session lifetime in minutes.",
        "is_sensitive": False,
        "category": "security",
        "type": "number",
        "min": 15,
        "max": 1440,
    },
    "registration_open": {
        "value": settings.REGISTRATION_OPEN,
        "description": "Allow new public user registrations.",
        "is_sensitive": False,
        "category": "application",
        "type": "boolean",
    },
    "rate_limit_per_minute": {
        "value": settings.RATE_LIMIT_PER_MINUTE,
        "description": "General API rate limit per client IP per minute.",
        "is_sensitive": False,
        "category": "rate_limits",
        "type": "number",
        "min": 20,
        "max": 10000,
    },
    "auth_rate_limit_per_minute": {
        "value": settings.AUTH_RATE_LIMIT_PER_MINUTE,
        "description": "Authentication endpoint rate limit per client IP per minute.",
        "is_sensitive": False,
        "category": "rate_limits",
        "type": "number",
        "min": 5,
        "max": 1000,
    },
    "chat_rate_limit_per_minute": {
        "value": settings.CHAT_RATE_LIMIT_PER_MINUTE,
        "description": "AI Assistant rate limit per client IP per minute.",
        "is_sensitive": False,
        "category": "rate_limits",
        "type": "number",
        "min": 5,
        "max": 1000,
    },
    "llm_provider": {
        "value": settings.LLM_PROVIDER,
        "description": "Configured AI provider (read-only from environment unless overridden safely).",
        "is_sensitive": False,
        "category": "ai",
        "type": "string",
    },
    "llm_model": {
        "value": settings.LLM_MODEL if settings.LLM_PROVIDER != "offline" else "rule-based-offline",
        "description": "Configured LLM model name.",
        "is_sensitive": False,
        "category": "ai",
        "type": "string",
    },
    "llm_api_key_configured": {
        "value": bool(settings.LLM_API_KEY),
        "description": "Whether an external LLM API key is configured in the server environment.",
        "is_sensitive": True,
        "category": "ai",
        "type": "boolean",
    },
    "maintenance_mode": {
        "value": False,
        "description": "When enabled, non-admin API requests return HTTP 503.",
        "is_sensitive": False,
        "category": "application",
        "type": "boolean",
    },
    "maintenance_message": {
        "value": "IntelliPulse AI is undergoing scheduled maintenance. Please check back shortly.",
        "description": "Message displayed to users while maintenance mode is active.",
        "is_sensitive": False,
        "category": "application",
        "type": "string",
    },
}


def get_setting(db: Session, key: str, default=None):
    row = db.scalar(select(PlatformSetting).where(PlatformSetting.key == key))
    if row is not None and row.value is not None:
        return row.value
    if key in DEFAULT_PLATFORM_SETTINGS:
        return DEFAULT_PLATFORM_SETTINGS[key]["value"]
    return default


def get_all_settings(db: Session, mask_sensitive: bool = True) -> dict:
    stored = {r.key: r for r in db.scalars(select(PlatformSetting))}
    out = {}
    for key, meta in DEFAULT_PLATFORM_SETTINGS.items():
        row = stored.get(key)
        raw_val = row.value if row is not None else meta["value"]
        is_sensitive = meta["is_sensitive"]
        out[key] = {
            "key": key,
            "value": "••••••••" if (mask_sensitive and is_sensitive and isinstance(raw_val, str) and raw_val) else raw_val,
            "description": meta["description"],
            "category": meta["category"],
            "type": meta["type"],
            "is_sensitive": is_sensitive,
            "updated_at": row.updated_at.isoformat() if row and row.updated_at else None,
            "min": meta.get("min"),
            "max": meta.get("max"),
        }
    return out


def update_settings(db: Session, updates: dict, admin: User) -> dict:
    allowed_keys = set(DEFAULT_PLATFORM_SETTINGS.keys()) - {"llm_api_key_configured"}
    changed = {}
    for key, value in updates.items():
        if key not in allowed_keys:
            continue
        meta = DEFAULT_PLATFORM_SETTINGS[key]
        # Basic server-side validation
        if meta["type"] == "number":
            try:
                num = int(value)
            except (TypeError, ValueError):
                raise ValueError(f"{key} must be an integer")
            if meta.get("min") is not None and num < meta["min"]:
                raise ValueError(f"{key} must be >= {meta['min']}")
            if meta.get("max") is not None and num > meta["max"]:
                raise ValueError(f"{key} must be <= {meta['max']}")
            value = num
        elif meta["type"] == "boolean":
            value = bool(value)
        elif meta["type"] == "list":
            if isinstance(value, str):
                value = [x.strip().lower() for x in value.split(",") if x.strip()]
            elif isinstance(value, list):
                value = [str(x).strip().lower() for x in value if str(x).strip()]
            else:
                raise ValueError(f"{key} must be a list of extensions")
            value = [x if x.startswith(".") else f".{x}" for x in value]
        elif meta["type"] == "string":
            value = str(value).strip()
        row = db.scalar(select(PlatformSetting).where(PlatformSetting.key == key))
        if row is None:
            row = PlatformSetting(
                key=key, value=value, description=meta["description"],
                is_sensitive=meta["is_sensitive"], updated_by=admin.id, updated_at=utcnow(),
            )
            db.add(row)
        else:
            row.value = value
            row.updated_by = admin.id
            row.updated_at = utcnow()
        changed[key] = value
    db.commit()
    return changed
