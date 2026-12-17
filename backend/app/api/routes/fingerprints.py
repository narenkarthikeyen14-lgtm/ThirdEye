"""Fingerprint examination and manual comparison endpoints under /api/v1/fingerprints."""

import uuid

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthContext, require_permissions
from app.core.database import get_db
from app.core.storage import StorageBackend
from app.schemas.biometrics import (
    FingerprintCategory,
    FingerprintComparisonCreateRequest,
    FingerprintComparisonListResponse,
    FingerprintComparisonOut,
    FingerprintCreateRequest,
    FingerprintDeleteResponse,
    FingerprintDetailOut,
    FingerprintListResponse,
    FingerprintOut,
    FingerprintStatus,
    FingerprintUpdateRequest,
)
from app.services.biometrics_service import (
    BiometricsAccessDeniedError,
    BiometricsConflictError,
    BiometricsNotFoundError,
    BiometricsPayloadTooLargeError,
    BiometricsPersistenceError,
    BiometricsStorageMissingError,
    BiometricsValidationError,
    create_fingerprint_comparison,
    create_fingerprint_record,
    get_fingerprint_record,
    list_fingerprint_comparisons,
    list_fingerprint_records,
    prepare_fingerprint_download,
    soft_delete_fingerprint_record,
    update_fingerprint_record,
    upload_fingerprint_document,
    upload_fingerprint_image,
)
from app.services.evidence_service import get_default_storage_backend

router = APIRouter(prefix="/fingerprints", tags=["Fingerprint Biometrics"])


def get_biometrics_storage_backend() -> StorageBackend:
    """FastAPI dependency returning the configured vault storage backend."""
    return get_default_storage_backend()


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _raise_http_for_biometrics_error(exc: Exception) -> None:
    if isinstance(exc, (BiometricsNotFoundError, BiometricsStorageMissingError)):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    if isinstance(exc, BiometricsAccessDeniedError):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    if isinstance(exc, BiometricsPayloadTooLargeError):
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=str(exc),
        ) from exc
    if isinstance(exc, BiometricsValidationError):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if isinstance(exc, BiometricsConflictError):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    if isinstance(exc, BiometricsPersistenceError):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An internal server error occurred.",
        ) from exc
    raise exc


@router.post(
    "",
    response_model=FingerprintOut,
    status_code=status.HTTP_201_CREATED,
)
def create_fingerprint_endpoint(
    request: Request,
    payload: FingerprintCreateRequest,
    auth_ctx: AuthContext = Depends(require_permissions("biometrics:fingerprint")),
    db: Session = Depends(get_db),
) -> FingerprintOut:
    """Register a new fingerprint examination record."""
    try:
        return create_fingerprint_record(
            db,
            payload=payload,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
        )
    except Exception as exc:
        _raise_http_for_biometrics_error(exc)


@router.get(
    "",
    response_model=FingerprintListResponse,
    status_code=status.HTTP_200_OK,
)
def list_fingerprints_endpoint(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    case_id: uuid.UUID | None = Query(default=None),
    category: FingerprintCategory | None = Query(default=None),
    status_filter: FingerprintStatus | None = Query(default=None, alias="status"),
    search: str | None = Query(default=None, max_length=120),
    auth_ctx: AuthContext = Depends(require_permissions("biometrics:fingerprint")),
    db: Session = Depends(get_db),
) -> FingerprintListResponse:
    """List accessible fingerprint records with pagination and filters."""
    try:
        return list_fingerprint_records(
            db,
            auth_ctx=auth_ctx,
            page=page,
            page_size=page_size,
            case_id=case_id,
            category=category,
            status_filter=status_filter,
            search=search,
        )
    except Exception as exc:
        _raise_http_for_biometrics_error(exc)


@router.get(
    "/{fingerprint_id}",
    response_model=FingerprintDetailOut,
    status_code=status.HTTP_200_OK,
)
def get_fingerprint_endpoint(
    fingerprint_id: uuid.UUID,
    auth_ctx: AuthContext = Depends(require_permissions("biometrics:fingerprint")),
    db: Session = Depends(get_db),
) -> FingerprintDetailOut:
    """Retrieve a fingerprint record and its manual comparison history."""
    try:
        return get_fingerprint_record(
            db,
            fingerprint_id=fingerprint_id,
            auth_ctx=auth_ctx,
        )
    except Exception as exc:
        _raise_http_for_biometrics_error(exc)


@router.patch(
    "/{fingerprint_id}",
    response_model=FingerprintOut,
    status_code=status.HTTP_200_OK,
)
def update_fingerprint_endpoint(
    request: Request,
    fingerprint_id: uuid.UUID,
    payload: FingerprintUpdateRequest,
    auth_ctx: AuthContext = Depends(require_permissions("biometrics:fingerprint")),
    db: Session = Depends(get_db),
) -> FingerprintOut:
    """Update permitted descriptive metadata, examiner annotations, and status."""
    try:
        return update_fingerprint_record(
            db,
            fingerprint_id=fingerprint_id,
            payload=payload,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
        )
    except Exception as exc:
        _raise_http_for_biometrics_error(exc)


