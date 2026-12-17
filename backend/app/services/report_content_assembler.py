"""Comprehensive 22-section forensic report content assembler with biometric filtering."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.analysis import AiAnalysisRecord, AnalysisDerivative, AnalysisReview
from app.models.biometrics import (
    DnaLabReport,
    DnaManualComparison,
    DnaProfile,
    DnaRecord,
    FingerprintComparison,
    FingerprintRecord,
)
from app.models.case import Case, CaseAssignment
from app.models.evidence import EvidenceCustodyEvent, EvidenceItem
from app.models.intelligence import (
    CaseInsightsSnapshot,
    CorrelationReview,
    EvidenceCorrelation,
    InvestigationReport,
    InvestigationTask,
    ReportReview,
)
from app.services.report_templates import (
    ReportTemplateId,
    ReportTemplateRegistry,
    default_template_registry,
)
from app.services.timeline_service import get_case_timeline

if TYPE_CHECKING:
    from app.api.dependencies.auth import AuthContext

MANDATORY_FORENSIC_LIMITATIONS = (
    "Preliminary forensic report. AI-generated detections, tracks, authenticity indicators, "
    "and automated correlations are non-conclusive investigative aids with uncalibrated "
    "confidence scores and must not be treated as proof of guilt, identity, or legal "
    "authenticity without qualified human forensic examination."
)


def _sanitized_investigator_text(
    investigator_sections: dict[str, Any] | None,
    key: str,
) -> str | None:
    if not investigator_sections or key not in investigator_sections:
        return None
    val = investigator_sections.get(key)
    if val is None:
        return None
    if isinstance(val, str):
        cleaned = val.strip()
        return cleaned or None
    return str(val).strip() or None


def assemble_forensic_report_content(
    db: Session,
    *,
    case_obj: Case,
    report: InvestigationReport,
    version_number: int,
    template_id: ReportTemplateId | str = "COMPREHENSIVE_FORENSIC",
    investigator_sections: dict[str, Any] | None = None,
    auth_ctx: AuthContext,
    registry: ReportTemplateRegistry | None = None,
) -> dict[str, Any]:
    """Assemble authorized, provenance-preserving multi-section forensic report content."""
    tmpl_reg = registry or default_template_registry
    tmpl_spec = tmpl_reg.validate(str(template_id))
    now = datetime.now(timezone.utc)

    has_fp_perm = "biometrics:fingerprint" in auth_ctx.permissions
    has_dna_perm = "biometrics:dna" in auth_ctx.permissions

    # Load case-scoped source records
    assignments = db.execute(
        select(CaseAssignment)
        .options(selectinload(CaseAssignment.user))
        .where(CaseAssignment.case_id == case_obj.id, CaseAssignment.revoked_at.is_(None))
    ).scalars().all()

    evidences = db.execute(
        select(EvidenceItem).where(
            EvidenceItem.case_id == case_obj.id, EvidenceItem.deleted_at.is_(None)
        )
    ).scalars().all()

    custody_rows = db.execute(
        select(EvidenceCustodyEvent, EvidenceItem.evidence_code)
        .join(EvidenceItem, EvidenceItem.id == EvidenceCustodyEvent.evidence_id)
        .where(EvidenceItem.case_id == case_obj.id, EvidenceItem.deleted_at.is_(None))
        .order_by(EvidenceCustodyEvent.occurred_at.asc())
    ).all()

    analyses = db.execute(
        select(AiAnalysisRecord)
        .options(
            selectinload(AiAnalysisRecord.derivatives),
            selectinload(AiAnalysisRecord.reviews),
        )
        .where(AiAnalysisRecord.case_id == case_obj.id, AiAnalysisRecord.deleted_at.is_(None))
    ).scalars().all()

    correlations = db.execute(
        select(EvidenceCorrelation)
        .options(selectinload(EvidenceCorrelation.reviews))
        .where(
            EvidenceCorrelation.case_id == case_obj.id,
            EvidenceCorrelation.deleted_at.is_(None),
        )
    ).scalars().all()

    # Filter correlations so unauthorized biometric entities never leak indirectly
    authorized_correlations: list[EvidenceCorrelation] = []
    for c in correlations:
        types = {c.source_entity_type, c.target_entity_type}
        if "FINGERPRINT_RECORD" in types and not has_fp_perm:
            continue
        if "DNA_RECORD" in types and not has_dna_perm:
            continue
        authorized_correlations.append(c)

    tasks = db.execute(
        select(InvestigationTask).where(
            InvestigationTask.case_id == case_obj.id, InvestigationTask.deleted_at.is_(None)
        )
    ).scalars().all()

    insights = db.execute(
        select(CaseInsightsSnapshot)
        .where(CaseInsightsSnapshot.case_id == case_obj.id)
        .order_by(CaseInsightsSnapshot.created_at.desc())
    ).scalars().all()

    report_reviews = db.execute(
        select(ReportReview)
        .where(ReportReview.report_id == report.id)
        .order_by(ReportReview.reviewed_at.asc())
    ).scalars().all()

    fp_records: list[FingerprintRecord] = []
    fp_comparisons: list[FingerprintComparison] = []
    if has_fp_perm:
        fp_records = list(
            db.execute(
                select(FingerprintRecord).where(
                    FingerprintRecord.case_id == case_obj.id,
                    FingerprintRecord.deleted_at.is_(None),
                )
            ).scalars().all()
        )
        fp_comparisons = list(
            db.execute(
                select(FingerprintComparison).where(
                    FingerprintComparison.case_id == case_obj.id
                )
            ).scalars().all()
        )

    dna_records: list[DnaRecord] = []
    dna_reports: list[DnaLabReport] = []
    dna_comparisons: list[DnaManualComparison] = []
    if has_dna_perm:
        dna_records = list(
            db.execute(
                select(DnaRecord).where(
                    DnaRecord.case_id == case_obj.id, DnaRecord.deleted_at.is_(None)
                )
            ).scalars().all()
        )
        dna_reports = list(
            db.execute(
                select(DnaLabReport).where(
                    DnaLabReport.case_id == case_obj.id, DnaLabReport.deleted_at.is_(None)
                )
            ).scalars().all()
        )
        dna_comparisons = list(
            db.execute(
                select(DnaManualComparison).where(DnaManualComparison.case_id == case_obj.id)
            ).scalars().all()
        )

    timeline_resp = get_case_timeline(
        db, case_id=case_obj.id, page=1, page_size=100, sort_order="asc", auth_ctx=auth_ctx
    )

    image_analyses = [a for a in analyses if a.modality == "Image"]
    video_analyses = [a for a in analyses if a.modality == "Video"]
    authenticity_entries = [
        {
            "analysis_code": a.analysis_code,
            "modality": a.modality,
            "authenticity": a.preliminary_results_json.get("authenticity"),
        }
        for a in analyses
        if isinstance(a.preliminary_results_json, dict)
        and a.preliminary_results_json.get("authenticity") is not None
    ]

    # Build individual section payloads (None = omit if optional & empty)
    section_builders: dict[str, dict[str, Any] | None] = {}

    section_builders["cover_page"] = {
        "origin": "SYSTEM_GENERATED",
        "platform": "ThirdEye Forensic Investigation & Evidence Intelligence Platform",
        "report_title": report.title,
        "report_code": report.report_code,
        "case_code": case_obj.case_code,
        "template_id": tmpl_spec.template_id,
        "template_name": tmpl_spec.name,
        "generated_at": now.isoformat(),
    }

    section_builders["report_identification"] = {
        "origin": "SYSTEM_GENERATED",
        "report_id": str(report.id),
        "report_code": report.report_code,
        "version_number": version_number,
        "status": report.status,
        "created_by_id": str(auth_ctx.user.id),
        "created_at": now.isoformat(),
    }

    exec_text = _sanitized_investigator_text(investigator_sections, "executive_summary")
    section_builders["executive_summary"] = {
        "origin": "INVESTIGATOR_AUTHORED" if exec_text else "SYSTEM_GENERATED",
        "summary_text": exec_text
        or f"Case {case_obj.case_code} ({case_obj.title}) — {len(evidences)} evidence item(s), {len(analyses)} analysis record(s).",
        "human_review_required": True,
    }

    section_builders["case_information"] = {
        "origin": "SYSTEM_GENERATED",
        "case_id": str(case_obj.id),
        "case_code": case_obj.case_code,
        "title": case_obj.title,
        "category": case_obj.category,
        "priority": case_obj.priority,
        "status": case_obj.status,
        "incident_date": case_obj.incident_date.isoformat() if case_obj.incident_date else None,
        "incident_location": case_obj.incident_location,
        "assigned_investigators": [
            {
                "investigator_code": a.user.investigator_code if a.user else None,
                "assignment_role": a.assignment_role,
            }
            for a in assignments
        ],
    }

    for inv_key in (
        "objectives_and_scope",
        "incident_background",
        "investigative_methodology",
        "investigator_observations",
        "conclusion_and_recommendations",
    ):
        txt = _sanitized_investigator_text(investigator_sections, inv_key)
        section_builders[inv_key] = (
            {"origin": "INVESTIGATOR_AUTHORED", "text": txt} if txt else None
        )

    section_builders["evidence_register"] = (
        {
            "origin": "SYSTEM_GENERATED",
            "count": len(evidences),
            "items": [
                {
                    "evidence_code": e.evidence_code,
                    "evidence_type": e.evidence_type,
                    "evidence_name": e.evidence_name,
                    "mime_type": e.mime_type,
                    "file_size_bytes": e.file_size_bytes,
                    "sha256_hash": e.sha256_hash,
                    "status": e.status,
                    "uploaded_at": e.uploaded_at.isoformat(),
                }
                for e in evidences
            ],
        }
        if evidences
        else None
    )

    section_builders["chain_of_custody"] = (
        {
            "origin": "SYSTEM_GENERATED",
            "count": len(custody_rows),
            "events": [
                {
                    "evidence_code": ev_code,
                    "event_type": ce.event_type,
                    "description": ce.description,
                    "occurred_at": ce.occurred_at.isoformat(),
                }
                for ce, ev_code in custody_rows
            ],
        }
        if custody_rows
        else None
    )

    section_builders["crime_scene_image_analysis"] = (
        {
            "origin": "AI_ENGINE_PRELIMINARY",
            "human_review_required": True,
            "count": len(image_analyses),
            "records": [
                {
                    "analysis_code": a.analysis_code,
                    "inference_mode": a.ai_inference_mode,
                    "model_version": a.model_version,
                    "processing_status": a.processing_status,
                    "review_status": a.review_status,
                    "derivative_count": len(a.derivatives),
                    "preliminary_note": "Preliminary AI output requiring human review.",
                }
                for a in image_analyses
            ],
        }
        if image_analyses
        else None
    )

    section_builders["cctv_video_intelligence"] = (
        {
            "origin": "AI_ENGINE_PRELIMINARY",
            "human_review_required": True,
            "count": len(video_analyses),
            "records": [
                {
                    "analysis_code": a.analysis_code,
                    "inference_mode": a.ai_inference_mode,
                    "model_version": a.model_version,
                    "processing_status": a.processing_status,
                    "review_status": a.review_status,
                    "extracted_frame_count": sum(
                        1 for d in a.derivatives if d.derivative_type == "EXTRACTED_FRAME"
                    ),
                    "preliminary_note": "Temporary visual tracking associations only; not biometric identity.",
                }
                for a in video_analyses
            ],
        }
        if video_analyses
        else None
    )

    section_builders["digital_evidence_authenticity"] = (
        {
            "origin": "AI_ENGINE_PRELIMINARY",
            "human_review_required": True,
            "count": len(authenticity_entries),
            "records": authenticity_entries,
        }
        if authenticity_entries
        else None
    )

    section_builders["fingerprint_examination"] = (
        {
            "origin": "SYSTEM_GENERATED",
            "record_count": len(fp_records),
            "comparison_count": len(fp_comparisons),
            "records": [
                {
                    "record_code": fp.record_code,
                    "category": fp.category,
                    "status": fp.status,
                    "collection_location": fp.collection_location,
                }
                for fp in fp_records
            ],
            "comparisons": [
                {
                    "id": str(fc.id),
                    "outcome": fc.comparison_outcome,
                    "review_status": fc.review_status,
                }
                for fc in fp_comparisons
            ],
        }
        if has_fp_perm and (fp_records or fp_comparisons)
        else None
    )

    section_builders["dna_records_and_lab_reports"] = (
        {
            "origin": "SYSTEM_GENERATED",
            "record_count": len(dna_records),
            "lab_report_count": len(dna_reports),
            "comparison_count": len(dna_comparisons),
            "records": [
                {
                    "record_code": d.record_code,
                    "sample_type": d.sample_type,
                    "laboratory_name": d.laboratory_name,
                    "report_status": d.report_status,
                }
                for d in dna_records
            ],
            "comparisons": [
                {
                    "id": str(dc.id),
                    "outcome": dc.comparison_outcome,
                    "review_status": dc.review_status,
                }
                for dc in dna_comparisons
            ],
        }
        if has_dna_perm and (dna_records or dna_reports or dna_comparisons)
        else None
    )

    section_builders["evidence_correlations"] = (
        {
            "origin": "SYSTEM_AND_INVESTIGATOR",
            "note": "Correlations are investigative leads only, never proof of guilt.",
            "count": len(authorized_correlations),
            "items": [
                {
                    "correlation_code": c.correlation_code,
                    "correlation_type": c.correlation_type,
                    "source_origin": c.source_origin,
                    "rationale": c.rationale,
                    "confidence_score": c.confidence_score,
                    "review_count": len(c.reviews),
                }
                for c in authorized_correlations
            ],
        }
        if authorized_correlations
        else None
    )

    section_builders["investigation_timeline"] = (
        {
            "origin": "SYSTEM_GENERATED",
            "total": timeline_resp.total,
            "events": [item.model_dump(mode="json") for item in timeline_resp.items],
        }
        if timeline_resp.items
        else None
    )

    section_builders["case_insights_and_tasks"] = (
        {
            "origin": "SYSTEM_AND_INVESTIGATOR",
            "insights": [
                {
                    "id": str(ins.id),
                    "category": ins.insight_category,
                    "source_origin": ins.source_origin,
                    "uncertainty_statement": ins.uncertainty_statement,
                }
                for ins in insights
            ],
            "tasks": [
                {
                    "task_code": t.task_code,
                    "title": t.title,
                    "priority": t.priority,
                    "status": t.status,
                }
                for t in tasks
            ],
        }
        if (insights or tasks)
        else None
    )

    section_builders["limitations_and_uncertainty"] = {
        "origin": "SYSTEM_GENERATED",
        "human_review_required": True,
        "statement": MANDATORY_FORENSIC_LIMITATIONS,
    }

    section_builders["reviewer_comments_and_approval"] = (
        {
            "origin": "INVESTIGATOR_AUTHORED",
            "count": len(report_reviews),
            "reviews": [
                {
                    "reviewer_id": str(r.reviewer_id),
                    "review_decision": r.review_decision,
                    "rationale": r.rationale,
                    "reviewed_at": r.reviewed_at.isoformat(),
                }
                for r in report_reviews
            ],
        }
        if report_reviews
        else None
    )

    app_refs: list[dict[str, str]] = [
        {"type": "EVIDENCE_ITEM", "code": e.evidence_code} for e in evidences
    ] + [{"type": "AI_ANALYSIS", "code": a.analysis_code} for a in analyses]
    if has_fp_perm:
        app_refs.extend({"type": "FINGERPRINT_RECORD", "code": fp.record_code} for fp in fp_records)
    if has_dna_perm:
        app_refs.extend({"type": "DNA_RECORD", "code": d.record_code} for d in dna_records)

    section_builders["appendices_and_references"] = (
        {"origin": "SYSTEM_GENERATED", "references": app_refs} if app_refs else None
    )

    # Assemble ordered template sections (omitting optional empty/unauthorized sections)
    ordered_sections: list[dict[str, Any]] = []
    for sec_spec in tmpl_spec.sections:
        if any(perm not in auth_ctx.permissions for perm in sec_spec.required_permissions):
            continue
        payload = section_builders.get(sec_spec.key)
        if payload is None and not sec_spec.required:
            continue
        if payload is None and sec_spec.required:
            payload = {
                "origin": "SYSTEM_GENERATED",
                "note": "No records currently available for this section.",
            }
        ordered_sections.append(
            {
                "section_number": sec_spec.section_number,
                "key": sec_spec.key,
                "title": sec_spec.title,
                "required": sec_spec.required,
                "data": payload,
            }
        )

    result: dict[str, Any] = {
        "template_id": tmpl_spec.template_id,
        "template_name": tmpl_spec.name,
        "sections": ordered_sections,
        "case": section_builders["case_information"],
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
            for c in authorized_correlations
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
        "uncertainty_statement": MANDATORY_FORENSIC_LIMITATIONS,
    }
    if has_fp_perm:
        result["fingerprints"] = [
            {"record_code": fp.record_code, "category": fp.category, "status": fp.status}
            for fp in fp_records
        ]
    if has_dna_perm:
        result["dna_records"] = [
            {"record_code": d.record_code, "sample_type": d.sample_type, "report_status": d.report_status}
            for d in dna_records
        ]
    return result
