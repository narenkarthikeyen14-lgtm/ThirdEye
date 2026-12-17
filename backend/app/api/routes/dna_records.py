"""DNA records, laboratory reports, profile summaries, and manual comparison endpoints."""

import uuid

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Query,
    Request,
    UploadFile,
    status,
)
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthContext, require_permissions
from app.api.routes.fingerprints import (
    _client_ip,
    _raise_http_for_biometrics_error,
    get_biometrics_storage_backend,
)
from app.core.database import get_db
from app.core.storage import StorageBackend
from app.schemas.biometrics import (
    DnaLabReportListResponse,
    DnaLabReportOut,
    DnaManualComparisonCreateRequest,
    DnaManualComparisonListResponse,
    DnaManualComparisonOut,
    DnaProfileCreateRequest,
    DnaProfileListResponse,
    DnaProfileOut,
    DnaRecordCreateRequest,
    DnaRecordDeleteResponse,
    DnaRecordDetailOut,
    DnaRecordListResponse,
    DnaRecordOut,
    DnaRecordUpdateRequest,
    DnaReportStatus,
    DnaSampleType,
)
from app.services.biometrics_service import (
    create_dna_manual_comparison,
    create_dna_profile,
    create_dna_record,
    get_dna_lab_report,
    get_dna_record,
    list_dna_lab_reports,
    list_dna_manual_comparisons,
    list_dna_profiles,
    list_dna_records,
    prepare_dna_lab_report_download,
    soft_delete_dna_record,
    update_dna_record,
    upload_dna_lab_report,
)

router = APIRouter(prefix="/dna-records", tags=["DNA Biometrics"])
dna_lab_reports_router = APIRouter(prefix="/dna-lab-reports", tags=["DNA Biometrics"])
dna_comparisons_router = APIRouter(prefix="/dna-comparisons", tags=["DNA Biometrics"])


@router.post(
    "",
    response_model=DnaRecordOut,
    status_code=status.HTTP_201_CREATED,
)
def create_dna_record_endpoint(
    request: Request,
    payload: DnaRecordCreateRequest,
    auth_ctx: AuthContext = Depends(require_permissions("biometrics:dna")),
    db: Session = Depends(get_db),
) -> DnaRecordOut:
    """Register a new biological DNA sample record."""
    try:
        return create_dna_record(
            db,
            payload=payload,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
        )
    except Exception as exc:
        _raise_http_for_biometrics_error(exc)


@router.get(
    "",
    response_model=DnaRecordListResponse,
    status_code=status.HTTP_200_OK,
)
def list_dna_records_endpoint(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    case_id: uuid.UUID | None = Query(default=None),
    sample_type: DnaSampleType | None = Query(default=None),
    report_status: DnaReportStatus | None = Query(default=None),
    search: str | None = Query(default=None, max_length=120),
    auth_ctx: AuthContext = Depends(require_permissions("biometrics:dna")),
    db: Session = Depends(get_db),
) -> DnaRecordListResponse:
    """List accessible DNA records with pagination and filters."""
    try:
        return list_dna_records(
            db,
            auth_ctx=auth_ctx,
            page=page,
            page_size=page_size,
            case_id=case_id,
            sample_type=sample_type,
            report_status=report_status,
            search=search,
        )
    except Exception as exc:
        _raise_http_for_biometrics_error(exc)


@router.get(
    "/{dna_id}",
    response_model=DnaRecordDetailOut,
    status_code=status.HTTP_200_OK,
)
def get_dna_record_endpoint(
    dna_id: uuid.UUID,
    auth_ctx: AuthContext = Depends(require_permissions("biometrics:dna")),
    db: Session = Depends(get_db),
) -> DnaRecordDetailOut:
    """Retrieve a DNA record with its lab reports and profile summaries."""
    try:
        return get_dna_record(db, dna_id=dna_id, auth_ctx=auth_ctx)
    except Exception as exc:
        _raise_http_for_biometrics_error(exc)


@router.patch(
    "/{dna_id}",
    response_model=DnaRecordOut,
    status_code=status.HTTP_200_OK,
)
def update_dna_record_endpoint(
    request: Request,
    dna_id: uuid.UUID,
    payload: DnaRecordUpdateRequest,
    auth_ctx: AuthContext = Depends(require_permissions("biometrics:dna")),
    db: Session = Depends(get_db),
) -> DnaRecordOut:
    """Update permitted descriptive and laboratory status metadata."""
    try:
        return update_dna_record(
            db,
            dna_id=dna_id,
            payload=payload,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
        )
    except Exception as exc:
        _raise_http_for_biometrics_error(exc)


@router.delete(
    "/{dna_id}",
    response_model=DnaRecordDeleteResponse,
    status_code=status.HTTP_200_OK,
)
def delete_dna_record_endpoint(
    request: Request,
    dna_id: uuid.UUID,
    auth_ctx: AuthContext = Depends(require_permissions("biometrics:dna")),
    db: Session = Depends(get_db),
) -> DnaRecordDeleteResponse:
    """Audited soft-delete of a DNA record."""
    try:
        return soft_delete_dna_record(
            db,
            dna_id=dna_id,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
        )
    except Exception as exc:
        _raise_http_for_biometrics_error(exc)


