"""Service layer for Investigation Reports, Immutable Versions, Reviews, and Exports."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import math
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from io import BytesIO
from typing import TYPE_CHECKING, Any, Literal

from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_max_evidence_upload_bytes
from app.core.rbac_catalog import INITIAL_ADMIN_ROLE_NAME
from app.core.storage import (
    StagedUpload,
    StorageBackend,
    StorageError,
    StorageObjectNotFoundError,
)
from app.models.analysis import AiAnalysisRecord
from app.models.biometrics import DnaRecord, FingerprintRecord
from app.models.case import Case, CaseAssignment
from app.models.evidence import EvidenceItem
from app.models.intelligence import (
    EvidenceCorrelation,
    InvestigationReport,
    InvestigationReportVersion,
    InvestigationTask,
    ReportReview,
)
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
from app.services.audit_service import record_audit_event
from app.services.pdf_report_renderer import render_forensic_report_pdf
from app.services.report_content_assembler import assemble_forensic_report_content
from app.services.report_templates import ReportTemplateValidationError, default_template_registry

if TYPE_CHECKING:
    from app.api.dependencies.auth import AuthContext

logger = logging.getLogger(__name__)


class ReportNotFoundError(Exception):
    """Raised when a report, version, or case does not exist (HTTP 404)."""


class ReportAccessDeniedError(Exception):
    """Raised when user lacks permission, case access, or write role (HTTP 403)."""


class ReportValidationError(Exception):
    """Raised on invalid report payload or version reference (HTTP 400)."""


class ReportConflictError(Exception):
    """Raised on invalid report status transition or immutable-report edit (HTTP 409)."""


class ReportPersistenceError(Exception):
    """Raised on unexpected DB or storage errors without leaking details (HTTP 500)."""


class ReportArtifactMissingError(Exception):
    """Raised when a canonical PDF artifact is missing from storage (HTTP 404)."""


class ReportIntegrityError(Exception):
    """Raised when a stored PDF artifact fails SHA-256 verification (HTTP 500)."""


class ReportRenderError(Exception):
    """Raised when PDF rendering fails safely without leaking internals (HTTP 500)."""


@dataclass(frozen=True)
class ReportPdfExportResult:
    """Result of generating or verifying a PDF report export."""

    pdf_bytes: bytes
    filename: str
    sha256_hash: str
    artifact_mode: Literal["canonical", "sanitized_on_demand", "on_demand"]
    report_id: uuid.UUID
    report_code: str
    version_id: uuid.UUID
    version_number: int


_FP_INDIRECT_MARKERS = ("FINGERPRINT", "TE-FP-")
_DNA_INDIRECT_MARKERS = ("DNA_", "DNA ", "TE-DNA-")
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def _is_administrator(auth_ctx: AuthContext) -> bool:
    return INITIAL_ADMIN_ROLE_NAME in auth_ctx.roles


def _require_writable_account(auth_ctx: AuthContext) -> None:
    if auth_ctx.user.account_status != "Active":
        raise ReportAccessDeniedError(
            "Restricted Reviewer accounts cannot create, modify, submit, or delete reports."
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
        raise ReportNotFoundError("Investigation case was not found.")

    if not _is_administrator(auth_ctx):
        assignment = db.execute(
            select(CaseAssignment).where(
                CaseAssignment.case_id == case_id,
                CaseAssignment.user_id == auth_ctx.user.id,
                CaseAssignment.revoked_at.is_(None),
            )
        ).scalar_one_or_none()
        if assignment is None:
            raise ReportAccessDeniedError("You are not assigned to this investigation case.")
    return case_obj


def _allocate_report_code(db: Session) -> str:
    seq_val = db.execute(text("SELECT nextval('public.seq_report_code')")).scalar_one()
    return f"TE-RPT-{int(seq_val):04d}"


def _build_authorized_case_snapshot(
    db: Session,
    *,
    case_obj: Case,
    auth_ctx: AuthContext,
) -> dict[str, Any]:
    """Assemble sanitized case summary respecting evidence and biometric permissions."""
    evidences = db.execute(
        select(EvidenceItem).where(
            EvidenceItem.case_id == case_obj.id, EvidenceItem.deleted_at.is_(None)
        )
    ).scalars().all()
    analyses = db.execute(
        select(AiAnalysisRecord).where(
            AiAnalysisRecord.case_id == case_obj.id, AiAnalysisRecord.deleted_at.is_(None)
        )
    ).scalars().all()
    correlations = db.execute(
        select(EvidenceCorrelation).where(
            EvidenceCorrelation.case_id == case_obj.id,
            EvidenceCorrelation.deleted_at.is_(None),
        )
    ).scalars().all()
    tasks = db.execute(
        select(InvestigationTask).where(
            InvestigationTask.case_id == case_obj.id, InvestigationTask.deleted_at.is_(None)
        )
    ).scalars().all()

    snapshot: dict[str, Any] = {
        "case": {
            "case_code": case_obj.case_code,
            "title": case_obj.title,
            "category": case_obj.category,
            "status": case_obj.status,
            "priority": case_obj.priority,
        },
        "evidence_summary": [
            {
                "evidence_code": e.evidence_code,
                "evidence_type": e.evidence_type,
                "evidence_name": e.evidence_name,
                "status": e.status,
            }
            for e in evidences
        ],
        "preliminary_ai_analyses": [
            {
                "analysis_code": a.analysis_code,
                "modality": a.modality,
                "inference_mode": a.ai_inference_mode,
                "processing_status": a.processing_status,
                "review_status": a.review_status,
                "preliminary_note": "Preliminary AI output requiring human review.",
            }
            for a in analyses
        ],
        "correlations": [
            {
                "correlation_code": c.correlation_code,
                "correlation_type": c.correlation_type,
                "source_origin": c.source_origin,
                "rationale": c.rationale,
            }
            for c in correlations
        ],
        "tasks": [
            {
                "task_code": t.task_code,
                "title": t.title,
                "status": t.status,
                "priority": t.priority,
            }
            for t in tasks
        ],
        "uncertainty_statement": (
            "Preliminary investigation report. AI-generated observations are non-conclusive "
            "and require qualified human forensic verification."
        ),
    }

    if "biometrics:fingerprint" in auth_ctx.permissions:
        fps = db.execute(
            select(FingerprintRecord).where(
                FingerprintRecord.case_id == case_obj.id,
                FingerprintRecord.deleted_at.is_(None),
            )
        ).scalars().all()
        snapshot["fingerprints"] = [
            {
                "record_code": fp.record_code,
                "category": fp.category,
                "status": fp.status,
            }
            for fp in fps
        ]

    if "biometrics:dna" in auth_ctx.permissions:
        dnas = db.execute(
            select(DnaRecord).where(
                DnaRecord.case_id == case_obj.id,
                DnaRecord.deleted_at.is_(None),
            )
        ).scalars().all()
        snapshot["dna_records"] = [
            {
                "record_code": d.record_code,
                "sample_type": d.sample_type,
                "report_status": d.report_status,
            }
            for d in dnas
        ]

    return snapshot


def _item_references_biometrics(
    item: Any,
    *,
    check_fp: bool,
    check_dna: bool,
) -> bool:
    """Return True if a correlation, timeline, task, or insight item references restricted biometrics."""
    if not isinstance(item, dict):
        return False
    blob = " ".join(
        str(item.get(k) or "")
        for k in (
            "source_entity_type",
            "target_entity_type",
            "entity_type",
            "entity_code",
            "correlation_type",
            "event_type",
            "title",
            "summary",
            "rationale",
            "description",
            "notes",
            "category",
        )
    ).upper()
    if check_fp and any(marker in blob for marker in _FP_INDIRECT_MARKERS):
        return True
    if check_dna and any(marker in blob for marker in _DNA_INDIRECT_MARKERS):
        return True
    return False


def _viewer_requires_biometric_redaction(
    content_json: dict[str, Any],
    *,
    auth_ctx: AuthContext,
) -> bool:
    """Return True if content_json contains any direct or indirect biometric data the viewer lacks permission for."""
    if not isinstance(content_json, dict):
        return True
    missing_fp = "biometrics:fingerprint" not in auth_ctx.permissions
    missing_dna = "biometrics:dna" not in auth_ctx.permissions
    if not missing_fp and not missing_dna:
        return False

    if missing_fp and content_json.get("fingerprints"):
        return True
    if missing_dna and content_json.get("dna_records"):
        return True

    sections = content_json.get("sections")
    if isinstance(sections, list):
        for sec in sections:
            if isinstance(sec, dict):
                s_key = sec.get("key")
                if missing_fp and s_key == "fingerprint_examination":
                    return True
                if missing_dna and s_key == "dna_records_and_lab_reports":
                    return True

    for list_key in ("correlations", "timeline_events", "tasks", "insights"):
        items = content_json.get(list_key)
        if isinstance(items, list):
            if any(
                _item_references_biometrics(it, check_fp=missing_fp, check_dna=missing_dna)
                for it in items
            ):
                return True
    return False


def _sanitize_content_for_viewer(
    content_json: dict[str, Any],
    *,
    auth_ctx: AuthContext,
) -> dict[str, Any]:
    """Strip restricted biometric sections, indirect biometric references, and storage keys on read/export."""
    has_fp = "biometrics:fingerprint" in auth_ctx.permissions
    has_dna = "biometrics:dna" in auth_ctx.permissions
    sanitized: dict[str, Any] = {}
    for key, val in content_json.items():
        lower_k = str(key).lower()
        if "storage_object_key" in lower_k or "storage_key" in lower_k or "str_vector" in lower_k or "template" in lower_k:
            if key != "template_id" and key != "template_name":
                continue
        if key == "fingerprints" and not has_fp:
            continue
        if key == "dna_records" and not has_dna:
            continue
        if key in ("correlations", "timeline_events", "tasks", "insights") and isinstance(val, list):
            if not has_fp or not has_dna:
                sanitized[key] = [
                    it
                    for it in val
                    if not _item_references_biometrics(
                        it, check_fp=not has_fp, check_dna=not has_dna
                    )
                ]
                continue
        sanitized[key] = val

    if isinstance(sanitized.get("sections"), list):
        has_corr = bool(sanitized.get("correlations"))
        filtered_secs = []
        for sec in sanitized["sections"]:
            if not isinstance(sec, dict):
                continue
            s_key = sec.get("key")
            if s_key == "fingerprint_examination" and not has_fp:
                continue
            if s_key == "dna_records_and_lab_reports" and not has_dna:
                continue
            if s_key == "evidence_correlations" and "correlations" in sanitized and not has_corr:
                continue
            filtered_secs.append(sec)
        sanitized["sections"] = filtered_secs
    return sanitized


def _serialize_version(
    ver: InvestigationReportVersion,
    *,
    auth_ctx: AuthContext,
) -> ReportVersionOut:
    return ReportVersionOut(
        id=ver.id,
        report_id=ver.report_id,
        case_id=ver.case_id,
        version_number=ver.version_number,
        content_json=_sanitize_content_for_viewer(ver.content_json, auth_ctx=auth_ctx),
        has_artifact=ver.artifact_storage_key is not None,
        artifact_sha256=ver.artifact_sha256,
        created_by_id=ver.created_by_id,
        created_at=ver.created_at,
    )


def _serialize_report(report: InvestigationReport) -> ReportOut:
    latest_ver = max((v.version_number for v in report.versions), default=1)
    return ReportOut(
        id=report.id,
        report_code=report.report_code,
        case_id=report.case_id,
        title=report.title,
        status=report.status,  # type: ignore[arg-type]
        latest_version_number=latest_ver,
        created_by_id=report.created_by_id,
        created_at=report.created_at,
        updated_at=report.updated_at,
    )


def _build_pdf_bytes_for_content(
    content_json: dict[str, Any],
    *,
    report_code: str,
    title: str,
    status: str,
    version_number: int,
    created_at: datetime,
) -> bytes:
    """Validate report content/template metadata and render PDF bytes."""
    if not isinstance(content_json, dict):
        raise ReportValidationError("Report version content is invalid.")

    template_id = content_json.get("template_id") or "COMPREHENSIVE_FORENSIC"
    try:
        spec = default_template_registry.validate(str(template_id))
    except ReportTemplateValidationError as exc:
        raise ReportValidationError(str(exc)) from exc

    template_metadata = {
        "template_id": spec.template_id,
        "name": spec.name,
        "description": spec.description,
    }
    report_metadata = {
        "report_code": report_code,
        "title": title,
        "status": status,
        "version_number": version_number,
        "created_at": created_at.isoformat(),
    }
    try:
        pdf_bytes = render_forensic_report_pdf(
            content_json,
            template_metadata=template_metadata,
            report_metadata=report_metadata,
        )
    except Exception as exc:
        logger.exception("Failed to render forensic report PDF")
        raise ReportRenderError("Failed to render report PDF.") from exc

    if not pdf_bytes or not pdf_bytes.startswith(b"%PDF-"):
        raise ReportRenderError("Failed to render valid report PDF output.")
    return pdf_bytes


def _persist_pdf_artifact(
    storage: StorageBackend,
    *,
    case_id: uuid.UUID,
    report: InvestigationReport,
    version_id: uuid.UUID,
    version_number: int,
    created_at: datetime,
    content_json: dict[str, Any],
) -> tuple[str, str]:
    """Render canonical PDF, stage it, compute SHA-256, and finalize to immutable vault."""
    pdf_bytes = _build_pdf_bytes_for_content(
        content_json,
        report_code=report.report_code,
        title=report.title,
        status=report.status,
        version_number=version_number,
        created_at=created_at,
    )
    staged: StagedUpload | None = None
    try:
        staged = storage.stage_upload(
            BytesIO(pdf_bytes),
            max_bytes=get_max_evidence_upload_bytes(),
        )
        obj_key = f"reports/{case_id}/{report.id}/{version_id}.pdf"
        storage.finalize_staged(staged, obj_key)
        return obj_key, staged.sha256_hash
    except StorageError as exc:
        raise ReportPersistenceError("Failed to store report version PDF artifact.") from exc
    finally:
        storage.cleanup_staged(staged)


def create_report(
    db: Session,
    *,
    payload: ReportCreateRequest,
    storage: StorageBackend,
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> ReportOut:
    """Create a DRAFT investigation report and initial immutable version 1."""
    _require_writable_account(auth_ctx)
    case_obj = _assert_case_access(db, case_id=payload.case_id, auth_ctx=auth_ctx)

    artifact_key: str | None = None
    artifact_sha: str | None = None
    try:
        code = _allocate_report_code(db)
        report = InvestigationReport(
            id=uuid.uuid4(),
            report_code=code,
            case_id=case_obj.id,
            title=payload.title,
            status="DRAFT",
            created_by_id=auth_ctx.user.id,
        )
        db.add(report)
        db.flush()

        inv_sections = (
            payload.investigator_sections.model_dump(exclude_none=True)
            if payload.investigator_sections
            else None
        )
        try:
            content = assemble_forensic_report_content(
                db,
                case_obj=case_obj,
                report=report,
                version_number=1,
                template_id=payload.template_id,
                investigator_sections=inv_sections,
                auth_ctx=auth_ctx,
            )
        except ReportTemplateValidationError as exc:
            raise ReportValidationError(str(exc)) from exc
        if payload.initial_content_json:
            content["investigator_sections"] = _sanitize_content_for_viewer(
                payload.initial_content_json, auth_ctx=auth_ctx
            )

        ver_id = uuid.uuid4()
        now_ts = datetime.now(timezone.utc)
        if payload.persist_artifact:
            artifact_key, artifact_sha = _persist_pdf_artifact(
                storage,
                case_id=case_obj.id,
                report=report,
                version_id=ver_id,
                version_number=1,
                created_at=now_ts,
                content_json=content,
            )

        ver = InvestigationReportVersion(
            id=ver_id,
            report_id=report.id,
            case_id=case_obj.id,
            version_number=1,
            content_json=content,
            artifact_storage_key=artifact_key,
            artifact_sha256=artifact_sha,
            created_by_id=auth_ctx.user.id,
        )
        db.add(ver)
        db.flush()

        record_audit_event(
            db,
            actor_id=auth_ctx.user.id,
            case_id=case_obj.id,
            entity_type="investigation_report",
            entity_code=code,
            action="REPORT_CREATED",
            ip_address=ip_address,
            details={"report_id": str(report.id), "version_number": 1},
        )
        record_audit_event(
            db,
            actor_id=auth_ctx.user.id,
            case_id=case_obj.id,
            entity_type="investigation_report_version",
            entity_code=code,
            action="REPORT_VERSION_CREATED",
            ip_address=ip_address,
            details={"report_id": str(report.id), "version_id": str(ver.id), "version_number": 1},
        )
        db.commit()
        db.refresh(report)
        return _serialize_report(report)
    except SQLAlchemyError as exc:
        db.rollback()
        if artifact_key is not None:
            storage.delete_uncommitted_object(artifact_key)
        logger.exception("Database failure creating investigation report")
        raise ReportPersistenceError("Failed to create investigation report.") from exc
    except Exception:
        db.rollback()
        if artifact_key is not None:
            storage.delete_uncommitted_object(artifact_key)
        raise


def _get_accessible_report(
    db: Session,
    *,
    report_id: uuid.UUID,
    auth_ctx: AuthContext,
    lock_for_update: bool = False,
) -> InvestigationReport:
    stmt = (
        select(InvestigationReport)
        .options(selectinload(InvestigationReport.versions))
        .where(InvestigationReport.id == report_id, InvestigationReport.deleted_at.is_(None))
    )
    if lock_for_update:
        stmt = stmt.with_for_update()
    report = db.execute(stmt).scalar_one_or_none()
    if report is None:
        raise ReportNotFoundError("Investigation report was not found.")
    _assert_case_access(db, case_id=report.case_id, auth_ctx=auth_ctx)
    return report


def list_reports(
    db: Session,
    *,
    case_id: uuid.UUID | None = None,
    status_filter: ReportStatus | None = None,
    page: int = 1,
    page_size: int = 20,
    auth_ctx: AuthContext,
) -> ReportListResponse:
    stmt = (
        select(InvestigationReport)
        .join(Case, Case.id == InvestigationReport.case_id)
        .options(selectinload(InvestigationReport.versions))
        .where(InvestigationReport.deleted_at.is_(None), Case.deleted_at.is_(None))
    )
    if case_id is not None:
        _assert_case_access(db, case_id=case_id, auth_ctx=auth_ctx)
        stmt = stmt.where(InvestigationReport.case_id == case_id)
    elif not _is_administrator(auth_ctx):
        assigned = select(CaseAssignment.case_id).where(
            CaseAssignment.user_id == auth_ctx.user.id,
            CaseAssignment.revoked_at.is_(None),
        )
        stmt = stmt.where(InvestigationReport.case_id.in_(assigned))

    if status_filter:
        stmt = stmt.where(InvestigationReport.status == status_filter)

    rows = db.execute(stmt.order_by(InvestigationReport.created_at.desc())).scalars().all()
    total = len(rows)
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    start = (page - 1) * page_size
    return ReportListResponse(
        items=[_serialize_report(r) for r in rows[start : start + page_size]],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def get_report_details(
    db: Session,
    *,
    report_id: uuid.UUID,
    auth_ctx: AuthContext,
) -> ReportDetailOut:
    report = _get_accessible_report(db, report_id=report_id, auth_ctx=auth_ctx)
    reviews = db.execute(
        select(ReportReview)
        .where(ReportReview.report_id == report.id)
        .order_by(ReportReview.reviewed_at.asc())
    ).scalars().all()
    base = _serialize_report(report)
    return ReportDetailOut(
        **base.model_dump(),
        versions=[_serialize_version(v, auth_ctx=auth_ctx) for v in report.versions],
        reviews=[ReportReviewOut.model_validate(r) for r in reviews],
    )


def update_report_draft(
    db: Session,
    *,
    report_id: uuid.UUID,
    payload: ReportUpdateRequest,
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> ReportOut:
    _require_writable_account(auth_ctx)
    report = _get_accessible_report(db, report_id=report_id, auth_ctx=auth_ctx, lock_for_update=True)
    if report.status not in ("DRAFT", "CHANGES_REQUESTED"):
        raise ReportConflictError(
            f"Cannot update report metadata while status is '{report.status}'."
        )

    report.title = payload.title
    try:
        record_audit_event(
            db,
            actor_id=auth_ctx.user.id,
            case_id=report.case_id,
            entity_type="investigation_report",
            entity_code=report.report_code,
            action="REPORT_UPDATED",
            ip_address=ip_address,
            details={"report_id": str(report.id)},
        )
        db.commit()
        db.refresh(report)
        return _serialize_report(report)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database failure updating investigation report")
        raise ReportPersistenceError("Failed to update investigation report.") from exc


def create_report_version(
    db: Session,
    *,
    report_id: uuid.UUID,
    payload: ReportVersionCreateRequest,
    storage: StorageBackend,
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> ReportVersionOut:
    """Create a new sequential immutable version under a row lock on the parent report."""
    _require_writable_account(auth_ctx)
    report = _get_accessible_report(db, report_id=report_id, auth_ctx=auth_ctx, lock_for_update=True)
    if report.status == "APPROVED":
        raise ReportConflictError("Approved reports cannot be mutated; create a new report instead.")
    if report.status == "SUBMITTED":
        raise ReportConflictError("Cannot add a new version while a report is SUBMITTED for review.")

    case_obj = _assert_case_access(db, case_id=report.case_id, auth_ctx=auth_ctx)
    max_ver = db.execute(
        select(func.coalesce(func.max(InvestigationReportVersion.version_number), 0)).where(
            InvestigationReportVersion.report_id == report.id
        )
    ).scalar_one()
    next_ver = int(max_ver) + 1

    content: dict[str, Any] = {"template_id": payload.template_id}
    if payload.include_case_summary:
        inv_sections = (
            payload.investigator_sections.model_dump(exclude_none=True)
            if payload.investigator_sections
            else None
        )
        try:
            content.update(
                assemble_forensic_report_content(
                    db,
                    case_obj=case_obj,
                    report=report,
                    version_number=next_ver,
                    template_id=payload.template_id,
                    investigator_sections=inv_sections,
                    auth_ctx=auth_ctx,
                )
            )
        except ReportTemplateValidationError as exc:
            raise ReportValidationError(str(exc)) from exc
    if payload.content_json:
        content["investigator_sections"] = _sanitize_content_for_viewer(
            payload.content_json, auth_ctx=auth_ctx
        )

    artifact_key: str | None = None
    artifact_sha: str | None = None
    ver_id = uuid.uuid4()
    now_ts = datetime.now(timezone.utc)
    if payload.persist_artifact:
        artifact_key, artifact_sha = _persist_pdf_artifact(
            storage,
            case_id=report.case_id,
            report=report,
            version_id=ver_id,
            version_number=next_ver,
            created_at=now_ts,
            content_json=content,
        )

    ver = InvestigationReportVersion(
        id=ver_id,
        report_id=report.id,
        case_id=report.case_id,
        version_number=next_ver,
        content_json=content,
        artifact_storage_key=artifact_key,
        artifact_sha256=artifact_sha,
        created_by_id=auth_ctx.user.id,
    )
    if report.status == "CHANGES_REQUESTED":
        report.status = "DRAFT"

    try:
        db.add(ver)
        db.flush()
        record_audit_event(
            db,
            actor_id=auth_ctx.user.id,
            case_id=report.case_id,
            entity_type="investigation_report_version",
            entity_code=report.report_code,
            action="REPORT_VERSION_CREATED",
            ip_address=ip_address,
            details={
                "report_id": str(report.id),
                "version_id": str(ver.id),
                "version_number": next_ver,
            },
        )
        db.commit()
        db.refresh(ver)
        return _serialize_version(ver, auth_ctx=auth_ctx)
    except SQLAlchemyError as exc:
        db.rollback()
        if artifact_key is not None:
            storage.delete_uncommitted_object(artifact_key)
        logger.exception("Database failure creating report version")
        raise ReportPersistenceError("Failed to create report version.") from exc
    except Exception:
        db.rollback()
        if artifact_key is not None:
            storage.delete_uncommitted_object(artifact_key)
        raise


def submit_report(
    db: Session,
    *,
    report_id: uuid.UUID,
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> ReportOut:
    _require_writable_account(auth_ctx)
    report = _get_accessible_report(db, report_id=report_id, auth_ctx=auth_ctx, lock_for_update=True)
    if report.status != "DRAFT":
        raise ReportConflictError(f"Only DRAFT reports can be submitted (current: '{report.status}').")
    if not report.versions:
        raise ReportValidationError("Cannot submit a report with no versions.")

    report.status = "SUBMITTED"
    try:
        record_audit_event(
            db,
            actor_id=auth_ctx.user.id,
            case_id=report.case_id,
            entity_type="investigation_report",
            entity_code=report.report_code,
            action="REPORT_SUBMITTED",
            ip_address=ip_address,
            details={"report_id": str(report.id)},
        )
        db.commit()
        db.refresh(report)
        return _serialize_report(report)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database failure submitting investigation report")
        raise ReportPersistenceError("Failed to submit investigation report.") from exc


def review_report(
    db: Session,
    *,
    report_id: uuid.UUID,
    payload: ReportReviewCreateRequest,
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> ReportReviewOut:
    """Append an immutable review decision for the latest submitted report version."""
    _require_writable_account(auth_ctx)
    report = _get_accessible_report(db, report_id=report_id, auth_ctx=auth_ctx, lock_for_update=True)
    if report.status != "SUBMITTED":
        raise ReportConflictError(
            f"Only SUBMITTED reports can be reviewed (current: '{report.status}')."
        )

    latest_ver = max(report.versions, key=lambda v: v.version_number, default=None)
    if latest_ver is None or latest_ver.id != payload.version_id:
        raise ReportValidationError(
            "Review must reference the latest report version belonging to this report."
        )

    review = ReportReview(
        id=uuid.uuid4(),
        report_id=report.id,
        case_id=report.case_id,
        version_id=latest_ver.id,
        reviewer_id=auth_ctx.user.id,
        review_decision=payload.review_decision,
        rationale=payload.rationale,
    )
    report.status = payload.review_decision

    try:
        db.add(review)
        db.flush()
        record_audit_event(
            db,
            actor_id=auth_ctx.user.id,
            case_id=report.case_id,
            entity_type="report_review",
            entity_code=report.report_code,
            action="REPORT_REVIEWED",
            ip_address=ip_address,
            details={
                "report_id": str(report.id),
                "version_id": str(latest_ver.id),
                "review_decision": payload.review_decision,
            },
        )
        record_audit_event(
            db,
            actor_id=auth_ctx.user.id,
            case_id=report.case_id,
            entity_type="investigation_report",
            entity_code=report.report_code,
            action="REPORT_APPROVED" if payload.review_decision == "APPROVED" else "REPORT_CHANGES_REQUESTED",
            ip_address=ip_address,
            details={"report_id": str(report.id), "version_number": latest_ver.version_number},
        )
        db.commit()
        db.refresh(review)
        return ReportReviewOut.model_validate(review)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database failure reviewing investigation report")
        raise ReportPersistenceError("Failed to record report review.") from exc


def soft_delete_report(
    db: Session,
    *,
    report_id: uuid.UUID,
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> ReportDeleteResponse:
    _require_writable_account(auth_ctx)
    report = _get_accessible_report(db, report_id=report_id, auth_ctx=auth_ctx, lock_for_update=True)
    if report.status != "DRAFT":
        raise ReportConflictError(
            f"Only DRAFT reports can be soft-deleted (current: '{report.status}')."
        )

    now = datetime.now(timezone.utc)
    report.deleted_at = now
    report.deleted_by_id = auth_ctx.user.id
    try:
        record_audit_event(
            db,
            actor_id=auth_ctx.user.id,
            case_id=report.case_id,
            entity_type="investigation_report",
            entity_code=report.report_code,
            action="REPORT_DELETED",
            ip_address=ip_address,
            details={"report_id": str(report.id)},
        )
        db.commit()
        return ReportDeleteResponse(
            id=report.id,
            report_code=report.report_code,
            deleted_at=now,
            deleted_by_id=auth_ctx.user.id,
        )
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database failure deleting investigation report")
        raise ReportPersistenceError("Failed to delete investigation report.") from exc


def list_report_versions(
    db: Session,
    *,
    report_id: uuid.UUID,
    auth_ctx: AuthContext,
) -> ReportVersionListResponse:
    report = _get_accessible_report(db, report_id=report_id, auth_ctx=auth_ctx)
    items = [_serialize_version(v, auth_ctx=auth_ctx) for v in report.versions]
    return ReportVersionListResponse(report_id=report.id, items=items, total=len(items))


def get_report_version(
    db: Session,
    *,
    report_id: uuid.UUID,
    version_id: uuid.UUID,
    auth_ctx: AuthContext,
) -> ReportVersionOut:
    report = _get_accessible_report(db, report_id=report_id, auth_ctx=auth_ctx)
    for v in report.versions:
        if v.id == version_id:
            return _serialize_version(v, auth_ctx=auth_ctx)
    raise ReportNotFoundError("Report version was not found.")


def list_report_reviews(
    db: Session,
    *,
    report_id: uuid.UUID,
    auth_ctx: AuthContext,
) -> ReportReviewListResponse:
    report = _get_accessible_report(db, report_id=report_id, auth_ctx=auth_ctx)
    reviews = db.execute(
        select(ReportReview)
        .where(ReportReview.report_id == report.id)
        .order_by(ReportReview.reviewed_at.asc())
    ).scalars().all()
    items = [ReportReviewOut.model_validate(r) for r in reviews]
    return ReportReviewListResponse(report_id=report.id, items=items, total=len(items))


def _resolve_accessible_report_and_version(
    db: Session,
    *,
    report_id: uuid.UUID | None,
    version_id: uuid.UUID,
    auth_ctx: AuthContext,
) -> tuple[InvestigationReport, InvestigationReportVersion]:
    """Load an accessible report and its target version, enforcing case-level authorization."""
    resolved_report_id = report_id
    if resolved_report_id is None:
        resolved_report_id = db.execute(
            select(InvestigationReportVersion.report_id).where(
                InvestigationReportVersion.id == version_id
            )
        ).scalar_one_or_none()
        if resolved_report_id is None:
            raise ReportNotFoundError("Report version was not found.")

    report = _get_accessible_report(db, report_id=resolved_report_id, auth_ctx=auth_ctx)
    ver = next((v for v in report.versions if v.id == version_id), None)
    if ver is None:
        raise ReportNotFoundError("Report version was not found.")
    return report, ver


def _safe_pdf_filename(report_code: str, version_number: int) -> str:
    base = _SAFE_FILENAME_RE.sub("_", f"{report_code}-v{version_number}")
    return f"{base.strip('._-') or 'forensic-report'}.pdf"


def export_report_version(
    db: Session,
    *,
    report_id: uuid.UUID | None = None,
    version_id: uuid.UUID,
    export_format: ReportExportFormat,
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> ReportExportOut:
    """Export an authorized report version in sanitized JSON or Markdown format."""
    if export_format == "pdf":
        raise ReportValidationError("Use PDF export path for format=pdf.")
    _require_writable_account(auth_ctx)
    report, ver = _resolve_accessible_report_and_version(
        db, report_id=report_id, version_id=version_id, auth_ctx=auth_ctx
    )

    sanitized_content = _sanitize_content_for_viewer(ver.content_json, auth_ctx=auth_ctx)

    markdown_text: str | None = None
    json_payload: dict[str, Any] | None = None
    if export_format == "json":
        json_payload = {
            "report_code": report.report_code,
            "report_id": str(report.id),
            "case_id": str(report.case_id),
            "title": report.title,
            "status": report.status,
            "version_number": ver.version_number,
            "created_at": ver.created_at.isoformat(),
            "content": sanitized_content,
        }
    else:
        lines = [
            f"# {report.title} ({report.report_code})",
            "",
            f"- **Case ID:** `{report.case_id}`",
            f"- **Status:** `{report.status}`",
            f"- **Version:** `v{ver.version_number}`",
            f"- **Created At:** `{ver.created_at.isoformat()}`",
            "",
            "> **Forensic Notice:** AI-generated observations are preliminary and require qualified human forensic review.",
            "",
            "## Structured Content",
            "```json",
            json.dumps(sanitized_content, indent=2, default=str),
            "```",
        ]
        markdown_text = "\n".join(lines)

    try:
        record_audit_event(
            db,
            actor_id=auth_ctx.user.id,
            case_id=report.case_id,
            entity_type="investigation_report_version",
            entity_code=report.report_code,
            action="REPORT_EXPORTED",
            ip_address=ip_address,
            details={
                "report_id": str(report.id),
                "version_id": str(ver.id),
                "version_number": ver.version_number,
                "export_format": export_format,
            },
        )
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database failure recording report export audit")
        raise ReportPersistenceError("Failed to record report export audit.") from exc

    return ReportExportOut(
        report_id=report.id,
        report_code=report.report_code,
        case_id=report.case_id,
        title=report.title,
        status=report.status,  # type: ignore[arg-type]
        version_id=ver.id,
        version_number=ver.version_number,
        export_format=export_format,
        content_json=json_payload,
        markdown_content=markdown_text,
        created_by_id=ver.created_by_id,
        created_at=ver.created_at,
    )


def export_report_version_pdf(
    db: Session,
    *,
    report_id: uuid.UUID | None = None,
    version_id: uuid.UUID,
    storage: StorageBackend,
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> ReportPdfExportResult:
    """Export an authorized report version as verified canonical or sanitized on-demand PDF."""
    _require_writable_account(auth_ctx)
    report, ver = _resolve_accessible_report_and_version(
        db, report_id=report_id, version_id=version_id, auth_ctx=auth_ctx
    )

    requires_redaction = _viewer_requires_biometric_redaction(ver.content_json, auth_ctx=auth_ctx)
    has_canonical_pdf = bool(
        ver.artifact_storage_key
        and ver.artifact_sha256
        and ver.artifact_storage_key.endswith(".pdf")
    )

    if has_canonical_pdf and not requires_redaction:
        assert ver.artifact_storage_key is not None
        assert ver.artifact_sha256 is not None
        try:
            chunks = list(storage.open_stream(ver.artifact_storage_key))
            pdf_bytes = b"".join(chunks)
        except StorageObjectNotFoundError as exc:
            raise ReportArtifactMissingError(
                "Canonical report PDF artifact is missing from storage."
            ) from exc
        except StorageError as exc:
            logger.exception("Storage failure reading canonical report PDF artifact")
            raise ReportPersistenceError("Failed to read canonical report PDF artifact.") from exc

        actual_sha = hashlib.sha256(pdf_bytes).hexdigest()
        if not hmac.compare_digest(actual_sha, ver.artifact_sha256):
            raise ReportIntegrityError("Report artifact integrity verification failed.")
        artifact_mode: Literal["canonical", "sanitized_on_demand", "on_demand"] = "canonical"
    else:
        sanitized_content = _sanitize_content_for_viewer(ver.content_json, auth_ctx=auth_ctx)
        pdf_bytes = _build_pdf_bytes_for_content(
            sanitized_content,
            report_code=report.report_code,
            title=report.title,
            status=report.status,
            version_number=ver.version_number,
            created_at=ver.created_at,
        )
        actual_sha = hashlib.sha256(pdf_bytes).hexdigest()
        artifact_mode = "sanitized_on_demand" if requires_redaction else "on_demand"

    try:
        record_audit_event(
            db,
            actor_id=auth_ctx.user.id,
            case_id=report.case_id,
            entity_type="investigation_report_version",
            entity_code=report.report_code,
            action="REPORT_EXPORTED",
            ip_address=ip_address,
            details={
                "report_id": str(report.id),
                "version_id": str(ver.id),
                "version_number": ver.version_number,
                "export_format": "pdf",
                "artifact_mode": artifact_mode,
                "delivered_sha256": actual_sha,
                "canonical_sha256": ver.artifact_sha256 if artifact_mode == "canonical" else None,
            },
        )
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database failure recording PDF report export audit")
        raise ReportPersistenceError("Failed to record report export audit.") from exc

    return ReportPdfExportResult(
        pdf_bytes=pdf_bytes,
        filename=_safe_pdf_filename(report.report_code, ver.version_number),
        sha256_hash=actual_sha,
        artifact_mode=artifact_mode,
        report_id=report.id,
        report_code=report.report_code,
        version_id=ver.id,
        version_number=ver.version_number,
    )
