"""Pydantic request and response schemas for authentication and RBAC."""

import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field


class LoginRequest(BaseModel):
    """Credentials payload for investigator/admin sign-in."""

    email: EmailStr
    password: str = Field(..., min_length=1, max_length=256)
    remember_me: bool = False


class RefreshRequest(BaseModel):
    """Payload containing an opaque refresh token to rotate."""

    refresh_token: str = Field(..., min_length=16, max_length=512)


class LogoutRequest(BaseModel):
    """Optional logout scope options."""

    all_sessions: bool = False


class UserProfileOut(BaseModel):
    """Sanitized authenticated user profile and effective RBAC entitlements."""

    id: uuid.UUID
    investigator_code: str
    full_name: str
    official_email: EmailStr
    department: str
    account_status: str
    roles: list[str]
    permissions: list[str]
    last_login_at: datetime | None = None


class TokenResponse(BaseModel):
    """Authentication token pair and sanitized user profile."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    refresh_expires_at: datetime
    user: UserProfileOut


class LogoutResponse(BaseModel):
    """Confirmation payload after session revocation."""

    status: str = "logged_out"
    revoked_sessions: int
