"""Pydantic validation schemas for structured preliminary AI observations."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

InferenceMode = Literal["SIMULATED_DEMO", "AI_ENGINE_PRELIMINARY"]
TaskType = Literal[
    "IMAGE_OBJECT_DETECTION",
    "CCTV_VIDEO_INTELLIGENCE",
    "IMAGE_AUTHENTICITY",
    "VIDEO_AUTHENTICITY",
    "AUDIO_AUTHENTICITY",
]

_FORBIDDEN_CONCLUSION_PHRASES = (
    "guilty",
    "confirmed suspect",
    "positive identification",
    "legal conclusion",
    "proven culprit",
)


class BoundingBox(BaseModel):
    """Validated bounding box coordinates in pixel space."""

    model_config = ConfigDict(extra="forbid")

    x1: float = Field(..., ge=0.0)
    y1: float = Field(..., ge=0.0)
    x2: float = Field(..., gt=0.0)
    y2: float = Field(..., gt=0.0)

    @model_validator(mode="after")
    def _validate_dimensions(self) -> BoundingBox:
        if self.x2 <= self.x1:
            raise ValueError("BoundingBox x2 must be strictly greater than x1.")
        if self.y2 <= self.y1:
            raise ValueError("BoundingBox y2 must be strictly greater than y1.")
        return self

    @property
    def width(self) -> float:
        return self.x2 - self.x1

    @property
    def height(self) -> float:
        return self.y2 - self.y1


class DetectionObservation(BaseModel):
    """Single preliminary AI observation with uncalibrated confidence and bbox."""

    model_config = ConfigDict(extra="forbid")

    detection_class: str = Field(..., min_length=1, max_length=120)
    confidence: float = Field(..., ge=0.0, le=1.0)
    bbox: BoundingBox
    segmentation_ref: uuid.UUID | None = None
    notes: str | None = Field(default=None, max_length=1000)

    @field_validator("detection_class")
    @classmethod
    def _clean_class(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("detection_class cannot be blank.")
        return cleaned


class AnalysisOutputPayload(BaseModel):
    """Structured AI output contract requiring uncertainty and human review."""

    model_config = ConfigDict(extra="forbid")

    analysis_id: uuid.UUID
    model_name: str = Field(..., min_length=1, max_length=120)
    model_version: str = Field(..., min_length=1, max_length=64)
    inference_mode: InferenceMode
    task_type: TaskType
    observations: list[DetectionObservation] = Field(default_factory=list)
    processing_metadata: dict[str, Any] = Field(default_factory=dict)
    uncertainty_statement: str = Field(..., min_length=10, max_length=1000)
    preliminary_label: str = Field(
        default="Preliminary AI-generated observation requiring qualified human forensic review.",
        min_length=10,
        max_length=300,
    )
    human_review_required: Literal[True] = True

    @field_validator("uncertainty_statement", "preliminary_label")
    @classmethod
    def _reject_conclusive_claims(cls, value: str) -> str:
        cleaned = value.strip()
        lower = cleaned.lower()
        for phrase in _FORBIDDEN_CONCLUSION_PHRASES:
            if phrase in lower:
                raise ValueError(
                    f"AI output text must not assert conclusive/legal claims ({phrase!r})."
                )
        return cleaned
