"""Structured schemas for digital evidence authenticity examination (no definitive verdicts)."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

MediaType = Literal["IMAGE", "VIDEO", "AUDIO"]

AuthenticityStatus = Literal[
    "NO_ANOMALY_DETECTED",
    "POTENTIAL_ANOMALY_INDICATOR",
    "INCONCLUSIVE",
    "FURTHER_EXAMINATION_RECOMMENDED",
]

_FORBIDDEN_VERDICT_PHRASES = (
    "proven authentic",
    "confirmed genuine",
    "definitely fake",
    "proven tampered",
    "guilty",
    "legal conclusion",
)


class AnomalyIndicator(BaseModel):
    """Single technical indicator observed by a deterministic or learned test."""

    model_config = ConfigDict(extra="forbid")

    technique: str = Field(..., min_length=1, max_length=120)
    status: AuthenticityStatus
    summary: str = Field(..., min_length=5, max_length=500)
    spatial_region: dict[str, Any] | None = None
    temporal_window: dict[str, Any] | None = None
    measurements: dict[str, Any] = Field(default_factory=dict)
    legitimate_explanations: list[str] = Field(default_factory=list)
    limitations: str = Field(..., min_length=5, max_length=500)


class AuthenticityDerivative(BaseModel):
    """Separate visualization derivative (ELA, noise residual, timeline, spectrogram)."""

    model_config = ConfigDict(extra="forbid")

    derivative_kind: Literal[
        "ELA_COMPARISON",
        "NOISE_RESIDUAL",
        "ANOMALY_HEATMAP",
        "VIDEO_ANOMALY_TIMELINE",
        "AUDIO_SPECTROGRAM",
    ]
    image_format: str = Field(default="PNG", min_length=1, max_length=16)
    mime_type: str = Field(default="image/png", min_length=1, max_length=64)
    width: int = Field(..., gt=0)
    height: int = Field(..., gt=0)
    duration_seconds: float | None = Field(default=None, ge=0.0)
    file_size_bytes: int = Field(..., gt=0)
    sha256_hash: str = Field(..., min_length=64, max_length=64)
    image_bytes: bytes


class AuthenticityAnalysisResult(BaseModel):
    """Structured authenticity examination output requiring qualified human review."""

    model_config = ConfigDict(extra="forbid")

    analysis_id: uuid.UUID
    media_type: MediaType
    techniques_used: list[str] = Field(..., min_length=1)
    model_name: str | None = Field(default=None, max_length=120)
    model_version: str | None = Field(default=None, max_length=64)
    overall_status: AuthenticityStatus
    indicators: list[AnomalyIndicator] = Field(default_factory=list)
    supporting_measurements: dict[str, Any] = Field(default_factory=dict)
    processing_metadata: dict[str, Any] = Field(default_factory=dict)
    derivatives: list[AuthenticityDerivative] = Field(default_factory=list)
    uncertainty_statement: str = Field(..., min_length=10, max_length=1000)
    human_review_required: Literal[True] = True

    @field_validator("uncertainty_statement")
    @classmethod
    def _reject_definitive_verdicts(cls, value: str) -> str:
        cleaned = value.strip()
        lower = cleaned.lower()
        for phrase in _FORBIDDEN_VERDICT_PHRASES:
            if phrase in lower:
                raise ValueError(
                    f"Authenticity uncertainty_statement must not assert definitive verdicts ({phrase!r})."
                )
        return cleaned