@router.post(
    "/{dna_id}/lab-reports",
    response_model=DnaLabReportOut,
    status_code=status.HTTP_201_CREATED,
)
def upload_dna_lab_report_endpoint(
    request: Request,
    dna_id: uuid.UUID,
    report_title: str = Form(...),
    laboratory_name: str = Form(...),
    laboratory_ref_number: str | None = Form(default=None),
    file: UploadFile = File(...),
    auth_ctx: AuthContext = Depends(require_permissions("biometrics:dna")),
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_biometrics_storage_backend),
) -> DnaLabReportOut:
    """Upload and seal a PDF DNA laboratory report in vault storage."""
    try:
        return upload_dna_lab_report(
            db,
            dna_id=dna_id,
            storage=storage,
            file_stream=file.file,
            raw_filename=file.filename,
            report_title=report_title,
            laboratory_name=laboratory_name,
            laboratory_ref_number=laboratory_ref_number,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
        )
    except Exception as exc:
        _raise_http_for_biometrics_error(exc)


@router.get(
    "/{dna_id}/lab-reports",
    response_model=DnaLabReportListResponse,
    status_code=status.HTTP_200_OK,
)
def list_dna_lab_reports_endpoint(
    dna_id: uuid.UUID,
    auth_ctx: AuthContext = Depends(require_permissions("biometrics:dna")),
    db: Session = Depends(get_db),
) -> DnaLabReportListResponse:
    """List laboratory reports attached to an accessible DNA record."""
    try:
        return list_dna_lab_reports(db, dna_id=dna_id, auth_ctx=auth_ctx)
    except Exception as exc:
        _raise_http_for_biometrics_error(exc)


@router.post(
    "/{dna_id}/profiles",
    response_model=DnaProfileOut,
    status_code=status.HTTP_201_CREATED,
)
def create_dna_profile_endpoint(
    request: Request,
    dna_id: uuid.UUID,
    payload: DnaProfileCreateRequest,
    auth_ctx: AuthContext = Depends(require_permissions("biometrics:dna")),
    db: Session = Depends(get_db),
) -> DnaProfileOut:
    """Record a structured DNA profile summary (no raw STR alleles)."""
    try:
        return create_dna_profile(
            db,
            dna_id=dna_id,
            payload=payload,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
        )
    except Exception as exc:
        _raise_http_for_biometrics_error(exc)


@router.get(
    "/{dna_id}/profiles",
    response_model=DnaProfileListResponse,
    status_code=status.HTTP_200_OK,
)
def list_dna_profiles_endpoint(
    dna_id: uuid.UUID,
    auth_ctx: AuthContext = Depends(require_permissions("biometrics:dna")),
    db: Session = Depends(get_db),
) -> DnaProfileListResponse:
    """List structured DNA profile summaries for an accessible DNA record."""
    try:
        return list_dna_profiles(db, dna_id=dna_id, auth_ctx=auth_ctx)
    except Exception as exc:
        _raise_http_for_biometrics_error(exc)


@router.get(
    "/{dna_id}/comparisons",
    response_model=DnaManualComparisonListResponse,
    status_code=status.HTTP_200_OK,
)
def list_dna_comparisons_endpoint(
    dna_id: uuid.UUID,
    auth_ctx: AuthContext = Depends(require_permissions("biometrics:dna")),
    db: Session = Depends(get_db),
) -> DnaManualComparisonListResponse:
    """List append-only manual comparisons involving profiles of this DNA record."""
    try:
        return list_dna_manual_comparisons(db, dna_id=dna_id, auth_ctx=auth_ctx)
    except Exception as exc:
        _raise_http_for_biometrics_error(exc)


@dna_lab_reports_router.get(
    "/{report_id}",
    response_model=DnaLabReportOut,
    status_code=status.HTTP_200_OK,
)
def get_dna_lab_report_endpoint(
    report_id: uuid.UUID,
    auth_ctx: AuthContext = Depends(require_permissions("biometrics:dna")),
    db: Session = Depends(get_db),
) -> DnaLabReportOut:
    """Retrieve metadata for a single accessible DNA laboratory report."""
    try:
        return get_dna_lab_report(db, report_id=report_id, auth_ctx=auth_ctx)
    except Exception as exc:
        _raise_http_for_biometrics_error(exc)


@dna_lab_reports_router.get(
    "/{report_id}/download",
    status_code=status.HTTP_200_OK,
)
def download_dna_lab_report_endpoint(
    request: Request,
    report_id: uuid.UUID,
    auth_ctx: AuthContext = Depends(require_permissions("biometrics:dna")),
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_biometrics_storage_backend),
) -> StreamingResponse:
    """Stream a DNA laboratory PDF report for an authorized user."""
    try:
        prepared = prepare_dna_lab_report_download(
            db,
            report_id=report_id,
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
        _raise_http_for_biometrics_error(exc)


@dna_comparisons_router.post(
    "",
    response_model=DnaManualComparisonOut,
    status_code=status.HTTP_201_CREATED,
)
def create_dna_comparison_endpoint(
    request: Request,
    payload: DnaManualComparisonCreateRequest,
    auth_ctx: AuthContext = Depends(require_permissions("biometrics:dna")),
    db: Session = Depends(get_db),
) -> DnaManualComparisonOut:
    """Append an immutable manual comparison between two same-case DNA profiles."""
    try:
        return create_dna_manual_comparison(
            db,
            payload=payload,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
        )
    except Exception as exc:
        _raise_http_for_biometrics_error(exc)
