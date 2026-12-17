"""Pydantic schemas for Case Insights, Investigation Reports, Versions, and Reviews."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.services.report_templates import ReportTemplateId

InsightCategory = Literal[
    "CASE_COMPLETENESS",
    "EVIDENCE_PATTERN",
    "INVESTIGATION_GAP",
    "SYSTEM_SUGGESTION",
    "INVESTIGATOR_NOTE",
]
InsightOrigin = Literal["SYSTEM_GENERATED", "INVESTIGATOR_AUTHORED"]

ReportStatus = Literal["DRAFT", "SUBMITTED", "APPROVED", "CHANGES_REQUESTED"]
ReportReviewDecision = Literal["APPROVED", "CHANGES_REQUESTED"]
ReportExportFormat = Literal["json", "markdown", "pdf"]

_FORBIDDEN_CONCLUSION_PHRASES = (
    "proven guilty",
    "confirmed culprit",
    "conclusive proof",
    "guilty",
)


def _clean_required_str(value: str, max_len: int, field_name: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_name} cannot be blank.")
    if len(cleaned) > max_len:
        raise ValueError(f"{field_name} exceeds maximum length of {max_len} characters.")
    return cleaned


def _reject_guilt_claims(value: str) -> str:
    lower = value.lower()
    for phrase in _FORBIDDEN_CONCLUSION_PHRASES:
        if phrase in lower:
            raise ValueError(
                f"Text must not assert guilt or conclusive proof ({phrase!r})."
            )
    return value


class InsightCreateRequest(BaseModel):
    """Investigator-authored case insight request (always INVESTIGATOR_AUTHORED)."""

    model_config = ConfigDict(extra="forbid")

    insight_category: InsightCategory
    insight_data_json: dict[str, Any] = Field(..., min_length=1)
    uncertainty_statement: str = Field(..., min_length=10, max_length=1000)
    provenance_json: dict[str, Any] = Field(default_factory=dict)

    @field_validator("uncertainty_statement")
    @classmethod
    def _clean_uncertainty(cls, value: str) -> str:
        return _reject_guilt_claims(_clean_required_str(value, 1000, "uncertainty_statement"))


class InsightOut(BaseModel):
    """Serialized append-only case insight snapshot."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    insight_category: InsightCategory
    source_origin: InsightOrigin
    insight_data_json: dict[str, Any]
    provenance_json: dict[str, Any]
    uncertainty_statement: str
    created_by_id: uuid.UUID
    created_at: datetime


class InsightListResponse(BaseModel):
    """Paginated list of case insight snapshots."""

    case_id: uuid.UUID
    items: list[InsightOut]
    total: int
    page: int
    page_size: int
    total_pages: int


