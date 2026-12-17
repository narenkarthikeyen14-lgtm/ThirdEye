"""Image and CCTV Video Analysis endpoints under /api/v1/analyses."""

import uuid

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.dependencies.auth import (
    AuthContext,
    get_current_auth_context,
    require_permissions,
)
from app.core.database import get_db
from app.core.storage import StorageBackend
from app.schemas.analysis import (
    AnalysisDeleteResponse,
    AnalysisDetailOut,
    AnalysisImageCreateRequest,
    AnalysisListResponse,
    AnalysisMetadataUpdateRequest,
    AnalysisModality,
    AnalysisOut,
    AnalysisProcessingStatus,
    AnalysisReviewCreateRequest,
    AnalysisReviewListResponse,
    AnalysisReviewOut,
    AnalysisReviewStatus,
    AnalysisStatusOut,
    AnalysisVideoCreateRequest,
    DerivativeIntegrityOut,
    DerivativeListResponse,
    DerivativeOut,
    DerivativeSourceOrigin,
    DerivativeType,
)
from app.services.analysis_service import (
    AnalysisAccessDeniedError,
    AnalysisConflictError,
    AnalysisNotFoundError,
    AnalysisPayloadTooLargeError,
    AnalysisPersistenceError,
    AnalysisStorageMissingError,
    AnalysisValidationError,
    create_analysis_review,
    create_derivative,
    create_image_analysis,
    create_video_analysis,
    get_analysis_details,
    get_analysis_status,
    get_derivative_details,
    list_analyses,
    list_analysis_reviews,
    list_derivatives,
    list_pending_reviews,
    prepare_derivative_download,
    soft_delete_analysis,
    update_analysis_metadata,
    verify_derivative_integrity,
)
from app.services.evidence_service import get_default_storage_backend

router = APIRouter(prefix="/analyses", tags=["Forensic Analysis"])
derivatives_router = APIRouter(prefix="/derivatives", tags=["Forensic Analysis"])


def get_analysis_storage_backend() -> StorageBackend:
    """FastAPI dependency returning the configured vault storage backend."""
    return get_default_storage_backend()


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _raise_http_for_analysis_error(exc: Exception) -> None:
    if isinstance(exc, (AnalysisNotFoundError, AnalysisStorageMissingError)):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    if isinstance(exc, AnalysisAccessDeniedError):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    if isinstance(exc, AnalysisPayloadTooLargeError):
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=str(exc),
        ) from exc
    if isinstance(exc, AnalysisValidationError):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if isinstance(exc, AnalysisConflictError):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    if isinstance(exc, AnalysisPersistenceError):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An internal server error occurred.",
        ) from exc
    raise exc


@router.post(
    "/image",
    response_model=AnalysisOut,
    status_code=status.HTTP_201_CREATED,
)
def create_image_analysis_endpoint(
    request: Request,
    payload: AnalysisImageCreateRequest,
    auth_ctx: AuthContext = Depends(require_permissions("analysis:image")),
    db: Session = Depends(get_db),
) -> AnalysisOut:
    """Queue a new Crime Scene Image Analysis record."""
    try:
        return create_image_analysis(
            db,
            payload=payload,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
        )
    except Exception as exc:
        _raise_http_for_analysis_error(exc)


@router.post(
    "/video",
    response_model=AnalysisOut,
    status_code=status.HTTP_201_CREATED,
)
def create_video_analysis_endpoint(
    request: Request,
    payload: AnalysisVideoCreateRequest,
    auth_ctx: AuthContext = Depends(require_permissions("analysis:video")),
    db: Session = Depends(get_db),
) -> AnalysisOut:
    """Queue a new CCTV Video Intelligence Analysis record."""
    try:
        return create_video_analysis(
            db,
            payload=payload,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
        )
    except Exception as exc:
        _raise_http_for_analysis_error(exc)


