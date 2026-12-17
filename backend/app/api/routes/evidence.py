"""Forensic Evidence Repository endpoints under /api/v1/evidence."""

import uuid
from datetime import datetime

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
from fastapi.responses import Response, StreamingResponse
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthContext, require_permissions
from app.core.database import get_db
from app.core.storage import StorageBackend
from app.schemas.evidence import (
    EvidenceCustodyListResponse,
    EvidenceDeleteResponse,
    EvidenceDetailOut,
    EvidenceIntegrityOut,
    EvidenceListResponse,
    EvidenceOut,
    EvidenceStatus,
    EvidenceType,
    EvidenceUpdateRequest,
)
from app.services.evidence_service import (
    EvidenceAccessDeniedError,
    EvidenceNotFoundError,
    EvidencePayloadTooLargeError,
    EvidencePersistenceError,
    EvidenceStorageMissingError,
    EvidenceValidationError,
    build_content_disposition,
    extract_video_frame,
    get_default_storage_backend,
    get_evidence_details,
    list_evidence,
    list_evidence_custody,
    prepare_evidence_download,
    soft_delete_evidence,
    update_evidence_metadata,
    upload_evidence,
    verify_evidence_integrity,
)

router = APIRouter(prefix="/evidence", tags=["Evidence Repository"])


def get_storage_backend() -> StorageBackend:
    """FastAPI dependency returning the configured evidence storage backend."""
    return get_default_storage_backend()


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _raise_http_for_evidence_error(exc: Exception) -> None:
    if isinstance(exc, (EvidenceNotFoundError, EvidenceStorageMissingError)):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    if isinstance(exc, EvidenceAccessDeniedError):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    if isinstance(exc, EvidencePayloadTooLargeError):
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=str(exc),
        ) from exc
    if isinstance(exc, EvidenceValidationError):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if isinstance(exc, EvidencePersistenceError):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An internal server error occurred.",
        ) from exc
    raise exc


@router.post(
    "",
    response_model=EvidenceOut,
    status_code=status.HTTP_201_CREATED,
)
def upload_evidence_endpoint(
    request: Request,
    file: UploadFile = File(...),
    case_id: uuid.UUID = Form(...),
    evidence_name: str = Form(...),
    description: str = Form(...),
    collection_location: str = Form(...),
    collection_datetime: datetime | None = Form(default=None),
    auth_ctx: AuthContext = Depends(require_permissions("evidence:upload")),
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_storage_backend),
) -> EvidenceOut:
    """Upload and register an unmodified forensic evidence file."""
    try:
        return upload_evidence(
            db,
            storage=storage,
            file_stream=file.file,
            raw_filename=file.filename,
            case_id=case_id,
            evidence_name=evidence_name,
            description=description,
            collection_location=collection_location,
            collection_datetime=collection_datetime,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
            path=request.url.path,
            method=request.method,
        )
    except Exception as exc:
        _raise_http_for_evidence_error(exc)
        raise


@router.get(
    "",
    response_model=EvidenceListResponse,
    status_code=status.HTTP_200_OK,
)
def list_evidence_endpoint(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    case_id: uuid.UUID | None = Query(default=None),
    evidence_type: EvidenceType | None = Query(default=None),
    status_filter: EvidenceStatus | None = Query(default=None, alias="status"),
    search: str | None = Query(default=None, max_length=120),
    auth_ctx: AuthContext = Depends(require_permissions("evidence:view")),
    db: Session = Depends(get_db),
) -> EvidenceListResponse:
    """List active evidence items scoped to accessible cases."""
    return list_evidence(
        db,
        auth_ctx=auth_ctx,
        page=page,
        page_size=page_size,
        case_id=case_id,
        evidence_type=evidence_type,
        status_filter=status_filter,
        search=search,
    )


@router.get(
    "/{evidence_id}",
    response_model=EvidenceDetailOut,
    status_code=status.HTTP_200_OK,
)
def get_evidence_endpoint(
    evidence_id: uuid.UUID,
    request: Request,
    auth_ctx: AuthContext = Depends(require_permissions("evidence:view")),
    db: Session = Depends(get_db),
) -> EvidenceDetailOut:
    """Retrieve evidence metadata and append-only custody history."""
    try:
        return get_evidence_details(
            db,
            evidence_id=evidence_id,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
            path=request.url.path,
            method=request.method,
        )
    except Exception as exc:
        _raise_http_for_evidence_error(exc)
        raise


