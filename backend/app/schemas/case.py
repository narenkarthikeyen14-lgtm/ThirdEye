"""Pydantic request and response schemas for Case Management & Assignments."""

import uuid
from datetime import date, datetime, time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

CaseCategory = Literal[
    "Murder",
    "Theft",
    "Cybercrime",
    "Missing Person",
    "Assault",
    "Fraud",
    "Other",
]

CasePriority = Literal["Low", "Medium", "High", "Critical"]

InitialCaseStatus = Literal["Open", "Under Investigation"]

CaseStatus = Literal[
    "Open",
    "Under Investigation",
    "Pending Review",
    "Closed",
]

AssignmentRole = Literal[
    "Lead",
    "Co-Investigator",
    "Forensic Analyst",
    "Reviewer",
]

CaseSortBy = Literal["created_at", "updated_at", "incident_date"]
SortOrder = Literal["asc", "desc"]


def _strip_required(value: str, field_label: str, min_len: int = 1) -> str:
    cleaned = value.strip()
    if len(cleaned) < min_len:
        if min_len == 1:
            raise ValueError(f"{field_label} cannot be blank.")
        raise ValueError(f"{field_label} must be at least {min_len} characters.")
    return cleaned


class InvestigatorLookupOut(BaseModel):
    """Minimal user information for investigator selection dropdowns."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    investigator_code: str
    full_name: str
    department: str
    account_status: str


class CaseCreateRequest(BaseModel):
    """Payload to register a new forensic investigation case."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(..., min_length=4, max_length=255)
    category: CaseCategory
    incident_date: date
    incident_time: time | None = None
    incident_location: str = Field(..., min_length=1, max_length=255)
    district: str = Field(..., min_length=1, max_length=120)
    state: str = Field(default="Karnataka", min_length=1, max_length=120)
    description: str = Field(..., min_length=10, max_length=20000)
    lead_investigator_id: uuid.UUID
    priority: CasePriority = "Medium"
    status: InitialCaseStatus = "Open"

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        return _strip_required(value, "Case title", min_len=4)

    @field_validator("incident_location")
    @classmethod
    def validate_location(cls, value: str) -> str:
        return _strip_required(value, "Incident location")

    @field_validator("district")
    @classmethod
    def validate_district(cls, value: str) -> str:
        return _strip_required(value, "District")

    @field_validator("state")
    @classmethod
    def validate_state(cls, value: str) -> str:
        return _strip_required(value, "State")

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str) -> str:
        return _strip_required(value, "Case description", min_len=10)


class CaseUpdateRequest(BaseModel):
    """Partial update payload for an existing case (case_code is immutable)."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=4, max_length=255)
    category: CaseCategory | None = None
    incident_date: date | None = None
    incident_time: time | None = None
    incident_location: str | None = Field(default=None, min_length=1, max_length=255)
    district: str | None = Field(default=None, min_length=1, max_length=120)
    state: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, min_length=10, max_length=20000)
    lead_investigator_id: uuid.UUID | None = None
    priority: CasePriority | None = None
    status: CaseStatus | None = None

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str | None) -> str | None:
        return _strip_required(value, "Case title", min_len=4) if value is not None else None

    @field_validator("incident_location")
    @classmethod
    def validate_location(cls, value: str | None) -> str | None:
        return (
            _strip_required(value, "Incident location")
            if value is not None
            else None
        )

    @field_validator("district")
    @classmethod
    def validate_district(cls, value: str | None) -> str | None:
        return _strip_required(value, "District") if value is not None else None

    @field_validator("state")
    @classmethod
    def validate_state(cls, value: str | None) -> str | None:
        return _strip_required(value, "State") if value is not None else None

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str | None) -> str | None:
        return (
            _strip_required(value, "Case description", min_len=10)
            if value is not None
            else None
        )


class CaseAssignmentCreateRequest(BaseModel):
    """Payload to assign an eligible investigator or reviewer to a case."""

    model_config = ConfigDict(extra="forbid")

    user_id: uuid.UUID
    assignment_role: AssignmentRole


class CaseAssignmentOut(BaseModel):
    """Serialized case assignment record with minimal user details."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    user_id: uuid.UUID
    assignment_role: AssignmentRole
    assigned_by_id: uuid.UUID
    assigned_at: datetime
    revoked_at: datetime | None = None
    user: InvestigatorLookupOut
    assigned_by: InvestigatorLookupOut


class CaseAssignmentListResponse(BaseModel):
    """List of assignments for a case."""

    case_id: uuid.UUID
    items: list[CaseAssignmentOut]


class CaseOut(BaseModel):
    """Standard serialized case master record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_code: str
    title: str
    category: CaseCategory
    incident_date: date
    incident_time: time | None = None
    incident_location: str
    district: str
    state: str
    description: str
    lead_investigator_id: uuid.UUID
    lead_investigator: InvestigatorLookupOut
    priority: CasePriority
    status: CaseStatus
    created_at: datetime
    updated_at: datetime


class CaseDetailOut(CaseOut):
    """Detailed case response including active team assignments."""

    assignments: list[CaseAssignmentOut] = Field(default_factory=list)


class CaseListResponse(BaseModel):
    """Paginated list of cases."""

    items: list[CaseOut]
    total: int
    page: int
    page_size: int
    total_pages: int


class CaseDeleteResponse(BaseModel):
    """Confirmation payload for audited case soft-deletion."""

    id: uuid.UUID
    case_code: str
    deleted_at: datetime
    deleted_by_id: uuid.UUID
