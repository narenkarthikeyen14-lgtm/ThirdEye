"""Pydantic request and response schemas for Fingerprint (and future DNA) APIs."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

FingerprintCategory = Literal["Latent", "Patent", "Plastic", "Rolled"]
FingerprintStatus = Literal[
    "Pending Examination",
    "Under Examination",
    "Awaiting Review",
    "Reviewed",
]
FingerprintComparisonOutcome = Literal[
    "Consistent Characteristics",
    "Inconclusive",
    "Excluded",
    "Requires Further Examination",
]
BiometricReviewStatus = Literal["Pending Review", "Under Review", "Reviewed"]

DnaSampleType = Literal["Blood", "Saliva", "Hair", "Tissue", "Bone", "Other"]
DnaReportStatus = Literal[
    "Awaiting Laboratory Results",
    "Report Received",
    "Under Investigator Review",
    "Reviewed",
]
DnaProfileType = Literal[
    "Autosomal STR",
    "Y-STR",
    "Mitochondrial DNA (mtDNA)",
    "X-STR",
    "Other Validated Assay",
]
DnaComparisonOutcome = Literal[
    "Consistent Profile Summary",
    "Inconclusive",
    "Excluded",
    "Requires Lab Confirmation",
]


def _strip_required(value: str, field_label: str, max_len: int) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_label} cannot be blank.")
    if len(cleaned) > max_len:
        raise ValueError(f"{field_label} exceeds maximum length of {max_len}.")
    return cleaned


def _strip_optional(value: str | None, max_len: int) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if len(cleaned) > max_len:
        raise ValueError(f"Value exceeds maximum length of {max_len}.")
    return cleaned


class FingerprintCreateRequest(BaseModel):
    """Request payload to register a new fingerprint examination record."""

    model_config = ConfigDict(extra="forbid")

    case_id: uuid.UUID
    evidence_id: uuid.UUID | None = None
    category: FingerprintCategory
    collection_location: str = Field(..., max_length=255)
    collection_datetime: datetime
    collected_by: str = Field(..., max_length=150)
    description: str = Field(..., max_length=4000)
    enhancements_json: dict[str, Any] | None = None
    annotations_json: dict[str, Any] | None = None
    examination_notes_json: dict[str, Any] | None = None

    @field_validator("collection_location")
    @classmethod
    def _clean_location(cls, v: str) -> str:
        return _strip_required(v, "collection_location", 255)

    @field_validator("collected_by")
    @classmethod
    def _clean_collected_by(cls, v: str) -> str:
        return _strip_required(v, "collected_by", 150)

    @field_validator("description")
    @classmethod
    def _clean_description(cls, v: str) -> str:
        return _strip_required(v, "description", 4000)


class FingerprintUpdateRequest(BaseModel):
    """Allowlisted descriptive/annotation metadata update payload."""

    model_config = ConfigDict(extra="forbid")

    category: FingerprintCategory | None = None
    collection_location: str | None = Field(default=None, max_length=255)
    collected_by: str | None = Field(default=None, max_length=150)
    description: str | None = Field(default=None, max_length=4000)
    enhancements_json: dict[str, Any] | None = None
    annotations_json: dict[str, Any] | None = None
    examination_notes_json: dict[str, Any] | None = None
    status: FingerprintStatus | None = None

    @field_validator("collection_location")
    @classmethod
    def _clean_location(cls, v: str | None) -> str | None:
        return _strip_optional(v, 255)

    @field_validator("collected_by")
    @classmethod
    def _clean_collected_by(cls, v: str | None) -> str | None:
        return _strip_optional(v, 150)

    @field_validator("description")
    @classmethod
    def _clean_description(cls, v: str | None) -> str | None:
        return _strip_optional(v, 4000)


class FingerprintOut(BaseModel):
    """Serialized fingerprint record (never exposes internal vault object keys)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    record_code: str
    case_id: uuid.UUID
    evidence_id: uuid.UUID | None = None
    category: FingerprintCategory
    collection_location: str
    collection_datetime: datetime
    collected_by: str
    description: str
    storage_backend: str | None = None
    has_image: bool
    image_sha256: str | None = None
    has_supporting_doc: bool
    supporting_doc_sha256: str | None = None
    enhancements_json: dict[str, Any] | None = None
    annotations_json: dict[str, Any] | None = None
    examination_notes_json: dict[str, Any] | None = None
    status: FingerprintStatus
    created_by_id: uuid.UUID
    created_at: datetime
    updated_at: datetime


