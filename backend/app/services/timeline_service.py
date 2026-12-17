"""Read-oriented Case Investigation Timeline aggregation and curated timeline events."""

from __future__ import annotations

import logging
import math
import uuid
from typing import TYPE_CHECKING, Literal

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.analysis import AiAnalysisRecord, AnalysisReview
from app.models.biometrics import DnaRecord, FingerprintRecord
from app.models.case import Case
from app.models.evidence import EvidenceCustodyEvent, EvidenceItem
from app.models.intelligence import (
    CorrelationReview,
    EvidenceCorrelation,
    InvestigationTask,
    TaskHistoryEvent,
    TimelineEvent,
)
from app.schemas.task import (
    CuratedTimelineEventOut,
    TimelineEntryOut,
    TimelineEventCreateRequest,
    TimelineListResponse,
)
from app.services.audit_service import record_audit_event
from app.services.task_service import (
    TaskNotFoundError,
    TaskPersistenceError,
    TaskValidationError,
    _assert_case_access,
    _require_writable_account,
)

if TYPE_CHECKING:
    from app.api.dependencies.auth import AuthContext

logger = logging.getLogger(__name__)


def _verify_curated_source_ref(
    db: Session,
    *,
    case_id: uuid.UUID,
    source_entity_type: str,
    source_entity_id: uuid.UUID | None,
) -> None:
    if source_entity_id is None:
        return
    if source_entity_type == "CASE":
        if source_entity_id != case_id:
            raise TaskValidationError("CASE timeline source_entity_id must match case_id.")
        return
    if source_entity_type == "EVIDENCE_ITEM":
        row = db.execute(
            select(EvidenceItem.id).where(
                EvidenceItem.id == source_entity_id,
                EvidenceItem.case_id == case_id,
                EvidenceItem.deleted_at.is_(None),
            )
        ).first()
    elif source_entity_type == "AI_ANALYSIS":
        row = db.execute(
            select(AiAnalysisRecord.id).where(
                AiAnalysisRecord.id == source_entity_id,
                AiAnalysisRecord.case_id == case_id,
                AiAnalysisRecord.deleted_at.is_(None),
            )
        ).first()
    elif source_entity_type == "INVESTIGATION_TASK":
        row = db.execute(
            select(InvestigationTask.id).where(
                InvestigationTask.id == source_entity_id,
                InvestigationTask.case_id == case_id,
                InvestigationTask.deleted_at.is_(None),
            )
        ).first()
    elif source_entity_type == "CORRELATION":
        row = db.execute(
            select(EvidenceCorrelation.id).where(
                EvidenceCorrelation.id == source_entity_id,
                EvidenceCorrelation.case_id == case_id,
                EvidenceCorrelation.deleted_at.is_(None),
            )
        ).first()
    else:
        raise TaskValidationError(f"Unsupported timeline source_entity_type '{source_entity_type}'.")

    if row is None:
        raise TaskNotFoundError(
            f"Referenced {source_entity_type} was not found in this investigation case."
        )


