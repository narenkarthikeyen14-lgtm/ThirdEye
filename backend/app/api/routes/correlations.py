"""Evidence Correlation Engine and Review endpoints under /api/v1/correlations."""

from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthContext, require_permissions
from app.core.database import get_db
from app.schemas.correlation import (
    CorrelationCreateRequest,
    CorrelationDeleteResponse,
    CorrelationDetailOut,
    CorrelationListResponse,
    CorrelationOrigin,
    CorrelationOut,
    CorrelationReviewCreateRequest,
    CorrelationReviewDecision,
    CorrelationReviewListResponse,
    CorrelationReviewOut,
    CorrelationUpdateRequest,
)
from app.services.correlation_service import (
    CorrelationAccessDeniedError,
    CorrelationNotFoundError,
    CorrelationPersistenceError,
    CorrelationValidationError,
    create_correlation_review,
    create_investigator_correlation,
    get_correlation_details,
    list_correlation_reviews,
    list_correlations,
    soft_delete_correlation,
    update_correlation,
)

router = APIRouter(prefix="/correlations", tags=["Evidence Correlations"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _raise_http_for_correlation_error(exc: Exception) -> None:
    if isinstance(exc, CorrelationNotFoundError):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    if isinstance(exc, CorrelationAccessDeniedError):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    if isinstance(exc, CorrelationValidationError):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if isinstance(exc, CorrelationPersistenceError):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An internal server error occurred.",
        ) from exc
    raise exc


@router.post(
    "",
    response_model=CorrelationOut,
    status_code=status.HTTP_201_CREATED,
)
def create_correlation_endpoint(
    request: Request,
    payload: CorrelationCreateRequest,
    auth_ctx: AuthContext = Depends(require_permissions("correlation:review")),
    db: Session = Depends(get_db),
) -> CorrelationOut:
    """Create an investigator-originated evidence correlation."""
    try:
        return create_investigator_correlation(
            db,
            payload=payload,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
        )
    except Exception as exc:
        _raise_http_for_correlation_error(exc)
        raise


@router.get(
    "",
    response_model=CorrelationListResponse,
    status_code=status.HTTP_200_OK,
)
def list_correlations_endpoint(
    case_id: uuid.UUID | None = Query(default=None),
    correlation_type: str | None = Query(default=None, max_length=64),
    source_origin: CorrelationOrigin | None = Query(default=None),
    review_decision: CorrelationReviewDecision | Literal["UNREVIEWED"] | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    auth_ctx: AuthContext = Depends(require_permissions("correlation:view")),
    db: Session = Depends(get_db),
) -> CorrelationListResponse:
    """List correlations for authorized cases with type, origin, and review filters."""
    try:
        return list_correlations(
            db,
            case_id=case_id,
            correlation_type=correlation_type,
            source_origin=source_origin,
            review_decision=review_decision,
            page=page,
            page_size=page_size,
            auth_ctx=auth_ctx,
        )
    except Exception as exc:
        _raise_http_for_correlation_error(exc)
        raise


@router.get(
    "/{correlation_id}",
    response_model=CorrelationDetailOut,
    status_code=status.HTTP_200_OK,
)
def get_correlation_endpoint(
    correlation_id: uuid.UUID,
    auth_ctx: AuthContext = Depends(require_permissions("correlation:view")),
    db: Session = Depends(get_db),
) -> CorrelationDetailOut:
    """Retrieve a correlation and its append-only review history."""
    try:
        return get_correlation_details(
            db,
            correlation_id=correlation_id,
            auth_ctx=auth_ctx,
        )
    except Exception as exc:
        _raise_http_for_correlation_error(exc)
        raise


@router.patch(
    "/{correlation_id}",
    response_model=CorrelationOut,
    status_code=status.HTTP_200_OK,
)
def update_correlation_endpoint(
    request: Request,
    correlation_id: uuid.UUID,
    payload: CorrelationUpdateRequest,
    auth_ctx: AuthContext = Depends(require_permissions("correlation:review")),
    db: Session = Depends(get_db),
) -> CorrelationOut:
    """Update permitted mutable fields on an evidence correlation."""
    try:
        return update_correlation(
            db,
            correlation_id=correlation_id,
            payload=payload,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
        )
    except Exception as exc:
        _raise_http_for_correlation_error(exc)
        raise


@router.delete(
    "/{correlation_id}",
    response_model=CorrelationDeleteResponse,
    status_code=status.HTTP_200_OK,
)
def delete_correlation_endpoint(
    request: Request,
    correlation_id: uuid.UUID,
    auth_ctx: AuthContext = Depends(require_permissions("correlation:review")),
    db: Session = Depends(get_db),
) -> CorrelationDeleteResponse:
    """Soft-delete an evidence correlation."""
    try:
        return soft_delete_correlation(
            db,
            correlation_id=correlation_id,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
        )
    except Exception as exc:
        _raise_http_for_correlation_error(exc)
        raise


@router.post(
    "/{correlation_id}/reviews",
    response_model=CorrelationReviewOut,
    status_code=status.HTTP_201_CREATED,
)
def create_correlation_review_endpoint(
    request: Request,
    correlation_id: uuid.UUID,
    payload: CorrelationReviewCreateRequest,
    auth_ctx: AuthContext = Depends(require_permissions("correlation:review")),
    db: Session = Depends(get_db),
) -> CorrelationReviewOut:
    """Append an immutable human review decision to a correlation."""
    try:
        return create_correlation_review(
            db,
            correlation_id=correlation_id,
            payload=payload,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
        )
    except Exception as exc:
        _raise_http_for_correlation_error(exc)
        raise


@router.get(
    "/{correlation_id}/reviews",
    response_model=CorrelationReviewListResponse,
    status_code=status.HTTP_200_OK,
)
def list_correlation_reviews_endpoint(
    correlation_id: uuid.UUID,
    auth_ctx: AuthContext = Depends(require_permissions("correlation:view")),
    db: Session = Depends(get_db),
) -> CorrelationReviewListResponse:
    """List chronological append-only reviews for a correlation."""
    try:
        return list_correlation_reviews(
            db,
            correlation_id=correlation_id,
            auth_ctx=auth_ctx,
        )
    except Exception as exc:
        _raise_http_for_correlation_error(exc)
        raise