class FingerprintComparisonCreateRequest(BaseModel):
    """Request payload to append a manual side-by-side fingerprint comparison."""

    model_config = ConfigDict(extra="forbid")

    record_b_id: uuid.UUID
    comparison_outcome: FingerprintComparisonOutcome
    observations: str = Field(..., max_length=4000)
    review_status: BiometricReviewStatus = "Pending Review"

    @field_validator("observations")
    @classmethod
    def _clean_observations(cls, v: str) -> str:
        return _strip_required(v, "observations", 4000)


class FingerprintComparisonOut(BaseModel):
    """Serialized append-only manual fingerprint comparison."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    record_a_id: uuid.UUID
    record_b_id: uuid.UUID
    compared_by_id: uuid.UUID
    comparison_outcome: FingerprintComparisonOutcome
    observations: str
    review_status: BiometricReviewStatus
    compared_at: datetime


class FingerprintComparisonListResponse(BaseModel):
    """List of manual comparisons for a fingerprint record."""

    fingerprint_id: uuid.UUID
    items: list[FingerprintComparisonOut]
    total: int


class FingerprintDetailOut(FingerprintOut):
    """Detailed fingerprint record including manual comparison history."""

    comparisons: list[FingerprintComparisonOut] = []


class FingerprintListResponse(BaseModel):
    """Paginated list of accessible fingerprint records."""

    items: list[FingerprintOut]
    total: int
    page: int
    page_size: int
    total_pages: int


class FingerprintDeleteResponse(BaseModel):
    """Response confirming audited soft-delete of a fingerprint record."""

    id: uuid.UUID
    record_code: str
    deleted_at: datetime
    deleted_by_id: uuid.UUID


# =============================================================================
# DNA Records, Laboratory Reports, Profiles & Manual Comparisons (Task 3.5)
# =============================================================================


class DnaRecordCreateRequest(BaseModel):
    """Request payload to register a biological DNA sample record."""

    model_config = ConfigDict(extra="forbid")

    case_id: uuid.UUID
    evidence_id: uuid.UUID | None = None
    sample_type: DnaSampleType
    collection_location: str = Field(..., max_length=255)
    collection_datetime: datetime
    collected_by: str = Field(..., max_length=150)
    laboratory_name: str = Field(..., max_length=180)
    laboratory_ref_number: str | None = Field(default=None, max_length=120)
    description: str = Field(..., max_length=4000)

    @field_validator("collection_location")
    @classmethod
    def _clean_dna_location(cls, v: str) -> str:
        return _strip_required(v, "collection_location", 255)

    @field_validator("collected_by")
    @classmethod
    def _clean_dna_collector(cls, v: str) -> str:
        return _strip_required(v, "collected_by", 150)

    @field_validator("laboratory_name")
    @classmethod
    def _clean_lab_name(cls, v: str) -> str:
        return _strip_required(v, "laboratory_name", 180)

    @field_validator("laboratory_ref_number")
    @classmethod
    def _clean_lab_ref(cls, v: str | None) -> str | None:
        return _strip_optional(v, 120)

    @field_validator("description")
    @classmethod
    def _clean_dna_desc(cls, v: str) -> str:
        return _strip_required(v, "description", 4000)


class DnaRecordUpdateRequest(BaseModel):
    """Allowlisted descriptive/lab metadata update payload for DNA records."""

    model_config = ConfigDict(extra="forbid")

    sample_type: DnaSampleType | None = None
    collection_location: str | None = Field(default=None, max_length=255)
    collected_by: str | None = Field(default=None, max_length=150)
    laboratory_name: str | None = Field(default=None, max_length=180)
    laboratory_ref_number: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=4000)
    report_status: DnaReportStatus | None = None

    @field_validator("collection_location")
    @classmethod
    def _clean_dna_location(cls, v: str | None) -> str | None:
        return _strip_optional(v, 255)

    @field_validator("collected_by")
    @classmethod
    def _clean_dna_collector(cls, v: str | None) -> str | None:
        return _strip_optional(v, 150)

    @field_validator("laboratory_name")
    @classmethod
    def _clean_lab_name(cls, v: str | None) -> str | None:
        return _strip_optional(v, 180)

    @field_validator("laboratory_ref_number")
    @classmethod
    def _clean_lab_ref(cls, v: str | None) -> str | None:
        return _strip_optional(v, 120)

    @field_validator("description")
    @classmethod
    def _clean_dna_desc(cls, v: str | None) -> str | None:
        return _strip_optional(v, 4000)


class DnaLabReportOut(BaseModel):
    """Serialized DNA laboratory report (never exposes vault object keys)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    dna_record_id: uuid.UUID
    case_id: uuid.UUID
    report_title: str
    laboratory_name: str
    laboratory_ref_number: str | None = None
    original_filename: str
    mime_type: str
    file_size_bytes: int
    sha256_hash: str
    storage_backend: str
    uploaded_by_id: uuid.UUID
    uploaded_at: datetime


