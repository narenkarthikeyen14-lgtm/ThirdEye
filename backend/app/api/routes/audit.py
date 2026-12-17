"""Read-only Audit Log retrieval endpoint under /api/v1/audit-logs."""

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthContext, require_permissions
from app.core.database import get_db
from app.schemas.audit import AuditLogListResponse
from app.services.audit_service import list_audit_logs

router = APIRouter(prefix="/audit-logs", tags=["Audit Logs"])


@router.get(
    "",
    response_model=AuditLogListResponse,
    status_code=status.HTTP_200_OK,
)
def get_audit_logs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    action: str | None = Query(default=None, max_length=64),
    entity_type: str | None = Query(default=None, max_length=48),
    actor_id: uuid.UUID | None = Query(default=None),
    case_id: uuid.UUID | None = Query(default=None),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    auth_ctx: AuthContext = Depends(require_permissions("audit:view")),
    db: Session = Depends(get_db),
) -> AuditLogListResponse:
    """Return paginated, RBAC-scoped immutable audit log records."""
    return list_audit_logs(
        db,
        auth_ctx=auth_ctx,
        page=page,
        page_size=page_size,
        action=action,
        entity_type=entity_type,
        actor_id=actor_id,
        case_id=case_id,
        date_from=date_from,
        date_to=date_to,
    )
