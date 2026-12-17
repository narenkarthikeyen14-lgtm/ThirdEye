"""Pydantic request and response schemas for the Evidence Repository API."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

EvidenceType = Literal["Image", "Video", "Document", "Audio"]
EvidenceStatus = Literal["Registered", "Under Review", "Verified", "Archived"]
IntegrityStatus = Literal["VERIFIED", "MISMATCH", "MISSING"]


def _strip_required(value: str, field_label: str, min_len: int = 1) -> str:
    cleaned = value.strip()
    if len(cleaned) < min_len:
        if min_len == 1:
            raise ValueError(f"{field_label} cannot be blank.")
        raise ValueError(f"{field_label} must be at least {min_len} characters.")
    return cleaned


class EvidenceActorOut(BaseModel):
    """Sanitized actor summary for evidence uploader and custody events."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    investigator_code: str
    full_name: str
    department: str


class EvidenceCustodyEventOut(BaseModel):
    """Append-only chain-of-custody ledger entry."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    evidence_id: uuid.UUID
    event_type: str
    actor_id: uuid.UUID
    actor: EvidenceActorOut
    description: str
    occurred_at: datetime


class EvidenceOut(BaseModel):
    """Serialized evidence metadata excluding internal storage object paths."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    evidence_code: str
    case_id: uuid.UUID
    live_session_id: uuid.UUID | None = None
    evidence_name: str
    original_filename: str
    file_extension: str
    mime_type: str
    evidence_type: EvidenceType
    capture_source: str
    description: str
    collection_location: str
    collection_datetime: datetime | None = None
    uploaded_by_id: uuid.UUID
    uploaded_by: EvidenceActorOut
    file_size_bytes: int
    sha256_hash: str
    storage_backend: str
    status: EvidenceStatus
    uploaded_at: datetime
    created_at: datetime
    updated_at: datetime
    duplicate_warning: str | None = None


class EvidenceDetailOut(EvidenceOut):
    """Detailed evidence response including append-only custody history."""

    custody_events: list[EvidenceCustodyEventOut] = Field(default_factory=list)


class EvidenceListResponse(BaseModel):
    """Paginated list of active evidence items."""

    items: list[EvidenceOut]
    total: int
    page: int
    page_size: int
    total_pages: int


class EvidenceUpdateRequest(BaseModel):
    """Audited descriptive/lifecycle update (immutable provenance fields forbidden)."""

    model_config = ConfigDict(extra="forbid")

    evidence_name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, min_length=6, max_length=20000)
    collection_location: str | None = Field(default=None, min_length=1, max_length=255)
    collection_datetime: datetime | None = None
    status: EvidenceStatus | None = None

    @field_validator("evidence_name")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        return (
            _strip_required(value, "Evidence name")
            if value is not None
            else None
        )

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str | None) -> str | None:
        return (
            _strip_required(value, "Description", min_len=6)
            if value is not None
            else None
        )

    @field_validator("collection_location")
    @classmethod
    def validate_location(cls, value: str | None) -> str | None:
        return (
            _strip_required(value, "Collection location")
            if value is not None
            else None
        )


class EvidenceDeleteResponse(BaseModel):
    """Confirmation payload for audited evidence archival / soft deletion."""

    id: uuid.UUID
    evidence_code: str
    status: EvidenceStatus
    deleted_at: datetime
    deleted_by_id: uuid.UUID


class EvidenceIntegrityOut(BaseModel):
    """Result of streaming SHA-256 and size integrity verification."""

    evidence_id: uuid.UUID
    evidence_code: str
    integrity_status: IntegrityStatus
    expected_sha256: str
    computed_sha256: str | None = None
    expected_size_bytes: int
    computed_size_bytes: int | None = None
    verified_at: datetime
    custody_event_id: uuid.UUID


class EvidenceCustodyListResponse(BaseModel):
    """Paginated append-only custody history for an evidence item."""

    evidence_id: uuid.UUID
    items: list[EvidenceCustodyEventOut]
    total: int
    page: int
    page_size: int
    total_pages: int
