"""Case Investigation Timeline endpoints under /api/v1/cases/{case_id}/timeline."""

from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthContext, require_permissions
from app.api.routes.tasks import _client_ip, _raise_http_for_task_error
from app.core.database import get_db
from app.schemas.task import (
    CuratedTimelineEventOut,
    TimelineEventCreateRequest,
    TimelineListResponse,
)
from app.services.timeline_service import (
    create_curated_timeline_event,
    get_case_timeline,
)

router = APIRouter(prefix="/cases", tags=["Investigation Timeline"])


@router.get(
    "/{case_id}/timeline",
    response_model=TimelineListResponse,
    status_code=status.HTTP_200_OK,
)
def get_case_timeline_endpoint(
    case_id: uuid.UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    sort_order: Literal["asc", "desc"] = Query(default="asc"),
    auth_ctx: AuthContext = Depends(require_permissions("tasks:view")),
    db: Session = Depends(get_db),
) -> TimelineListResponse:
    """Retrieve deterministic, paginated chronological timeline for an authorized case."""
    try:
        return get_case_timeline(
            db,
            case_id=case_id,
            page=page,
            page_size=page_size,
            sort_order=sort_order,
            auth_ctx=auth_ctx,
        )
    except Exception as exc:
        _raise_http_for_task_error(exc)
        raise


@router.post(
    "/{case_id}/timeline",
    response_model=CuratedTimelineEventOut,
    status_code=status.HTTP_201_CREATED,
)
def create_curated_timeline_event_endpoint(
    request: Request,
    case_id: uuid.UUID,
    payload: TimelineEventCreateRequest,
    auth_ctx: AuthContext = Depends(require_permissions("tasks:manage")),
    db: Session = Depends(get_db),
) -> CuratedTimelineEventOut:
    """Add an investigator-curated timeline entry without mutating audit or custody ledgers."""
    try:
        return create_curated_timeline_event(
            db,
            case_id=case_id,
            payload=payload,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
        )
    except Exception as exc:
        _raise_http_for_task_error(exc)
        raise