class DnaLabReportListResponse(BaseModel):
    """List of laboratory reports attached to a DNA record."""

    dna_record_id: uuid.UUID
    items: list[DnaLabReportOut]
    total: int


class DnaProfileCreateRequest(BaseModel):
    """Request payload to record a structured DNA profile summary (no raw STR alleles)."""

    model_config = ConfigDict(extra="forbid")

    lab_report_id: uuid.UUID | None = None
    profile_label: str = Field(..., max_length=120)
    profile_type: DnaProfileType
    laboratory_ref_number: str | None = Field(default=None, max_length=120)
    examiner_summary: str = Field(..., max_length=4000)

    @field_validator("profile_label")
    @classmethod
    def _clean_label(cls, v: str) -> str:
        return _strip_required(v, "profile_label", 120)

    @field_validator("laboratory_ref_number")
    @classmethod
    def _clean_lab_ref(cls, v: str | None) -> str | None:
        return _strip_optional(v, 120)

    @field_validator("examiner_summary")
    @classmethod
    def _clean_summary(cls, v: str) -> str:
        return _strip_required(v, "examiner_summary", 4000)


class DnaProfileOut(BaseModel):
    """Serialized DNA profile summary."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    dna_record_id: uuid.UUID
    lab_report_id: uuid.UUID | None = None
    case_id: uuid.UUID
    profile_label: str
    profile_type: DnaProfileType
    laboratory_ref_number: str | None = None
    examiner_summary: str
    review_status: BiometricReviewStatus
    created_by_id: uuid.UUID
    created_at: datetime
    updated_at: datetime


class DnaProfileListResponse(BaseModel):
    """List of DNA profile summaries for a DNA record."""

    dna_record_id: uuid.UUID
    items: list[DnaProfileOut]
    total: int


class DnaManualComparisonCreateRequest(BaseModel):
    """Request payload to append an immutable manual DNA profile comparison."""

    model_config = ConfigDict(extra="forbid")

    profile_a_id: uuid.UUID
    profile_b_id: uuid.UUID
    comparison_outcome: DnaComparisonOutcome
    observations: str = Field(..., max_length=4000)
    review_status: BiometricReviewStatus = "Pending Review"

    @field_validator("observations")
    @classmethod
    def _clean_obs(cls, v: str) -> str:
        return _strip_required(v, "observations", 4000)


class DnaManualComparisonOut(BaseModel):
    """Serialized append-only manual DNA profile comparison."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    profile_a_id: uuid.UUID
    profile_b_id: uuid.UUID
    compared_by_id: uuid.UUID
    comparison_outcome: DnaComparisonOutcome
    observations: str
    review_status: BiometricReviewStatus
    compared_at: datetime


class DnaManualComparisonListResponse(BaseModel):
    """List of manual comparisons involving profiles of a DNA record."""

    dna_record_id: uuid.UUID
    items: list[DnaManualComparisonOut]
    total: int


class DnaRecordOut(BaseModel):
    """Serialized biological DNA sample record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    record_code: str
    case_id: uuid.UUID
    evidence_id: uuid.UUID | None = None
    sample_type: DnaSampleType
    collection_location: str
    collection_datetime: datetime
    collected_by: str
    laboratory_name: str
    laboratory_ref_number: str | None = None
    description: str
    report_status: DnaReportStatus
    created_by_id: uuid.UUID
    created_at: datetime
    updated_at: datetime


class DnaRecordDetailOut(DnaRecordOut):
    """Detailed DNA record including lab reports and profile summaries."""

    lab_reports: list[DnaLabReportOut] = []
    profiles: list[DnaProfileOut] = []


class DnaRecordListResponse(BaseModel):
    """Paginated list of accessible DNA records."""

    items: list[DnaRecordOut]
    total: int
    page: int
    page_size: int
    total_pages: int


class DnaRecordDeleteResponse(BaseModel):
    """Response confirming audited soft-delete of a DNA record."""

    id: uuid.UUID
    record_code: str
    deleted_at: datetime
    deleted_by_id: uuid.UUID
