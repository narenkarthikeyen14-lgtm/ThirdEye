"""Service layer for append-only Case Insights Snapshots."""

from __future__ import annotations

import logging
import math
import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.rbac_catalog import INITIAL_ADMIN_ROLE_NAME
from app.models.analysis import AiAnalysisRecord
from app.models.case import Case, CaseAssignment
from app.models.evidence import EvidenceItem
from app.models.intelligence import (
    CaseInsightsSnapshot,
    CorrelationReview,
    EvidenceCorrelation,
    InvestigationTask,
)
from app.schemas.insights_reports import (
    InsightCategory,
    InsightCreateRequest,
    InsightListResponse,
    InsightOrigin,
    InsightOut,
)
from app.services.audit_service import record_audit_event

if TYPE_CHECKING:
    from app.api.dependencies.auth import AuthContext

logger = logging.getLogger(__name__)


class InsightNotFoundError(Exception):
    """Raised when an insight or case does not exist (HTTP 404)."""


class InsightAccessDeniedError(Exception):
    """Raised when user lacks permission, case access, or write role (HTTP 403)."""


class InsightPersistenceError(Exception):
    """Raised on unexpected DB errors without leaking internal details (HTTP 500)."""


def _is_administrator(auth_ctx: AuthContext) -> bool:
    return INITIAL_ADMIN_ROLE_NAME in auth_ctx.roles


