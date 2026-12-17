"""Authentication, refresh-token rotation, session management, and audit service."""

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, selectinload

from app.core.config import (
    get_refresh_token_expire_hours,
    get_refresh_token_remember_me_days,
)
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    password_needs_rehash,
    verify_dummy_password,
    verify_password,
)
from app.models.rbac import Role
from app.models.user import User, UserSession
from app.schemas.auth import TokenResponse, UserProfileOut
from app.services.audit_service import record_audit_event, sanitize_ip_address

ALLOWED_ACCOUNT_STATUSES = frozenset({"Active", "Restricted Reviewer"})
MAX_USER_AGENT_LENGTH = 255


class AuthenticationError(Exception):
    """Raised when credentials or tokens are invalid, expired, or revoked (HTTP 401)."""


class AuthorizationError(Exception):
    """Raised when an authenticated account is disabled or unauthorized (HTTP 403)."""


def normalize_user_agent(user_agent: str | None) -> str | None:
    """Truncate User-Agent safely to fit user_sessions.user_agent VARCHAR(255)."""
    if not user_agent:
        return None
    cleaned = user_agent.strip()
    return cleaned[:MAX_USER_AGENT_LENGTH] or None


def extract_roles_and_permissions(user: User) -> tuple[list[str], list[str]]:
    """Return sorted unique role names and permission codes loaded from ORM relationships."""
    role_names = sorted({role.name for role in user.roles})
    permission_codes = sorted(
        {perm.code for role in user.roles for perm in role.permissions}
    )
    return role_names, permission_codes


def build_user_profile(user: User) -> UserProfileOut:
    """Construct a sanitized UserProfileOut schema excluding password hashes."""
    roles, permissions = extract_roles_and_permissions(user)
    return UserProfileOut(
        id=user.id,
        investigator_code=user.investigator_code,
        full_name=user.full_name,
        official_email=user.official_email,
        department=user.department,
        account_status=user.account_status,
        roles=roles,
        permissions=permissions,
        last_login_at=user.last_login_at,
    )


def _compute_refresh_expiry(now: datetime, remember_me: bool) -> datetime:
    if remember_me:
        return now + timedelta(days=get_refresh_token_remember_me_days())
    return now + timedelta(hours=get_refresh_token_expire_hours())


def _issue_session_and_tokens(
    db: Session,
    *,
    user: User,
    remember_me: bool,
    now: datetime,
    ip_address: str | None,
    user_agent: str | None,
) -> TokenResponse:
    """Create a new UserSession with hashed refresh token and return signed token envelope."""
    raw_refresh_token = generate_refresh_token()
    refresh_token_hash = hash_refresh_token(raw_refresh_token)
    refresh_expires_at = _compute_refresh_expiry(now, remember_me)

    session_record = UserSession(
        id=uuid.uuid4(),
        user_id=user.id,
        refresh_token_hash=refresh_token_hash,
        remember_me=remember_me,
        ip_address=sanitize_ip_address(ip_address),
        user_agent=normalize_user_agent(user_agent),
        expires_at=refresh_expires_at,
        created_at=now,
    )
    db.add(session_record)
    db.flush()

    access_token, expires_in = create_access_token(
        user_id=user.id,
        session_id=session_record.id,
        now=now,
    )
    return TokenResponse(
        access_token=access_token,
        refresh_token=raw_refresh_token,
        token_type="bearer",
        expires_in=expires_in,
        refresh_expires_at=refresh_expires_at,
        user=build_user_profile(user),
    )


def load_user_with_rbac(db: Session, user_id: uuid.UUID) -> User | None:
    """Load a User with roles and permissions via ORM relationships."""
    stmt = (
        select(User)
        .options(selectinload(User.roles).selectinload(Role.permissions))
        .where(User.id == user_id)
    )
    return db.execute(stmt).scalar_one_or_none()


def authenticate_user_and_create_session(
    db: Session,
    *,
    email: str,
    password: str,
    remember_me: bool,
    ip_address: str | None,
    user_agent: str | None,
) -> TokenResponse:
    """Authenticate an investigator/admin account and issue initial session tokens."""
    normalized_email = email.strip().lower()
    stmt = (
        select(User)
        .options(selectinload(User.roles).selectinload(Role.permissions))
        .where(func.lower(User.official_email) == normalized_email)
    )
    user = db.execute(stmt).scalar_one_or_none()

    if user is None:
        verify_dummy_password(password)
        record_audit_event(
            db,
            action="AUTH_LOGIN_FAILED",
            entity_type="auth",
            actor_id=None,
            entity_code="LOGIN",
            details={"reason": "invalid_credentials"},
            ip_address=ip_address,
        )
        db.commit()
        raise AuthenticationError("Invalid email or password.")

    if not verify_password(password, user.password_hash):
        record_audit_event(
            db,
            action="AUTH_LOGIN_FAILED",
            entity_type="user",
            actor_id=user.id,
            entity_code=user.investigator_code,
            details={"reason": "invalid_credentials", "user_id": str(user.id)},
            ip_address=ip_address,
        )
        db.commit()
        raise AuthenticationError("Invalid email or password.")

    if user.account_status not in ALLOWED_ACCOUNT_STATUSES:
        record_audit_event(
            db,
            action="AUTH_LOGIN_BLOCKED",
            entity_type="user",
            actor_id=user.id,
            entity_code=user.investigator_code,
            details={
                "reason": "account_status_restricted",
                "account_status": user.account_status,
                "user_id": str(user.id),
            },
            ip_address=ip_address,
        )
        db.commit()
        raise AuthorizationError("Account is not authorized for access.")

    now = datetime.now(timezone.utc)
    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)

    user.last_login_at = now
    token_response = _issue_session_and_tokens(
        db,
        user=user,
        remember_me=remember_me,
        now=now,
        ip_address=ip_address,
        user_agent=user_agent,
    )
    record_audit_event(
        db,
        action="AUTH_LOGIN_SUCCESS",
        entity_type="user",
        actor_id=user.id,
        entity_code=user.investigator_code,
        details={"remember_me": remember_me, "user_id": str(user.id)},
        ip_address=ip_address,
    )
    db.commit()
    return token_response


