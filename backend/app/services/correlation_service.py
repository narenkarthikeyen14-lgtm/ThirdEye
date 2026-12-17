"""Service layer for Evidence Correlation Engine and append-only Correlation Reviews."""

from __future__ import annotations

import logging
import math
import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.core.rbac_catalog import INITIAL_ADMIN_ROLE_NAME
from app.models.analysis import AiAnalysisRecord, AnalysisDerivative
from app.models.biometrics import DnaRecord, FingerprintRecord
from app.models.case import Case, CaseAssignment
from app.models.evidence import EvidenceItem
from app.models.intelligence import CorrelationReview, EvidenceCorrelation
from app.schemas.correlation import (
    CorrelationCreateRequest,
    CorrelationDeleteResponse,
    CorrelationDetailOut,
    CorrelationEntityType,
    CorrelationListResponse,
    CorrelationOrigin,
    CorrelationOut,
    CorrelationReviewCreateRequest,
    CorrelationReviewDecision,
    CorrelationReviewListResponse,
    CorrelationReviewOut,
    CorrelationUpdateRequest,
)
from app.services.audit_service import record_audit_event

if TYPE_CHECKING:
    from app.api.dependencies.auth import AuthContext

logger = logging.getLogger(__name__)


class CorrelationNotFoundError(Exception):
    """Raised when a correlation, case, or referenced entity does not exist (HTTP 404)."""


class CorrelationAccessDeniedError(Exception):
    """Raised when user lacks permission, case access, or biometric permission (HTTP 403)."""


class CorrelationValidationError(Exception):
    """Raised when cross-case, self-reference, or entity validation fails (HTTP 400)."""


class CorrelationPersistenceError(Exception):
    """Raised on unexpected DB errors without leaking internal details (HTTP 500)."""


def _is_administrator(auth_ctx: AuthContext) -> bool:
    return INITIAL_ADMIN_ROLE_NAME in auth_ctx.roles


