"""Investigation Report, Immutable Version, Review, and Export endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthContext, require_permissions
from app.core.database import get_db
from app.core.storage import StorageBackend
from app.schemas.insights_reports import (
    ReportCreateRequest,
    ReportDeleteResponse,
    ReportDetailOut,
    ReportExportFormat,
    ReportExportOut,
    ReportListResponse,
    ReportOut,
    ReportReviewCreateRequest,
    ReportReviewListResponse,
    ReportReviewOut,
    ReportStatus,
    ReportUpdateRequest,
    ReportVersionCreateRequest,
    ReportVersionListResponse,
    ReportVersionOut,
)
from app.services.evidence_service import get_default_storage_backend
from app.services.report_service import (
    ReportAccessDeniedError,
    ReportArtifactMissingError,
    ReportConflictError,
    ReportIntegrityError,
    ReportNotFoundError,
    ReportPersistenceError,
    ReportRenderError,
    ReportValidationError,
    create_report,
    create_report_version,
    export_report_version,
    export_report_version_pdf,
    get_report_details,
    get_report_version,
    list_report_reviews,
    list_report_versions,
    list_reports,
    review_report,
    soft_delete_report,
    submit_report,
    update_report_draft,
)

router = APIRouter(prefix="/investigation-reports", tags=["Investigation Reports"])


def get_report_storage_backend() -> StorageBackend:
    return get_default_storage_backend()


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _raise_http_for_report_error(exc: Exception) -> None:
    if isinstance(exc, (ReportNotFoundError, ReportArtifactMissingError)):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    if isinstance(exc, ReportAccessDeniedError):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    if isinstance(exc, ReportValidationError):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if isinstance(exc, ReportConflictError):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    if isinstance(exc, (ReportIntegrityError, ReportRenderError)):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc
    if isinstance(exc, ReportPersistenceError):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An internal server error occurred.",
        ) from exc
    raise exc


def _build_export_response(
    *,
    db: Session,
    report_id: uuid.UUID | None,
    version_id: uuid.UUID,
    export_format: ReportExportFormat,
    auth_ctx: AuthContext,
    storage: StorageBackend,
    ip_address: str | None,
) -> ReportExportOut | Response:
    if export_format == "pdf":
        result = export_report_version_pdf(
            db,
            report_id=report_id,
            version_id=version_id,
            storage=storage,
            auth_ctx=auth_ctx,
            ip_address=ip_address,
        )
        return Response(
            content=result.pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="{result.filename}"',
                "X-Content-Type-Options": "nosniff",
            },
        )
    return export_report_version(
        db,
        report_id=report_id,
        version_id=version_id,
        export_format=export_format,
        auth_ctx=auth_ctx,
        ip_address=ip_address,
    )


@router.post("", response_model=ReportOut, status_code=status.HTTP_201_CREATED)
def create_report_endpoint(
    request: Request,
    payload: ReportCreateRequest,
    auth_ctx: AuthContext = Depends(require_permissions("reports:generate")),
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_report_storage_backend),
) -> ReportOut:
    try:
        return create_report(
            db,
            payload=payload,
            storage=storage,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
        )
    except Exception as exc:
        _raise_http_for_report_error(exc)
        raise


@router.get("", response_model=ReportListResponse, status_code=status.HTTP_200_OK)
def list_reports_endpoint(
    case_id: uuid.UUID | None = Query(default=None),
    status_filter: ReportStatus | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    auth_ctx: AuthContext = Depends(require_permissions("reports:view")),
    db: Session = Depends(get_db),
) -> ReportListResponse:
    try:
        return list_reports(
            db,
            case_id=case_id,
            status_filter=status_filter,
            page=page,
            page_size=page_size,
            auth_ctx=auth_ctx,
        )
    except Exception as exc:
        _raise_http_for_report_error(exc)
        raise


@router.get(
    "/versions/{version_id}/export",
    response_model=None,
    status_code=status.HTTP_200_OK,
)
def export_report_version_by_id_endpoint(
    request: Request,
    version_id: uuid.UUID,
    export_format: ReportExportFormat = Query(default="json", alias="format"),
    auth_ctx: AuthContext = Depends(require_permissions("reports:generate")),
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_report_storage_backend),
) -> ReportExportOut | Response:
    try:
        return _build_export_response(
            db=db,
            report_id=None,
            version_id=version_id,
            export_format=export_format,
            auth_ctx=auth_ctx,
            storage=storage,
            ip_address=_client_ip(request),
        )
    except Exception as exc:
        _raise_http_for_report_error(exc)
        raise


@router.get("/{report_id}", response_model=ReportDetailOut, status_code=status.HTTP_200_OK)
def get_report_endpoint(
    report_id: uuid.UUID,
    auth_ctx: AuthContext = Depends(require_permissions("reports:view")),
    db: Session = Depends(get_db),
) -> ReportDetailOut:
    try:
        return get_report_details(db, report_id=report_id, auth_ctx=auth_ctx)
    except Exception as exc:
        _raise_http_for_report_error(exc)
        raise


@router.patch("/{report_id}", response_model=ReportOut, status_code=status.HTTP_200_OK)
def update_report_endpoint(
    request: Request,
    report_id: uuid.UUID,
    payload: ReportUpdateRequest,
    auth_ctx: AuthContext = Depends(require_permissions("reports:generate")),
    db: Session = Depends(get_db),
) -> ReportOut:
    try:
        return update_report_draft(
            db,
            report_id=report_id,
            payload=payload,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
        )
    except Exception as exc:
        _raise_http_for_report_error(exc)
        raise


@router.delete("/{report_id}", response_model=ReportDeleteResponse, status_code=status.HTTP_200_OK)
def delete_report_endpoint(
    request: Request,
    report_id: uuid.UUID,
    auth_ctx: AuthContext = Depends(require_permissions("reports:generate")),
    db: Session = Depends(get_db),
) -> ReportDeleteResponse:
    try:
        return soft_delete_report(
            db,
            report_id=report_id,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
        )
    except Exception as exc:
        _raise_http_for_report_error(exc)
        raise


@router.post(
    "/{report_id}/versions",
    response_model=ReportVersionOut,
    status_code=status.HTTP_201_CREATED,
)
def create_report_version_endpoint(
    request: Request,
    report_id: uuid.UUID,
    payload: ReportVersionCreateRequest,
    auth_ctx: AuthContext = Depends(require_permissions("reports:generate")),
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_report_storage_backend),
) -> ReportVersionOut:
    try:
        return create_report_version(
            db,
            report_id=report_id,
            payload=payload,
            storage=storage,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
        )
    except Exception as exc:
        _raise_http_for_report_error(exc)
        raise


@router.get(
    "/{report_id}/versions",
    response_model=ReportVersionListResponse,
    status_code=status.HTTP_200_OK,
)
def list_report_versions_endpoint(
    report_id: uuid.UUID,
    auth_ctx: AuthContext = Depends(require_permissions("reports:view")),
    db: Session = Depends(get_db),
) -> ReportVersionListResponse:
    try:
        return list_report_versions(db, report_id=report_id, auth_ctx=auth_ctx)
    except Exception as exc:
        _raise_http_for_report_error(exc)
        raise


@router.get(
    "/{report_id}/versions/{version_id}",
    response_model=ReportVersionOut,
    status_code=status.HTTP_200_OK,
)
def get_report_version_endpoint(
    report_id: uuid.UUID,
    version_id: uuid.UUID,
    auth_ctx: AuthContext = Depends(require_permissions("reports:view")),
    db: Session = Depends(get_db),
) -> ReportVersionOut:
    try:
        return get_report_version(db, report_id=report_id, version_id=version_id, auth_ctx=auth_ctx)
    except Exception as exc:
        _raise_http_for_report_error(exc)
        raise


@router.post("/{report_id}/submit", response_model=ReportOut, status_code=status.HTTP_200_OK)
def submit_report_endpoint(
    request: Request,
    report_id: uuid.UUID,
    auth_ctx: AuthContext = Depends(require_permissions("reports:generate")),
    db: Session = Depends(get_db),
) -> ReportOut:
    try:
        return submit_report(
            db,
            report_id=report_id,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
        )
    except Exception as exc:
        _raise_http_for_report_error(exc)
        raise


@router.post(
    "/{report_id}/reviews",
    response_model=ReportReviewOut,
    status_code=status.HTTP_201_CREATED,
)
def review_report_endpoint(
    request: Request,
    report_id: uuid.UUID,
    payload: ReportReviewCreateRequest,
    auth_ctx: AuthContext = Depends(require_permissions("reports:review")),
    db: Session = Depends(get_db),
) -> ReportReviewOut:
    try:
        return review_report(
            db,
            report_id=report_id,
            payload=payload,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
        )
    except Exception as exc:
        _raise_http_for_report_error(exc)
        raise


@router.get(
    "/{report_id}/reviews",
    response_model=ReportReviewListResponse,
    status_code=status.HTTP_200_OK,
)
def list_report_reviews_endpoint(
    report_id: uuid.UUID,
    auth_ctx: AuthContext = Depends(require_permissions("reports:view")),
    db: Session = Depends(get_db),
) -> ReportReviewListResponse:
    try:
        return list_report_reviews(db, report_id=report_id, auth_ctx=auth_ctx)
    except Exception as exc:
        _raise_http_for_report_error(exc)
        raise


@router.get(
    "/{report_id}/versions/{version_id}/export",
    response_model=None,
    status_code=status.HTTP_200_OK,
)
def export_report_version_endpoint(
    request: Request,
    report_id: uuid.UUID,
    version_id: uuid.UUID,
    export_format: ReportExportFormat = Query(default="json", alias="format"),
    auth_ctx: AuthContext = Depends(require_permissions("reports:generate")),
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_report_storage_backend),
) -> ReportExportOut | Response:
    try:
        return _build_export_response(
            db=db,
            report_id=report_id,
            version_id=version_id,
            export_format=export_format,
            auth_ctx=auth_ctx,
            storage=storage,
            ip_address=_client_ip(request),
        )
    except Exception as exc:
        _raise_http_for_report_error(exc)
        raise
