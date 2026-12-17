"""Transactional service layer for Fingerprint Examination and Manual Comparisons."""

from __future__ import annotations

import logging
import math
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import TYPE_CHECKING, BinaryIO

from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import get_max_evidence_upload_bytes
from app.core.rbac_catalog import INITIAL_ADMIN_ROLE_NAME
from app.core.storage import (
    StagedUpload,
    StorageBackend,
    StorageEmptyFileError,
    StorageError,
    StorageObjectExistsError,
    StoragePayloadTooLargeError,
)
from app.models.biometrics import (
    DnaLabReport,
    DnaManualComparison,
    DnaProfile,
    DnaRecord,
    FingerprintComparison,
    FingerprintRecord,
)
from app.models.case import Case, CaseAssignment
from app.models.evidence import EvidenceItem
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
from app.services.audit_service import record_audit_event
from app.services.evidence_service import (
    EvidenceValidationError,
    build_content_disposition,
    extract_safe_extension,
    sanitize_original_filename,
    validate_file_signature,
)

if TYPE_CHECKING:
    from app.api.dependencies.auth import AuthContext

logger = logging.getLogger(__name__)

_ALLOWED_FP_IMAGE_EXTS = frozenset({"jpg", "jpeg", "png", "webp"})
_ALLOWED_FP_DOC_EXTS = frozenset({"pdf"})


class BiometricsNotFoundError(Exception):
    """Raised when a biometric record, case, or evidence does not exist (HTTP 404)."""


class BiometricsAccessDeniedError(Exception):
    """Raised when user lacks permission, case access, or write role (HTTP 403)."""


class BiometricsValidationError(Exception):
    """Raised when cross-case, self-comparison, or file validation fails (HTTP 400)."""


class BiometricsConflictError(Exception):
    """Raised when attempting to overwrite an existing immutable biometric file (HTTP 409)."""


class BiometricsPayloadTooLargeError(Exception):
    """Raised when uploaded file exceeds configured maximum size (HTTP 413)."""


class BiometricsStorageMissingError(Exception):
    """Raised when a biometric file is missing from storage (HTTP 404)."""


class BiometricsPersistenceError(Exception):
    """Raised on unexpected DB or storage errors without exposing internals (HTTP 500)."""


@dataclass(frozen=True)
class FingerprintDownloadPrepared:
    """Validated metadata and storage coordinates for streaming a fingerprint file."""

    fingerprint_id: uuid.UUID
    storage_object_key: str
    mime_type: str
    content_disposition: str


def _is_administrator(auth_ctx: AuthContext) -> bool:
    return INITIAL_ADMIN_ROLE_NAME in auth_ctx.roles


def _require_writable_account(auth_ctx: AuthContext) -> None:
    if auth_ctx.user.account_status != "Active":
        raise BiometricsAccessDeniedError(
            "Restricted Reviewer accounts cannot create, modify, or delete biometric records."
        )


def _assert_case_access(
    db: Session,
    *,
    case_id: uuid.UUID,
    auth_ctx: AuthContext,
) -> Case:
    case_obj = db.execute(
        select(Case).where(Case.id == case_id, Case.deleted_at.is_(None))
    ).scalar_one_or_none()
    if case_obj is None:
        raise BiometricsNotFoundError("Investigation case was not found.")

    if not _is_administrator(auth_ctx):
        assignment = db.execute(
            select(CaseAssignment).where(
                CaseAssignment.case_id == case_id,
                CaseAssignment.user_id == auth_ctx.user.id,
                CaseAssignment.revoked_at.is_(None),
            )
        ).scalar_one_or_none()
        if assignment is None:
            raise BiometricsAccessDeniedError(
                "You do not have access to this investigation case."
            )
    return case_obj


