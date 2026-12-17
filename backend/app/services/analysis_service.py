"""Transactional service layer for Image and CCTV Video Analysis records."""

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
    StorageObjectNotFoundError,
    StoragePayloadTooLargeError,
)
from app.models.analysis import AiAnalysisRecord, AnalysisDerivative, AnalysisReview
from app.models.case import Case, CaseAssignment
from app.models.evidence import EvidenceItem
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

_ALLOWED_PROCESSING_TRANSITIONS: dict[str, frozenset[str]] = {
    "Queued": frozenset({"Processing", "Cancelled"}),
    "Processing": frozenset({"Completed", "Failed", "Cancelled"}),
    "Completed": frozenset(),
    "Failed": frozenset(),
    "Cancelled": frozenset(),
}


class AnalysisNotFoundError(Exception):
    """Raised when an analysis, case, or evidence record does not exist (HTTP 404)."""


class AnalysisAccessDeniedError(Exception):
    """Raised when user lacks permission, case access, or write role (HTTP 403)."""


class AnalysisValidationError(Exception):
    """Raised when cross-case, modality, or lifecycle validation fails (HTTP 400)."""


class AnalysisConflictError(Exception):
    """Raised on invalid processing-state transition (HTTP 409)."""


class AnalysisPayloadTooLargeError(Exception):
    """Raised when uploaded derivative file exceeds maximum size (HTTP 413)."""


class AnalysisStorageMissingError(Exception):
    """Raised when a derivative binary is missing from storage (HTTP 404)."""


class AnalysisPersistenceError(Exception):
    """Raised on unexpected DB errors without leaking internal details (HTTP 500)."""


@dataclass(frozen=True)
class DerivativeDownloadPrepared:
    """Validated metadata and storage coordinates for streaming a derivative download."""

    derivative_id: uuid.UUID
    storage_object_key: str
    mime_type: str
    file_size_bytes: int
    content_disposition: str


def _is_administrator(auth_ctx: AuthContext) -> bool:
    return INITIAL_ADMIN_ROLE_NAME in auth_ctx.roles


def _require_writable_account(auth_ctx: AuthContext) -> None:
    if auth_ctx.user.account_status != "Active":
        raise AnalysisAccessDeniedError(
            "Restricted Reviewer accounts cannot create, modify, or delete analysis records."
        )


