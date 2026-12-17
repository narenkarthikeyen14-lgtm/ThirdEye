"""Pydantic response schemas for read-only Audit Log retrieval."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class AuditActorOut(BaseModel):
    """Minimal sanitized actor metadata for audit log entries."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    investigator_code: str
    full_name: str
    department: str


class AuditLogOut(BaseModel):
    """Sanitized immutable audit event record."""

    id: int
    action: str
    entity_type: str
    entity_code: str | None = None
    case_id: uuid.UUID | None = None
    actor: AuditActorOut | None = None
    details: dict[str, Any] | None = None
    occurred_at: datetime


class AuditLogListResponse(BaseModel):
    """Paginated list of audit log entries."""

    items: list[AuditLogOut]
    total: int
    page: int
    page_size: int
    total_pages: int
