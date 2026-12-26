"""Pure-stdlib RFC 6238 TOTP (Two-Factor Authentication) helper — zero external dependencies."""
import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote


def generate_totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def _normalize_secret(secret: str) -> bytes:
    pad = "=" * ((8 - len(secret) % 8) % 8)
    return base64.b32decode(secret.upper() + pad, casefold=True)


def totp_code(secret: str, for_time: int | None = None, period: int = 30, digits: int = 6) -> str:
    key = _normalize_secret(secret)
    counter = int((for_time if for_time is not None else time.time()) // period)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code = (struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF) % (10 ** digits)
    return str(code).zfill(digits)


def verify_totp(secret: str, code: str, window: int = 1, period: int = 30) -> bool:
    cleaned = "".join(ch for ch in (code or "") if ch.isdigit())
    if len(cleaned) != 6:
        return False
    now = int(time.time())
    for delta in range(-window, window + 1):
        expected = totp_code(secret, now + delta * period, period=period)
        if hmac.compare_digest(expected, cleaned):
            return True
    return False


def otpauth_uri(secret: str, email: str, issuer: str = "IntelliPulse AI") -> str:
    label = quote(f"{issuer}:{email}")
    return f"otpauth://totp/{label}?secret={secret}&issuer={quote(issuer)}&algorithm=SHA1&digits=6&period=30"