@router.get(
    "/{evidence_id}/download",
    status_code=status.HTTP_200_OK,
)
def download_evidence_endpoint(
    evidence_id: uuid.UUID,
    request: Request,
    auth_ctx: AuthContext = Depends(require_permissions("evidence:view")),
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_storage_backend),
) -> StreamingResponse:
    """Stream original stored evidence bytes through an authenticated endpoint."""
    try:
        prepared = prepare_evidence_download(
            db,
            storage=storage,
            evidence_id=evidence_id,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
            path=request.url.path,
            method=request.method,
        )
        stream_iter = storage.open_stream(prepared.storage_object_key)
    except Exception as exc:
        _raise_http_for_evidence_error(exc)
        raise

    return StreamingResponse(
        stream_iter,
        media_type=prepared.mime_type,
        headers={
            "Content-Disposition": prepared.content_disposition,
            "X-Content-Type-Options": "nosniff",
            "Content-Length": str(prepared.file_size_bytes),
        },
    )


@router.get(
    "/{evidence_id}/extract-frame",
    status_code=status.HTTP_200_OK,
)
def extract_evidence_frame_endpoint(
    evidence_id: uuid.UUID,
    request: Request,
    timestamp: float = Query(default=0.0, ge=0.0, le=86400.0),
    auth_ctx: AuthContext = Depends(require_permissions("evidence:view")),
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_storage_backend),
) -> Response:
    """Extract a single PNG frame at the requested timestamp without altering original video."""
    try:
        png_bytes, filename = extract_video_frame(
            db,
            storage=storage,
            evidence_id=evidence_id,
            timestamp_seconds=timestamp,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
            path=request.url.path,
            method=request.method,
        )
    except Exception as exc:
        _raise_http_for_evidence_error(exc)
        raise

    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={
            "Content-Disposition": build_content_disposition(filename),
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Timestamp": f"{timestamp:.3f}",
        },
    )


@router.patch(
    "/{evidence_id}",
    response_model=EvidenceOut,
    status_code=status.HTTP_200_OK,
)
def update_evidence_endpoint(
    evidence_id: uuid.UUID,
    payload: EvidenceUpdateRequest,
    request: Request,
    auth_ctx: AuthContext = Depends(require_permissions("evidence:update")),
    db: Session = Depends(get_db),
) -> EvidenceOut:
    """Update audited descriptive metadata and lifecycle status."""
    try:
        return update_evidence_metadata(
            db,
            evidence_id=evidence_id,
            payload=payload,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
            path=request.url.path,
            method=request.method,
        )
    except Exception as exc:
        _raise_http_for_evidence_error(exc)
        raise


@router.delete(
    "/{evidence_id}",
    response_model=EvidenceDeleteResponse,
    status_code=status.HTTP_200_OK,
)
def soft_delete_evidence_endpoint(
    evidence_id: uuid.UUID,
    request: Request,
    auth_ctx: AuthContext = Depends(require_permissions("evidence:update")),
    db: Session = Depends(get_db),
) -> EvidenceDeleteResponse:
    """Audited soft-delete/archival of evidence (preserves binary and DB row)."""
    try:
        return soft_delete_evidence(
            db,
            evidence_id=evidence_id,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
            path=request.url.path,
            method=request.method,
        )
    except Exception as exc:
        _raise_http_for_evidence_error(exc)
        raise


@router.post(
    "/{evidence_id}/verify",
    response_model=EvidenceIntegrityOut,
    status_code=status.HTTP_200_OK,
)
def verify_evidence_endpoint(
    evidence_id: uuid.UUID,
    request: Request,
    auth_ctx: AuthContext = Depends(require_permissions("evidence:view")),
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_storage_backend),
) -> EvidenceIntegrityOut:
    """Recompute SHA-256 and byte size from stored original and log outcome."""
    try:
        return verify_evidence_integrity(
            db,
            storage=storage,
            evidence_id=evidence_id,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
            path=request.url.path,
            method=request.method,
        )
    except Exception as exc:
        _raise_http_for_evidence_error(exc)
        raise


@router.get(
    "/{evidence_id}/custody",
    response_model=EvidenceCustodyListResponse,
    status_code=status.HTTP_200_OK,
)
def list_evidence_custody_endpoint(
    evidence_id: uuid.UUID,
    request: Request,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    auth_ctx: AuthContext = Depends(require_permissions("evidence:view")),
    db: Session = Depends(get_db),
) -> EvidenceCustodyListResponse:
    """Return chronological append-only custody events for an evidence item."""
    try:
        return list_evidence_custody(
            db,
            evidence_id=evidence_id,
            page=page,
            page_size=page_size,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
            path=request.url.path,
            method=request.method,
        )
    except Exception as exc:
        _raise_http_for_evidence_error(exc)
        raise