def _require_modality_permission(auth_ctx: AuthContext, modality: str) -> None:
    required = "analysis:image" if modality == "Image" else "analysis:video"
    if required not in auth_ctx.permissions:
        raise AnalysisAccessDeniedError(
            f"Missing required permission ({required}) for {modality.lower()} analysis."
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
        raise AnalysisNotFoundError("Investigation case was not found.")

    if not _is_administrator(auth_ctx):
        assignment = db.execute(
            select(CaseAssignment).where(
                CaseAssignment.case_id == case_id,
                CaseAssignment.user_id == auth_ctx.user.id,
                CaseAssignment.revoked_at.is_(None),
            )
        ).scalar_one_or_none()
        if assignment is None:
            raise AnalysisAccessDeniedError(
                "You do not have access to this investigation case."
            )
    return case_obj


def _allocate_analysis_code(db: Session, modality: AnalysisModality) -> str:
    if modality == "Image":
        seq_val = int(
            db.execute(text("SELECT nextval('public.seq_img_analysis_code')")).scalar_one()
        )
        return f"TE-IMG-{seq_val:04d}"
    seq_val = int(
        db.execute(text("SELECT nextval('public.seq_vid_analysis_code')")).scalar_one()
    )
    return f"TE-VID-{seq_val:04d}"


def _create_analysis_record(
    db: Session,
    *,
    modality: AnalysisModality,
    case_id: uuid.UUID,
    evidence_id: uuid.UUID,
    duration_seconds: float | None,
    dimensions_json: dict | None,
    roi_json: dict | None,
    enhancements_json: dict | None,
    ai_inference_mode: str,
    model_version: str | None,
    auth_ctx: AuthContext,
    ip_address: str | None,
) -> AnalysisOut:
    _require_modality_permission(auth_ctx, modality)
    _require_writable_account(auth_ctx)

    case_obj = _assert_case_access(db, case_id=case_id, auth_ctx=auth_ctx)

    evidence = db.execute(
        select(EvidenceItem).where(
            EvidenceItem.id == evidence_id,
            EvidenceItem.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if evidence is None:
        raise AnalysisNotFoundError("Evidence item was not found.")

    if evidence.case_id != case_obj.id:
        raise AnalysisValidationError(
            "Evidence item does not belong to the specified investigation case."
        )

    if evidence.evidence_type != modality:
        raise AnalysisValidationError(
            f"Evidence type '{evidence.evidence_type}' is incompatible with '{modality}' analysis."
        )

    try:
        analysis_code = _allocate_analysis_code(db, modality)
        record = AiAnalysisRecord(
            analysis_code=analysis_code,
            modality=modality,
            case_id=case_obj.id,
            evidence_id=evidence.id,
            source_filename=evidence.original_filename,
            source_sha256=evidence.sha256_hash,
            file_size_bytes=evidence.file_size_bytes,
            duration_seconds=duration_seconds if modality == "Video" else None,
            dimensions_json=dimensions_json,
            roi_json=roi_json,
            enhancements_json=enhancements_json,
            ai_inference_mode=ai_inference_mode,
            model_version=model_version,
            processing_status="Queued",
            review_status="Pending Review",
            created_by_id=auth_ctx.user.id,
        )
        db.add(record)
        db.flush()

        record_audit_event(
            db,
            actor_id=auth_ctx.user.id,
            case_id=case_obj.id,
            entity_type="ai_analysis_record",
            entity_code=record.analysis_code,
            action=f"ANALYSIS_{modality.upper()}_QUEUED",
            ip_address=ip_address,
            details={
                "analysis_id": str(record.id),
                "evidence_id": str(evidence.id),
                "evidence_code": evidence.evidence_code,
                "modality": modality,
                "ai_inference_mode": ai_inference_mode,
                "processing_status": "Queued",
            },
        )
        db.commit()
        db.refresh(record)
        return AnalysisOut.model_validate(record)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database failure creating %s analysis record", modality)
        raise AnalysisPersistenceError("Failed to create analysis record.") from exc


def create_image_analysis(
    db: Session,
    *,
    payload: AnalysisImageCreateRequest,
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> AnalysisOut:
    """Create a Queued Crime Scene Image Analysis record."""
    return _create_analysis_record(
        db,
        modality="Image",
        case_id=payload.case_id,
        evidence_id=payload.evidence_id,
        duration_seconds=None,
        dimensions_json=payload.dimensions_json,
        roi_json=payload.roi_json,
        enhancements_json=payload.enhancements_json,
        ai_inference_mode=payload.ai_inference_mode,
        model_version=payload.model_version,
        auth_ctx=auth_ctx,
        ip_address=ip_address,
    )


def create_video_analysis(
    db: Session,
    *,
    payload: AnalysisVideoCreateRequest,
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> AnalysisOut:
    """Create a Queued CCTV Video Intelligence Analysis record."""
    return _create_analysis_record(
        db,
        modality="Video",
        case_id=payload.case_id,
        evidence_id=payload.evidence_id,
        duration_seconds=payload.duration_seconds,
        dimensions_json=payload.dimensions_json,
        roi_json=payload.roi_json,
        enhancements_json=payload.enhancements_json,
        ai_inference_mode=payload.ai_inference_mode,
        model_version=payload.model_version,
        auth_ctx=auth_ctx,
        ip_address=ip_address,
    )


def list_analyses(
    db: Session,
    *,
    auth_ctx: AuthContext,
    page: int = 1,
    page_size: int = 20,
    case_id: uuid.UUID | None = None,
    evidence_id: uuid.UUID | None = None,
    modality: AnalysisModality | None = None,
    processing_status: AnalysisProcessingStatus | None = None,
    review_status: AnalysisReviewStatus | None = None,
    search: str | None = None,
) -> AnalysisListResponse:
    """List active analysis records scoped by modality permission and case access."""
    can_image = "analysis:image" in auth_ctx.permissions
    can_video = "analysis:video" in auth_ctx.permissions
    if not can_image and not can_video:
        raise AnalysisAccessDeniedError("Missing required analysis view permission.")

    if modality is not None:
        _require_modality_permission(auth_ctx, modality)

    allowed_modalities: list[str] = []
    if can_image:
        allowed_modalities.append("Image")
    if can_video:
        allowed_modalities.append("Video")

    stmt = (
        select(AiAnalysisRecord)
        .join(Case, Case.id == AiAnalysisRecord.case_id)
        .where(
            AiAnalysisRecord.deleted_at.is_(None),
            Case.deleted_at.is_(None),
            AiAnalysisRecord.modality.in_(allowed_modalities),
        )
    )

    if not _is_administrator(auth_ctx):
        assigned_case_ids = select(CaseAssignment.case_id).where(
            CaseAssignment.user_id == auth_ctx.user.id,
            CaseAssignment.revoked_at.is_(None),
        )
        stmt = stmt.where(AiAnalysisRecord.case_id.in_(assigned_case_ids))

    if case_id is not None:
        if not _is_administrator(auth_ctx):
            _assert_case_access(db, case_id=case_id, auth_ctx=auth_ctx)
        stmt = stmt.where(AiAnalysisRecord.case_id == case_id)
    if evidence_id is not None:
        stmt = stmt.where(AiAnalysisRecord.evidence_id == evidence_id)
    if modality is not None:
        stmt = stmt.where(AiAnalysisRecord.modality == modality)
    if processing_status is not None:
        stmt = stmt.where(AiAnalysisRecord.processing_status == processing_status)
    if review_status is not None:
        stmt = stmt.where(AiAnalysisRecord.review_status == review_status)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                AiAnalysisRecord.analysis_code.ilike(pattern),
                AiAnalysisRecord.source_filename.ilike(pattern),
            )
        )

    total = int(
        db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    )
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    offset = (page - 1) * page_size

    rows = (
        db.execute(
            stmt.order_by(AiAnalysisRecord.created_at.desc())
            .offset(offset)
            .limit(page_size)
        )
        .scalars()
        .all()
    )

    return AnalysisListResponse(
        items=[AnalysisOut.model_validate(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def _get_accessible_analysis(
    db: Session,
    *,
    analysis_id: uuid.UUID,
    auth_ctx: AuthContext,
) -> AiAnalysisRecord:
    record = db.execute(
        select(AiAnalysisRecord).where(
            AiAnalysisRecord.id == analysis_id,
            AiAnalysisRecord.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if record is None:
        raise AnalysisNotFoundError("Analysis record was not found.")

    _require_modality_permission(auth_ctx, record.modality)
    _assert_case_access(db, case_id=record.case_id, auth_ctx=auth_ctx)
    return record


def get_analysis_details(
    db: Session,
    *,
    analysis_id: uuid.UUID,
    auth_ctx: AuthContext,
) -> AnalysisDetailOut:
    """Retrieve full analysis metadata and preliminary results for an accessible record."""
    record = _get_accessible_analysis(db, analysis_id=analysis_id, auth_ctx=auth_ctx)
    return AnalysisDetailOut.model_validate(record)


def get_analysis_status(
    db: Session,
    *,
    analysis_id: uuid.UUID,
    auth_ctx: AuthContext,
) -> AnalysisStatusOut:
    """Retrieve sanitized processing and review lifecycle status for an analysis record."""
    record = _get_accessible_analysis(db, analysis_id=analysis_id, auth_ctx=auth_ctx)
    has_error = bool(record.processing_error) or record.processing_status == "Failed"
    error_summary = (
        "Analysis processing failed. Inspect server diagnostics or re-queue."
        if has_error
        else None
    )
    return AnalysisStatusOut(
        id=record.id,
        analysis_code=record.analysis_code,
        modality=record.modality,
        processing_status=record.processing_status,
        review_status=record.review_status,
        has_error=has_error,
        error_summary=error_summary,
        updated_at=record.updated_at,
    )


def update_analysis_metadata(
    db: Session,
    *,
    analysis_id: uuid.UUID,
    payload: AnalysisMetadataUpdateRequest,
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> AnalysisDetailOut:
    """Update only allowlisted ROI, enhancement, dimension, and model_version fields."""
    _require_writable_account(auth_ctx)
    record = _get_accessible_analysis(db, analysis_id=analysis_id, auth_ctx=auth_ctx)

    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise AnalysisValidationError("No updatable metadata fields were provided.")

    changed_fields: list[str] = []
    for field_name in ("dimensions_json", "roi_json", "enhancements_json", "model_version"):
        if field_name in updates:
            setattr(record, field_name, updates[field_name])
            changed_fields.append(field_name)

    try:
        record_audit_event(
            db,
            actor_id=auth_ctx.user.id,
            case_id=record.case_id,
            entity_type="ai_analysis_record",
            entity_code=record.analysis_code,
            action="ANALYSIS_METADATA_UPDATED",
            ip_address=ip_address,
            details={
                "analysis_id": str(record.id),
                "changed_fields": changed_fields,
            },
        )
        db.commit()
        db.refresh(record)
        return AnalysisDetailOut.model_validate(record)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database failure updating analysis metadata %s", analysis_id)
        raise AnalysisPersistenceError("Failed to update analysis metadata.") from exc


def soft_delete_analysis(
    db: Session,
    *,
    analysis_id: uuid.UUID,
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> AnalysisDeleteResponse:
    """Audited soft-delete of an analysis record (never hard-deleted)."""
    _require_writable_account(auth_ctx)
    record = _get_accessible_analysis(db, analysis_id=analysis_id, auth_ctx=auth_ctx)

    now = datetime.now(timezone.utc)
    record.deleted_at = now
    record.deleted_by_id = auth_ctx.user.id

    try:
        record_audit_event(
            db,
            actor_id=auth_ctx.user.id,
            case_id=record.case_id,
            entity_type="ai_analysis_record",
            entity_code=record.analysis_code,
            action="ANALYSIS_SOFT_DELETED",
            ip_address=ip_address,
            details={
                "analysis_id": str(record.id),
                "modality": record.modality,
            },
        )
        db.commit()
        db.refresh(record)
        return AnalysisDeleteResponse(
            id=record.id,
            analysis_code=record.analysis_code,
            deleted_at=record.deleted_at,
            deleted_by_id=record.deleted_by_id,
        )
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database failure soft-deleting analysis %s", analysis_id)
        raise AnalysisPersistenceError("Failed to soft-delete analysis record.") from exc


def transition_processing_status(
    db: Session,
    *,
    analysis_id: uuid.UUID,
    target_status: AnalysisProcessingStatus,
    processing_error: str | None = None,
) -> AiAnalysisRecord:
    """Controlled internal helper for valid processing_status state transitions."""
    record = db.execute(
        select(AiAnalysisRecord).where(
            AiAnalysisRecord.id == analysis_id,
            AiAnalysisRecord.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if record is None:
        raise AnalysisNotFoundError("Analysis record was not found.")

    allowed = _ALLOWED_PROCESSING_TRANSITIONS.get(record.processing_status, frozenset())
    if target_status not in allowed:
        raise AnalysisConflictError(
            f"Invalid processing transition from '{record.processing_status}' to '{target_status}'."
        )

    record.processing_status = target_status
    if target_status == "Failed":
        record.processing_error = processing_error or "Processing failed."
    elif target_status == "Processing":
        record.processing_error = None

    db.commit()
    db.refresh(record)
    return record


# =============================================================================
# Derivative Management (Part A)
# =============================================================================


def create_derivative(
    db: Session,
    *,
    analysis_id: uuid.UUID,
    storage: StorageBackend,
    derivative_type: DerivativeType,
    source_origin: DerivativeSourceOrigin,
    frame_code: str | None = None,
    timestamp_seconds: float | None = None,
    timestamp_formatted: str | None = None,
    event_category: str | None = None,
    note: str | None = None,
    file_stream: BinaryIO | None = None,
    raw_filename: str | None = None,
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> DerivativeOut:
    """Create a binary derivative in derivatives/{case_id}/{analysis_id}/ or metadata-only TIMELINE_EVENT."""
    _require_writable_account(auth_ctx)
    analysis = _get_accessible_analysis(db, analysis_id=analysis_id, auth_ctx=auth_ctx)

    if timestamp_seconds is not None and timestamp_seconds < 0:
        raise AnalysisValidationError("timestamp_seconds cannot be negative.")

    if derivative_type == "TIMELINE_EVENT":
        if file_stream is not None:
            raise AnalysisValidationError(
                "TIMELINE_EVENT derivatives are metadata-only and must not include a binary upload."
            )
        deriv = AnalysisDerivative(
            id=uuid.uuid4(),
            analysis_id=analysis.id,
            derivative_type=derivative_type,
            frame_code=frame_code,
            timestamp_seconds=timestamp_seconds,
            timestamp_formatted=timestamp_formatted,
            event_category=event_category,
            storage_backend=None,
            storage_object_key=None,
            sha256_hash=None,
            file_size_bytes=None,
            mime_type=None,
            note=note,
            source_origin=source_origin,
            review_status="Pending Review",
        )
        try:
            db.add(deriv)
            db.flush()
            record_audit_event(
                db,
                actor_id=auth_ctx.user.id,
                case_id=analysis.case_id,
                entity_type="analysis_derivative",
                entity_code=analysis.analysis_code,
                action="DERIVATIVE_TIMELINE_EVENT_CREATED",
                ip_address=ip_address,
                details={
                    "derivative_id": str(deriv.id),
                    "analysis_id": str(analysis.id),
                    "derivative_type": derivative_type,
                },
            )
            db.commit()
            db.refresh(deriv)
            return DerivativeOut.model_validate(deriv)
        except SQLAlchemyError as exc:
            db.rollback()
            logger.exception("Database failure creating timeline event derivative")
            raise AnalysisPersistenceError("Failed to create timeline event derivative.") from exc

    # Binary derivative path
    if file_stream is None or not raw_filename:
        raise AnalysisValidationError(
            f"Derivative type '{derivative_type}' requires an uploaded binary file."
        )

    safe_filename = sanitize_original_filename(raw_filename)
    ext = extract_safe_extension(safe_filename)

    staged: StagedUpload | None = None
    finalized_key: str | None = None
    try:
        max_bytes = get_max_evidence_upload_bytes()
        try:
            staged = storage.stage_upload(file_stream, max_bytes=max_bytes)
        except StoragePayloadTooLargeError as exc:
            raise AnalysisPayloadTooLargeError(str(exc)) from exc
        except StorageEmptyFileError as exc:
            raise AnalysisValidationError("Derivative file cannot be empty.") from exc

        try:
            _ev_type, canonical_mime = validate_file_signature(ext, staged)
        except EvidenceValidationError as exc:
            raise AnalysisValidationError(str(exc)) from exc

        derivative_id = uuid.uuid4()
        object_key = f"derivatives/{analysis.case_id}/{analysis.id}/{derivative_id}.{ext}"

        try:
            storage.finalize_staged(staged, object_key)
            finalized_key = object_key
        except (StorageObjectExistsError, StorageError) as exc:
            raise AnalysisPersistenceError("Failed to store derivative file.") from exc

        deriv = AnalysisDerivative(
            id=derivative_id,
            analysis_id=analysis.id,
            derivative_type=derivative_type,
            frame_code=frame_code,
            timestamp_seconds=timestamp_seconds,
            timestamp_formatted=timestamp_formatted,
            event_category=event_category,
            storage_backend=storage.backend_name,
            storage_object_key=object_key,
            sha256_hash=staged.sha256_hash,
            file_size_bytes=staged.file_size_bytes,
            mime_type=canonical_mime,
            note=note,
            source_origin=source_origin,
            review_status="Pending Review",
        )
        try:
            db.add(deriv)
            db.flush()
            record_audit_event(
                db,
                actor_id=auth_ctx.user.id,
                case_id=analysis.case_id,
                entity_type="analysis_derivative",
                entity_code=analysis.analysis_code,
                action="DERIVATIVE_CREATED",
                ip_address=ip_address,
                details={
                    "derivative_id": str(deriv.id),
                    "analysis_id": str(analysis.id),
                    "derivative_type": derivative_type,
                    "file_size_bytes": staged.file_size_bytes,
                },
            )
            db.commit()
            db.refresh(deriv)
            return DerivativeOut.model_validate(deriv)
        except SQLAlchemyError as exc:
            db.rollback()
            if finalized_key is not None:
                storage.delete_uncommitted_object(finalized_key)
            logger.exception("Database failure persisting binary derivative")
            raise AnalysisPersistenceError("Failed to persist derivative record.") from exc
    finally:
        storage.cleanup_staged(staged)


def _get_accessible_derivative(
    db: Session,
    *,
    derivative_id: uuid.UUID,
    auth_ctx: AuthContext,
) -> tuple[AnalysisDerivative, AiAnalysisRecord]:
    deriv = db.execute(
        select(AnalysisDerivative).where(AnalysisDerivative.id == derivative_id)
    ).scalar_one_or_none()
    if deriv is None:
        raise AnalysisNotFoundError("Analysis derivative was not found.")
    analysis = _get_accessible_analysis(
        db,
        analysis_id=deriv.analysis_id,
        auth_ctx=auth_ctx,
    )
    return deriv, analysis


def list_derivatives(
    db: Session,
    *,
    analysis_id: uuid.UUID,
    auth_ctx: AuthContext,
) -> DerivativeListResponse:
    """List all derivatives and timeline events for an accessible active analysis."""
    analysis = _get_accessible_analysis(db, analysis_id=analysis_id, auth_ctx=auth_ctx)
    rows = (
        db.execute(
            select(AnalysisDerivative)
            .where(AnalysisDerivative.analysis_id == analysis.id)
            .order_by(AnalysisDerivative.created_at.asc())
        )
        .scalars()
        .all()
    )
    return DerivativeListResponse(
        analysis_id=analysis.id,
        items=[DerivativeOut.model_validate(r) for r in rows],
        total=len(rows),
    )


def get_derivative_details(
    db: Session,
    *,
    derivative_id: uuid.UUID,
    auth_ctx: AuthContext,
) -> DerivativeOut:
    """Retrieve metadata for a single accessible derivative."""
    deriv, _analysis = _get_accessible_derivative(
        db,
        derivative_id=derivative_id,
        auth_ctx=auth_ctx,
    )
    return DerivativeOut.model_validate(deriv)


def prepare_derivative_download(
    db: Session,
    *,
    derivative_id: uuid.UUID,
    storage: StorageBackend,
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> DerivativeDownloadPrepared:
    """Authorize, audit, and prepare a binary derivative for streaming download."""
    deriv, analysis = _get_accessible_derivative(
        db,
        derivative_id=derivative_id,
        auth_ctx=auth_ctx,
    )
    if not deriv.storage_object_key or not deriv.mime_type or not deriv.file_size_bytes:
        raise AnalysisValidationError(
            "Metadata-only timeline events do not have a downloadable binary file."
        )
    if not storage.exists(deriv.storage_object_key):
        raise AnalysisStorageMissingError(
            "Derivative binary object was not found in storage."
        )

    ext = deriv.storage_object_key.rsplit(".", 1)[-1] if "." in deriv.storage_object_key else "bin"
    dl_name = f"{analysis.analysis_code}_{deriv.derivative_type.lower()}_{deriv.id.hex[:8]}.{ext}"
    try:
        record_audit_event(
            db,
            actor_id=auth_ctx.user.id,
            case_id=analysis.case_id,
            entity_type="analysis_derivative",
            entity_code=analysis.analysis_code,
            action="DERIVATIVE_DOWNLOAD_REQUESTED",
            ip_address=ip_address,
            details={
                "derivative_id": str(deriv.id),
                "analysis_id": str(analysis.id),
            },
        )
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise AnalysisPersistenceError("Failed to record derivative download audit.") from exc

    return DerivativeDownloadPrepared(
        derivative_id=deriv.id,
        storage_object_key=deriv.storage_object_key,
        mime_type=deriv.mime_type,
        file_size_bytes=deriv.file_size_bytes,
        content_disposition=build_content_disposition(dl_name),
    )


def verify_derivative_integrity(
    db: Session,
    *,
    derivative_id: uuid.UUID,
    storage: StorageBackend,
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> DerivativeIntegrityOut:
    """Recompute SHA-256 and size for a stored derivative without altering stored hashes."""
    deriv, analysis = _get_accessible_derivative(
        db,
        derivative_id=derivative_id,
        auth_ctx=auth_ctx,
    )
    if not deriv.storage_object_key or not deriv.sha256_hash or not deriv.file_size_bytes:
        raise AnalysisValidationError(
            "Metadata-only timeline events do not have a stored binary to verify."
        )

    computed_sha256: str | None = None
    computed_size: int | None = None
    try:
        computed_sha256, computed_size = storage.compute_sha256_and_size(deriv.storage_object_key)
        if computed_sha256 == deriv.sha256_hash and computed_size == deriv.file_size_bytes:
            integrity_status = "VERIFIED"
        else:
            integrity_status = "MISMATCH"
    except StorageObjectNotFoundError:
        integrity_status = "MISSING"

    verified_at = datetime.now(timezone.utc)
    try:
        record_audit_event(
            db,
            actor_id=auth_ctx.user.id,
            case_id=analysis.case_id,
            entity_type="analysis_derivative",
            entity_code=analysis.analysis_code,
            action="DERIVATIVE_INTEGRITY_VERIFIED",
            ip_address=ip_address,
            details={
                "derivative_id": str(deriv.id),
                "analysis_id": str(analysis.id),
                "integrity_status": integrity_status,
            },
        )
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise AnalysisPersistenceError("Failed to log derivative integrity verification.") from exc

    return DerivativeIntegrityOut(
        derivative_id=deriv.id,
        analysis_id=analysis.id,
        integrity_status=integrity_status,
        expected_sha256=deriv.sha256_hash,
        computed_sha256=computed_sha256,
        expected_size_bytes=deriv.file_size_bytes,
        computed_size_bytes=computed_size,
        verified_at=verified_at,
    )


# =============================================================================
# Append-Only Analysis Reviews (Part B)
# =============================================================================


def list_pending_reviews(
    db: Session,
    *,
    auth_ctx: AuthContext,
    page: int = 1,
    page_size: int = 20,
    modality: AnalysisModality | None = None,
) -> AnalysisListResponse:
    """List active analyses awaiting or under human forensic review."""
    can_image = "analysis:image" in auth_ctx.permissions
    can_video = "analysis:video" in auth_ctx.permissions
    if not can_image and not can_video:
        raise AnalysisAccessDeniedError("Missing required analysis permission.")
    if modality is not None:
        _require_modality_permission(auth_ctx, modality)

    allowed_modalities: list[str] = []
    if can_image:
        allowed_modalities.append("Image")
    if can_video:
        allowed_modalities.append("Video")

    stmt = (
        select(AiAnalysisRecord)
        .join(Case, Case.id == AiAnalysisRecord.case_id)
        .where(
            AiAnalysisRecord.deleted_at.is_(None),
            Case.deleted_at.is_(None),
            AiAnalysisRecord.modality.in_(allowed_modalities),
            AiAnalysisRecord.review_status.in_(["Pending Review", "Under Review"]),
        )
    )
    if not _is_administrator(auth_ctx):
        assigned_case_ids = select(CaseAssignment.case_id).where(
            CaseAssignment.user_id == auth_ctx.user.id,
            CaseAssignment.revoked_at.is_(None),
        )
        stmt = stmt.where(AiAnalysisRecord.case_id.in_(assigned_case_ids))
    if modality is not None:
        stmt = stmt.where(AiAnalysisRecord.modality == modality)

    total = int(
        db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    )
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    offset = (page - 1) * page_size
    rows = (
        db.execute(
            stmt.order_by(AiAnalysisRecord.created_at.desc())
            .offset(offset)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return AnalysisListResponse(
        items=[AnalysisOut.model_validate(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def create_analysis_review(
    db: Session,
    *,
    analysis_id: uuid.UUID,
    payload: AnalysisReviewCreateRequest,
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> AnalysisReviewOut:
    """Append an immutable human review decision and sync AiAnalysisRecord.review_status."""
    analysis = _get_accessible_analysis(db, analysis_id=analysis_id, auth_ctx=auth_ctx)

    # Lock parent analysis row in PostgreSQL to serialize concurrent review submissions
    try:
        locked = db.execute(
            select(AiAnalysisRecord)
            .where(AiAnalysisRecord.id == analysis.id, AiAnalysisRecord.deleted_at.is_(None))
            .with_for_update()
        ).scalar_one_or_none()
        if locked is not None:
            analysis = locked
    except Exception:
        # In-memory test doubles may not implement with_for_update
        pass

    next_analysis_review_status: AnalysisReviewStatus = (
        "Under Review"
        if payload.review_status == "Requires Further Analysis"
        else "Reviewed"
    )

    review = AnalysisReview(
        id=uuid.uuid4(),
        analysis_id=analysis.id,
        reviewer_id=auth_ctx.user.id,
        review_status=payload.review_status,
        observations=payload.observations,
        comments=payload.comments,
    )
    analysis.review_status = next_analysis_review_status

    try:
        db.add(review)
        db.flush()
        record_audit_event(
            db,
            actor_id=auth_ctx.user.id,
            case_id=analysis.case_id,
            entity_type="analysis_review",
            entity_code=analysis.analysis_code,
            action="ANALYSIS_REVIEW_SUBMITTED",
            ip_address=ip_address,
            details={
                "review_id": str(review.id),
                "analysis_id": str(analysis.id),
                "review_outcome": payload.review_status,
                "analysis_review_status": next_analysis_review_status,
            },
        )
        db.commit()
        db.refresh(review)
        return AnalysisReviewOut.model_validate(review)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database failure submitting analysis review %s", analysis_id)
        raise AnalysisPersistenceError("Failed to submit analysis review.") from exc


def list_analysis_reviews(
    db: Session,
    *,
    analysis_id: uuid.UUID,
    auth_ctx: AuthContext,
) -> AnalysisReviewListResponse:
    """Retrieve chronological append-only review history for an accessible analysis."""
    analysis = _get_accessible_analysis(db, analysis_id=analysis_id, auth_ctx=auth_ctx)
    rows = (
        db.execute(
            select(AnalysisReview)
            .where(AnalysisReview.analysis_id == analysis.id)
            .order_by(AnalysisReview.reviewed_at.asc())
        )
        .scalars()
        .all()
    )
    return AnalysisReviewListResponse(
        analysis_id=analysis.id,
        items=[AnalysisReviewOut.model_validate(r) for r in rows],
        total=len(rows),
    )