def _require_writable_account(auth_ctx: AuthContext) -> None:
    if auth_ctx.user.account_status != "Active":
        raise CorrelationAccessDeniedError(
            "Restricted Reviewer accounts cannot create, modify, delete, or submit correlations."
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
        raise CorrelationNotFoundError("Investigation case was not found.")

    if not _is_administrator(auth_ctx):
        assignment = db.execute(
            select(CaseAssignment).where(
                CaseAssignment.case_id == case_id,
                CaseAssignment.user_id == auth_ctx.user.id,
                CaseAssignment.revoked_at.is_(None),
            )
        ).scalar_one_or_none()
        if assignment is None:
            raise CorrelationAccessDeniedError(
                "You are not assigned to this investigation case."
            )
    return case_obj


def _allocate_correlation_code(db: Session) -> str:
    seq_val = db.execute(text("SELECT nextval('public.seq_correlation_code')")).scalar_one()
    return f"TE-COR-{int(seq_val):04d}"


def _resolve_and_verify_entity(
    db: Session,
    *,
    entity_type: CorrelationEntityType,
    entity_id: uuid.UUID,
    case_id: uuid.UUID,
    auth_ctx: AuthContext | None,
) -> None:
    """Resolve polymorphic source/target entity, enforce same-case membership & biometric perms."""
    if entity_type == "EVIDENCE_ITEM":
        row = db.execute(
            select(EvidenceItem.id, EvidenceItem.case_id).where(
                EvidenceItem.id == entity_id,
                EvidenceItem.deleted_at.is_(None),
            )
        ).first()
    elif entity_type == "AI_ANALYSIS":
        row = db.execute(
            select(AiAnalysisRecord.id, AiAnalysisRecord.case_id).where(
                AiAnalysisRecord.id == entity_id,
                AiAnalysisRecord.deleted_at.is_(None),
            )
        ).first()
    elif entity_type == "ANALYSIS_DERIVATIVE":
        row = db.execute(
            select(AnalysisDerivative.id, AiAnalysisRecord.case_id)
            .join(AiAnalysisRecord, AiAnalysisRecord.id == AnalysisDerivative.analysis_id)
            .where(
                AnalysisDerivative.id == entity_id,
                AiAnalysisRecord.deleted_at.is_(None),
            )
        ).first()
    elif entity_type == "FINGERPRINT_RECORD":
        if auth_ctx is not None and "biometrics:fingerprint" not in auth_ctx.permissions:
            raise CorrelationAccessDeniedError(
                "Missing required permission (biometrics:fingerprint) to reference fingerprint records."
            )
        row = db.execute(
            select(FingerprintRecord.id, FingerprintRecord.case_id).where(
                FingerprintRecord.id == entity_id,
                FingerprintRecord.deleted_at.is_(None),
            )
        ).first()
    elif entity_type == "DNA_RECORD":
        if auth_ctx is not None and "biometrics:dna" not in auth_ctx.permissions:
            raise CorrelationAccessDeniedError(
                "Missing required permission (biometrics:dna) to reference DNA records."
            )
        row = db.execute(
            select(DnaRecord.id, DnaRecord.case_id).where(
                DnaRecord.id == entity_id,
                DnaRecord.deleted_at.is_(None),
            )
        ).first()
    else:
        raise CorrelationValidationError(f"Unsupported entity type '{entity_type}'.")

    if row is None:
        raise CorrelationNotFoundError(
            f"Referenced {entity_type} entity was not found or has been archived."
        )
    if row[1] != case_id:
        raise CorrelationValidationError(
            "Cross-case correlation references are prohibited; both entities must belong to the same case."
        )


def _serialize_correlation(corr: EvidenceCorrelation) -> CorrelationOut:
    latest_decision = corr.reviews[-1].review_decision if corr.reviews else None
    return CorrelationOut(
        id=corr.id,
        correlation_code=corr.correlation_code,
        case_id=corr.case_id,
        source_entity_type=corr.source_entity_type,  # type: ignore[arg-type]
        source_entity_id=corr.source_entity_id,
        target_entity_type=corr.target_entity_type,  # type: ignore[arg-type]
        target_entity_id=corr.target_entity_id,
        correlation_type=corr.correlation_type,
        source_origin=corr.source_origin,  # type: ignore[arg-type]
        rationale=corr.rationale,
        confidence_score=corr.confidence_score,
        latest_review_decision=latest_decision,  # type: ignore[arg-type]
        created_by_id=corr.created_by_id,
        created_at=corr.created_at,
        updated_at=corr.updated_at,
    )


def _create_correlation_internal(
    db: Session,
    *,
    case_id: uuid.UUID,
    source_entity_type: CorrelationEntityType,
    source_entity_id: uuid.UUID,
    target_entity_type: CorrelationEntityType,
    target_entity_id: uuid.UUID,
    correlation_type: str,
    source_origin: CorrelationOrigin,
    rationale: str,
    confidence_score: float | None,
    actor_id: uuid.UUID,
    auth_ctx: AuthContext | None,
    ip_address: str | None = None,
) -> CorrelationOut:
    if source_entity_type == target_entity_type and source_entity_id == target_entity_id:
        raise CorrelationValidationError(
            "Self-referential correlations are not permitted."
        )

    _resolve_and_verify_entity(
        db,
        entity_type=source_entity_type,
        entity_id=source_entity_id,
        case_id=case_id,
        auth_ctx=auth_ctx,
    )
    _resolve_and_verify_entity(
        db,
        entity_type=target_entity_type,
        entity_id=target_entity_id,
        case_id=case_id,
        auth_ctx=auth_ctx,
    )

    try:
        code = _allocate_correlation_code(db)
        corr = EvidenceCorrelation(
            correlation_code=code,
            case_id=case_id,
            source_entity_type=source_entity_type,
            source_entity_id=source_entity_id,
            target_entity_type=target_entity_type,
            target_entity_id=target_entity_id,
            correlation_type=correlation_type,
            source_origin=source_origin,
            rationale=rationale,
            confidence_score=confidence_score,
            created_by_id=actor_id,
        )
        db.add(corr)
        db.flush()

        record_audit_event(
            db,
            actor_id=actor_id,
            case_id=case_id,
            entity_type="evidence_correlation",
            entity_code=code,
            action="CORRELATION_CREATED" if source_origin == "INVESTIGATOR_CREATED" else "CORRELATION_SYSTEM_SUGGESTED",
            ip_address=ip_address,
            details={
                "correlation_id": str(corr.id),
                "source_origin": source_origin,
                "correlation_type": correlation_type,
                "source_entity_type": source_entity_type,
                "target_entity_type": target_entity_type,
            },
        )
        db.commit()
        db.refresh(corr)
        return CorrelationOut(
            id=corr.id,
            correlation_code=corr.correlation_code,
            case_id=corr.case_id,
            source_entity_type=corr.source_entity_type,  # type: ignore[arg-type]
            source_entity_id=corr.source_entity_id,
            target_entity_type=corr.target_entity_type,  # type: ignore[arg-type]
            target_entity_id=corr.target_entity_id,
            correlation_type=corr.correlation_type,
            source_origin=corr.source_origin,  # type: ignore[arg-type]
            rationale=corr.rationale,
            confidence_score=corr.confidence_score,
            latest_review_decision=None,
            created_by_id=corr.created_by_id,
            created_at=corr.created_at,
            updated_at=corr.updated_at,
        )
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database failure creating evidence correlation")
        raise CorrelationPersistenceError("Failed to create evidence correlation.") from exc


def create_investigator_correlation(
    db: Session,
    *,
    payload: CorrelationCreateRequest,
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> CorrelationOut:
    """Create an investigator-originated correlation (public API path)."""
    _require_writable_account(auth_ctx)
    _assert_case_access(db, case_id=payload.case_id, auth_ctx=auth_ctx)
    return _create_correlation_internal(
        db,
        case_id=payload.case_id,
        source_entity_type=payload.source_entity_type,
        source_entity_id=payload.source_entity_id,
        target_entity_type=payload.target_entity_type,
        target_entity_id=payload.target_entity_id,
        correlation_type=payload.correlation_type,
        source_origin="INVESTIGATOR_CREATED",
        rationale=payload.rationale,
        confidence_score=payload.confidence_score,
        actor_id=auth_ctx.user.id,
        auth_ctx=auth_ctx,
        ip_address=ip_address,
    )


def create_system_suggested_correlation(
    db: Session,
    *,
    case_id: uuid.UUID,
    source_entity_type: CorrelationEntityType,
    source_entity_id: uuid.UUID,
    target_entity_type: CorrelationEntityType,
    target_entity_id: uuid.UUID,
    correlation_type: str,
    rationale: str,
    confidence_score: float | None,
    system_actor_id: uuid.UUID,
) -> CorrelationOut:
    """Trusted internal service path for creating SYSTEM_SUGGESTED correlations."""
    case_obj = db.execute(
        select(Case).where(Case.id == case_id, Case.deleted_at.is_(None))
    ).scalar_one_or_none()
    if case_obj is None:
        raise CorrelationNotFoundError("Investigation case was not found.")
    if confidence_score is not None and not (0.0 <= confidence_score <= 1.0):
        raise CorrelationValidationError("confidence_score must be between 0.0 and 1.0.")

    return _create_correlation_internal(
        db,
        case_id=case_id,
        source_entity_type=source_entity_type,
        source_entity_id=source_entity_id,
        target_entity_type=target_entity_type,
        target_entity_id=target_entity_id,
        correlation_type=correlation_type,
        source_origin="SYSTEM_SUGGESTED",
        rationale=rationale,
        confidence_score=confidence_score,
        actor_id=system_actor_id,
        auth_ctx=None,
        ip_address=None,
    )


def _get_accessible_correlation(
    db: Session,
    *,
    correlation_id: uuid.UUID,
    auth_ctx: AuthContext,
) -> EvidenceCorrelation:
    corr = db.execute(
        select(EvidenceCorrelation)
        .options(selectinload(EvidenceCorrelation.reviews))
        .where(
            EvidenceCorrelation.id == correlation_id,
            EvidenceCorrelation.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if corr is None:
        raise CorrelationNotFoundError("Evidence correlation was not found.")
    _assert_case_access(db, case_id=corr.case_id, auth_ctx=auth_ctx)
    return corr


def list_correlations(
    db: Session,
    *,
    case_id: uuid.UUID | None = None,
    correlation_type: str | None = None,
    source_origin: CorrelationOrigin | None = None,
    review_decision: CorrelationReviewDecision | Literal["UNREVIEWED"] | None = None,
    page: int = 1,
    page_size: int = 20,
    auth_ctx: AuthContext,
) -> CorrelationListResponse:
    """List correlations scoped to authorized active cases with filters."""
    stmt = (
        select(EvidenceCorrelation)
        .join(Case, Case.id == EvidenceCorrelation.case_id)
        .options(selectinload(EvidenceCorrelation.reviews))
        .where(
            EvidenceCorrelation.deleted_at.is_(None),
            Case.deleted_at.is_(None),
        )
    )
    if case_id is not None:
        _assert_case_access(db, case_id=case_id, auth_ctx=auth_ctx)
        stmt = stmt.where(EvidenceCorrelation.case_id == case_id)
    elif not _is_administrator(auth_ctx):
        assigned_case_ids = select(CaseAssignment.case_id).where(
            CaseAssignment.user_id == auth_ctx.user.id,
            CaseAssignment.revoked_at.is_(None),
        )
        stmt = stmt.where(EvidenceCorrelation.case_id.in_(assigned_case_ids))

    if correlation_type:
        stmt = stmt.where(EvidenceCorrelation.correlation_type == correlation_type.strip())
    if source_origin:
        stmt = stmt.where(EvidenceCorrelation.source_origin == source_origin)

    all_rows = db.execute(
        stmt.order_by(EvidenceCorrelation.created_at.desc())
    ).scalars().all()

    filtered = [_serialize_correlation(c) for c in all_rows]
    if review_decision == "UNREVIEWED":
        filtered = [c for c in filtered if c.latest_review_decision is None]
    elif review_decision is not None:
        filtered = [c for c in filtered if c.latest_review_decision == review_decision]

    total = len(filtered)
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    start = (page - 1) * page_size
    return CorrelationListResponse(
        items=filtered[start : start + page_size],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def get_correlation_details(
    db: Session,
    *,
    correlation_id: uuid.UUID,
    auth_ctx: AuthContext,
) -> CorrelationDetailOut:
    corr = _get_accessible_correlation(db, correlation_id=correlation_id, auth_ctx=auth_ctx)
    base = _serialize_correlation(corr)
    return CorrelationDetailOut(
        **base.model_dump(),
        reviews=[CorrelationReviewOut.model_validate(r) for r in corr.reviews],
    )


def update_correlation(
    db: Session,
    *,
    correlation_id: uuid.UUID,
    payload: CorrelationUpdateRequest,
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> CorrelationOut:
    """Update permitted mutable fields on an existing correlation."""
    _require_writable_account(auth_ctx)
    corr = _get_accessible_correlation(db, correlation_id=correlation_id, auth_ctx=auth_ctx)

    updated_fields: list[str] = []
    if payload.correlation_type is not None:
        corr.correlation_type = payload.correlation_type
        updated_fields.append("correlation_type")
    if payload.rationale is not None:
        corr.rationale = payload.rationale
        updated_fields.append("rationale")
    if "confidence_score" in payload.model_fields_set:
        corr.confidence_score = payload.confidence_score
        updated_fields.append("confidence_score")

    try:
        record_audit_event(
            db,
            actor_id=auth_ctx.user.id,
            case_id=corr.case_id,
            entity_type="evidence_correlation",
            entity_code=corr.correlation_code,
            action="CORRELATION_UPDATED",
            ip_address=ip_address,
            details={
                "correlation_id": str(corr.id),
                "updated_fields": updated_fields,
            },
        )
        db.commit()
        db.refresh(corr)
        return _serialize_correlation(corr)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database failure updating evidence correlation")
        raise CorrelationPersistenceError("Failed to update evidence correlation.") from exc


def soft_delete_correlation(
    db: Session,
    *,
    correlation_id: uuid.UUID,
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> CorrelationDeleteResponse:
    """Soft-delete a correlation while preserving audit history."""
    _require_writable_account(auth_ctx)
    corr = _get_accessible_correlation(db, correlation_id=correlation_id, auth_ctx=auth_ctx)

    now = datetime.now(timezone.utc)
    corr.deleted_at = now
    corr.deleted_by_id = auth_ctx.user.id
    try:
        record_audit_event(
            db,
            actor_id=auth_ctx.user.id,
            case_id=corr.case_id,
            entity_type="evidence_correlation",
            entity_code=corr.correlation_code,
            action="CORRELATION_DELETED",
            ip_address=ip_address,
            details={"correlation_id": str(corr.id)},
        )
        db.commit()
        return CorrelationDeleteResponse(
            id=corr.id,
            correlation_code=corr.correlation_code,
            deleted_at=now,
            deleted_by_id=auth_ctx.user.id,
        )
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database failure soft-deleting correlation")
        raise CorrelationPersistenceError("Failed to delete evidence correlation.") from exc


def create_correlation_review(
    db: Session,
    *,
    correlation_id: uuid.UUID,
    payload: CorrelationReviewCreateRequest,
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> CorrelationReviewOut:
    """Append an immutable human review decision to correlation_reviews."""
    _require_writable_account(auth_ctx)
    corr = _get_accessible_correlation(db, correlation_id=correlation_id, auth_ctx=auth_ctx)

    review = CorrelationReview(
        id=uuid.uuid4(),
        correlation_id=corr.id,
        case_id=corr.case_id,
        reviewer_id=auth_ctx.user.id,
        review_decision=payload.review_decision,
        rationale=payload.rationale,
    )
    try:
        db.add(review)
        db.flush()
        record_audit_event(
            db,
            actor_id=auth_ctx.user.id,
            case_id=corr.case_id,
            entity_type="correlation_review",
            entity_code=corr.correlation_code,
            action="CORRELATION_REVIEW_SUBMITTED",
            ip_address=ip_address,
            details={
                "review_id": str(review.id),
                "correlation_id": str(corr.id),
                "review_decision": payload.review_decision,
            },
        )
        db.commit()
        db.refresh(review)
        return CorrelationReviewOut.model_validate(review)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database failure creating correlation review")
        raise CorrelationPersistenceError("Failed to submit correlation review.") from exc


def list_correlation_reviews(
    db: Session,
    *,
    correlation_id: uuid.UUID,
    auth_ctx: AuthContext,
) -> CorrelationReviewListResponse:
    corr = _get_accessible_correlation(db, correlation_id=correlation_id, auth_ctx=auth_ctx)
    items = [CorrelationReviewOut.model_validate(r) for r in corr.reviews]
    return CorrelationReviewListResponse(
        correlation_id=corr.id,
        items=items,
        total=len(items),
    )