@router.get(
    "",
    response_model=AnalysisListResponse,
    status_code=status.HTTP_200_OK,
)
def list_analyses_endpoint(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    case_id: uuid.UUID | None = Query(default=None),
    evidence_id: uuid.UUID | None = Query(default=None),
    modality: AnalysisModality | None = Query(default=None),
    processing_status: AnalysisProcessingStatus | None = Query(default=None),
    review_status: AnalysisReviewStatus | None = Query(default=None),
    search: str | None = Query(default=None, max_length=120),
    auth_ctx: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
) -> AnalysisListResponse:
    """List accessible image/video analysis records with pagination and filters."""
    try:
        return list_analyses(
            db,
            auth_ctx=auth_ctx,
            page=page,
            page_size=page_size,
            case_id=case_id,
            evidence_id=evidence_id,
            modality=modality,
            processing_status=processing_status,
            review_status=review_status,
            search=search,
        )
    except Exception as exc:
        _raise_http_for_analysis_error(exc)


@router.get(
    "/pending-reviews",
    response_model=AnalysisListResponse,
    status_code=status.HTTP_200_OK,
)
def list_pending_reviews_endpoint(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    modality: AnalysisModality | None = Query(default=None),
    auth_ctx: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
) -> AnalysisListResponse:
    """List accessible analyses awaiting or under human forensic review."""
    try:
        return list_pending_reviews(
            db,
            auth_ctx=auth_ctx,
            page=page,
            page_size=page_size,
            modality=modality,
        )
    except Exception as exc:
        _raise_http_for_analysis_error(exc)


@router.get(
    "/{analysis_id}",
    response_model=AnalysisDetailOut,
    status_code=status.HTTP_200_OK,
)
def get_analysis_endpoint(
    analysis_id: uuid.UUID,
    auth_ctx: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
) -> AnalysisDetailOut:
    """Retrieve a single analysis record by UUID."""
    try:
        return get_analysis_details(db, analysis_id=analysis_id, auth_ctx=auth_ctx)
    except Exception as exc:
        _raise_http_for_analysis_error(exc)


@router.get(
    "/{analysis_id}/status",
    response_model=AnalysisStatusOut,
    status_code=status.HTTP_200_OK,
)
def get_analysis_status_endpoint(
    analysis_id: uuid.UUID,
    auth_ctx: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
) -> AnalysisStatusOut:
    """Retrieve processing and review status for an analysis record."""
    try:
        return get_analysis_status(db, analysis_id=analysis_id, auth_ctx=auth_ctx)
    except Exception as exc:
        _raise_http_for_analysis_error(exc)


@router.patch(
    "/{analysis_id}",
    response_model=AnalysisDetailOut,
    status_code=status.HTTP_200_OK,
)
def update_analysis_metadata_endpoint(
    request: Request,
    analysis_id: uuid.UUID,
    payload: AnalysisMetadataUpdateRequest,
    auth_ctx: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
) -> AnalysisDetailOut:
    """Update permitted ROI, enhancement, dimension, and model_version metadata."""
    try:
        return update_analysis_metadata(
            db,
            analysis_id=analysis_id,
            payload=payload,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
        )
    except Exception as exc:
        _raise_http_for_analysis_error(exc)


@router.delete(
    "/{analysis_id}",
    response_model=AnalysisDeleteResponse,
    status_code=status.HTTP_200_OK,
)
def soft_delete_analysis_endpoint(
    request: Request,
    analysis_id: uuid.UUID,
    auth_ctx: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
) -> AnalysisDeleteResponse:
    """Audited soft-delete of an analysis record."""
    try:
        return soft_delete_analysis(
            db,
            analysis_id=analysis_id,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
        )
    except Exception as exc:
        _raise_http_for_analysis_error(exc)


@router.post(
    "/{analysis_id}/derivatives",
    response_model=DerivativeOut,
    status_code=status.HTTP_201_CREATED,
)
def create_derivative_endpoint(
    request: Request,
    analysis_id: uuid.UUID,
    derivative_type: DerivativeType = Form(...),
    source_origin: DerivativeSourceOrigin = Form(...),
    frame_code: str | None = Form(default=None),
    timestamp_seconds: float | None = Form(default=None),
    timestamp_formatted: str | None = Form(default=None),
    event_category: str | None = Form(default=None),
    note: str | None = Form(default=None),
    file: UploadFile | None = File(default=None),
    auth_ctx: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_analysis_storage_backend),
) -> DerivativeOut:
    """Create a vault-stored binary derivative or metadata-only TIMELINE_EVENT."""
    try:
        return create_derivative(
            db,
            analysis_id=analysis_id,
            storage=storage,
            derivative_type=derivative_type,
            source_origin=source_origin,
            frame_code=frame_code,
            timestamp_seconds=timestamp_seconds,
            timestamp_formatted=timestamp_formatted,
            event_category=event_category,
            note=note,
            file_stream=file.file if file is not None else None,
            raw_filename=file.filename if file is not None else None,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
        )
    except Exception as exc:
        _raise_http_for_analysis_error(exc)


@router.get(
    "/{analysis_id}/derivatives",
    response_model=DerivativeListResponse,
    status_code=status.HTTP_200_OK,
)
def list_derivatives_endpoint(
    analysis_id: uuid.UUID,
    auth_ctx: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
) -> DerivativeListResponse:
    """List derivatives and timeline events for an accessible analysis."""
    try:
        return list_derivatives(db, analysis_id=analysis_id, auth_ctx=auth_ctx)
    except Exception as exc:
        _raise_http_for_analysis_error(exc)


@router.post(
    "/{analysis_id}/reviews",
    response_model=AnalysisReviewOut,
    status_code=status.HTTP_201_CREATED,
)
def create_analysis_review_endpoint(
    request: Request,
    analysis_id: uuid.UUID,
    payload: AnalysisReviewCreateRequest,
    auth_ctx: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
) -> AnalysisReviewOut:
    """Append an immutable human forensic review decision to an analysis."""
    try:
        return create_analysis_review(
            db,
            analysis_id=analysis_id,
            payload=payload,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
        )
    except Exception as exc:
        _raise_http_for_analysis_error(exc)


@router.get(
    "/{analysis_id}/reviews",
    response_model=AnalysisReviewListResponse,
    status_code=status.HTTP_200_OK,
)
def list_analysis_reviews_endpoint(
    analysis_id: uuid.UUID,
    auth_ctx: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
) -> AnalysisReviewListResponse:
    """Retrieve chronological append-only review history for an analysis."""
    try:
        return list_analysis_reviews(db, analysis_id=analysis_id, auth_ctx=auth_ctx)
    except Exception as exc:
        _raise_http_for_analysis_error(exc)


@derivatives_router.get(
    "/{derivative_id}",
    response_model=DerivativeOut,
    status_code=status.HTTP_200_OK,
)
def get_derivative_endpoint(
    derivative_id: uuid.UUID,
    auth_ctx: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
) -> DerivativeOut:
    """Retrieve metadata for a single accessible derivative."""
    try:
        return get_derivative_details(db, derivative_id=derivative_id, auth_ctx=auth_ctx)
    except Exception as exc:
        _raise_http_for_analysis_error(exc)


@derivatives_router.get(
    "/{derivative_id}/download",
    status_code=status.HTTP_200_OK,
)
def download_derivative_endpoint(
    request: Request,
    derivative_id: uuid.UUID,
    auth_ctx: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_analysis_storage_backend),
) -> StreamingResponse:
    """Stream a binary derivative from vault storage."""
    try:
        prepared = prepare_derivative_download(
            db,
            derivative_id=derivative_id,
            storage=storage,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
        )
        return StreamingResponse(
            storage.open_stream(prepared.storage_object_key),
            media_type=prepared.mime_type,
            headers={
                "Content-Disposition": prepared.content_disposition,
                "Content-Length": str(prepared.file_size_bytes),
                "X-Content-Type-Options": "nosniff",
            },
        )
    except Exception as exc:
        _raise_http_for_analysis_error(exc)


@derivatives_router.post(
    "/{derivative_id}/verify",
    response_model=DerivativeIntegrityOut,
    status_code=status.HTTP_200_OK,
)
def verify_derivative_endpoint(
    request: Request,
    derivative_id: uuid.UUID,
    auth_ctx: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_analysis_storage_backend),
) -> DerivativeIntegrityOut:
    """Verify stored derivative SHA-256 and size without modifying stored hashes."""
    try:
        return verify_derivative_integrity(
            db,
            derivative_id=derivative_id,
            storage=storage,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
        )
    except Exception as exc:
        _raise_http_for_analysis_error(exc)