@router.delete(
    "/{fingerprint_id}",
    response_model=FingerprintDeleteResponse,
    status_code=status.HTTP_200_OK,
)
def delete_fingerprint_endpoint(
    request: Request,
    fingerprint_id: uuid.UUID,
    auth_ctx: AuthContext = Depends(require_permissions("biometrics:fingerprint")),
    db: Session = Depends(get_db),
) -> FingerprintDeleteResponse:
    """Audited soft-delete of a fingerprint record."""
    try:
        return soft_delete_fingerprint_record(
            db,
            fingerprint_id=fingerprint_id,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
        )
    except Exception as exc:
        _raise_http_for_biometrics_error(exc)


@router.post(
    "/{fingerprint_id}/image",
    response_model=FingerprintOut,
    status_code=status.HTTP_200_OK,
)
def upload_fingerprint_image_endpoint(
    request: Request,
    fingerprint_id: uuid.UUID,
    file: UploadFile = File(...),
    auth_ctx: AuthContext = Depends(require_permissions("biometrics:fingerprint")),
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_biometrics_storage_backend),
) -> FingerprintOut:
    """Upload and seal a fingerprint image in vault storage."""
    try:
        return upload_fingerprint_image(
            db,
            fingerprint_id=fingerprint_id,
            storage=storage,
            file_stream=file.file,
            raw_filename=file.filename,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
        )
    except Exception as exc:
        _raise_http_for_biometrics_error(exc)


@router.post(
    "/{fingerprint_id}/document",
    response_model=FingerprintOut,
    status_code=status.HTTP_200_OK,
)
def upload_fingerprint_document_endpoint(
    request: Request,
    fingerprint_id: uuid.UUID,
    file: UploadFile = File(...),
    auth_ctx: AuthContext = Depends(require_permissions("biometrics:fingerprint")),
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_biometrics_storage_backend),
) -> FingerprintOut:
    """Upload and seal a supporting PDF document in vault storage."""
    try:
        return upload_fingerprint_document(
            db,
            fingerprint_id=fingerprint_id,
            storage=storage,
            file_stream=file.file,
            raw_filename=file.filename,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
        )
    except Exception as exc:
        _raise_http_for_biometrics_error(exc)


@router.get(
    "/{fingerprint_id}/image",
    status_code=status.HTTP_200_OK,
)
def download_fingerprint_image_endpoint(
    request: Request,
    fingerprint_id: uuid.UUID,
    auth_ctx: AuthContext = Depends(require_permissions("biometrics:fingerprint")),
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_biometrics_storage_backend),
) -> StreamingResponse:
    """Stream the stored fingerprint image for an authorized user."""
    try:
        prepared = prepare_fingerprint_download(
            db,
            fingerprint_id=fingerprint_id,
            kind="image",
            storage=storage,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
        )
        return StreamingResponse(
            storage.open_stream(prepared.storage_object_key),
            media_type=prepared.mime_type,
            headers={
                "Content-Disposition": prepared.content_disposition,
                "X-Content-Type-Options": "nosniff",
            },
        )
    except Exception as exc:
        _raise_http_for_biometrics_error(exc)


@router.get(
    "/{fingerprint_id}/document",
    status_code=status.HTTP_200_OK,
)
def download_fingerprint_document_endpoint(
    request: Request,
    fingerprint_id: uuid.UUID,
    auth_ctx: AuthContext = Depends(require_permissions("biometrics:fingerprint")),
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_biometrics_storage_backend),
) -> StreamingResponse:
    """Stream the stored supporting PDF document for an authorized user."""
    try:
        prepared = prepare_fingerprint_download(
            db,
            fingerprint_id=fingerprint_id,
            kind="document",
            storage=storage,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
        )
        return StreamingResponse(
            storage.open_stream(prepared.storage_object_key),
            media_type=prepared.mime_type,
            headers={
                "Content-Disposition": prepared.content_disposition,
                "X-Content-Type-Options": "nosniff",
            },
        )
    except Exception as exc:
        _raise_http_for_biometrics_error(exc)


@router.post(
    "/{fingerprint_id}/comparisons",
    response_model=FingerprintComparisonOut,
    status_code=status.HTTP_201_CREATED,
)
def create_fingerprint_comparison_endpoint(
    request: Request,
    fingerprint_id: uuid.UUID,
    payload: FingerprintComparisonCreateRequest,
    auth_ctx: AuthContext = Depends(require_permissions("biometrics:fingerprint")),
    db: Session = Depends(get_db),
) -> FingerprintComparisonOut:
    """Append a manual side-by-side fingerprint comparison record."""
    try:
        return create_fingerprint_comparison(
            db,
            fingerprint_id=fingerprint_id,
            payload=payload,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
        )
    except Exception as exc:
        _raise_http_for_biometrics_error(exc)


@router.get(
    "/{fingerprint_id}/comparisons",
    response_model=FingerprintComparisonListResponse,
    status_code=status.HTTP_200_OK,
)
def list_fingerprint_comparisons_endpoint(
    fingerprint_id: uuid.UUID,
    auth_ctx: AuthContext = Depends(require_permissions("biometrics:fingerprint")),
    db: Session = Depends(get_db),
) -> FingerprintComparisonListResponse:
    """List append-only manual comparisons involving this fingerprint record."""
    try:
        return list_fingerprint_comparisons(
            db,
            fingerprint_id=fingerprint_id,
            auth_ctx=auth_ctx,
        )
    except Exception as exc:
        _raise_http_for_biometrics_error(exc)
