"""Password hashing (Argon2id), JWT access tokens, and opaque refresh token helpers."""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from uuid import UUID

import jwt
from jwt import InvalidTokenError
from pwdlib import PasswordHash

from app.core.config import settings

_password_hasher = PasswordHash.recommended()


class TokenValidationError(Exception):
    """Raised when a JWT access token is malformed, expired, or has invalid claims."""


@dataclass(frozen=True)
class AccessTokenPayload:
    user_id: UUID
    role: str
    company_id: UUID | None
    expires_at: datetime


def hash_password(password: str) -> str:
    """Hash a plaintext password with Argon2id."""
    return _password_hasher.hash(password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored Argon2id hash."""
    if not plain_password or not password_hash:
        return False
    try:
        return _password_hasher.verify(plain_password, password_hash)
    except Exception:
        return False


def create_access_token(
    *,
    user_id: UUID,
    role: str,
    company_id: UUID | None,
    expires_delta: timedelta | None = None,
) -> tuple[str, int]:
    """Create a signed HS256 JWT access token. Returns (token, expires_in_seconds)."""
    now = datetime.now(timezone.utc)
    delta = expires_delta or timedelta(minutes=settings.access_token_expire_minutes)
    exp = now + delta
    payload: dict[str, object] = {
        "sub": str(user_id),
        "role": role,
        "company_id": str(company_id) if company_id is not None else None,
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return token, int(delta.total_seconds())


def decode_access_token(token: str) -> AccessTokenPayload:
    """Verify signature, expiration, and claim structure of a JWT access token."""
    try:
        raw = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "role", "exp", "type"]},
        )
    except InvalidTokenError as exc:
        raise TokenValidationError("Invalid or expired access token.") from exc

    if raw.get("type") != "access":
        raise TokenValidationError("Invalid token type.")

    try:
        user_id = UUID(str(raw["sub"]))
        raw_company_id = raw.get("company_id")
        company_id = UUID(str(raw_company_id)) if raw_company_id else None
        role = str(raw["role"])
        expires_at = datetime.fromtimestamp(int(raw["exp"]), tz=timezone.utc)
    except (ValueError, TypeError, KeyError) as exc:
        raise TokenValidationError("Malformed token claims.") from exc

    return AccessTokenPayload(
        user_id=user_id,
        role=role,
        company_id=company_id,
        expires_at=expires_at,
    )


def generate_refresh_token() -> tuple[str, str, datetime]:
    """Generate an opaque refresh token, its SHA-256 hex digest, and its UTC expiry."""
    raw_token = secrets.token_urlsafe(48)
    token_hash = hash_refresh_token(raw_token)
    expires_at = datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_expire_days)
    return raw_token, token_hash, expires_at


def hash_refresh_token(raw_token: str) -> str:
    """Return the deterministic SHA-256 hex digest stored in refresh_tokens.token_hash."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