def create_curated_timeline_event(
    db: Session,
    *,
    case_id: uuid.UUID,
    payload: TimelineEventCreateRequest,
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> CuratedTimelineEventOut:
    """Create an investigator-curated timeline entry without modifying audit/custody ledgers."""
    _require_writable_account(auth_ctx)
    case_obj = _assert_case_access(db, case_id=case_id, auth_ctx=auth_ctx)
    _verify_curated_source_ref(
        db,
        case_id=case_obj.id,
        source_entity_type=payload.source_entity_type,
        source_entity_id=payload.source_entity_id,
    )

    ev = TimelineEvent(
        id=uuid.uuid4(),
        case_id=case_obj.id,
        source_entity_type=payload.source_entity_type,
        source_entity_id=payload.source_entity_id,
        event_type=payload.event_type,
        event_timestamp=payload.event_timestamp,
        display_summary=payload.display_summary,
        provenance_json={"origin": "INVESTIGATOR_CURATED"},
        created_by_id=auth_ctx.user.id,
    )
    try:
        db.add(ev)
        db.flush()
        record_audit_event(
            db,
            actor_id=auth_ctx.user.id,
            case_id=case_obj.id,
            entity_type="timeline_event",
            entity_code=case_obj.case_code,
            action="TIMELINE_EVENT_CREATED",
            ip_address=ip_address,
            details={"timeline_event_id": str(ev.id), "event_type": payload.event_type},
        )
        db.commit()
        db.refresh(ev)
        return CuratedTimelineEventOut.model_validate(ev)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database failure creating curated timeline event")
        raise TaskPersistenceError("Failed to create timeline event.") from exc


def get_case_timeline(
    db: Session,
    *,
    case_id: uuid.UUID,
    page: int = 1,
    page_size: int = 50,
    sort_order: Literal["asc", "desc"] = "asc",
    auth_ctx: AuthContext,
) -> TimelineListResponse:
    """Aggregate read-only chronological projections across authorized case sources."""
    case_obj = _assert_case_access(db, case_id=case_id, auth_ctx=auth_ctx)
    entries: list[TimelineEntryOut] = []

    # 1. Case registration
    entries.append(
        TimelineEntryOut(
            source_type="CASE",
            source_id=case_obj.id,
            event_type="CASE_REGISTERED",
            event_timestamp=case_obj.created_at,
            display_summary=f"Case {case_obj.case_code} registered ({case_obj.title}).",
            actor_id=case_obj.lead_investigator_id,
            provenance={"case_code": case_obj.case_code, "status": case_obj.status},
        )
    )

    # 2. Evidence items (never expose storage_object_key)
    ev_rows = db.execute(
        select(EvidenceItem).where(
            EvidenceItem.case_id == case_id,
            EvidenceItem.deleted_at.is_(None),
        )
    ).scalars().all()
    for ev in ev_rows:
        entries.append(
            TimelineEntryOut(
                source_type="EVIDENCE_ITEM",
                source_id=ev.id,
                event_type="EVIDENCE_REGISTERED",
                event_timestamp=ev.uploaded_at,
                display_summary=f"Evidence {ev.evidence_code} ({ev.evidence_type}) registered.",
                actor_id=ev.uploaded_by_id,
                provenance={"evidence_code": ev.evidence_code, "evidence_type": ev.evidence_type},
            )
        )

    # 3. Evidence custody events
    custody_rows = db.execute(
        select(EvidenceCustodyEvent, EvidenceItem.evidence_code)
        .join(EvidenceItem, EvidenceItem.id == EvidenceCustodyEvent.evidence_id)
        .where(
            EvidenceItem.case_id == case_id,
            EvidenceItem.deleted_at.is_(None),
        )
    ).all()
    for ce, ev_code in custody_rows:
        entries.append(
            TimelineEntryOut(
                source_type="EVIDENCE_CUSTODY_EVENT",
                source_id=ce.id,
                event_type=ce.event_type,
                event_timestamp=ce.occurred_at,
                display_summary=f"Custody [{ev_code}]: {ce.description}",
                actor_id=ce.actor_id,
                provenance={"evidence_code": ev_code},
            )
        )

    # 4. AI analysis records & reviews
    analysis_rows = db.execute(
        select(AiAnalysisRecord).where(
            AiAnalysisRecord.case_id == case_id,
            AiAnalysisRecord.deleted_at.is_(None),
        )
    ).scalars().all()
    for ar in analysis_rows:
        entries.append(
            TimelineEntryOut(
                source_type="AI_ANALYSIS",
                source_id=ar.id,
                event_type="AI_ANALYSIS_QUEUED",
                event_timestamp=ar.created_at,
                display_summary=f"Analysis {ar.analysis_code} ({ar.modality}, {ar.ai_inference_mode}).",
                actor_id=ar.created_by_id,
                provenance={"analysis_code": ar.analysis_code, "processing_status": ar.processing_status},
            )
        )

    review_rows = db.execute(
        select(AnalysisReview, AiAnalysisRecord.analysis_code)
        .join(AiAnalysisRecord, AiAnalysisRecord.id == AnalysisReview.analysis_id)
        .where(
            AiAnalysisRecord.case_id == case_id,
            AiAnalysisRecord.deleted_at.is_(None),
        )
    ).all()
    for rev, a_code in review_rows:
        entries.append(
            TimelineEntryOut(
                source_type="ANALYSIS_REVIEW",
                source_id=rev.id,
                event_type="ANALYSIS_REVIEWED",
                event_timestamp=rev.reviewed_at,
                display_summary=f"Analysis {a_code} reviewed: {rev.review_status}.",
                actor_id=rev.reviewer_id,
                provenance={"analysis_code": a_code, "review_status": rev.review_status},
            )
        )

    # 5. Correlations & reviews
    corr_rows = db.execute(
        select(EvidenceCorrelation).where(
            EvidenceCorrelation.case_id == case_id,
            EvidenceCorrelation.deleted_at.is_(None),
        )
    ).scalars().all()
    for corr in corr_rows:
        entries.append(
            TimelineEntryOut(
                source_type="EVIDENCE_CORRELATION",
                source_id=corr.id,
                event_type="CORRELATION_CREATED",
                event_timestamp=corr.created_at,
                display_summary=f"Correlation {corr.correlation_code} ({corr.correlation_type}).",
                actor_id=corr.created_by_id,
                provenance={"correlation_code": corr.correlation_code, "source_origin": corr.source_origin},
            )
        )

    corr_rev_rows = db.execute(
        select(CorrelationReview, EvidenceCorrelation.correlation_code)
        .join(EvidenceCorrelation, EvidenceCorrelation.id == CorrelationReview.correlation_id)
        .where(
            CorrelationReview.case_id == case_id,
            EvidenceCorrelation.deleted_at.is_(None),
        )
    ).all()
    for crev, c_code in corr_rev_rows:
        entries.append(
            TimelineEntryOut(
                source_type="CORRELATION_REVIEW",
                source_id=crev.id,
                event_type="CORRELATION_REVIEWED",
                event_timestamp=crev.reviewed_at,
                display_summary=f"Correlation {c_code} review: {crev.review_decision}.",
                actor_id=crev.reviewer_id,
                provenance={"correlation_code": c_code, "review_decision": crev.review_decision},
            )
        )

    # 6. Investigation tasks & task history
    task_hist_rows = db.execute(
        select(TaskHistoryEvent, InvestigationTask.task_code)
        .join(InvestigationTask, InvestigationTask.id == TaskHistoryEvent.task_id)
        .where(
            TaskHistoryEvent.case_id == case_id,
            InvestigationTask.deleted_at.is_(None),
        )
    ).all()
    for th, t_code in task_hist_rows:
        entries.append(
            TimelineEntryOut(
                source_type="TASK_HISTORY",
                source_id=th.id,
                event_type=th.event_type,
                event_timestamp=th.occurred_at,
                display_summary=f"Task {t_code}: {th.event_type}.",
                actor_id=th.actor_id,
                provenance={"task_code": t_code},
            )
        )

    # 7. Curated timeline events
    curated_rows = db.execute(
        select(TimelineEvent).where(TimelineEvent.case_id == case_id)
    ).scalars().all()
    for ce in curated_rows:
        entries.append(
            TimelineEntryOut(
                source_type="TIMELINE_EVENT",
                source_id=ce.id,
                event_type=ce.event_type,
                event_timestamp=ce.event_timestamp,
                display_summary=ce.display_summary,
                actor_id=ce.created_by_id,
                provenance=ce.provenance_json,
            )
        )

    # 8. Biometric-permission-gated events (never expose templates or STR vectors)
    if "biometrics:fingerprint" in auth_ctx.permissions:
        fp_rows = db.execute(
            select(FingerprintRecord).where(
                FingerprintRecord.case_id == case_id,
                FingerprintRecord.deleted_at.is_(None),
            )
        ).scalars().all()
        for fp in fp_rows:
            entries.append(
                TimelineEntryOut(
                    source_type="FINGERPRINT_RECORD",
                    source_id=fp.id,
                    event_type="FINGERPRINT_RECORD_CREATED",
                    event_timestamp=fp.created_at,
                    display_summary=f"Fingerprint record {fp.record_code} ({fp.category}) logged.",
                    actor_id=fp.created_by_id,
                    provenance={"record_code": fp.record_code, "category": fp.category},
                )
            )

    if "biometrics:dna" in auth_ctx.permissions:
        dna_rows = db.execute(
            select(DnaRecord).where(
                DnaRecord.case_id == case_id,
                DnaRecord.deleted_at.is_(None),
            )
        ).scalars().all()
        for dna in dna_rows:
            entries.append(
                TimelineEntryOut(
                    source_type="DNA_RECORD",
                    source_id=dna.id,
                    event_type="DNA_RECORD_CREATED",
                    event_timestamp=dna.created_at,
                    display_summary=f"DNA sample record {dna.record_code} ({dna.sample_type}) logged.",
                    actor_id=dna.created_by_id,
                    provenance={"record_code": dna.record_code, "sample_type": dna.sample_type},
                )
            )

    # Deterministic sort: (event_timestamp, source_type, str(source_id))
    entries.sort(
        key=lambda item: (item.event_timestamp, item.source_type, str(item.source_id)),
        reverse=(sort_order == "desc"),
    )

    total = len(entries)
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    start = (page - 1) * page_size
    return TimelineListResponse(
        case_id=case_id,
        items=entries[start : start + page_size],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )
