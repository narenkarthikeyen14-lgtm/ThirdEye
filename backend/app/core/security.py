"""Cryptographic helpers for Argon2id passwords, HS256 JWTs, and HMAC-SHA256 refresh tokens."""

import hashlib
import hmac
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from jwt import InvalidTokenError as PyJWTInvalidTokenError

from app.core.config import (
    JWT_ISSUER,
    get_access_token_expire_minutes,
    get_jwt_algorithm,
    get_jwt_secret_key,
    get_refresh_token_pepper_bytes,
)

# Argon2id configuration following OWASP memory-hard guidelines
_PASSWORD_HASHER = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
    hash_len=32,
    salt_len=16,
    type=Type.ID,
)

# Process-local dummy hash used purely to equalize timing when an email is unknown.
_DUMMY_PASSWORD_HASH = _PASSWORD_HASHER.hash("ThirdEye-Constant-Time-Dummy-Check")


class TokenValidationError(Exception):
    """Raised when an access token fails signature, expiry, or claim validation."""


@dataclass(frozen=True)
class AccessTokenClaims:
    """Validated claims extracted from an access JWT."""

    user_id: uuid.UUID
    session_id: uuid.UUID
    jti: str
    issued_at: datetime
    expires_at: datetime


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    if not plain_password:
        raise ValueError("Password cannot be empty.")
    return _PASSWORD_HASHER.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored Argon2id hash in constant time."""
    if not plain_password or not password_hash:
        return False
    try:
        return _PASSWORD_HASHER.verify(password_hash, plain_password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def verify_dummy_password(plain_password: str) -> None:
    """Run Argon2id verification against a dummy hash to mitigate user-enumeration timing."""
    try:
        _PASSWORD_HASHER.verify(_DUMMY_PASSWORD_HASH, plain_password or "")
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return


def password_needs_rehash(password_hash: str) -> bool:
    """Return True if an existing Argon2 hash should be rehashed with current parameters."""
    try:
        return _PASSWORD_HASHER.check_needs_rehash(password_hash)
    except InvalidHashError:
        return False


def generate_refresh_token() -> str:
    """Generate a high-entropy opaque refresh token (never persisted in plaintext)."""
    return secrets.token_urlsafe(48)


def hash_refresh_token(raw_token: str) -> str:
    """Compute a 64-char hex HMAC-SHA256 digest of a raw refresh token for DB lookup."""
    if not raw_token:
        raise ValueError("Refresh token cannot be empty.")
    pepper = get_refresh_token_pepper_bytes()
    return hmac.new(
        pepper,
        raw_token.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def create_access_token(
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    now: datetime | None = None,
) -> tuple[str, int]:
    """Sign a short-lived JWT access token bound to a server-tracked session ID."""
    issued_at = now or datetime.now(timezone.utc)
    expire_minutes = get_access_token_expire_minutes()
    expires_at = issued_at + timedelta(minutes=expire_minutes)

    payload = {
        "sub": str(user_id),
        "sid": str(session_id),
        "jti": str(uuid.uuid4()),
        "iss": JWT_ISSUER,
        "type": "access",
        "iat": int(issued_at.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    encoded = jwt.encode(
        payload,
        get_jwt_secret_key(),
        algorithm=get_jwt_algorithm(),
    )
    return encoded, expire_minutes * 60


def decode_access_token(token: str) -> AccessTokenClaims:
    """Decode and strictly validate an access JWT without exposing secret details."""
    if not token or not token.strip():
        raise TokenValidationError("Missing access token.")

    try:
        payload = jwt.decode(
            token,
            get_jwt_secret_key(),
            algorithms=[get_jwt_algorithm()],
            issuer=JWT_ISSUER,
            options={
                "require": ["sub", "sid", "jti", "iss", "type", "iat", "exp"],
            },
        )
    except (PyJWTInvalidTokenError, RuntimeError) as exc:
        raise TokenValidationError("Invalid or expired access token.") from exc

    if payload.get("type") != "access":
        raise TokenValidationError("Invalid token type.")

    try:
        user_id = uuid.UUID(str(payload["sub"]))
        session_id = uuid.UUID(str(payload["sid"]))
        jti = str(payload["jti"])
        issued_at = datetime.fromtimestamp(int(payload["iat"]), tz=timezone.utc)
        expires_at = datetime.fromtimestamp(int(payload["exp"]), tz=timezone.utc)
    except (ValueError, TypeError, KeyError) as exc:
        raise TokenValidationError("Malformed access token claims.") from exc

    return AccessTokenClaims(
        user_id=user_id,
        session_id=session_id,
        jti=jti,
        issued_at=issued_at,
        expires_at=expires_at,
    )
