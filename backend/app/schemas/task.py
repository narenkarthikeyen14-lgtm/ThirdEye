"""Pydantic schemas for Investigation Tasks, Comments, History, and Case Timeline."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

TaskPriority = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
TaskStatus = Literal["TODO", "IN_PROGRESS", "BLOCKED", "COMPLETED", "CANCELLED"]

CuratedTimelineEventType = Literal[
    "FIELD_OBSERVATION",
    "INTERVIEW_NOTE",
    "TIMELINE_MILESTONE",
    "INVESTIGATOR_NOTE",
]

TimelineSourceEntityType = Literal[
    "CASE",
    "EVIDENCE_ITEM",
    "AI_ANALYSIS",
    "INVESTIGATION_TASK",
    "CORRELATION",
]


def _clean_required_str(value: str, max_len: int, field_name: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_name} cannot be blank.")
    if len(cleaned) > max_len:
        raise ValueError(f"{field_name} exceeds maximum length of {max_len} characters.")
    return cleaned


def _clean_optional_str(value: str | None, max_len: int) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if len(cleaned) > max_len:
        raise ValueError(f"Value exceeds maximum length of {max_len} characters.")
    return cleaned


class TaskCreateRequest(BaseModel):
    """Create a case-scoped investigation task."""

    model_config = ConfigDict(extra="forbid")

    case_id: uuid.UUID
    title: str = Field(..., min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    assignee_id: uuid.UUID | None = None
    priority: TaskPriority = "MEDIUM"
    due_date: date | None = None

    @field_validator("title")
    @classmethod
    def _clean_title(cls, value: str) -> str:
        return _clean_required_str(value, 200, "title")

    @field_validator("description")
    @classmethod
    def _clean_desc(cls, value: str | None) -> str | None:
        return _clean_optional_str(value, 4000)


class TaskUpdateRequest(BaseModel):
    """Update permitted task fields."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    priority: TaskPriority | None = None
    due_date: date | None = None
    status: TaskStatus | None = None
    assignee_id: uuid.UUID | None = None

    @field_validator("title")
    @classmethod
    def _clean_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _clean_required_str(value, 200, "title")

    @field_validator("description")
    @classmethod
    def _clean_desc(cls, value: str | None) -> str | None:
        return _clean_optional_str(value, 4000)


class TaskStatusUpdateRequest(BaseModel):
    """Dedicated status transition request."""

    model_config = ConfigDict(extra="forbid")

    status: TaskStatus


class TaskAssignRequest(BaseModel):
    """Dedicated assignee update request."""

    model_config = ConfigDict(extra="forbid")

    assignee_id: uuid.UUID | None = None


class TaskCommentCreateRequest(BaseModel):
    """Create a discussion comment on a task."""

    model_config = ConfigDict(extra="forbid")

    content: str = Field(..., min_length=1, max_length=4000)

    @field_validator("content")
    @classmethod
    def _clean_content(cls, value: str) -> str:
        return _clean_required_str(value, 4000, "content")


class TaskCommentOut(BaseModel):
    """Serialized task comment."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    task_id: uuid.UUID
    case_id: uuid.UUID
    author_id: uuid.UUID
    content: str
    created_at: datetime


class TaskCommentListResponse(BaseModel):
    """List of comments for a task."""

    task_id: uuid.UUID
    items: list[TaskCommentOut]
    total: int


class TaskHistoryEventOut(BaseModel):
    """Serialized append-only task history event."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    task_id: uuid.UUID
    case_id: uuid.UUID
    actor_id: uuid.UUID
    event_type: str
    previous_value_json: dict[str, Any] | None = None
    new_value_json: dict[str, Any] | None = None
    occurred_at: datetime


class TaskHistoryListResponse(BaseModel):
    """Chronological append-only task history."""

    task_id: uuid.UUID
    items: list[TaskHistoryEventOut]
    total: int


class TaskOut(BaseModel):
    """Serialized investigation task."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    task_code: str
    case_id: uuid.UUID
    title: str
    description: str | None = None
    assignee_id: uuid.UUID | None = None
    priority: TaskPriority
    status: TaskStatus
    due_date: date | None = None
    created_by_id: uuid.UUID
    created_at: datetime
    updated_at: datetime


class TaskDetailOut(TaskOut):
    """Detailed task response including comments and append-only history."""

    comments: list[TaskCommentOut] = Field(default_factory=list)
    history_events: list[TaskHistoryEventOut] = Field(default_factory=list)


class TaskListResponse(BaseModel):
    """Paginated list of accessible investigation tasks."""

    items: list[TaskOut]
    total: int
    page: int
    page_size: int
    total_pages: int


class TaskDeleteResponse(BaseModel):
    """Soft-delete confirmation for an investigation task."""

    id: uuid.UUID
    task_code: str
    deleted_at: datetime
    deleted_by_id: uuid.UUID


class TimelineEventCreateRequest(BaseModel):
    """Create an investigator-curated timeline entry (never masquerades as system event)."""

    model_config = ConfigDict(extra="forbid")

    event_type: CuratedTimelineEventType
    event_timestamp: datetime
    display_summary: str = Field(..., min_length=3, max_length=500)
    source_entity_type: TimelineSourceEntityType = "CASE"
    source_entity_id: uuid.UUID | None = None

    @field_validator("display_summary")
    @classmethod
    def _clean_summary(cls, value: str) -> str:
        return _clean_required_str(value, 500, "display_summary")


class CuratedTimelineEventOut(BaseModel):
    """Serialized curated timeline event."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    source_entity_type: str
    source_entity_id: uuid.UUID | None = None
    event_type: str
    event_timestamp: datetime
    display_summary: str
    provenance_json: dict[str, Any]
    created_by_id: uuid.UUID | None = None
    created_at: datetime


class TimelineEntryOut(BaseModel):
    """Unified read-only case timeline projection."""

    source_type: str
    source_id: uuid.UUID
    event_type: str
    event_timestamp: datetime
    display_summary: str
    actor_id: uuid.UUID | None = None
    provenance: dict[str, Any] = Field(default_factory=dict)


class TimelineListResponse(BaseModel):
    """Paginated deterministic case timeline."""

    case_id: uuid.UUID
    items: list[TimelineEntryOut]
    total: int
    page: int
    page_size: int
    total_pages: int
