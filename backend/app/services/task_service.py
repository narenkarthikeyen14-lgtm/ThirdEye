"""Service layer for Investigation Tasks, Comments, and append-only Task History."""

from __future__ import annotations

import logging
import math
import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any

from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.core.rbac_catalog import INITIAL_ADMIN_ROLE_NAME
from app.models.case import Case, CaseAssignment
from app.models.intelligence import InvestigationTask, TaskComment, TaskHistoryEvent
from app.models.rbac import Role
from app.models.user import User, UserRole
from app.schemas.task import (
    TaskAssignRequest,
    TaskCommentCreateRequest,
    TaskCommentListResponse,
    TaskCommentOut,
    TaskCreateRequest,
    TaskDeleteResponse,
    TaskDetailOut,
    TaskHistoryEventOut,
    TaskHistoryListResponse,
    TaskListResponse,
    TaskOut,
    TaskPriority,
    TaskStatus,
    TaskStatusUpdateRequest,
    TaskUpdateRequest,
)
from app.services.audit_service import record_audit_event

if TYPE_CHECKING:
    from app.api.dependencies.auth import AuthContext

logger = logging.getLogger(__name__)


class TaskNotFoundError(Exception):
    """Raised when a task, comment, case, or assignee does not exist (HTTP 404)."""


class TaskAccessDeniedError(Exception):
    """Raised when user lacks permission, case access, or write role (HTTP 403)."""


class TaskValidationError(Exception):
    """Raised when assignee eligibility or task validation fails (HTTP 400)."""


class TaskPersistenceError(Exception):
    """Raised on unexpected DB errors without leaking internal details (HTTP 500)."""


def _is_administrator(auth_ctx: AuthContext) -> bool:
    return INITIAL_ADMIN_ROLE_NAME in auth_ctx.roles


def _require_writable_account(auth_ctx: AuthContext) -> None:
    if auth_ctx.user.account_status != "Active":
        raise TaskAccessDeniedError(
            "Restricted Reviewer accounts cannot create, modify, comment on, or delete tasks."
        )


def _assert_case_access(
    db: Session,
    *,
    case_id: uuid.UUID,
    auth_ctx: AuthContext,
) -> Case:
    case_obj = db.execute(
        select(Case).where(Case.id == case_id, Case.deleted_at.is_(None))
    ).scalar_one_or_none()
    if case_obj is None:
        raise TaskNotFoundError("Investigation case was not found.")

    if not _is_administrator(auth_ctx):
        assignment = db.execute(
            select(CaseAssignment).where(
                CaseAssignment.case_id == case_id,
                CaseAssignment.user_id == auth_ctx.user.id,
                CaseAssignment.revoked_at.is_(None),
            )
        ).scalar_one_or_none()
        if assignment is None:
            raise TaskAccessDeniedError("You are not assigned to this investigation case.")
    return case_obj


def _validate_task_assignee(
    db: Session,
    *,
    assignee_id: uuid.UUID | None,
    case_id: uuid.UUID,
) -> None:
    if assignee_id is None:
        return
    user = db.execute(select(User).where(User.id == assignee_id)).scalar_one_or_none()
    if user is None:
        raise TaskNotFoundError("Target assignee account was not found.")
    if user.account_status != "Active":
        raise TaskValidationError(
            f"Assignee account status '{user.account_status}' is not eligible for task assignment."
        )

    is_admin = db.execute(
        select(Role.id)
        .join(UserRole, UserRole.role_id == Role.id)
        .where(UserRole.user_id == assignee_id, Role.name == INITIAL_ADMIN_ROLE_NAME)
    ).first()
    if is_admin is None:
        assignment = db.execute(
            select(CaseAssignment).where(
                CaseAssignment.case_id == case_id,
                CaseAssignment.user_id == assignee_id,
                CaseAssignment.revoked_at.is_(None),
            )
        ).scalar_one_or_none()
        if assignment is None:
            raise TaskValidationError(
                "Target assignee must have an active case assignment on this case."
            )


