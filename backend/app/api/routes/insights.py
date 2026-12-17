"""Case Insights Snapshot endpoints under /api/v1/cases/{case_id}/insights."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthContext, require_permissions
from app.core.database import get_db
from app.schemas.insights_reports import (
    InsightCategory,
    InsightCreateRequest,
    InsightListResponse,
    InsightOrigin,
    InsightOut,
)
from app.services.insights_service import (
    InsightAccessDeniedError,
    InsightNotFoundError,
    InsightPersistenceError,
    create_investigator_insight,
    generate_system_insight_snapshot,
    get_case_insight,
    list_case_insights,
)

router = APIRouter(prefix="/cases", tags=["Case Insights"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _raise_http_for_insight_error(exc: Exception) -> None:
    if isinstance(exc, InsightNotFoundError):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    if isinstance(exc, InsightAccessDeniedError):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    if isinstance(exc, InsightPersistenceError):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An internal server error occurred.",
        ) from exc
    raise exc


@router.post(
    "/{case_id}/insights",
    response_model=InsightOut,
    status_code=status.HTTP_201_CREATED,
)
def create_investigator_insight_endpoint(
    request: Request,
    case_id: uuid.UUID,
    payload: InsightCreateRequest,
    auth_ctx: AuthContext = Depends(require_permissions("insights:create")),
    db: Session = Depends(get_db),
) -> InsightOut:
    """Create an investigator-authored append-only insight snapshot."""
    try:
        return create_investigator_insight(
            db,
            case_id=case_id,
            payload=payload,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
        )
    except Exception as exc:
        _raise_http_for_insight_error(exc)
        raise


@router.post(
    "/{case_id}/insights/generate",
    response_model=InsightOut,
    status_code=status.HTTP_201_CREATED,
)
def generate_system_insight_endpoint(
    request: Request,
    case_id: uuid.UUID,
    auth_ctx: AuthContext = Depends(require_permissions("insights:create")),
    db: Session = Depends(get_db),
) -> InsightOut:
    """Generate a deterministic system completeness insight snapshot for a case."""
    try:
        return generate_system_insight_snapshot(
            db,
            case_id=case_id,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
        )
    except Exception as exc:
        _raise_http_for_insight_error(exc)
        raise


@router.get(
    "/{case_id}/insights",
    response_model=InsightListResponse,
    status_code=status.HTTP_200_OK,
)
def list_case_insights_endpoint(
    case_id: uuid.UUID,
    insight_category: InsightCategory | None = Query(default=None),
    source_origin: InsightOrigin | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    auth_ctx: AuthContext = Depends(require_permissions("insights:view")),
    db: Session = Depends(get_db),
) -> InsightListResponse:
    """List append-only insight snapshots for an authorized case."""
    try:
        return list_case_insights(
            db,
            case_id=case_id,
            insight_category=insight_category,
            source_origin=source_origin,
            page=page,
            page_size=page_size,
            auth_ctx=auth_ctx,
        )
    except Exception as exc:
        _raise_http_for_insight_error(exc)
        raise


@router.get(
    "/{case_id}/insights/{insight_id}",
    response_model=InsightOut,
    status_code=status.HTTP_200_OK,
)
def get_case_insight_endpoint(
    case_id: uuid.UUID,
    insight_id: uuid.UUID,
    auth_ctx: AuthContext = Depends(require_permissions("insights:view")),
    db: Session = Depends(get_db),
) -> InsightOut:
    """Retrieve a single case insight snapshot."""
    try:
        return get_case_insight(
            db,
            case_id=case_id,
            insight_id=insight_id,
            auth_ctx=auth_ctx,
        )
    except Exception as exc:
        _raise_http_for_insight_error(exc)
        raise
