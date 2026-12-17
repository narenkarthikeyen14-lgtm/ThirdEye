"""Append-only audit logging and read-only retrieval service."""

from __future__ import annotations

import ipaddress
import math
import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.rbac_catalog import INITIAL_ADMIN_ROLE_NAME
from app.models.audit import AuditLog
from app.models.case import Case, CaseAssignment
from app.schemas.audit import AuditActorOut, AuditLogListResponse, AuditLogOut

if TYPE_CHECKING:
    from app.api.dependencies.auth import AuthContext

MAX_ENTITY_CODE_LENGTH = 32
_SENSITIVE_DETAIL_KEY_FRAGMENTS = (
    "password",
    "secret",
    "token",
    "hash",
    "authorization",
    "cookie",
    "ip_address",
    "user_agent",
)


def sanitize_ip_address(raw_ip: str | None) -> str | None:
    """Validate an IPv4/IPv6 address for PostgreSQL INET storage, returning None if invalid."""
    if not raw_ip:
        return None
    candidate = raw_ip.strip()
    if not candidate:
        return None
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return None


def sanitize_audit_details(details: dict[str, Any] | None) -> dict[str, Any] | None:
    """Strip sensitive keys recursively before returning audit details via API."""
    if not isinstance(details, dict):
        return None

    sanitized: dict[str, Any] = {}
    for key, value in details.items():
        lower_key = str(key).lower()
        if any(frag in lower_key for frag in _SENSITIVE_DETAIL_KEY_FRAGMENTS):
            continue
        if isinstance(value, dict):
            nested = sanitize_audit_details(value)
            if nested is not None:
                sanitized[key] = nested
        else:
            sanitized[key] = value
    return sanitized


def record_audit_event(
    db: Session,
    *,
    action: str,
    entity_type: str,
    actor_id: uuid.UUID | None = None,
    case_id: uuid.UUID | None = None,
    entity_code: str | None = None,
    details: dict[str, Any] | None = None,
    ip_address: str | None = None,
) -> AuditLog:
    """Append an immutable row to audit_logs (INSERT only; never updates or deletes)."""
    normalized_code: str | None = None
    if entity_code:
        normalized_code = entity_code.strip()[:MAX_ENTITY_CODE_LENGTH] or None

    entry = AuditLog(
        actor_id=actor_id,
        case_id=case_id,
        entity_type=entity_type[:48],
        entity_code=normalized_code,
        action=action[:64],
        details_json=details,
        ip_address=sanitize_ip_address(ip_address),
    )
    db.add(entry)
    return entry


def list_audit_logs(
    db: Session,
    *,
    auth_ctx: AuthContext,
    page: int = 1,
    page_size: int = 20,
    action: str | None = None,
    entity_type: str | None = None,
    actor_id: uuid.UUID | None = None,
    case_id: uuid.UUID | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
) -> AuditLogListResponse:
    """Read-only paginated retrieval of audit logs scoped by RBAC and case access."""
    conditions = []

    if INITIAL_ADMIN_ROLE_NAME not in auth_ctx.roles:
        assigned_case_ids = select(CaseAssignment.case_id).where(
            CaseAssignment.user_id == auth_ctx.user.id,
            CaseAssignment.revoked_at.is_(None),
        )
        accessible_case_ids = select(Case.id).where(
            Case.deleted_at.is_(None),
            or_(
                Case.lead_investigator_id == auth_ctx.user.id,
                Case.id.in_(assigned_case_ids),
            ),
        )
        conditions.append(
            or_(
                AuditLog.case_id.in_(accessible_case_ids),
                and_(
                    AuditLog.case_id.is_(None),
                    AuditLog.actor_id == auth_ctx.user.id,
                ),
            )
        )

    if action and action.strip():
        conditions.append(AuditLog.action == action.strip())
    if entity_type and entity_type.strip():
        conditions.append(AuditLog.entity_type == entity_type.strip())
    if actor_id is not None:
        conditions.append(AuditLog.actor_id == actor_id)
    if case_id is not None:
        conditions.append(AuditLog.case_id == case_id)
    if date_from is not None:
        conditions.append(AuditLog.occurred_at >= date_from)
    if date_to is not None:
        conditions.append(AuditLog.occurred_at <= date_to)

    total = int(
        db.execute(select(func.count(AuditLog.id)).where(*conditions)).scalar_one()
    )
    stmt = (
        select(AuditLog)
        .options(selectinload(AuditLog.actor))
        .where(*conditions)
        .order_by(AuditLog.occurred_at.desc(), AuditLog.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = db.execute(stmt).scalars().all()
    total_pages = math.ceil(total / page_size) if total > 0 else 0

    items = [
        AuditLogOut(
            id=row.id,
            action=row.action,
            entity_type=row.entity_type,
            entity_code=row.entity_code,
            case_id=row.case_id,
            actor=(
                AuditActorOut.model_validate(row.actor)
                if row.actor is not None
                else None
            ),
            details=sanitize_audit_details(row.details_json),
            occurred_at=row.occurred_at,
        )
        for row in rows
    ]

    return AuditLogListResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )
