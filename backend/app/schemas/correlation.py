"""Pydantic schemas for Evidence Correlation Engine and Correlation Review APIs."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

CorrelationEntityType = Literal[
    "EVIDENCE_ITEM",
    "AI_ANALYSIS",
    "ANALYSIS_DERIVATIVE",
    "FINGERPRINT_RECORD",
    "DNA_RECORD",
]
CorrelationOrigin = Literal["SYSTEM_SUGGESTED", "INVESTIGATOR_CREATED"]
CorrelationReviewDecision = Literal["ACCEPTED", "REJECTED", "NEEDS_MORE_INFORMATION"]

_FORBIDDEN_CONCLUSION_PHRASES = (
    "proven guilty",
    "confirmed suspect",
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
                f"Correlation rationale must not assert proof or guilt ({phrase!r})."
            )
    return value


class CorrelationCreateRequest(BaseModel):
    """Investigator-created correlation request (never accepts client source_origin)."""

    model_config = ConfigDict(extra="forbid")

    case_id: uuid.UUID
    source_entity_type: CorrelationEntityType
    source_entity_id: uuid.UUID
    target_entity_type: CorrelationEntityType
    target_entity_id: uuid.UUID
    correlation_type: str = Field(..., min_length=2, max_length=64)
    rationale: str = Field(..., min_length=5, max_length=4000)
    confidence_score: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Optional uncalibrated score (never a probability or proof).",
    )

    @field_validator("correlation_type")
    @classmethod
    def _clean_type(cls, value: str) -> str:
        return _clean_required_str(value, 64, "correlation_type")

    @field_validator("rationale")
    @classmethod
    def _clean_rationale(cls, value: str) -> str:
        return _reject_guilt_claims(_clean_required_str(value, 4000, "rationale"))


class CorrelationUpdateRequest(BaseModel):
    """Allowlisted mutable fields on an existing correlation (preserves provenance/case)."""

    model_config = ConfigDict(extra="forbid")

    correlation_type: str | None = Field(default=None, min_length=2, max_length=64)
    rationale: str | None = Field(default=None, min_length=5, max_length=4000)
    confidence_score: float | None = Field(default=None, ge=0.0, le=1.0)

    @field_validator("correlation_type")
    @classmethod
    def _clean_type(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _clean_required_str(value, 64, "correlation_type")

    @field_validator("rationale")
    @classmethod
    def _clean_rationale(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _reject_guilt_claims(_clean_required_str(value, 4000, "rationale"))


class CorrelationReviewCreateRequest(BaseModel):
    """Append-only human review decision on an evidence correlation."""

    model_config = ConfigDict(extra="forbid")

    review_decision: CorrelationReviewDecision
    rationale: str = Field(..., min_length=5, max_length=4000)

    @field_validator("rationale")
    @classmethod
    def _clean_rationale(cls, value: str) -> str:
        return _reject_guilt_claims(_clean_required_str(value, 4000, "rationale"))


class CorrelationReviewOut(BaseModel):
    """Serialized append-only correlation review."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    correlation_id: uuid.UUID
    case_id: uuid.UUID
    reviewer_id: uuid.UUID
    review_decision: CorrelationReviewDecision
    rationale: str
    reviewed_at: datetime


class CorrelationOut(BaseModel):
    """Serialized evidence correlation with explicit uncalibrated confidence note."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    correlation_code: str
    case_id: uuid.UUID
    source_entity_type: CorrelationEntityType
    source_entity_id: uuid.UUID
    target_entity_type: CorrelationEntityType
    target_entity_id: uuid.UUID
    correlation_type: str
    source_origin: CorrelationOrigin
    rationale: str
    confidence_score: float | None = None
    confidence_note: str = (
        "Uncalibrated indicator score only; never a probability or proof of guilt."
    )
    latest_review_decision: CorrelationReviewDecision | None = None
    created_by_id: uuid.UUID
    created_at: datetime
    updated_at: datetime


class CorrelationDetailOut(CorrelationOut):
    """Detailed correlation response including append-only review history."""

    reviews: list[CorrelationReviewOut] = Field(default_factory=list)


class CorrelationListResponse(BaseModel):
    """Paginated list of accessible correlations."""

    items: list[CorrelationOut]
    total: int
    page: int
    page_size: int
    total_pages: int


class CorrelationDeleteResponse(BaseModel):
    """Soft-delete confirmation for a correlation."""

    id: uuid.UUID
    correlation_code: str
    deleted_at: datetime
    deleted_by_id: uuid.UUID


class CorrelationReviewListResponse(BaseModel):
    """Chronological append-only review history for a correlation."""

    correlation_id: uuid.UUID
    items: list[CorrelationReviewOut]
    total: int
