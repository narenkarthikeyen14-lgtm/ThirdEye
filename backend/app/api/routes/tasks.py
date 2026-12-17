"""Investigation Task, Comment, and History endpoints under /api/v1/investigation-tasks."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthContext, require_permissions
from app.core.database import get_db
from app.schemas.task import (
    TaskAssignRequest,
    TaskCommentCreateRequest,
    TaskCommentListResponse,
    TaskCommentOut,
    TaskCreateRequest,
    TaskDeleteResponse,
    TaskDetailOut,
    TaskHistoryListResponse,
    TaskListResponse,
    TaskOut,
    TaskPriority,
    TaskStatus,
    TaskStatusUpdateRequest,
    TaskUpdateRequest,
)
from app.services.task_service import (
    TaskAccessDeniedError,
    TaskNotFoundError,
    TaskPersistenceError,
    TaskValidationError,
    assign_task,
    change_task_status,
    create_task,
    create_task_comment,
    get_task_comment,
    get_task_details,
    list_task_comments,
    list_task_history,
    list_tasks,
    soft_delete_task,
    update_task,
)

router = APIRouter(prefix="/investigation-tasks", tags=["Investigation Tasks"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _raise_http_for_task_error(exc: Exception) -> None:
    if isinstance(exc, TaskNotFoundError):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    if isinstance(exc, TaskAccessDeniedError):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    if isinstance(exc, TaskValidationError):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if isinstance(exc, TaskPersistenceError):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An internal server error occurred.",
        ) from exc
    raise exc


@router.post("", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
def create_task_endpoint(
    request: Request,
    payload: TaskCreateRequest,
    auth_ctx: AuthContext = Depends(require_permissions("tasks:manage")),
    db: Session = Depends(get_db),
) -> TaskOut:
    try:
        return create_task(db, payload=payload, auth_ctx=auth_ctx, ip_address=_client_ip(request))
    except Exception as exc:
        _raise_http_for_task_error(exc)
        raise


@router.get("", response_model=TaskListResponse, status_code=status.HTTP_200_OK)
def list_tasks_endpoint(
    case_id: uuid.UUID | None = Query(default=None),
    status_filter: TaskStatus | None = Query(default=None, alias="status"),
    priority: TaskPriority | None = Query(default=None),
    assignee_id: uuid.UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    auth_ctx: AuthContext = Depends(require_permissions("tasks:view")),
    db: Session = Depends(get_db),
) -> TaskListResponse:
    try:
        return list_tasks(
            db,
            case_id=case_id,
            status_filter=status_filter,
            priority_filter=priority,
            assignee_id=assignee_id,
            page=page,
            page_size=page_size,
            auth_ctx=auth_ctx,
        )
    except Exception as exc:
        _raise_http_for_task_error(exc)
        raise


@router.get("/{task_id}", response_model=TaskDetailOut, status_code=status.HTTP_200_OK)
def get_task_endpoint(
    task_id: uuid.UUID,
    auth_ctx: AuthContext = Depends(require_permissions("tasks:view")),
    db: Session = Depends(get_db),
) -> TaskDetailOut:
    try:
        return get_task_details(db, task_id=task_id, auth_ctx=auth_ctx)
    except Exception as exc:
        _raise_http_for_task_error(exc)
        raise


@router.patch("/{task_id}", response_model=TaskOut, status_code=status.HTTP_200_OK)
def update_task_endpoint(
    request: Request,
    task_id: uuid.UUID,
    payload: TaskUpdateRequest,
    auth_ctx: AuthContext = Depends(require_permissions("tasks:manage")),
    db: Session = Depends(get_db),
) -> TaskOut:
    try:
        return update_task(
            db,
            task_id=task_id,
            payload=payload,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
        )
    except Exception as exc:
        _raise_http_for_task_error(exc)
        raise


@router.patch("/{task_id}/status", response_model=TaskOut, status_code=status.HTTP_200_OK)
def change_task_status_endpoint(
    request: Request,
    task_id: uuid.UUID,
    payload: TaskStatusUpdateRequest,
    auth_ctx: AuthContext = Depends(require_permissions("tasks:manage")),
    db: Session = Depends(get_db),
) -> TaskOut:
    try:
        return change_task_status(
            db,
            task_id=task_id,
            payload=payload,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
        )
    except Exception as exc:
        _raise_http_for_task_error(exc)
        raise


@router.patch("/{task_id}/assign", response_model=TaskOut, status_code=status.HTTP_200_OK)
def assign_task_endpoint(
    request: Request,
    task_id: uuid.UUID,
    payload: TaskAssignRequest,
    auth_ctx: AuthContext = Depends(require_permissions("tasks:manage")),
    db: Session = Depends(get_db),
) -> TaskOut:
    try:
        return assign_task(
            db,
            task_id=task_id,
            payload=payload,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
        )
    except Exception as exc:
        _raise_http_for_task_error(exc)
        raise


@router.delete("/{task_id}", response_model=TaskDeleteResponse, status_code=status.HTTP_200_OK)
def delete_task_endpoint(
    request: Request,
    task_id: uuid.UUID,
    auth_ctx: AuthContext = Depends(require_permissions("tasks:manage")),
    db: Session = Depends(get_db),
) -> TaskDeleteResponse:
    try:
        return soft_delete_task(db, task_id=task_id, auth_ctx=auth_ctx, ip_address=_client_ip(request))
    except Exception as exc:
        _raise_http_for_task_error(exc)
        raise


@router.get("/{task_id}/history", response_model=TaskHistoryListResponse, status_code=status.HTTP_200_OK)
def list_task_history_endpoint(
    task_id: uuid.UUID,
    auth_ctx: AuthContext = Depends(require_permissions("tasks:view")),
    db: Session = Depends(get_db),
) -> TaskHistoryListResponse:
    try:
        return list_task_history(db, task_id=task_id, auth_ctx=auth_ctx)
    except Exception as exc:
        _raise_http_for_task_error(exc)
        raise


@router.post("/{task_id}/comments", response_model=TaskCommentOut, status_code=status.HTTP_201_CREATED)
def create_task_comment_endpoint(
    request: Request,
    task_id: uuid.UUID,
    payload: TaskCommentCreateRequest,
    auth_ctx: AuthContext = Depends(require_permissions("tasks:manage")),
    db: Session = Depends(get_db),
) -> TaskCommentOut:
    try:
        return create_task_comment(
            db,
            task_id=task_id,
            payload=payload,
            auth_ctx=auth_ctx,
            ip_address=_client_ip(request),
        )
    except Exception as exc:
        _raise_http_for_task_error(exc)
        raise


@router.get("/{task_id}/comments", response_model=TaskCommentListResponse, status_code=status.HTTP_200_OK)
def list_task_comments_endpoint(
    task_id: uuid.UUID,
    auth_ctx: AuthContext = Depends(require_permissions("tasks:view")),
    db: Session = Depends(get_db),
) -> TaskCommentListResponse:
    try:
        return list_task_comments(db, task_id=task_id, auth_ctx=auth_ctx)
    except Exception as exc:
        _raise_http_for_task_error(exc)
        raise


@router.get("/{task_id}/comments/{comment_id}", response_model=TaskCommentOut, status_code=status.HTTP_200_OK)
def get_task_comment_endpoint(
    task_id: uuid.UUID,
    comment_id: uuid.UUID,
    auth_ctx: AuthContext = Depends(require_permissions("tasks:view")),
    db: Session = Depends(get_db),
) -> TaskCommentOut:
    try:
        return get_task_comment(db, task_id=task_id, comment_id=comment_id, auth_ctx=auth_ctx)
    except Exception as exc:
        _raise_http_for_task_error(exc)
        raise