def _to_fingerprint_out(record: FingerprintRecord) -> FingerprintOut:
    return FingerprintOut(
        id=record.id,
        record_code=record.record_code,
        case_id=record.case_id,
        evidence_id=record.evidence_id,
        category=record.category,
        collection_location=record.collection_location,
        collection_datetime=record.collection_datetime,
        collected_by=record.collected_by,
        description=record.description,
        storage_backend=record.storage_backend,
        has_image=bool(record.image_storage_key),
        image_sha256=record.image_sha256,
        has_supporting_doc=bool(record.supporting_doc_key),
        supporting_doc_sha256=record.supporting_doc_sha256,
        enhancements_json=record.enhancements_json,
        annotations_json=record.annotations_json,
        examination_notes_json=record.examination_notes_json,
        status=record.status,
        created_by_id=record.created_by_id,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


def _allocate_fingerprint_code(db: Session) -> str:
    seq_val = int(
        db.execute(text("SELECT nextval('public.seq_fingerprint_code')")).scalar_one()
    )
    return f"TE-FP-{seq_val:04d}"


def _get_accessible_fingerprint(
    db: Session,
    *,
    fingerprint_id: uuid.UUID,
    auth_ctx: AuthContext,
) -> FingerprintRecord:
    record = db.execute(
        select(FingerprintRecord).where(
            FingerprintRecord.id == fingerprint_id,
            FingerprintRecord.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if record is None:
        raise BiometricsNotFoundError("Fingerprint record was not found.")
    _assert_case_access(db, case_id=record.case_id, auth_ctx=auth_ctx)
    return record


def create_fingerprint_record(
    db: Session,
    *,
    payload: FingerprintCreateRequest,
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> FingerprintOut:
    """Create a new fingerprint examination record with sequence-allocated TE-FP-NNNN code."""
    _require_writable_account(auth_ctx)
    case_obj = _assert_case_access(db, case_id=payload.case_id, auth_ctx=auth_ctx)

    if payload.evidence_id is not None:
        evidence = db.execute(
            select(EvidenceItem).where(
                EvidenceItem.id == payload.evidence_id,
                EvidenceItem.deleted_at.is_(None),
            )
        ).scalar_one_or_none()
        if evidence is None:
            raise BiometricsNotFoundError("Referenced evidence item was not found.")
        if evidence.case_id != case_obj.id:
            raise BiometricsValidationError(
                "Referenced evidence item does not belong to the specified case."
            )

    try:
        record_code = _allocate_fingerprint_code(db)
        record = FingerprintRecord(
            record_code=record_code,
            case_id=case_obj.id,
            evidence_id=payload.evidence_id,
            category=payload.category,
            collection_location=payload.collection_location,
            collection_datetime=payload.collection_datetime,
            collected_by=payload.collected_by,
            description=payload.description,
            enhancements_json=payload.enhancements_json,
            annotations_json=payload.annotations_json,
            examination_notes_json=payload.examination_notes_json,
            status="Pending Examination",
            created_by_id=auth_ctx.user.id,
        )
        db.add(record)
        db.flush()

        record_audit_event(
            db,
            actor_id=auth_ctx.user.id,
            case_id=case_obj.id,
            entity_type="fingerprint_record",
            entity_code=record.record_code,
            action="FINGERPRINT_RECORD_CREATED",
            ip_address=ip_address,
            details={
                "fingerprint_id": str(record.id),
                "category": record.category,
                "evidence_id": str(payload.evidence_id) if payload.evidence_id else None,
            },
        )
        db.commit()
        db.refresh(record)
        return _to_fingerprint_out(record)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database failure creating fingerprint record")
        raise BiometricsPersistenceError("Failed to create fingerprint record.") from exc


def list_fingerprint_records(
    db: Session,
    *,
    auth_ctx: AuthContext,
    page: int = 1,
    page_size: int = 20,
    case_id: uuid.UUID | None = None,
    category: FingerprintCategory | None = None,
    status_filter: FingerprintStatus | None = None,
    search: str | None = None,
) -> FingerprintListResponse:
    """List active fingerprint records scoped by case-level authorization."""
    stmt = (
        select(FingerprintRecord)
        .join(Case, Case.id == FingerprintRecord.case_id)
        .where(
            FingerprintRecord.deleted_at.is_(None),
            Case.deleted_at.is_(None),
        )
    )
    if not _is_administrator(auth_ctx):
        assigned_cases = select(CaseAssignment.case_id).where(
            CaseAssignment.user_id == auth_ctx.user.id,
            CaseAssignment.revoked_at.is_(None),
        )
        stmt = stmt.where(FingerprintRecord.case_id.in_(assigned_cases))

    if case_id is not None:
        if not _is_administrator(auth_ctx):
            _assert_case_access(db, case_id=case_id, auth_ctx=auth_ctx)
        stmt = stmt.where(FingerprintRecord.case_id == case_id)
    if category is not None:
        stmt = stmt.where(FingerprintRecord.category == category)
    if status_filter is not None:
        stmt = stmt.where(FingerprintRecord.status == status_filter)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                FingerprintRecord.record_code.ilike(pattern),
                FingerprintRecord.collection_location.ilike(pattern),
                FingerprintRecord.collected_by.ilike(pattern),
                FingerprintRecord.description.ilike(pattern),
            )
        )

    total = int(
        db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    )
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    offset = (page - 1) * page_size
    rows = (
        db.execute(
            stmt.order_by(FingerprintRecord.created_at.desc())
            .offset(offset)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return FingerprintListResponse(
        items=[_to_fingerprint_out(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def get_fingerprint_record(
    db: Session,
    *,
    fingerprint_id: uuid.UUID,
    auth_ctx: AuthContext,
) -> FingerprintDetailOut:
    """Retrieve a fingerprint record and its manual comparison history."""
    record = _get_accessible_fingerprint(
        db,
        fingerprint_id=fingerprint_id,
        auth_ctx=auth_ctx,
    )
    comparisons = (
        db.execute(
            select(FingerprintComparison)
            .where(
                or_(
                    FingerprintComparison.record_a_id == record.id,
                    FingerprintComparison.record_b_id == record.id,
                )
            )
            .order_by(FingerprintComparison.compared_at.desc())
        )
        .scalars()
        .all()
    )
    base = _to_fingerprint_out(record)
    return FingerprintDetailOut(
        **base.model_dump(),
        comparisons=[FingerprintComparisonOut.model_validate(c) for c in comparisons],
    )


def update_fingerprint_record(
    db: Session,
    *,
    fingerprint_id: uuid.UUID,
    payload: FingerprintUpdateRequest,
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> FingerprintOut:
    """Update only allowlisted descriptive, annotation, and examination status fields."""
    _require_writable_account(auth_ctx)
    record = _get_accessible_fingerprint(
        db,
        fingerprint_id=fingerprint_id,
        auth_ctx=auth_ctx,
    )

    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise BiometricsValidationError("No updatable fingerprint fields were provided.")

    changed_fields: list[str] = []
    for field_name in (
        "category",
        "collection_location",
        "collected_by",
        "description",
        "enhancements_json",
        "annotations_json",
        "examination_notes_json",
        "status",
    ):
        if field_name in updates:
            setattr(record, field_name, updates[field_name])
            changed_fields.append(field_name)

    try:
        record_audit_event(
            db,
            actor_id=auth_ctx.user.id,
            case_id=record.case_id,
            entity_type="fingerprint_record",
            entity_code=record.record_code,
            action="FINGERPRINT_RECORD_UPDATED",
            ip_address=ip_address,
            details={
                "fingerprint_id": str(record.id),
                "changed_fields": changed_fields,
            },
        )
        db.commit()
        db.refresh(record)
        return _to_fingerprint_out(record)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database failure updating fingerprint record %s", fingerprint_id)
        raise BiometricsPersistenceError("Failed to update fingerprint record.") from exc


def soft_delete_fingerprint_record(
    db: Session,
    *,
    fingerprint_id: uuid.UUID,
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> FingerprintDeleteResponse:
    """Audited soft-delete of a fingerprint record."""
    _require_writable_account(auth_ctx)
    record = _get_accessible_fingerprint(
        db,
        fingerprint_id=fingerprint_id,
        auth_ctx=auth_ctx,
    )

    now = datetime.now(timezone.utc)
    record.deleted_at = now
    record.deleted_by_id = auth_ctx.user.id

    try:
        record_audit_event(
            db,
            actor_id=auth_ctx.user.id,
            case_id=record.case_id,
            entity_type="fingerprint_record",
            entity_code=record.record_code,
            action="FINGERPRINT_RECORD_SOFT_DELETED",
            ip_address=ip_address,
            details={"fingerprint_id": str(record.id)},
        )
        db.commit()
        db.refresh(record)
        return FingerprintDeleteResponse(
            id=record.id,
            record_code=record.record_code,
            deleted_at=record.deleted_at,
            deleted_by_id=record.deleted_by_id,
        )
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database failure soft-deleting fingerprint %s", fingerprint_id)
        raise BiometricsPersistenceError("Failed to soft-delete fingerprint record.") from exc


def _upload_fingerprint_binary(
    db: Session,
    *,
    fingerprint_id: uuid.UUID,
    storage: StorageBackend,
    file_stream: BinaryIO,
    raw_filename: str | None,
    kind: str,
    allowed_exts: frozenset[str],
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> FingerprintOut:
    _require_writable_account(auth_ctx)
    record = _get_accessible_fingerprint(
        db,
        fingerprint_id=fingerprint_id,
        auth_ctx=auth_ctx,
    )

    if kind == "image" and record.image_storage_key is not None:
        raise BiometricsConflictError(
            "A fingerprint image is already attached to this record and cannot be overwritten."
        )
    if kind == "document" and record.supporting_doc_key is not None:
        raise BiometricsConflictError(
            "A supporting document is already attached to this record and cannot be overwritten."
        )

    safe_filename = sanitize_original_filename(raw_filename)
    ext = extract_safe_extension(safe_filename)
    if ext not in allowed_exts:
        raise BiometricsValidationError(
            f"Unsupported {kind} extension '.{ext or 'none'}'. Allowed: {', '.join(sorted(allowed_exts))}."
        )

    staged: StagedUpload | None = None
    finalized_key: str | None = None
    try:
        max_bytes = get_max_evidence_upload_bytes()
        try:
            staged = storage.stage_upload(file_stream, max_bytes=max_bytes)
        except StoragePayloadTooLargeError as exc:
            raise BiometricsPayloadTooLargeError(str(exc)) from exc
        except StorageEmptyFileError as exc:
            raise BiometricsValidationError(f"Uploaded {kind} file cannot be empty.") from exc

        try:
            validate_file_signature(ext, staged)
        except EvidenceValidationError as exc:
            raise BiometricsValidationError(str(exc)) from exc

        object_key = f"biometrics/fingerprints/{record.case_id}/{record.id}_{kind}.{ext}"
        try:
            storage.finalize_staged(staged, object_key)
            finalized_key = object_key
        except StorageObjectExistsError as exc:
            raise BiometricsConflictError("Target biometric object already exists in vault.") from exc
        except StorageError as exc:
            raise BiometricsPersistenceError(f"Failed to store fingerprint {kind}.") from exc

        record.storage_backend = storage.backend_name
        if kind == "image":
            record.image_storage_key = object_key
            record.image_sha256 = staged.sha256_hash
            audit_action = "FINGERPRINT_IMAGE_UPLOADED"
        else:
            record.supporting_doc_key = object_key
            record.supporting_doc_sha256 = staged.sha256_hash
            audit_action = "FINGERPRINT_DOCUMENT_UPLOADED"

        try:
            record_audit_event(
                db,
                actor_id=auth_ctx.user.id,
                case_id=record.case_id,
                entity_type="fingerprint_record",
                entity_code=record.record_code,
                action=audit_action,
                ip_address=ip_address,
                details={
                    "fingerprint_id": str(record.id),
                    "kind": kind,
                    "file_size_bytes": staged.file_size_bytes,
                },
            )
            db.commit()
            db.refresh(record)
            return _to_fingerprint_out(record)
        except SQLAlchemyError as exc:
            db.rollback()
            if finalized_key is not None:
                storage.delete_uncommitted_object(finalized_key)
            logger.exception("Database failure persisting fingerprint %s", kind)
            raise BiometricsPersistenceError(f"Failed to persist fingerprint {kind}.") from exc
    finally:
        storage.cleanup_staged(staged)


def upload_fingerprint_image(
    db: Session,
    *,
    fingerprint_id: uuid.UUID,
    storage: StorageBackend,
    file_stream: BinaryIO,
    raw_filename: str | None,
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> FingerprintOut:
    """Upload and seal a fingerprint image under biometrics/fingerprints/."""
    return _upload_fingerprint_binary(
        db,
        fingerprint_id=fingerprint_id,
        storage=storage,
        file_stream=file_stream,
        raw_filename=raw_filename,
        kind="image",
        allowed_exts=_ALLOWED_FP_IMAGE_EXTS,
        auth_ctx=auth_ctx,
        ip_address=ip_address,
    )


def upload_fingerprint_document(
    db: Session,
    *,
    fingerprint_id: uuid.UUID,
    storage: StorageBackend,
    file_stream: BinaryIO,
    raw_filename: str | None,
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> FingerprintOut:
    """Upload and seal a supporting PDF document under biometrics/fingerprints/."""
    return _upload_fingerprint_binary(
        db,
        fingerprint_id=fingerprint_id,
        storage=storage,
        file_stream=file_stream,
        raw_filename=raw_filename,
        kind="document",
        allowed_exts=_ALLOWED_FP_DOC_EXTS,
        auth_ctx=auth_ctx,
        ip_address=ip_address,
    )


def prepare_fingerprint_download(
    db: Session,
    *,
    fingerprint_id: uuid.UUID,
    kind: str,
    storage: StorageBackend,
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> FingerprintDownloadPrepared:
    """Authorize, audit, and prepare a fingerprint image or PDF for streaming download."""
    record = _get_accessible_fingerprint(
        db,
        fingerprint_id=fingerprint_id,
        auth_ctx=auth_ctx,
    )
    object_key = (
        record.image_storage_key if kind == "image" else record.supporting_doc_key
    )
    if not object_key:
        raise BiometricsNotFoundError(f"No {kind} is attached to this fingerprint record.")
    if not storage.exists(object_key):
        raise BiometricsStorageMissingError(
            f"Fingerprint {kind} object was not found in vault storage."
        )

    ext = object_key.rsplit(".", 1)[-1].lower() if "." in object_key else "bin"
    mime_map = {
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "png": "image/png",
        "webp": "image/webp",
        "pdf": "application/pdf",
    }
    mime_type = mime_map.get(ext, "application/octet-stream")
    dl_filename = f"{record.record_code}_{kind}.{ext}"

    try:
        record_audit_event(
            db,
            actor_id=auth_ctx.user.id,
            case_id=record.case_id,
            entity_type="fingerprint_record",
            entity_code=record.record_code,
            action=f"FINGERPRINT_{kind.upper()}_DOWNLOAD_REQUESTED",
            ip_address=ip_address,
            details={"fingerprint_id": str(record.id), "kind": kind},
        )
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise BiometricsPersistenceError("Failed to log fingerprint download.") from exc

    return FingerprintDownloadPrepared(
        fingerprint_id=record.id,
        storage_object_key=object_key,
        mime_type=mime_type,
        content_disposition=build_content_disposition(dl_filename),
    )


def create_fingerprint_comparison(
    db: Session,
    *,
    fingerprint_id: uuid.UUID,
    payload: FingerprintComparisonCreateRequest,
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> FingerprintComparisonOut:
    """Append an immutable manual side-by-side fingerprint comparison."""
    _require_writable_account(auth_ctx)
    record_a = _get_accessible_fingerprint(
        db,
        fingerprint_id=fingerprint_id,
        auth_ctx=auth_ctx,
    )

    if record_a.id == payload.record_b_id:
        raise BiometricsValidationError("Cannot compare a fingerprint record with itself.")

    record_b = db.execute(
        select(FingerprintRecord).where(
            FingerprintRecord.id == payload.record_b_id,
            FingerprintRecord.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if record_b is None:
        raise BiometricsNotFoundError("Target comparison fingerprint record was not found.")

    if record_b.case_id != record_a.case_id:
        raise BiometricsValidationError(
            "Both fingerprint records must belong to the same investigation case."
        )

    comparison = FingerprintComparison(
        id=uuid.uuid4(),
        case_id=record_a.case_id,
        record_a_id=record_a.id,
        record_b_id=record_b.id,
        compared_by_id=auth_ctx.user.id,
        comparison_outcome=payload.comparison_outcome,
        observations=payload.observations,
        review_status=payload.review_status,
    )
    try:
        db.add(comparison)
        db.flush()
        record_audit_event(
            db,
            actor_id=auth_ctx.user.id,
            case_id=record_a.case_id,
            entity_type="fingerprint_comparison",
            entity_code=record_a.record_code,
            action="FINGERPRINT_COMPARISON_CREATED",
            ip_address=ip_address,
            details={
                "comparison_id": str(comparison.id),
                "record_a_id": str(record_a.id),
                "record_b_id": str(record_b.id),
                "comparison_outcome": payload.comparison_outcome,
            },
        )
        db.commit()
        db.refresh(comparison)
        return FingerprintComparisonOut.model_validate(comparison)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database failure creating fingerprint comparison")
        raise BiometricsPersistenceError("Failed to create fingerprint comparison.") from exc


def list_fingerprint_comparisons(
    db: Session,
    *,
    fingerprint_id: uuid.UUID,
    auth_ctx: AuthContext,
) -> FingerprintComparisonListResponse:
    """List append-only manual comparisons involving an accessible fingerprint record."""
    record = _get_accessible_fingerprint(
        db,
        fingerprint_id=fingerprint_id,
        auth_ctx=auth_ctx,
    )
    rows = (
        db.execute(
            select(FingerprintComparison)
            .where(
                or_(
                    FingerprintComparison.record_a_id == record.id,
                    FingerprintComparison.record_b_id == record.id,
                )
            )
            .order_by(FingerprintComparison.compared_at.desc())
        )
        .scalars()
        .all()
    )
    return FingerprintComparisonListResponse(
        fingerprint_id=record.id,
        items=[FingerprintComparisonOut.model_validate(r) for r in rows],
        total=len(rows),
    )


# =============================================================================
# DNA Records, Laboratory Reports, Profiles & Manual Comparisons (Task 3.5)
# =============================================================================


@dataclass(frozen=True)
class DnaLabReportDownloadPrepared:
    """Validated metadata and storage coordinates for streaming a DNA lab report."""

    report_id: uuid.UUID
    storage_object_key: str
    mime_type: str
    file_size_bytes: int
    content_disposition: str


def _allocate_dna_code(db: Session) -> str:
    seq_val = int(
        db.execute(text("SELECT nextval('public.seq_dna_code')")).scalar_one()
    )
    return f"TE-DNA-{seq_val:04d}"


def _get_accessible_dna_record(
    db: Session,
    *,
    dna_id: uuid.UUID,
    auth_ctx: AuthContext,
) -> DnaRecord:
    record = db.execute(
        select(DnaRecord).where(
            DnaRecord.id == dna_id,
            DnaRecord.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if record is None:
        raise BiometricsNotFoundError("DNA record was not found.")
    _assert_case_access(db, case_id=record.case_id, auth_ctx=auth_ctx)
    return record


def create_dna_record(
    db: Session,
    *,
    payload: DnaRecordCreateRequest,
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> DnaRecordOut:
    """Create a biological DNA sample record with sequence-allocated TE-DNA-NNNN code."""
    _require_writable_account(auth_ctx)
    case_obj = _assert_case_access(db, case_id=payload.case_id, auth_ctx=auth_ctx)

    if payload.evidence_id is not None:
        evidence = db.execute(
            select(EvidenceItem).where(
                EvidenceItem.id == payload.evidence_id,
                EvidenceItem.deleted_at.is_(None),
            )
        ).scalar_one_or_none()
        if evidence is None:
            raise BiometricsNotFoundError("Referenced evidence item was not found.")
        if evidence.case_id != case_obj.id:
            raise BiometricsValidationError(
                "Referenced evidence item does not belong to the specified case."
            )

    try:
        record_code = _allocate_dna_code(db)
        record = DnaRecord(
            record_code=record_code,
            case_id=case_obj.id,
            evidence_id=payload.evidence_id,
            sample_type=payload.sample_type,
            collection_location=payload.collection_location,
            collection_datetime=payload.collection_datetime,
            collected_by=payload.collected_by,
            laboratory_name=payload.laboratory_name,
            laboratory_ref_number=payload.laboratory_ref_number,
            description=payload.description,
            report_status="Awaiting Laboratory Results",
            created_by_id=auth_ctx.user.id,
        )
        db.add(record)
        db.flush()

        record_audit_event(
            db,
            actor_id=auth_ctx.user.id,
            case_id=case_obj.id,
            entity_type="dna_record",
            entity_code=record.record_code,
            action="DNA_RECORD_CREATED",
            ip_address=ip_address,
            details={
                "dna_record_id": str(record.id),
                "sample_type": record.sample_type,
                "evidence_id": str(payload.evidence_id) if payload.evidence_id else None,
            },
        )
        db.commit()
        db.refresh(record)
        return DnaRecordOut.model_validate(record)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database failure creating DNA record")
        raise BiometricsPersistenceError("Failed to create DNA record.") from exc


def list_dna_records(
    db: Session,
    *,
    auth_ctx: AuthContext,
    page: int = 1,
    page_size: int = 20,
    case_id: uuid.UUID | None = None,
    sample_type: DnaSampleType | None = None,
    report_status: DnaReportStatus | None = None,
    search: str | None = None,
) -> DnaRecordListResponse:
    """List active DNA records scoped by case-level authorization."""
    stmt = (
        select(DnaRecord)
        .join(Case, Case.id == DnaRecord.case_id)
        .where(
            DnaRecord.deleted_at.is_(None),
            Case.deleted_at.is_(None),
        )
    )
    if not _is_administrator(auth_ctx):
        assigned_cases = select(CaseAssignment.case_id).where(
            CaseAssignment.user_id == auth_ctx.user.id,
            CaseAssignment.revoked_at.is_(None),
        )
        stmt = stmt.where(DnaRecord.case_id.in_(assigned_cases))

    if case_id is not None:
        if not _is_administrator(auth_ctx):
            _assert_case_access(db, case_id=case_id, auth_ctx=auth_ctx)
        stmt = stmt.where(DnaRecord.case_id == case_id)
    if sample_type is not None:
        stmt = stmt.where(DnaRecord.sample_type == sample_type)
    if report_status is not None:
        stmt = stmt.where(DnaRecord.report_status == report_status)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                DnaRecord.record_code.ilike(pattern),
                DnaRecord.laboratory_name.ilike(pattern),
                DnaRecord.laboratory_ref_number.ilike(pattern),
                DnaRecord.description.ilike(pattern),
            )
        )

    total = int(
        db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    )
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    offset = (page - 1) * page_size
    rows = (
        db.execute(
            stmt.order_by(DnaRecord.created_at.desc())
            .offset(offset)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return DnaRecordListResponse(
        items=[DnaRecordOut.model_validate(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def get_dna_record(
    db: Session,
    *,
    dna_id: uuid.UUID,
    auth_ctx: AuthContext,
) -> DnaRecordDetailOut:
    """Retrieve a DNA record with its active laboratory reports and profile summaries."""
    record = _get_accessible_dna_record(db, dna_id=dna_id, auth_ctx=auth_ctx)
    reports = (
        db.execute(
            select(DnaLabReport)
            .where(
                DnaLabReport.dna_record_id == record.id,
                DnaLabReport.deleted_at.is_(None),
            )
            .order_by(DnaLabReport.uploaded_at.desc())
        )
        .scalars()
        .all()
    )
    profiles = (
        db.execute(
            select(DnaProfile)
            .where(
                DnaProfile.dna_record_id == record.id,
                DnaProfile.deleted_at.is_(None),
            )
            .order_by(DnaProfile.created_at.desc())
        )
        .scalars()
        .all()
    )
    base = DnaRecordOut.model_validate(record)
    return DnaRecordDetailOut(
        **base.model_dump(),
        lab_reports=[DnaLabReportOut.model_validate(r) for r in reports],
        profiles=[DnaProfileOut.model_validate(p) for p in profiles],
    )


def update_dna_record(
    db: Session,
    *,
    dna_id: uuid.UUID,
    payload: DnaRecordUpdateRequest,
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> DnaRecordOut:
    """Update only allowlisted descriptive/lab metadata fields for a DNA record."""
    _require_writable_account(auth_ctx)
    record = _get_accessible_dna_record(db, dna_id=dna_id, auth_ctx=auth_ctx)

    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise BiometricsValidationError("No updatable DNA record fields were provided.")

    changed_fields: list[str] = []
    for field_name in (
        "sample_type",
        "collection_location",
        "collected_by",
        "laboratory_name",
        "laboratory_ref_number",
        "description",
        "report_status",
    ):
        if field_name in updates:
            setattr(record, field_name, updates[field_name])
            changed_fields.append(field_name)

    try:
        record_audit_event(
            db,
            actor_id=auth_ctx.user.id,
            case_id=record.case_id,
            entity_type="dna_record",
            entity_code=record.record_code,
            action="DNA_RECORD_UPDATED",
            ip_address=ip_address,
            details={
                "dna_record_id": str(record.id),
                "changed_fields": changed_fields,
            },
        )
        db.commit()
        db.refresh(record)
        return DnaRecordOut.model_validate(record)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database failure updating DNA record %s", dna_id)
        raise BiometricsPersistenceError("Failed to update DNA record.") from exc


def soft_delete_dna_record(
    db: Session,
    *,
    dna_id: uuid.UUID,
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> DnaRecordDeleteResponse:
    """Audited soft-delete of a DNA record."""
    _require_writable_account(auth_ctx)
    record = _get_accessible_dna_record(db, dna_id=dna_id, auth_ctx=auth_ctx)

    now = datetime.now(timezone.utc)
    record.deleted_at = now
    record.deleted_by_id = auth_ctx.user.id

    try:
        record_audit_event(
            db,
            actor_id=auth_ctx.user.id,
            case_id=record.case_id,
            entity_type="dna_record",
            entity_code=record.record_code,
            action="DNA_RECORD_SOFT_DELETED",
            ip_address=ip_address,
            details={"dna_record_id": str(record.id)},
        )
        db.commit()
        db.refresh(record)
        return DnaRecordDeleteResponse(
            id=record.id,
            record_code=record.record_code,
            deleted_at=record.deleted_at,
            deleted_by_id=record.deleted_by_id,
        )
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database failure soft-deleting DNA record %s", dna_id)
        raise BiometricsPersistenceError("Failed to soft-delete DNA record.") from exc


def upload_dna_lab_report(
    db: Session,
    *,
    dna_id: uuid.UUID,
    storage: StorageBackend,
    file_stream: BinaryIO,
    raw_filename: str | None,
    report_title: str,
    laboratory_name: str,
    laboratory_ref_number: str | None = None,
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> DnaLabReportOut:
    """Upload and seal a PDF laboratory DNA report under biometrics/dna_reports/."""
    _require_writable_account(auth_ctx)
    record = _get_accessible_dna_record(db, dna_id=dna_id, auth_ctx=auth_ctx)

    clean_title = (report_title or "").strip()
    clean_lab = (laboratory_name or "").strip()
    if not clean_title or len(clean_title) > 255:
        raise BiometricsValidationError("report_title is required (max 255 chars).")
    if not clean_lab or len(clean_lab) > 180:
        raise BiometricsValidationError("laboratory_name is required (max 180 chars).")
    clean_ref = (laboratory_ref_number or "").strip() or None
    if clean_ref and len(clean_ref) > 120:
        raise BiometricsValidationError("laboratory_ref_number exceeds 120 chars.")

    safe_filename = sanitize_original_filename(raw_filename)
    ext = extract_safe_extension(safe_filename)
    if ext != "pdf":
        raise BiometricsValidationError(
            "Only PDF laboratory reports (.pdf) are supported."
        )

    staged: StagedUpload | None = None
    finalized_key: str | None = None
    try:
        max_bytes = get_max_evidence_upload_bytes()
        try:
            staged = storage.stage_upload(file_stream, max_bytes=max_bytes)
        except StoragePayloadTooLargeError as exc:
            raise BiometricsPayloadTooLargeError(str(exc)) from exc
        except StorageEmptyFileError as exc:
            raise BiometricsValidationError("Laboratory report file cannot be empty.") from exc

        try:
            _ev_type, canonical_mime = validate_file_signature(ext, staged)
        except EvidenceValidationError as exc:
            raise BiometricsValidationError(str(exc)) from exc

        report_id = uuid.uuid4()
        object_key = f"biometrics/dna_reports/{record.case_id}/{record.id}_{report_id}.{ext}"

        try:
            storage.finalize_staged(staged, object_key)
            finalized_key = object_key
        except StorageObjectExistsError as exc:
            raise BiometricsConflictError("Laboratory report object already exists in vault.") from exc
        except StorageError as exc:
            raise BiometricsPersistenceError("Failed to store DNA laboratory report.") from exc

        report = DnaLabReport(
            id=report_id,
            dna_record_id=record.id,
            case_id=record.case_id,
            report_title=clean_title,
            laboratory_name=clean_lab,
            laboratory_ref_number=clean_ref,
            original_filename=safe_filename,
            mime_type=canonical_mime,
            file_size_bytes=staged.file_size_bytes,
            sha256_hash=staged.sha256_hash,
            storage_backend=storage.backend_name,
            storage_object_key=object_key,
            uploaded_by_id=auth_ctx.user.id,
        )
        try:
            db.add(report)
            if record.report_status == "Awaiting Laboratory Results":
                record.report_status = "Report Received"
            db.flush()
            record_audit_event(
                db,
                actor_id=auth_ctx.user.id,
                case_id=record.case_id,
                entity_type="dna_lab_report",
                entity_code=record.record_code,
                action="DNA_LAB_REPORT_UPLOADED",
                ip_address=ip_address,
                details={
                    "report_id": str(report.id),
                    "dna_record_id": str(record.id),
                    "file_size_bytes": staged.file_size_bytes,
                },
            )
            db.commit()
            db.refresh(report)
            return DnaLabReportOut.model_validate(report)
        except SQLAlchemyError as exc:
            db.rollback()
            if finalized_key is not None:
                storage.delete_uncommitted_object(finalized_key)
            logger.exception("Database failure persisting DNA lab report")
            raise BiometricsPersistenceError("Failed to persist DNA laboratory report.") from exc
    finally:
        storage.cleanup_staged(staged)


def list_dna_lab_reports(
    db: Session,
    *,
    dna_id: uuid.UUID,
    auth_ctx: AuthContext,
) -> DnaLabReportListResponse:
    """List active laboratory reports for an accessible DNA record."""
    record = _get_accessible_dna_record(db, dna_id=dna_id, auth_ctx=auth_ctx)
    rows = (
        db.execute(
            select(DnaLabReport)
            .where(
                DnaLabReport.dna_record_id == record.id,
                DnaLabReport.deleted_at.is_(None),
            )
            .order_by(DnaLabReport.uploaded_at.desc())
        )
        .scalars()
        .all()
    )
    return DnaLabReportListResponse(
        dna_record_id=record.id,
        items=[DnaLabReportOut.model_validate(r) for r in rows],
        total=len(rows),
    )


def _get_accessible_dna_lab_report(
    db: Session,
    *,
    report_id: uuid.UUID,
    auth_ctx: AuthContext,
) -> tuple[DnaLabReport, DnaRecord]:
    report = db.execute(
        select(DnaLabReport).where(
            DnaLabReport.id == report_id,
            DnaLabReport.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if report is None:
        raise BiometricsNotFoundError("DNA laboratory report was not found.")
    dna_record = _get_accessible_dna_record(
        db,
        dna_id=report.dna_record_id,
        auth_ctx=auth_ctx,
    )
    return report, dna_record


def get_dna_lab_report(
    db: Session,
    *,
    report_id: uuid.UUID,
    auth_ctx: AuthContext,
) -> DnaLabReportOut:
    """Retrieve metadata for a single accessible DNA laboratory report."""
    report, _dna = _get_accessible_dna_lab_report(
        db,
        report_id=report_id,
        auth_ctx=auth_ctx,
    )
    return DnaLabReportOut.model_validate(report)


def prepare_dna_lab_report_download(
    db: Session,
    *,
    report_id: uuid.UUID,
    storage: StorageBackend,
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> DnaLabReportDownloadPrepared:
    """Authorize, audit, and prepare a DNA laboratory PDF report for streaming download."""
    report, dna_record = _get_accessible_dna_lab_report(
        db,
        report_id=report_id,
        auth_ctx=auth_ctx,
    )
    if not storage.exists(report.storage_object_key):
        raise BiometricsStorageMissingError(
            "DNA laboratory report file was not found in vault storage."
        )

    try:
        record_audit_event(
            db,
            actor_id=auth_ctx.user.id,
            case_id=report.case_id,
            entity_type="dna_lab_report",
            entity_code=dna_record.record_code,
            action="DNA_LAB_REPORT_DOWNLOAD_REQUESTED",
            ip_address=ip_address,
            details={
                "report_id": str(report.id),
                "dna_record_id": str(dna_record.id),
            },
        )
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise BiometricsPersistenceError("Failed to log DNA report download.") from exc

    return DnaLabReportDownloadPrepared(
        report_id=report.id,
        storage_object_key=report.storage_object_key,
        mime_type=report.mime_type,
        file_size_bytes=report.file_size_bytes,
        content_disposition=build_content_disposition(report.original_filename),
    )


def create_dna_profile(
    db: Session,
    *,
    dna_id: uuid.UUID,
    payload: DnaProfileCreateRequest,
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> DnaProfileOut:
    """Record a structured DNA profile summary (no raw STR alleles/vectors)."""
    _require_writable_account(auth_ctx)
    record = _get_accessible_dna_record(db, dna_id=dna_id, auth_ctx=auth_ctx)

    if payload.lab_report_id is not None:
        report = db.execute(
            select(DnaLabReport).where(
                DnaLabReport.id == payload.lab_report_id,
                DnaLabReport.deleted_at.is_(None),
            )
        ).scalar_one_or_none()
        if report is None:
            raise BiometricsNotFoundError("Referenced DNA laboratory report was not found.")
        if report.dna_record_id != record.id or report.case_id != record.case_id:
            raise BiometricsValidationError(
                "Referenced laboratory report must belong to the same DNA record and case."
            )

    profile = DnaProfile(
        id=uuid.uuid4(),
        dna_record_id=record.id,
        lab_report_id=payload.lab_report_id,
        case_id=record.case_id,
        profile_label=payload.profile_label,
        profile_type=payload.profile_type,
        laboratory_ref_number=payload.laboratory_ref_number,
        examiner_summary=payload.examiner_summary,
        review_status="Pending Review",
        created_by_id=auth_ctx.user.id,
    )
    try:
        db.add(profile)
        db.flush()
        record_audit_event(
            db,
            actor_id=auth_ctx.user.id,
            case_id=record.case_id,
            entity_type="dna_profile",
            entity_code=record.record_code,
            action="DNA_PROFILE_CREATED",
            ip_address=ip_address,
            details={
                "profile_id": str(profile.id),
                "dna_record_id": str(record.id),
                "profile_type": payload.profile_type,
            },
        )
        db.commit()
        db.refresh(profile)
        return DnaProfileOut.model_validate(profile)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database failure creating DNA profile")
        raise BiometricsPersistenceError("Failed to create DNA profile summary.") from exc


def list_dna_profiles(
    db: Session,
    *,
    dna_id: uuid.UUID,
    auth_ctx: AuthContext,
) -> DnaProfileListResponse:
    """List active DNA profile summaries for an accessible DNA record."""
    record = _get_accessible_dna_record(db, dna_id=dna_id, auth_ctx=auth_ctx)
    rows = (
        db.execute(
            select(DnaProfile)
            .where(
                DnaProfile.dna_record_id == record.id,
                DnaProfile.deleted_at.is_(None),
            )
            .order_by(DnaProfile.created_at.desc())
        )
        .scalars()
        .all()
    )
    return DnaProfileListResponse(
        dna_record_id=record.id,
        items=[DnaProfileOut.model_validate(r) for r in rows],
        total=len(rows),
    )


def create_dna_manual_comparison(
    db: Session,
    *,
    payload: DnaManualComparisonCreateRequest,
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> DnaManualComparisonOut:
    """Append an immutable manual comparison between two same-case DNA profiles."""
    _require_writable_account(auth_ctx)
    if payload.profile_a_id == payload.profile_b_id:
        raise BiometricsValidationError("Cannot compare a DNA profile with itself.")

    profile_a = db.execute(
        select(DnaProfile).where(
            DnaProfile.id == payload.profile_a_id,
            DnaProfile.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if profile_a is None:
        raise BiometricsNotFoundError("First DNA profile was not found.")

    _assert_case_access(db, case_id=profile_a.case_id, auth_ctx=auth_ctx)

    profile_b = db.execute(
        select(DnaProfile).where(
            DnaProfile.id == payload.profile_b_id,
            DnaProfile.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if profile_b is None:
        raise BiometricsNotFoundError("Second DNA profile was not found.")

    if profile_b.case_id != profile_a.case_id:
        raise BiometricsValidationError(
            "Both DNA profiles must belong to the same investigation case."
        )

    dna_rec_a = _get_accessible_dna_record(
        db,
        dna_id=profile_a.dna_record_id,
        auth_ctx=auth_ctx,
    )

    comparison = DnaManualComparison(
        id=uuid.uuid4(),
        case_id=profile_a.case_id,
        profile_a_id=profile_a.id,
        profile_b_id=profile_b.id,
        compared_by_id=auth_ctx.user.id,
        comparison_outcome=payload.comparison_outcome,
        observations=payload.observations,
        review_status=payload.review_status,
    )
    try:
        db.add(comparison)
        db.flush()
        record_audit_event(
            db,
            actor_id=auth_ctx.user.id,
            case_id=profile_a.case_id,
            entity_type="dna_manual_comparison",
            entity_code=dna_rec_a.record_code,
            action="DNA_MANUAL_COMPARISON_CREATED",
            ip_address=ip_address,
            details={
                "comparison_id": str(comparison.id),
                "profile_a_id": str(profile_a.id),
                "profile_b_id": str(profile_b.id),
                "comparison_outcome": payload.comparison_outcome,
            },
        )
        db.commit()
        db.refresh(comparison)
        return DnaManualComparisonOut.model_validate(comparison)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database failure creating DNA manual comparison")
        raise BiometricsPersistenceError("Failed to create DNA manual comparison.") from exc


def list_dna_manual_comparisons(
    db: Session,
    *,
    dna_id: uuid.UUID,
    auth_ctx: AuthContext,
) -> DnaManualComparisonListResponse:
    """List append-only manual comparisons involving profiles of an accessible DNA record."""
    record = _get_accessible_dna_record(db, dna_id=dna_id, auth_ctx=auth_ctx)
    profile_ids = (
        db.execute(
            select(DnaProfile.id).where(
                DnaProfile.dna_record_id == record.id,
                DnaProfile.deleted_at.is_(None),
            )
        )
        .scalars()
        .all()
    )
    if not profile_ids:
        return DnaManualComparisonListResponse(dna_record_id=record.id, items=[], total=0)

    rows = (
        db.execute(
            select(DnaManualComparison)
            .where(
                or_(
                    DnaManualComparison.profile_a_id.in_(profile_ids),
                    DnaManualComparison.profile_b_id.in_(profile_ids),
                )
            )
            .order_by(DnaManualComparison.compared_at.desc())
        )
        .scalars()
        .all()
    )
    return DnaManualComparisonListResponse(
        dna_record_id=record.id,
        items=[DnaManualComparisonOut.model_validate(r) for r in rows],
        total=len(rows),
    )
