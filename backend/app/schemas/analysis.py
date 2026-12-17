"""Pydantic request and response schemas for Image and CCTV Video Analysis APIs."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

AnalysisModality = Literal["Image", "Video"]
AiInferenceMode = Literal["SIMULATED_DEMO", "AI_ENGINE_PRELIMINARY"]
AnalysisProcessingStatus = Literal[
    "Queued",
    "Processing",
    "Completed",
    "Failed",
    "Cancelled",
]
AnalysisReviewStatus = Literal["Pending Review", "Under Review", "Reviewed"]
AnalysisReviewOutcome = Literal[
    "Accepted",
    "Rejected",
    "Requires Further Analysis",
    "Reviewed",
]
DerivativeType = Literal[
    "ENHANCED_IMAGE",
    "EXTRACTED_FRAME",
    "CROPPED_ROI",
    "TRANSCODED_CLIP",
    "TIMELINE_EVENT",
]
DerivativeSourceOrigin = Literal[
    "SYSTEM_GENERATED",
    "INVESTIGATOR_CAPTURED",
    "MANUAL_EVENT",
]
IntegrityVerificationStatus = Literal["VERIFIED", "MISMATCH", "MISSING"]


def _clean_optional_str(value: str | None, max_len: int) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if len(cleaned) > max_len:
        raise ValueError(f"Value exceeds maximum length of {max_len} characters.")
    return cleaned


class AnalysisImageCreateRequest(BaseModel):
    """Request payload to queue a Crime Scene Image Analysis record."""

    model_config = ConfigDict(extra="forbid")

    case_id: uuid.UUID
    evidence_id: uuid.UUID
    dimensions_json: dict[str, Any] | None = None
    roi_json: dict[str, Any] | None = None
    enhancements_json: dict[str, Any] | None = None
    ai_inference_mode: AiInferenceMode = "SIMULATED_DEMO"
    model_version: str | None = Field(default=None, max_length=64)

    @field_validator("model_version")
    @classmethod
    def _validate_model_version(cls, value: str | None) -> str | None:
        return _clean_optional_str(value, 64)


class AnalysisVideoCreateRequest(BaseModel):
    """Request payload to queue a CCTV Video Intelligence Analysis record."""

    model_config = ConfigDict(extra="forbid")

    case_id: uuid.UUID
    evidence_id: uuid.UUID
    duration_seconds: float | None = Field(default=None, ge=0)
    dimensions_json: dict[str, Any] | None = None
    roi_json: dict[str, Any] | None = None
    enhancements_json: dict[str, Any] | None = None
    ai_inference_mode: AiInferenceMode = "SIMULATED_DEMO"
    model_version: str | None = Field(default=None, max_length=64)

    @field_validator("model_version")
    @classmethod
    def _validate_model_version(cls, value: str | None) -> str | None:
        return _clean_optional_str(value, 64)


class AnalysisMetadataUpdateRequest(BaseModel):
    """Allowlisted descriptive/ROI/enhancement metadata update payload."""

    model_config = ConfigDict(extra="forbid")

    dimensions_json: dict[str, Any] | None = None
    roi_json: dict[str, Any] | None = None
    enhancements_json: dict[str, Any] | None = None
    model_version: str | None = Field(default=None, max_length=64)

    @field_validator("model_version")
    @classmethod
    def _validate_model_version(cls, value: str | None) -> str | None:
        return _clean_optional_str(value, 64)


class AnalysisOut(BaseModel):
    """Serialized summary/standard analysis record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    analysis_code: str
    modality: AnalysisModality
    case_id: uuid.UUID
    evidence_id: uuid.UUID
    source_filename: str
    source_sha256: str
    file_size_bytes: int
    duration_seconds: float | None = None
    dimensions_json: dict[str, Any] | None = None
    roi_json: dict[str, Any] | None = None
    enhancements_json: dict[str, Any] | None = None
    ai_inference_mode: AiInferenceMode
    model_version: str | None = None
    processing_status: AnalysisProcessingStatus
    review_status: AnalysisReviewStatus
    created_by_id: uuid.UUID
    created_at: datetime
    updated_at: datetime


class AnalysisDetailOut(AnalysisOut):
    """Detailed analysis response including preliminary structured output."""

    preliminary_results_json: dict[str, Any] | None = None


class AnalysisStatusOut(BaseModel):
    """Processing and review lifecycle status for an analysis record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    analysis_code: str
    modality: AnalysisModality
    processing_status: AnalysisProcessingStatus
    review_status: AnalysisReviewStatus
    has_error: bool
    error_summary: str | None = None
    updated_at: datetime


class AnalysisListResponse(BaseModel):
    """Paginated list of accessible analysis records."""

    items: list[AnalysisOut]
    total: int
    page: int
    page_size: int
    total_pages: int


class AnalysisDeleteResponse(BaseModel):
    """Response confirming audited soft deletion of an analysis record."""

    id: uuid.UUID
    analysis_code: str
    deleted_at: datetime
    deleted_by_id: uuid.UUID


class DerivativeOut(BaseModel):
    """Serialized derivative or timeline event (never exposes vault object keys)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    analysis_id: uuid.UUID
    derivative_type: DerivativeType
    frame_code: str | None = None
    timestamp_seconds: float | None = None
    timestamp_formatted: str | None = None
    event_category: str | None = None
    storage_backend: str | None = None
    sha256_hash: str | None = None
    file_size_bytes: int | None = None
    mime_type: str | None = None
    note: str | None = None
    source_origin: DerivativeSourceOrigin
    review_status: AnalysisReviewStatus
    created_at: datetime
    updated_at: datetime


class DerivativeListResponse(BaseModel):
    """List of derivatives and timeline events for an analysis."""

    analysis_id: uuid.UUID
    items: list[DerivativeOut]
    total: int


class DerivativeIntegrityOut(BaseModel):
    """Result of recomputing SHA-256 and size for a stored binary derivative."""

    derivative_id: uuid.UUID
    analysis_id: uuid.UUID
    integrity_status: IntegrityVerificationStatus
    expected_sha256: str
    computed_sha256: str | None = None
    expected_size_bytes: int
    computed_size_bytes: int | None = None
    verified_at: datetime


class AnalysisReviewCreateRequest(BaseModel):
    """Request payload to append an immutable human review decision."""

    model_config = ConfigDict(extra="forbid")

    review_status: AnalysisReviewOutcome
    observations: str | None = Field(default=None, max_length=4000)
    comments: str | None = Field(default=None, max_length=4000)

    @field_validator("observations", "comments")
    @classmethod
    def _clean_text(cls, value: str | None) -> str | None:
        return _clean_optional_str(value, 4000)


class AnalysisReviewOut(BaseModel):
    """Serialized append-only human review record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    analysis_id: uuid.UUID
    reviewer_id: uuid.UUID
    review_status: AnalysisReviewOutcome
    observations: str | None = None
    comments: str | None = None
    reviewed_at: datetime


class AnalysisReviewListResponse(BaseModel):
    """Chronological append-only review history for an analysis."""

    analysis_id: uuid.UUID
    items: list[AnalysisReviewOut]
    total: int