def rotate_refresh_session(
    db: Session,
    *,
    raw_refresh_token: str,
    ip_address: str | None,
    user_agent: str | None,
) -> TokenResponse:
    """Atomically rotate a refresh token using SELECT FOR UPDATE and reuse detection."""
    token_hash = hash_refresh_token(raw_refresh_token)
    now = datetime.now(timezone.utc)

    session_stmt = (
        select(UserSession)
        .where(UserSession.refresh_token_hash == token_hash)
        .with_for_update()
    )
    session_record = db.execute(session_stmt).scalar_one_or_none()

    if session_record is None:
        record_audit_event(
            db,
            action="AUTH_REFRESH_FAILED",
            entity_type="auth_session",
            actor_id=None,
            entity_code="REFRESH",
            details={"reason": "token_not_found"},
            ip_address=ip_address,
        )
        db.commit()
        raise AuthenticationError("Invalid or expired session.")

    if session_record.revoked_at is not None:
        # Confirmed reuse of a previously rotated or logged-out refresh token:
        # revoke all remaining active sessions for this user immediately.
        revoked_result = db.execute(
            update(UserSession)
            .where(
                UserSession.user_id == session_record.user_id,
                UserSession.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        record_audit_event(
            db,
            action="AUTH_REFRESH_REUSE_DETECTED",
            entity_type="auth_session",
            actor_id=session_record.user_id,
            entity_code="SESSION_REUSE",
            details={
                "reused_session_id": str(session_record.id),
                "revoked_active_sessions": int(revoked_result.rowcount or 0),
                "user_id": str(session_record.user_id),
            },
            ip_address=ip_address,
        )
        db.commit()
        raise AuthenticationError("Session is invalid or has been revoked.")

    user = load_user_with_rbac(db, session_record.user_id)
    if user is None:
        session_record.revoked_at = now
        db.commit()
        raise AuthenticationError("Invalid or expired session.")

    if session_record.expires_at <= now:
        session_record.revoked_at = now
        record_audit_event(
            db,
            action="AUTH_REFRESH_EXPIRED",
            entity_type="auth_session",
            actor_id=user.id,
            entity_code=user.investigator_code,
            details={"session_id": str(session_record.id), "user_id": str(user.id)},
            ip_address=ip_address,
        )
        db.commit()
        raise AuthenticationError("Session has expired.")

    if user.account_status not in ALLOWED_ACCOUNT_STATUSES:
        session_record.revoked_at = now
        db.execute(
            update(UserSession)
            .where(
                UserSession.user_id == user.id,
                UserSession.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        record_audit_event(
            db,
            action="AUTH_REFRESH_BLOCKED",
            entity_type="user",
            actor_id=user.id,
            entity_code=user.investigator_code,
            details={
                "reason": "account_status_restricted",
                "account_status": user.account_status,
                "user_id": str(user.id),
            },
            ip_address=ip_address,
        )
        db.commit()
        raise AuthorizationError("Account is not authorized for access.")

    # Rotate inside the same transaction: revoke consumed session and issue replacement.
    session_record.revoked_at = now
    token_response = _issue_session_and_tokens(
        db,
        user=user,
        remember_me=session_record.remember_me,
        now=now,
        ip_address=ip_address,
        user_agent=user_agent,
    )
    record_audit_event(
        db,
        action="AUTH_TOKEN_REFRESHED",
        entity_type="auth_session",
        actor_id=user.id,
        entity_code=user.investigator_code,
        details={
            "previous_session_id": str(session_record.id),
            "user_id": str(user.id),
        },
        ip_address=ip_address,
    )
    db.commit()
    return token_response


def logout_session(
    db: Session,
    *,
    user: User,
    session_id: uuid.UUID,
    all_sessions: bool,
    ip_address: str | None,
) -> int:
    """Revoke the active session (or all active user sessions) and log AUTH_LOGOUT."""
    now = datetime.now(timezone.utc)
    revoked_count = 0

    if all_sessions:
        result = db.execute(
            update(UserSession)
            .where(
                UserSession.user_id == user.id,
                UserSession.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        revoked_count = int(result.rowcount or 0)
    else:
        locked_session = db.execute(
            select(UserSession)
            .where(
                UserSession.id == session_id,
                UserSession.user_id == user.id,
            )
            .with_for_update()
        ).scalar_one_or_none()
        if locked_session is not None and locked_session.revoked_at is None:
            locked_session.revoked_at = now
            revoked_count = 1

    record_audit_event(
        db,
        action="AUTH_LOGOUT",
        entity_type="auth_session",
        actor_id=user.id,
        entity_code=user.investigator_code,
        details={
            "session_id": str(session_id),
            "all_sessions": all_sessions,
            "revoked_sessions": revoked_count,
            "user_id": str(user.id),
        },
        ip_address=ip_address,
    )
    db.commit()
    return revoked_count