class InvestigatorSectionsInput(BaseModel):
    """Structured investigator-authored narrative sections (never overwritten by AI)."""

    model_config = ConfigDict(extra="forbid")

    executive_summary: str | None = Field(default=None, max_length=8000)
    objectives_and_scope: str | None = Field(default=None, max_length=8000)
    incident_background: str | None = Field(default=None, max_length=8000)
    investigative_methodology: str | None = Field(default=None, max_length=8000)
    investigator_observations: str | None = Field(default=None, max_length=8000)
    conclusion_and_recommendations: str | None = Field(default=None, max_length=8000)

    @field_validator(
        "executive_summary",
        "objectives_and_scope",
        "incident_background",
        "investigative_methodology",
        "investigator_observations",
        "conclusion_and_recommendations",
    )
    @classmethod
    def _clean_narrative(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        return _reject_guilt_claims(cleaned)


class ReportCreateRequest(BaseModel):
    """Create a new investigation report draft and initial version 1."""

    model_config = ConfigDict(extra="forbid")

    case_id: uuid.UUID
    title: str = Field(..., min_length=3, max_length=255)
    template_id: ReportTemplateId = "COMPREHENSIVE_FORENSIC"
    investigator_sections: InvestigatorSectionsInput | None = None
    initial_content_json: dict[str, Any] = Field(default_factory=dict)
    persist_artifact: bool = False

    @field_validator("title")
    @classmethod
    def _clean_title(cls, value: str) -> str:
        return _reject_guilt_claims(_clean_required_str(value, 255, "title"))


class ReportUpdateRequest(BaseModel):
    """Update permitted mutable header fields on a DRAFT/CHANGES_REQUESTED report."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(..., min_length=3, max_length=255)

    @field_validator("title")
    @classmethod
    def _clean_title(cls, value: str) -> str:
        return _reject_guilt_claims(_clean_required_str(value, 255, "title"))


class ReportVersionCreateRequest(BaseModel):
    """Create a new sequential immutable version of an investigation report."""

    model_config = ConfigDict(extra="forbid")

    template_id: ReportTemplateId = "COMPREHENSIVE_FORENSIC"
    investigator_sections: InvestigatorSectionsInput | None = None
    content_json: dict[str, Any] = Field(default_factory=dict)
    include_case_summary: bool = True
    persist_artifact: bool = False


class ReportReviewCreateRequest(BaseModel):
    """Append an immutable review decision on a specific report version."""

    model_config = ConfigDict(extra="forbid")

    version_id: uuid.UUID
    review_decision: ReportReviewDecision
    rationale: str = Field(..., min_length=5, max_length=4000)

    @field_validator("rationale")
    @classmethod
    def _clean_rationale(cls, value: str) -> str:
        return _reject_guilt_claims(_clean_required_str(value, 4000, "rationale"))


class ReportReviewOut(BaseModel):
    """Serialized append-only report review."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    report_id: uuid.UUID
    case_id: uuid.UUID
    version_id: uuid.UUID
    reviewer_id: uuid.UUID
    review_decision: ReportReviewDecision
    rationale: str
    reviewed_at: datetime


class ReportVersionOut(BaseModel):
    """Serialized immutable report version (never exposes artifact_storage_key)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    report_id: uuid.UUID
    case_id: uuid.UUID
    version_number: int
    content_json: dict[str, Any]
    has_artifact: bool = False
    artifact_sha256: str | None = None
    created_by_id: uuid.UUID
    created_at: datetime


class ReportOut(BaseModel):
    """Serialized investigation report header."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    report_code: str
    case_id: uuid.UUID
    title: str
    status: ReportStatus
    latest_version_number: int = 1
    created_by_id: uuid.UUID
    created_at: datetime
    updated_at: datetime


class ReportDetailOut(ReportOut):
    """Detailed report including immutable version history and reviews."""

    versions: list[ReportVersionOut] = Field(default_factory=list)
    reviews: list[ReportReviewOut] = Field(default_factory=list)


class ReportListResponse(BaseModel):
    """Paginated list of accessible investigation reports."""

    items: list[ReportOut]
    total: int
    page: int
    page_size: int
    total_pages: int


class ReportDeleteResponse(BaseModel):
    """Soft-delete confirmation for a DRAFT investigation report."""

    id: uuid.UUID
    report_code: str
    deleted_at: datetime
    deleted_by_id: uuid.UUID


class ReportVersionListResponse(BaseModel):
    report_id: uuid.UUID
    items: list[ReportVersionOut]
    total: int


class ReportReviewListResponse(BaseModel):
    report_id: uuid.UUID
    items: list[ReportReviewOut]
    total: int


class ReportExportOut(BaseModel):
    """Sanitized JSON or Markdown export payload for an authorized report version."""

    report_id: uuid.UUID
    report_code: str
    case_id: uuid.UUID
    title: str
    status: ReportStatus
    version_id: uuid.UUID
    version_number: int
    export_format: ReportExportFormat
    content_json: dict[str, Any] | None = None
    markdown_content: str | None = None
    created_by_id: uuid.UUID
    created_at: datetime