def _require_writable_account(auth_ctx: AuthContext) -> None:
    if auth_ctx.user.account_status != "Active":
        raise InsightAccessDeniedError(
            "Restricted Reviewer accounts cannot create or generate insight snapshots."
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
        raise InsightNotFoundError("Investigation case was not found.")

    if not _is_administrator(auth_ctx):
        assignment = db.execute(
            select(CaseAssignment).where(
                CaseAssignment.case_id == case_id,
                CaseAssignment.user_id == auth_ctx.user.id,
                CaseAssignment.revoked_at.is_(None),
            )
        ).scalar_one_or_none()
        if assignment is None:
            raise InsightAccessDeniedError("You are not assigned to this investigation case.")
    return case_obj


def create_investigator_insight(
    db: Session,
    *,
    case_id: uuid.UUID,
    payload: InsightCreateRequest,
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> InsightOut:
    """Append an investigator-authored insight snapshot (always INVESTIGATOR_AUTHORED)."""
    _require_writable_account(auth_ctx)
    case_obj = _assert_case_access(db, case_id=case_id, auth_ctx=auth_ctx)

    provenance = dict(payload.provenance_json or {})
    provenance["authored_by"] = str(auth_ctx.user.id)
    provenance["origin"] = "INVESTIGATOR_AUTHORED"

    snap = CaseInsightsSnapshot(
        id=uuid.uuid4(),
        case_id=case_obj.id,
        insight_category=payload.insight_category,
        source_origin="INVESTIGATOR_AUTHORED",
        insight_data_json=payload.insight_data_json,
        provenance_json=provenance,
        uncertainty_statement=payload.uncertainty_statement,
        created_by_id=auth_ctx.user.id,
    )
    try:
        db.add(snap)
        db.flush()
        record_audit_event(
            db,
            actor_id=auth_ctx.user.id,
            case_id=case_obj.id,
            entity_type="case_insight",
            entity_code=case_obj.case_code,
            action="INSIGHT_CREATED",
            ip_address=ip_address,
            details={
                "insight_id": str(snap.id),
                "insight_category": payload.insight_category,
                "source_origin": "INVESTIGATOR_AUTHORED",
            },
        )
        db.commit()
        db.refresh(snap)
        return InsightOut.model_validate(snap)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database failure creating investigator insight")
        raise InsightPersistenceError("Failed to create case insight.") from exc


def generate_system_insight_snapshot(
    db: Session,
    *,
    case_id: uuid.UUID,
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> InsightOut:
    """Generate a deterministic, explainable CASE_COMPLETENESS snapshot from case records."""
    _require_writable_account(auth_ctx)
    case_obj = _assert_case_access(db, case_id=case_id, auth_ctx=auth_ctx)
    now = datetime.now(timezone.utc)

    evidences = db.execute(
        select(EvidenceItem).where(EvidenceItem.case_id == case_id, EvidenceItem.deleted_at.is_(None))
    ).scalars().all()
    analyses = db.execute(
        select(AiAnalysisRecord).where(
            AiAnalysisRecord.case_id == case_id, AiAnalysisRecord.deleted_at.is_(None)
        )
    ).scalars().all()
    tasks = db.execute(
        select(InvestigationTask).where(
            InvestigationTask.case_id == case_id, InvestigationTask.deleted_at.is_(None)
        )
    ).scalars().all()
    corrs = db.execute(
        select(EvidenceCorrelation).where(
            EvidenceCorrelation.case_id == case_id, EvidenceCorrelation.deleted_at.is_(None)
        )
    ).scalars().all()
    reviewed_corr_ids = set(
        db.execute(
            select(CorrelationReview.correlation_id).where(CorrelationReview.case_id == case_id)
        ).scalars().all()
    )

    pending_analysis_reviews = [
        str(a.id)
        for a in analyses
        if a.processing_status == "Completed" and a.review_status != "Reviewed"
    ]
    failed_analyses = [str(a.id) for a in analyses if a.processing_status == "Failed"]
    unassigned_tasks = [
        str(t.id)
        for t in tasks
        if t.assignee_id is None and t.status not in ("COMPLETED", "CANCELLED")
    ]
    overdue_tasks = [
        str(t.id)
        for t in tasks
        if t.due_date is not None
        and t.due_date < now.date()
        and t.status not in ("COMPLETED", "CANCELLED")
    ]
    unreviewed_correlations = [str(c.id) for c in corrs if c.id not in reviewed_corr_ids]

    gaps: list[dict[str, object]] = []
    if not evidences:
        gaps.append({"rule": "RULE_NO_EVIDENCE", "summary": "No active evidence items registered."})
    if pending_analysis_reviews:
        gaps.append(
            {
                "rule": "RULE_PENDING_ANALYSIS_REVIEW",
                "count": len(pending_analysis_reviews),
                "analysis_ids": pending_analysis_reviews,
            }
        )
    if unassigned_tasks:
        gaps.append(
            {
                "rule": "RULE_UNASSIGNED_TASKS",
                "count": len(unassigned_tasks),
                "task_ids": unassigned_tasks,
            }
        )
    if overdue_tasks:
        gaps.append(
            {
                "rule": "RULE_OVERDUE_TASKS",
                "count": len(overdue_tasks),
                "task_ids": overdue_tasks,
            }
        )
    if unreviewed_correlations:
        gaps.append(
            {
                "rule": "RULE_UNREVIEWED_CORRELATIONS",
                "count": len(unreviewed_correlations),
                "correlation_ids": unreviewed_correlations,
            }
        )
    if failed_analyses:
        gaps.append(
            {
                "rule": "RULE_FAILED_ANALYSES",
                "count": len(failed_analyses),
                "analysis_ids": failed_analyses,
            }
        )

    insight_data = {
        "evidence_count": len(evidences),
        "analysis_count": len(analyses),
        "task_count": len(tasks),
        "correlation_count": len(corrs),
        "gaps": gaps,
        "human_review_required": True,
    }
    provenance = {
        "origin": "SYSTEM_GENERATED",
        "generated_at": now.isoformat(),
        "rules_evaluated": [
            "RULE_NO_EVIDENCE",
            "RULE_PENDING_ANALYSIS_REVIEW",
            "RULE_UNASSIGNED_TASKS",
            "RULE_OVERDUE_TASKS",
            "RULE_UNREVIEWED_CORRELATIONS",
            "RULE_FAILED_ANALYSES",
        ],
        "source_record_counts": {
            "evidence_items": len(evidences),
            "ai_analyses": len(analyses),
            "investigation_tasks": len(tasks),
            "evidence_correlations": len(corrs),
        },
    }
    uncertainty = (
        "Deterministic case-completeness summary derived from current database records only. "
        "Does not evaluate evidentiary sufficiency, guilt, or legal conclusions; qualified "
        "human investigator review is required."
    )

    snap = CaseInsightsSnapshot(
        id=uuid.uuid4(),
        case_id=case_obj.id,
        insight_category="CASE_COMPLETENESS",
        source_origin="SYSTEM_GENERATED",
        insight_data_json=insight_data,
        provenance_json=provenance,
        uncertainty_statement=uncertainty,
        created_by_id=auth_ctx.user.id,
    )
    try:
        db.add(snap)
        db.flush()
        record_audit_event(
            db,
            actor_id=auth_ctx.user.id,
            case_id=case_obj.id,
            entity_type="case_insight",
            entity_code=case_obj.case_code,
            action="INSIGHT_SNAPSHOT_GENERATED",
            ip_address=ip_address,
            details={
                "insight_id": str(snap.id),
                "gap_count": len(gaps),
                "source_origin": "SYSTEM_GENERATED",
            },
        )
        db.commit()
        db.refresh(snap)
        return InsightOut.model_validate(snap)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database failure generating system insight snapshot")
        raise InsightPersistenceError("Failed to generate case insight snapshot.") from exc


def list_case_insights(
    db: Session,
    *,
    case_id: uuid.UUID,
    insight_category: InsightCategory | None = None,
    source_origin: InsightOrigin | None = None,
    page: int = 1,
    page_size: int = 20,
    auth_ctx: AuthContext,
) -> InsightListResponse:
    _assert_case_access(db, case_id=case_id, auth_ctx=auth_ctx)
    stmt = select(CaseInsightsSnapshot).where(CaseInsightsSnapshot.case_id == case_id)
    if insight_category:
        stmt = stmt.where(CaseInsightsSnapshot.insight_category == insight_category)
    if source_origin:
        stmt = stmt.where(CaseInsightsSnapshot.source_origin == source_origin)

    rows = db.execute(stmt.order_by(CaseInsightsSnapshot.created_at.desc())).scalars().all()
    total = len(rows)
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    start = (page - 1) * page_size
    return InsightListResponse(
        case_id=case_id,
        items=[InsightOut.model_validate(r) for r in rows[start : start + page_size]],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def get_case_insight(
    db: Session,
    *,
    case_id: uuid.UUID,
    insight_id: uuid.UUID,
    auth_ctx: AuthContext,
) -> InsightOut:
    _assert_case_access(db, case_id=case_id, auth_ctx=auth_ctx)
    snap = db.execute(
        select(CaseInsightsSnapshot).where(
            CaseInsightsSnapshot.id == insight_id,
            CaseInsightsSnapshot.case_id == case_id,
        )
    ).scalar_one_or_none()
    if snap is None:
        raise InsightNotFoundError("Case insight snapshot was not found.")
    return InsightOut.model_validate(snap)
