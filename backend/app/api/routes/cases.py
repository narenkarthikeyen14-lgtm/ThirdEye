"""Case Management and Investigator Assignment endpoints under /api/v1/cases."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.api.dependencies.auth import (
    AuthContext,
    require_any_permission,
    require_permissions,
)
from app.core.database import get_db
from app.schemas.case import (
    CaseAssignmentCreateRequest,
    CaseAssignmentListResponse,
    CaseAssignmentOut,
    CaseCategory,
    CaseCreateRequest,
    CaseDeleteResponse,
    CaseDetailOut,
    CaseListResponse,
    CaseOut,
    CasePriority,
    CaseSortBy,
    CaseStatus,
    CaseUpdateRequest,
    InvestigatorLookupOut,
    SortOrder,
)
from app.services.case_service import (
    CaseAccessDeniedError,
    CaseConflictError,
    CaseNotFoundError,
    CasePersistenceError,
    CaseValidationError,
    add_case_assignment,
    create_case,
    get_case_details,
    list_case_assignments,
    list_cases,
    list_eligible_investigators,
    revoke_case_assignment,
    soft_delete_case,
    update_case,
)

router = APIRouter(prefix="/cases", tags=["Cases"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _raise_http_for_case_error(exc: Exception) -> None:
    if isinstance(exc, CaseNotFoundError):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    if isinstance(exc, CaseAccessDeniedError):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    if isinstance(exc, CaseValidationError):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if isinstance(exc, CaseConflictError):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    if isinstance(exc, CasePersistenceError):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An internal server error occurred.",
        ) from exc
    raise exc


@router.get(
    "/investigators",
    response_model=list[InvestigatorLookupOut],
    status_code=status.HTTP_200_OK,
)
def lookup_investigators(
    search: str | None = Query(default=None, max_length=120),
    eligible_for_lead: bool = Query(default=False),
    _auth_ctx: AuthContext = Depends(
        require_any_permission("cases:create", "cases:assign", "users:view")
    ),
    db: Session = Depends(get_db),
) -> list[InvestigatorLookupOut]:
    """Return minimal eligible investigator records for case assignment selectors."""
    return list_eligible_investigators(
        db,
        search=search,
        eligible_for_lead=eligible_for_lead,
    )


@router.post(
    "",
    response_model=CaseOut,
    status_code=status.HTTP_201_CREATED,
)
def create_case_endpoint(
    payload: CaseCreateRequest,
    request: Request,
    auth_ctx: AuthContext = Depends(require_permissions("cases:create")),
    db: Session = Depends(get_db),
) -> CaseOut:
    """Register a new investigation case with sequence-generated case_code."""
    try:
        return create_case(
            db,
            payload=payload,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
        )
    except Exception as exc:
        _raise_http_for_case_error(exc)
        raise


@router.get(
    "",
    response_model=CaseListResponse,
    status_code=status.HTTP_200_OK,
)
def list_cases_endpoint(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    search: str | None = Query(default=None, max_length=120),
    category: CaseCategory | None = Query(default=None),
    priority: CasePriority | None = Query(default=None),
    status_filter: CaseStatus | None = Query(default=None, alias="status"),
    lead_investigator_id: uuid.UUID | None = Query(default=None),
    sort_by: CaseSortBy = Query(default="created_at"),
    sort_order: SortOrder = Query(default="desc"),
    auth_ctx: AuthContext = Depends(require_permissions("cases:view")),
    db: Session = Depends(get_db),
) -> CaseListResponse:
    """List active investigation cases with pagination, search, and filters."""
    return list_cases(
        db,
        auth_ctx=auth_ctx,
        page=page,
        page_size=page_size,
        search=search,
        category=category,
        priority=priority,
        status_filter=status_filter,
        lead_investigator_id=lead_investigator_id,
        sort_by=sort_by,
        sort_order=sort_order,
    )


@router.get(
    "/{case_id}",
    response_model=CaseDetailOut,
    status_code=status.HTTP_200_OK,
)
def get_case_endpoint(
    case_id: uuid.UUID,
    request: Request,
    auth_ctx: AuthContext = Depends(require_permissions("cases:view")),
    db: Session = Depends(get_db),
) -> CaseDetailOut:
    """Retrieve case details and active assignments."""
    try:
        return get_case_details(
            db,
            case_id=case_id,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
            path=request.url.path,
            method=request.method,
        )
    except Exception as exc:
        _raise_http_for_case_error(exc)
        raise


@router.patch(
    "/{case_id}",
    response_model=CaseOut,
    status_code=status.HTTP_200_OK,
)
def update_case_endpoint(
    case_id: uuid.UUID,
    payload: CaseUpdateRequest,
    request: Request,
    auth_ctx: AuthContext = Depends(require_permissions("cases:update")),
    db: Session = Depends(get_db),
) -> CaseOut:
    """Update case metadata, priority, status, or lead investigator."""
    try:
        return update_case(
            db,
            case_id=case_id,
            payload=payload,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
            path=request.url.path,
            method=request.method,
        )
    except Exception as exc:
        _raise_http_for_case_error(exc)
        raise


@router.post(
    "/{case_id}/assignments",
    response_model=CaseAssignmentOut,
    status_code=status.HTTP_201_CREATED,
)
def add_assignment_endpoint(
    case_id: uuid.UUID,
    payload: CaseAssignmentCreateRequest,
    request: Request,
    auth_ctx: AuthContext = Depends(require_permissions("cases:assign")),
    db: Session = Depends(get_db),
) -> CaseAssignmentOut:
    """Assign an eligible investigator or reviewer to an active case."""
    try:
        return add_case_assignment(
            db,
            case_id=case_id,
            payload=payload,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
            path=request.url.path,
            method=request.method,
        )
    except Exception as exc:
        _raise_http_for_case_error(exc)
        raise


@router.get(
    "/{case_id}/assignments",
    response_model=CaseAssignmentListResponse,
    status_code=status.HTTP_200_OK,
)
def list_assignments_endpoint(
    case_id: uuid.UUID,
    request: Request,
    include_revoked: bool = Query(default=False),
    auth_ctx: AuthContext = Depends(require_permissions("cases:view")),
    db: Session = Depends(get_db),
) -> CaseAssignmentListResponse:
    """List investigators/reviewers assigned to an active case."""
    try:
        return list_case_assignments(
            db,
            case_id=case_id,
            include_revoked=include_revoked,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
            path=request.url.path,
            method=request.method,
        )
    except Exception as exc:
        _raise_http_for_case_error(exc)
        raise


@router.delete(
    "/{case_id}/assignments/{assignment_id}",
    response_model=CaseAssignmentOut,
    status_code=status.HTTP_200_OK,
)
def revoke_assignment_endpoint(
    case_id: uuid.UUID,
    assignment_id: uuid.UUID,
    request: Request,
    auth_ctx: AuthContext = Depends(require_permissions("cases:assign")),
    db: Session = Depends(get_db),
) -> CaseAssignmentOut:
    """Soft-revoke a non-Lead investigator assignment."""
    try:
        return revoke_case_assignment(
            db,
            case_id=case_id,
            assignment_id=assignment_id,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
            path=request.url.path,
            method=request.method,
        )
    except Exception as exc:
        _raise_http_for_case_error(exc)
        raise


@router.delete(
    "/{case_id}",
    response_model=CaseDeleteResponse,
    status_code=status.HTTP_200_OK,
)
def soft_delete_case_endpoint(
    case_id: uuid.UUID,
    request: Request,
    auth_ctx: AuthContext = Depends(require_permissions("cases:update")),
    db: Session = Depends(get_db),
) -> CaseDeleteResponse:
    """Audited soft-delete of an investigation case (never hard-deletes)."""
    try:
        return soft_delete_case(
            db,
            case_id=case_id,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
            path=request.url.path,
            method=request.method,
        )
    except Exception as exc:
        _raise_http_for_case_error(exc)
        raise
