"""Environment-based configuration loader for the ThirdEye backend."""

import hashlib
import hmac
import json
import os
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[2]
ENV_FILE_PATH = BACKEND_DIR / ".env"

# Load backend/.env using explicit UTF-8 encoding for Windows compatibility
load_dotenv(dotenv_path=ENV_FILE_PATH, encoding="utf-8", override=False)

APP_TITLE = "ThirdEye API"
APP_VERSION = "1.0.0"
APP_DESCRIPTION = (
    "AI-Assisted Forensic Investigation and Evidence Intelligence Platform."
)
API_V1_PREFIX = "/api/v1"
DEFAULT_CORS_ORIGINS = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
)
PLACEHOLDER_TOKENS = ("YOUR_PASSWORD", "YOUR_MIGRATOR_PASSWORD")


def get_cors_origins() -> list[str]:
    """Return allowed CORS origins from CORS_ALLOWED_ORIGINS env var or safe local defaults."""
    raw = (os.getenv("CORS_ALLOWED_ORIGINS") or "").strip()
    if not raw:
        return list(DEFAULT_CORS_ORIGINS)

    origins: list[str] = []
    if raw.startswith("["):
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                origins = [str(item).strip().rstrip("/") for item in parsed if str(item).strip()]
        except json.JSONDecodeError:
            origins = []
    else:
        origins = [item.strip().rstrip("/") for item in raw.split(",") if item.strip()]

    return origins or list(DEFAULT_CORS_ORIGINS)


def get_database_url() -> str:
    """Return runtime DATABASE_URL from environment, raising clearly if unset."""
    database_url = (os.getenv("DATABASE_URL") or "").strip()
    if not database_url:
        raise RuntimeError(
            "DATABASE_URL is not configured. Set DATABASE_URL in backend/.env "
            "(see backend/.env.example)."
        )
    return database_url


def get_migration_database_url() -> str:
    """Return Alembic MIGRATION_DATABASE_URL from environment, raising clearly if unset."""
    migration_url = (os.getenv("MIGRATION_DATABASE_URL") or "").strip()
    if not migration_url:
        raise RuntimeError(
            "MIGRATION_DATABASE_URL is not configured. Set MIGRATION_DATABASE_URL "
            "in backend/.env (see backend/.env.example)."
        )
    return migration_url


def has_placeholder_password(database_url: str) -> bool:
    """Return True if the URL still contains a template placeholder password."""
    return any(token in database_url for token in PLACEHOLDER_TOKENS)


def mask_database_url(database_url: str) -> str:
    """Return database URL with password redacted for safe logging."""
    try:
        parsed = urlsplit(database_url)
        if not parsed.password:
            return database_url
        user = parsed.username or ""
        host = parsed.hostname or ""
        port = f":{parsed.port}" if parsed.port else ""
        netloc = f"{user}:***@{host}{port}" if user else f"***@{host}{port}"
        return urlunsplit(
            (parsed.scheme, netloc, parsed.path, parsed.query, parsed.fragment)
        )
    except Exception:
        return "<redacted-database-url>"


ALLOWED_JWT_ALGORITHMS = ("HS256", "HS384", "HS512")
MIN_JWT_SECRET_LENGTH = 32
JWT_ISSUER = "thirdeye-api"


def _get_positive_int_env(name: str, default: int) -> int:
    raw = (os.getenv(name) or "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise RuntimeError(f"{name} must be a positive integer.") from exc
    if value <= 0:
        raise RuntimeError(f"{name} must be greater than zero.")
    return value


def get_jwt_secret_key() -> str:
    """Return strong JWT_SECRET_KEY from environment without silent generation or defaults."""
    secret = (os.getenv("JWT_SECRET_KEY") or "").strip()
    if not secret:
        raise RuntimeError(
            "JWT_SECRET_KEY is not configured. Set a strong secret (>= 32 chars) in backend/.env."
        )
    if (
        secret.startswith("REPLACE_WITH_")
        or secret.startswith("YOUR_")
        or has_placeholder_password(secret)
    ):
        raise RuntimeError(
            "JWT_SECRET_KEY still contains a template placeholder value. Set a real secret in backend/.env."
        )
    if len(secret) < MIN_JWT_SECRET_LENGTH:
        raise RuntimeError(
            f"JWT_SECRET_KEY must be at least {MIN_JWT_SECRET_LENGTH} characters long."
        )
    return secret


def get_jwt_algorithm() -> str:
    """Return validated HMAC JWT signing algorithm."""
    alg = (os.getenv("JWT_ALGORITHM") or "HS256").strip().upper()
    if alg not in ALLOWED_JWT_ALGORITHMS:
        raise RuntimeError(
            f"Unsupported JWT_ALGORITHM '{alg}'. Allowed values: {', '.join(ALLOWED_JWT_ALGORITHMS)}."
        )
    return alg


def get_access_token_expire_minutes() -> int:
    """Return access-token lifetime in minutes."""
    return _get_positive_int_env("ACCESS_TOKEN_EXPIRE_MINUTES", 15)


def get_refresh_token_expire_hours() -> int:
    """Return standard refresh-session lifetime in hours."""
    return _get_positive_int_env("REFRESH_TOKEN_EXPIRE_HOURS", 12)


def get_refresh_token_remember_me_days() -> int:
    """Return extended remember-me refresh-session lifetime in days."""
    return _get_positive_int_env("REFRESH_TOKEN_REMEMBER_ME_DAYS", 14)


def get_refresh_token_pepper_bytes() -> bytes:
    """Return dedicated HMAC key for refresh-token hashing (domain-separated if derived)."""
    raw_pepper = (os.getenv("REFRESH_TOKEN_PEPPER") or "").strip()
    if raw_pepper:
        if raw_pepper.startswith("REPLACE_WITH_") or raw_pepper.startswith("YOUR_"):
            raise RuntimeError("REFRESH_TOKEN_PEPPER still contains a placeholder value.")
        if len(raw_pepper) < MIN_JWT_SECRET_LENGTH:
            raise RuntimeError(
                f"REFRESH_TOKEN_PEPPER must be at least {MIN_JWT_SECRET_LENGTH} characters long when set."
            )
        return raw_pepper.encode("utf-8")

    jwt_secret = get_jwt_secret_key().encode("utf-8")
    return hmac.new(
        jwt_secret,
        b"thirdeye:refresh-token-pepper:v1",
        hashlib.sha256,
    ).digest()


DEFAULT_EVIDENCE_VAULT_DIR = BACKEND_DIR / "storage_vault"
DEFAULT_MAX_EVIDENCE_UPLOAD_BYTES = 104_857_600  # 100 MiB


def get_evidence_vault_dir() -> Path:
    """Return resolved local evidence vault directory path."""
    raw = (os.getenv("EVIDENCE_VAULT_DIR") or "").strip()
    if raw:
        return Path(raw).expanduser().resolve()
    return DEFAULT_EVIDENCE_VAULT_DIR.resolve()


def get_max_evidence_upload_bytes() -> int:
    """Return maximum allowed evidence upload size in bytes (default 100 MiB)."""
    return _get_positive_int_env(
        "MAX_EVIDENCE_UPLOAD_BYTES",
        DEFAULT_MAX_EVIDENCE_UPLOAD_BYTES,
    )