def _allocate_task_code(db: Session) -> str:
    seq_val = db.execute(text("SELECT nextval('public.seq_task_code')")).scalar_one()
    return f"TE-TASK-{int(seq_val):04d}"


def _append_task_history(
    db: Session,
    *,
    task: InvestigationTask,
    actor_id: uuid.UUID,
    event_type: str,
    previous_value: dict[str, Any] | None = None,
    new_value: dict[str, Any] | None = None,
) -> TaskHistoryEvent:
    ev = TaskHistoryEvent(
        id=uuid.uuid4(),
        task_id=task.id,
        case_id=task.case_id,
        actor_id=actor_id,
        event_type=event_type,
        previous_value_json=previous_value,
        new_value_json=new_value,
    )
    db.add(ev)
    return ev


def create_task(
    db: Session,
    *,
    payload: TaskCreateRequest,
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> TaskOut:
    """Create an investigation task with initial TASK_CREATED history and audit event."""
    _require_writable_account(auth_ctx)
    _assert_case_access(db, case_id=payload.case_id, auth_ctx=auth_ctx)
    _validate_task_assignee(db, assignee_id=payload.assignee_id, case_id=payload.case_id)

    try:
        code = _allocate_task_code(db)
        task = InvestigationTask(
            id=uuid.uuid4(),
            task_code=code,
            case_id=payload.case_id,
            title=payload.title,
            description=payload.description,
            assignee_id=payload.assignee_id,
            priority=payload.priority,
            status="TODO",
            due_date=payload.due_date,
            created_by_id=auth_ctx.user.id,
        )
        db.add(task)
        db.flush()

        _append_task_history(
            db,
            task=task,
            actor_id=auth_ctx.user.id,
            event_type="TASK_CREATED",
            previous_value=None,
            new_value={
                "status": task.status,
                "priority": task.priority,
                "assignee_id": str(task.assignee_id) if task.assignee_id else None,
                "due_date": task.due_date.isoformat() if task.due_date else None,
            },
        )
        record_audit_event(
            db,
            actor_id=auth_ctx.user.id,
            case_id=task.case_id,
            entity_type="investigation_task",
            entity_code=code,
            action="TASK_CREATED",
            ip_address=ip_address,
            details={"task_id": str(task.id), "priority": task.priority, "status": task.status},
        )
        db.commit()
        db.refresh(task)
        return TaskOut.model_validate(task)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database failure creating investigation task")
        raise TaskPersistenceError("Failed to create investigation task.") from exc


def _get_accessible_task(
    db: Session,
    *,
    task_id: uuid.UUID,
    auth_ctx: AuthContext,
) -> InvestigationTask:
    task = db.execute(
        select(InvestigationTask)
        .options(
            selectinload(InvestigationTask.comments),
            selectinload(InvestigationTask.history_events),
        )
        .where(InvestigationTask.id == task_id, InvestigationTask.deleted_at.is_(None))
    ).scalar_one_or_none()
    if task is None:
        raise TaskNotFoundError("Investigation task was not found.")
    _assert_case_access(db, case_id=task.case_id, auth_ctx=auth_ctx)
    return task


def list_tasks(
    db: Session,
    *,
    case_id: uuid.UUID | None = None,
    status_filter: TaskStatus | None = None,
    priority_filter: TaskPriority | None = None,
    assignee_id: uuid.UUID | None = None,
    page: int = 1,
    page_size: int = 20,
    auth_ctx: AuthContext,
) -> TaskListResponse:
    stmt = (
        select(InvestigationTask)
        .join(Case, Case.id == InvestigationTask.case_id)
        .where(InvestigationTask.deleted_at.is_(None), Case.deleted_at.is_(None))
    )
    if case_id is not None:
        _assert_case_access(db, case_id=case_id, auth_ctx=auth_ctx)
        stmt = stmt.where(InvestigationTask.case_id == case_id)
    elif not _is_administrator(auth_ctx):
        assigned = select(CaseAssignment.case_id).where(
            CaseAssignment.user_id == auth_ctx.user.id,
            CaseAssignment.revoked_at.is_(None),
        )
        stmt = stmt.where(InvestigationTask.case_id.in_(assigned))

    if status_filter:
        stmt = stmt.where(InvestigationTask.status == status_filter)
    if priority_filter:
        stmt = stmt.where(InvestigationTask.priority == priority_filter)
    if assignee_id is not None:
        stmt = stmt.where(InvestigationTask.assignee_id == assignee_id)

    rows = db.execute(stmt.order_by(InvestigationTask.created_at.desc())).scalars().all()
    total = len(rows)
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    start = (page - 1) * page_size
    return TaskListResponse(
        items=[TaskOut.model_validate(r) for r in rows[start : start + page_size]],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def get_task_details(
    db: Session,
    *,
    task_id: uuid.UUID,
    auth_ctx: AuthContext,
) -> TaskDetailOut:
    task = _get_accessible_task(db, task_id=task_id, auth_ctx=auth_ctx)
    return TaskDetailOut.model_validate(task)


def update_task(
    db: Session,
    *,
    task_id: uuid.UUID,
    payload: TaskUpdateRequest,
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> TaskOut:
    _require_writable_account(auth_ctx)
    task = _get_accessible_task(db, task_id=task_id, auth_ctx=auth_ctx)

    prev_vals: dict[str, Any] = {}
    new_vals: dict[str, Any] = {}
    events_to_append: list[tuple[str, dict[str, Any], dict[str, Any]]] = []

    if payload.title is not None and payload.title != task.title:
        prev_vals["title"] = task.title
        new_vals["title"] = payload.title
        task.title = payload.title

    if "description" in payload.model_fields_set and payload.description != task.description:
        prev_vals["description_changed"] = True
        new_vals["description_changed"] = True
        task.description = payload.description

    if payload.priority is not None and payload.priority != task.priority:
        events_to_append.append(
            ("TASK_PRIORITY_CHANGED", {"priority": task.priority}, {"priority": payload.priority})
        )
        task.priority = payload.priority

    if "due_date" in payload.model_fields_set and payload.due_date != task.due_date:
        events_to_append.append(
            (
                "TASK_DUE_DATE_CHANGED",
                {"due_date": task.due_date.isoformat() if task.due_date else None},
                {"due_date": payload.due_date.isoformat() if payload.due_date else None},
            )
        )
        task.due_date = payload.due_date

    if payload.status is not None and payload.status != task.status:
        events_to_append.append(
            ("TASK_STATUS_CHANGED", {"status": task.status}, {"status": payload.status})
        )
        task.status = payload.status

    if "assignee_id" in payload.model_fields_set and payload.assignee_id != task.assignee_id:
        _validate_task_assignee(db, assignee_id=payload.assignee_id, case_id=task.case_id)
        events_to_append.append(
            (
                "TASK_ASSIGNED",
                {"assignee_id": str(task.assignee_id) if task.assignee_id else None},
                {"assignee_id": str(payload.assignee_id) if payload.assignee_id else None},
            )
        )
        task.assignee_id = payload.assignee_id

    if prev_vals:
        events_to_append.append(("TASK_UPDATED", prev_vals, new_vals))

    try:
        for ev_type, pv, nv in events_to_append:
            _append_task_history(
                db,
                task=task,
                actor_id=auth_ctx.user.id,
                event_type=ev_type,
                previous_value=pv,
                new_value=nv,
            )

        record_audit_event(
            db,
            actor_id=auth_ctx.user.id,
            case_id=task.case_id,
            entity_type="investigation_task",
            entity_code=task.task_code,
            action="TASK_UPDATED",
            ip_address=ip_address,
            details={"task_id": str(task.id), "events": [e[0] for e in events_to_append]},
        )
        db.commit()
        db.refresh(task)
        return TaskOut.model_validate(task)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database failure updating investigation task")
        raise TaskPersistenceError("Failed to update investigation task.") from exc


def change_task_status(
    db: Session,
    *,
    task_id: uuid.UUID,
    payload: TaskStatusUpdateRequest,
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> TaskOut:
    return update_task(
        db,
        task_id=task_id,
        payload=TaskUpdateRequest(status=payload.status),
        auth_ctx=auth_ctx,
        ip_address=ip_address,
    )


def assign_task(
    db: Session,
    *,
    task_id: uuid.UUID,
    payload: TaskAssignRequest,
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> TaskOut:
    return update_task(
        db,
        task_id=task_id,
        payload=TaskUpdateRequest(assignee_id=payload.assignee_id),
        auth_ctx=auth_ctx,
        ip_address=ip_address,
    )


def soft_delete_task(
    db: Session,
    *,
    task_id: uuid.UUID,
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> TaskDeleteResponse:
    _require_writable_account(auth_ctx)
    task = _get_accessible_task(db, task_id=task_id, auth_ctx=auth_ctx)

    now = datetime.now(timezone.utc)
    task.deleted_at = now
    task.deleted_by_id = auth_ctx.user.id
    try:
        _append_task_history(
            db,
            task=task,
            actor_id=auth_ctx.user.id,
            event_type="TASK_DELETED",
            previous_value={"status": task.status},
            new_value={"deleted_at": now.isoformat()},
        )
        record_audit_event(
            db,
            actor_id=auth_ctx.user.id,
            case_id=task.case_id,
            entity_type="investigation_task",
            entity_code=task.task_code,
            action="TASK_DELETED",
            ip_address=ip_address,
            details={"task_id": str(task.id)},
        )
        db.commit()
        return TaskDeleteResponse(
            id=task.id,
            task_code=task.task_code,
            deleted_at=now,
            deleted_by_id=auth_ctx.user.id,
        )
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database failure soft-deleting investigation task")
        raise TaskPersistenceError("Failed to delete investigation task.") from exc


def list_task_history(
    db: Session,
    *,
    task_id: uuid.UUID,
    auth_ctx: AuthContext,
) -> TaskHistoryListResponse:
    task = _get_accessible_task(db, task_id=task_id, auth_ctx=auth_ctx)
    items = [TaskHistoryEventOut.model_validate(h) for h in task.history_events]
    return TaskHistoryListResponse(task_id=task.id, items=items, total=len(items))


def create_task_comment(
    db: Session,
    *,
    task_id: uuid.UUID,
    payload: TaskCommentCreateRequest,
    auth_ctx: AuthContext,
    ip_address: str | None = None,
) -> TaskCommentOut:
    _require_writable_account(auth_ctx)
    task = _get_accessible_task(db, task_id=task_id, auth_ctx=auth_ctx)

    comment = TaskComment(
        id=uuid.uuid4(),
        task_id=task.id,
        case_id=task.case_id,
        author_id=auth_ctx.user.id,
        content=payload.content,
    )
    try:
        db.add(comment)
        db.flush()
        record_audit_event(
            db,
            actor_id=auth_ctx.user.id,
            case_id=task.case_id,
            entity_type="task_comment",
            entity_code=task.task_code,
            action="TASK_COMMENT_CREATED",
            ip_address=ip_address,
            details={"task_id": str(task.id), "comment_id": str(comment.id)},
        )
        db.commit()
        db.refresh(comment)
        return TaskCommentOut.model_validate(comment)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database failure creating task comment")
        raise TaskPersistenceError("Failed to create task comment.") from exc


def list_task_comments(
    db: Session,
    *,
    task_id: uuid.UUID,
    auth_ctx: AuthContext,
) -> TaskCommentListResponse:
    task = _get_accessible_task(db, task_id=task_id, auth_ctx=auth_ctx)
    items = [TaskCommentOut.model_validate(c) for c in task.comments]
    return TaskCommentListResponse(task_id=task.id, items=items, total=len(items))


def get_task_comment(
    db: Session,
    *,
    task_id: uuid.UUID,
    comment_id: uuid.UUID,
    auth_ctx: AuthContext,
) -> TaskCommentOut:
    task = _get_accessible_task(db, task_id=task_id, auth_ctx=auth_ctx)
    for c in task.comments:
        if c.id == comment_id:
            return TaskCommentOut.model_validate(c)
    raise TaskNotFoundError("Task comment was not found.")
