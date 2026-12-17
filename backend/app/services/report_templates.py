"""Pure-Python Forensic Report Template Registry for ThirdEye Phase 7."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

ReportTemplateId = Literal[
    "COMPREHENSIVE_FORENSIC",
    "CRIME_SCENE_IMAGE",
    "CCTV_VIDEO_INTELLIGENCE",
    "EVIDENCE_AUTHENTICITY",
    "FINGERPRINT_EXAMINATION",
    "DNA_LAB_SUMMARY",
    "CORRELATION_INVESTIGATION_SUMMARY",
]


@dataclass(frozen=True)
class TemplateSectionSpec:
    """Definition of a single ordered section within a forensic report template."""

    section_number: int
    key: str
    title: str
    required: bool = False
    required_permissions: tuple[str, ...] = ()


@dataclass(frozen=True)
class ReportTemplateSpec:
    """Metadata and ordered section layout for a forensic report template."""

    template_id: ReportTemplateId
    name: str
    description: str
    sections: tuple[TemplateSectionSpec, ...]


# Canonical 22 forensic report sections
_ALL_22_SECTIONS: dict[str, TemplateSectionSpec] = {
    "cover_page": TemplateSectionSpec(1, "cover_page", "Report Cover Page", required=True),
    "report_identification": TemplateSectionSpec(
        2, "report_identification", "Report Identification and Version Information", required=True
    ),
    "executive_summary": TemplateSectionSpec(3, "executive_summary", "Executive Summary", required=True),
    "case_information": TemplateSectionSpec(4, "case_information", "Case Information", required=True),
    "objectives_and_scope": TemplateSectionSpec(
        5, "objectives_and_scope", "Investigation Objectives and Scope", required=False
    ),
    "incident_background": TemplateSectionSpec(
        6, "incident_background", "Incident and Investigation Background", required=False
    ),
    "investigative_methodology": TemplateSectionSpec(
        7, "investigative_methodology", "Investigative Methodology", required=False
    ),
    "evidence_register": TemplateSectionSpec(8, "evidence_register", "Evidence Register", required=False),
    "chain_of_custody": TemplateSectionSpec(
        9, "chain_of_custody", "Evidence Collection and Chain of Custody", required=False
    ),
    "crime_scene_image_analysis": TemplateSectionSpec(
        10, "crime_scene_image_analysis", "Crime Scene Image Analysis", required=False
    ),
    "cctv_video_intelligence": TemplateSectionSpec(
        11, "cctv_video_intelligence", "CCTV Video Intelligence and Tracking", required=False
    ),
    "digital_evidence_authenticity": TemplateSectionSpec(
        12, "digital_evidence_authenticity", "Digital Evidence Authenticity Examination", required=False
    ),
    "fingerprint_examination": TemplateSectionSpec(
        13,
        "fingerprint_examination",
        "Fingerprint Examination Records",
        required=False,
        required_permissions=("biometrics:fingerprint",),
    ),
    "dna_records_and_lab_reports": TemplateSectionSpec(
        14,
        "dna_records_and_lab_reports",
        "DNA Records and Laboratory Reports",
        required=False,
        required_permissions=("biometrics:dna",),
    ),
    "evidence_correlations": TemplateSectionSpec(
        15, "evidence_correlations", "Evidence Correlation Findings", required=False
    ),
    "investigation_timeline": TemplateSectionSpec(
        16, "investigation_timeline", "Investigation Timeline", required=False
    ),
    "case_insights_and_tasks": TemplateSectionSpec(
        17, "case_insights_and_tasks", "Case Insights and Outstanding Tasks", required=False
    ),
    "investigator_observations": TemplateSectionSpec(
        18, "investigator_observations", "Investigator Observations and Findings", required=False
    ),
    "limitations_and_uncertainty": TemplateSectionSpec(
        19, "limitations_and_uncertainty", "Limitations and Uncertainty", required=True
    ),
    "conclusion_and_recommendations": TemplateSectionSpec(
        20, "conclusion_and_recommendations", "Conclusion and Recommendations", required=False
    ),
    "reviewer_comments_and_approval": TemplateSectionSpec(
        21, "reviewer_comments_and_approval", "Reviewer Comments and Approval Information", required=False
    ),
    "appendices_and_references": TemplateSectionSpec(
        22, "appendices_and_references", "Appendices and Evidence References", required=False
    ),
}


def _build_sections(*keys: str, required_keys: frozenset[str] = frozenset()) -> tuple[TemplateSectionSpec, ...]:
    result: list[TemplateSectionSpec] = []
    for key in keys:
        base = _ALL_22_SECTIONS[key]
        is_req = base.required or (key in required_keys)
        result.append(
            TemplateSectionSpec(
                section_number=base.section_number,
                key=base.key,
                title=base.title,
                required=is_req,
                required_permissions=base.required_permissions,
            )
        )
    return tuple(result)


class ReportTemplateValidationError(ValueError):
    """Raised when an unknown or invalid report template identifier is requested."""


class ReportTemplateRegistry:
    """Registry of approved forensic report templates and their ordered sections."""

    def __init__(self) -> None:
        self._templates: dict[str, ReportTemplateSpec] = {}
        self._register_defaults()

    def _register_defaults(self) -> None:
        self.register(
            ReportTemplateSpec(
                template_id="COMPREHENSIVE_FORENSIC",
                name="Comprehensive Forensic Investigation Report",
                description="Full 22-section multi-modal forensic dossier covering evidence, AI analyses, biometrics, correlations, timeline, insights, and review history.",
                sections=_build_sections(*_ALL_22_SECTIONS.keys()),
            )
        )
        self.register(
            ReportTemplateSpec(
                template_id="CRIME_SCENE_IMAGE",
                name="Crime Scene Analysis Report",
                description="Focused crime scene image analysis report covering evidence register, custody, RT-DETR preliminary detections, derivatives, and human review.",
                sections=_build_sections(
                    "cover_page",
                    "report_identification",
                    "executive_summary",
                    "case_information",
                    "objectives_and_scope",
                    "investigative_methodology",
                    "evidence_register",
                    "chain_of_custody",
                    "crime_scene_image_analysis",
                    "investigator_observations",
                    "limitations_and_uncertainty",
                    "conclusion_and_recommendations",
                    "reviewer_comments_and_approval",
                    "appendices_and_references",
                    required_keys=frozenset({"crime_scene_image_analysis"}),
                ),
            )
        )
        self.register(
            ReportTemplateSpec(
                template_id="CCTV_VIDEO_INTELLIGENCE",
                name="CCTV Video Intelligence Report",
                description="Focused CCTV video intelligence report covering video evidence, frame sampling, RT-DETR detections, temporary ByteTrack trajectories, and extracted frames.",
                sections=_build_sections(
                    "cover_page",
                    "report_identification",
                    "executive_summary",
                    "case_information",
                    "objectives_and_scope",
                    "investigative_methodology",
                    "evidence_register",
                    "chain_of_custody",
                    "cctv_video_intelligence",
                    "investigation_timeline",
                    "investigator_observations",
                    "limitations_and_uncertainty",
                    "conclusion_and_recommendations",
                    "reviewer_comments_and_approval",
                    "appendices_and_references",
                    required_keys=frozenset({"cctv_video_intelligence"}),
                ),
            )
        )
        self.register(
            ReportTemplateSpec(
                template_id="EVIDENCE_AUTHENTICITY",
                name="Digital Evidence Authenticity Examination Report",
                description="Technical authenticity indicator report covering ELA, noise residuals, compression/FFT checks, video temporal checks, and uncertainty disclosures.",
                sections=_build_sections(
                    "cover_page",
                    "report_identification",
                    "executive_summary",
                    "case_information",
                    "investigative_methodology",
                    "evidence_register",
                    "chain_of_custody",
                    "digital_evidence_authenticity",
                    "investigator_observations",
                    "limitations_and_uncertainty",
                    "conclusion_and_recommendations",
                    "reviewer_comments_and_approval",
                    "appendices_and_references",
                    required_keys=frozenset({"digital_evidence_authenticity"}),
                ),
            )
        )
        self.register(
            ReportTemplateSpec(
                template_id="FINGERPRINT_EXAMINATION",
                name="Fingerprint Examination Report",
                description="Biometric-authorized fingerprint examination and manual comparison summary (never exposes raw templates).",
                sections=_build_sections(
                    "cover_page",
                    "report_identification",
                    "executive_summary",
                    "case_information",
                    "investigative_methodology",
                    "evidence_register",
                    "fingerprint_examination",
                    "investigator_observations",
                    "limitations_and_uncertainty",
                    "conclusion_and_recommendations",
                    "reviewer_comments_and_approval",
                    "appendices_and_references",
                    required_keys=frozenset({"fingerprint_examination"}),
                ),
            )
        )
        self.register(
            ReportTemplateSpec(
                template_id="DNA_LAB_SUMMARY",
                name="DNA Laboratory Records Summary",
                description="Biometric-authorized DNA sample tracking, laboratory report metadata, and manual comparison summary (never exposes raw STR vectors).",
                sections=_build_sections(
                    "cover_page",
                    "report_identification",
                    "executive_summary",
                    "case_information",
                    "investigative_methodology",
                    "evidence_register",
                    "dna_records_and_lab_reports",
                    "investigator_observations",
                    "limitations_and_uncertainty",
                    "conclusion_and_recommendations",
                    "reviewer_comments_and_approval",
                    "appendices_and_references",
                    required_keys=frozenset({"dna_records_and_lab_reports"}),
                ),
            )
        )
        self.register(
            ReportTemplateSpec(
                template_id="CORRELATION_INVESTIGATION_SUMMARY",
                name="Evidence Correlation and Investigation Summary",
                description="Investigative lead summary combining evidence correlations, human correlation reviews, case timeline, insights, and tasks.",
                sections=_build_sections(
                    "cover_page",
                    "report_identification",
                    "executive_summary",
                    "case_information",
                    "evidence_register",
                    "evidence_correlations",
                    "investigation_timeline",
                    "case_insights_and_tasks",
                    "investigator_observations",
                    "limitations_and_uncertainty",
                    "conclusion_and_recommendations",
                    "reviewer_comments_and_approval",
                    "appendices_and_references",
                    required_keys=frozenset({"evidence_correlations", "investigation_timeline"}),
                ),
            )
        )

    def register(self, spec: ReportTemplateSpec) -> None:
        self._templates[spec.template_id] = spec

    def validate(self, template_id: str) -> ReportTemplateSpec:
        cleaned = (template_id or "").strip()
        if cleaned not in self._templates:
            raise ReportTemplateValidationError(
                f"Unsupported report template '{template_id}'."
            )
        return self._templates[cleaned]

    def list_templates(self) -> list[ReportTemplateSpec]:
        return list(self._templates.values())


default_template_registry = ReportTemplateRegistry()
