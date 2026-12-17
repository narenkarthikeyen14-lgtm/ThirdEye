"""Authentication and current-user endpoints under /api/v1/auth."""

from fastapi import APIRouter, Body, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthContext, get_current_auth_context
from app.core.database import get_db
from app.schemas.auth import (
    LoginRequest,
    LogoutRequest,
    LogoutResponse,
    RefreshRequest,
    TokenResponse,
    UserProfileOut,
)
from app.services.auth_service import (
    AuthenticationError,
    AuthorizationError,
    authenticate_user_and_create_session,
    build_user_profile,
    logout_session,
    rotate_refresh_session,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _user_agent(request: Request) -> str | None:
    return request.headers.get("user-agent")


@router.post("/login", response_model=TokenResponse, status_code=status.HTTP_200_OK)
def login(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Authenticate an authorized investigator/admin and issue access + refresh tokens."""
    try:
        return authenticate_user_and_create_session(
            db,
            email=payload.email,
            password=payload.password,
            remember_me=payload.remember_me,
            ip_address=_client_ip(request),
            user_agent=_user_agent(request),
        )
    except AuthenticationError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except AuthorizationError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc


@router.post("/refresh", response_model=TokenResponse, status_code=status.HTTP_200_OK)
def refresh_tokens(
    payload: RefreshRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Rotate an active refresh token atomically and detect token reuse."""
    try:
        return rotate_refresh_session(
            db,
            raw_refresh_token=payload.refresh_token,
            ip_address=_client_ip(request),
            user_agent=_user_agent(request),
        )
    except AuthenticationError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except AuthorizationError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc


@router.post("/logout", response_model=LogoutResponse, status_code=status.HTTP_200_OK)
def logout(
    request: Request,
    payload: LogoutRequest | None = Body(default=None),
    auth_ctx: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
) -> LogoutResponse:
    """Revoke the active server session (or all sessions for the current user)."""
    revoked_count = logout_session(
        db,
        user=auth_ctx.user,
        session_id=auth_ctx.session.id,
        all_sessions=bool(payload.all_sessions) if payload else False,
        ip_address=_client_ip(request),
    )
    return LogoutResponse(status="logged_out", revoked_sessions=revoked_count)


@router.get("/me", response_model=UserProfileOut, status_code=status.HTTP_200_OK)
def read_current_user(
    auth_ctx: AuthContext = Depends(get_current_auth_context),
) -> UserProfileOut:
    """Return the authenticated investigator profile, roles, and permissions."""
    return build_user_profile(auth_ctx.user)
