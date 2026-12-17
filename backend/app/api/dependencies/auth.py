"""FastAPI authentication and RBAC permission dependencies."""

from dataclasses import dataclass
from datetime import datetime, timezone

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import TokenValidationError, decode_access_token
from app.models.user import User, UserSession
from app.services.audit_service import record_audit_event
from app.services.auth_service import (
    ALLOWED_ACCOUNT_STATUSES,
    extract_roles_and_permissions,
    load_user_with_rbac,
)

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class AuthContext:
    """Authenticated principal, active session, and resolved RBAC entitlements."""

    user: User
    session: UserSession
    roles: frozenset[str]
    permissions: frozenset[str]


def _unauthorized(detail: str = "Invalid or expired authentication credentials.") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_auth_context(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> AuthContext:
    """Validate Bearer JWT, active server session, and user account status."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _unauthorized("Authentication credentials were not provided.")

    try:
        claims = decode_access_token(credentials.credentials)
    except TokenValidationError as exc:
        raise _unauthorized() from exc

    now = datetime.now(timezone.utc)
    session_record = db.execute(
        select(UserSession).where(
            UserSession.id == claims.session_id,
            UserSession.user_id == claims.user_id,
        )
    ).scalar_one_or_none()

    if (
        session_record is None
        or session_record.revoked_at is not None
        or session_record.expires_at <= now
    ):
        raise _unauthorized("Session is invalid, expired, or revoked.")

    user = load_user_with_rbac(db, claims.user_id)
    if user is None:
        raise _unauthorized()

    if user.account_status not in ALLOWED_ACCOUNT_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is not authorized for access.",
        )

    roles, permissions = extract_roles_and_permissions(user)
    return AuthContext(
        user=user,
        session=session_record,
        roles=frozenset(roles),
        permissions=frozenset(permissions),
    )


def get_current_user(
    auth_ctx: AuthContext = Depends(get_current_auth_context),
) -> User:
    """Return the authenticated active User instance."""
    return auth_ctx.user


def require_permissions(*required_permissions: str):
    """Dependency factory enforcing one or more RBAC permission codes."""
    if not required_permissions:
        raise ValueError("require_permissions expects at least one permission code.")

    def _permission_guard(
        request: Request,
        auth_ctx: AuthContext = Depends(get_current_auth_context),
        db: Session = Depends(get_db),
    ) -> AuthContext:
        missing = sorted(
            perm for perm in required_permissions if perm not in auth_ctx.permissions
        )
        if missing:
            client_ip = request.client.host if request.client else None
            record_audit_event(
                db,
                action="AUTHZ_PERMISSION_DENIED",
                entity_type="authorization",
                actor_id=auth_ctx.user.id,
                entity_code=auth_ctx.user.investigator_code,
                details={
                    "missing_permissions": missing,
                    "path": request.url.path,
                    "method": request.method,
                    "user_id": str(auth_ctx.user.id),
                },
                ip_address=client_ip,
            )
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions for this operation.",
            )
        return auth_ctx

    return _permission_guard


def require_any_permission(*allowed_permissions: str):
    """Dependency factory enforcing at least one of the specified RBAC permission codes."""
    if not allowed_permissions:
        raise ValueError("require_any_permission expects at least one permission code.")

    allowed_set = frozenset(allowed_permissions)

    def _any_permission_guard(
        request: Request,
        auth_ctx: AuthContext = Depends(get_current_auth_context),
        db: Session = Depends(get_db),
    ) -> AuthContext:
        if not (auth_ctx.permissions & allowed_set):
            client_ip = request.client.host if request.client else None
            record_audit_event(
                db,
                action="AUTHZ_PERMISSION_DENIED",
                entity_type="authorization",
                actor_id=auth_ctx.user.id,
                entity_code=auth_ctx.user.investigator_code,
                details={
                    "required_any_of": sorted(allowed_set),
                    "path": request.url.path,
                    "method": request.method,
                    "user_id": str(auth_ctx.user.id),
                },
                ip_address=client_ip,
            )
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions for this operation.",
            )
        return auth_ctx

    return _any_permission_guard
