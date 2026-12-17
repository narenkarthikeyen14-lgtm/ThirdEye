"""Transactional service layer for Case Management, Assignments, and Scoping."""

from __future__ import annotations

import math
import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any

from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.core.rbac_catalog import INITIAL_ADMIN_ROLE_NAME
from app.models.case import Case, CaseAssignment
from app.models.user import User

if TYPE_CHECKING:
    from app.api.dependencies.auth import AuthContext
from app.schemas.case import (
    CaseAssignmentCreateRequest,
    CaseAssignmentListResponse,
    CaseAssignmentOut,
    CaseCreateRequest,
    CaseDeleteResponse,
    CaseDetailOut,
    CaseListResponse,
    CaseOut,
    CaseSortBy,
    CaseUpdateRequest,
    InvestigatorLookupOut,
    SortOrder,
)
from app.services.audit_service import record_audit_event


class CaseNotFoundError(Exception):
    """Raised when a case or active assignment does not exist (HTTP 404)."""


class CaseAccessDeniedError(Exception):
    """Raised when a user lacks case-level access or assignment rights (HTTP 403)."""


class CaseValidationError(Exception):
    """Raised when business/account eligibility validation fails (HTTP 400)."""


class CaseConflictError(Exception):
    """Raised on duplicate active assignment or invalid Lead revocation (HTTP 409)."""


class CasePersistenceError(Exception):
    """Raised on unexpected database errors without exposing internals (HTTP 500)."""


def _is_administrator(auth_ctx: AuthContext) -> bool:
    return INITIAL_ADMIN_ROLE_NAME in auth_ctx.roles


def _allocate_case_code(db: Session, now: datetime) -> str:
    """Allocate a non-reusable monotonic case code from PostgreSQL seq_case_code."""
    seq_val = db.execute(text("SELECT nextval('public.seq_case_code')")).scalar_one()
    return f"TE-{now.year}-{int(seq_val):04d}"


def _serialize_user(user: User) -> InvestigatorLookupOut:
    return InvestigatorLookupOut.model_validate(user)


def _serialize_assignment(assignment: CaseAssignment) -> CaseAssignmentOut:
    return CaseAssignmentOut(
        id=assignment.id,
        case_id=assignment.case_id,
        user_id=assignment.user_id,
        assignment_role=assignment.assignment_role,  # type: ignore[arg-type]
        assigned_by_id=assignment.assigned_by_id,
        assigned_at=assignment.assigned_at,
        revoked_at=assignment.revoked_at,
        user=_serialize_user(assignment.user),
        assigned_by=_serialize_user(assignment.assigned_by),
    )


def _serialize_case(case: Case) -> CaseOut:
    return CaseOut(
        id=case.id,
        case_code=case.case_code,
        title=case.title,
        category=case.category,  # type: ignore[arg-type]
        incident_date=case.incident_date,
        incident_time=case.incident_time,
        incident_location=case.incident_location,
        district=case.district,
        state=case.state,
        description=case.description,
        lead_investigator_id=case.lead_investigator_id,
        lead_investigator=_serialize_user(case.lead_investigator),
        priority=case.priority,  # type: ignore[arg-type]
        status=case.status,  # type: ignore[arg-type]
        created_at=case.created_at,
        updated_at=case.updated_at,
    )


def _validate_target_user(
    db: Session,
    user_id: uuid.UUID,
    *,
    assignment_role: str,
) -> User:
    """Verify target user exists and their account_status permits the requested role."""
    user = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
    if user is None:
        raise CaseValidationError("Target investigator account was not found.")

    if user.account_status in ("Suspended", "Deactivated"):
        raise CaseValidationError(
            f"User account with status '{user.account_status}' cannot be assigned to a case."
        )

    if user.account_status == "Restricted Reviewer" and assignment_role != "Reviewer":
        raise CaseValidationError(
            "Restricted Reviewer accounts may only be assigned with role 'Reviewer'."
        )

    if user.account_status not in ("Active", "Restricted Reviewer"):
        raise CaseValidationError("Target account is not eligible for case assignment.")

    return user


def _load_active_case(
    db: Session,
    case_id: uuid.UUID,
    *,
    for_update: bool = False,
) -> Case:
    stmt = (
        select(Case)
        .options(selectinload(Case.lead_investigator))
        .where(Case.id == case_id, Case.deleted_at.is_(None))
    )
    if for_update:
        stmt = stmt.with_for_update()
    case = db.execute(stmt).scalar_one_or_none()
    if case is None:
        raise CaseNotFoundError("Case record not found.")
    return case


def _ensure_case_access(
    db: Session,
    *,
    case: Case,
    auth_ctx: AuthContext,
    ip_address: str | None,
    path: str,
    method: str,
) -> None:
    """Enforce Administrator override or active Lead/Assignee membership."""
    if _is_administrator(auth_ctx):
        return

    if case.lead_investigator_id == auth_ctx.user.id:
        return

    active_membership = db.execute(
        select(CaseAssignment.id).where(
            CaseAssignment.case_id == case.id,
            CaseAssignment.user_id == auth_ctx.user.id,
            CaseAssignment.revoked_at.is_(None),
        )
    ).scalar_one_or_none()

    if active_membership is not None:
        return

    record_audit_event(
        db,
        action="CASE_ACCESS_DENIED",
        entity_type="case",
        actor_id=auth_ctx.user.id,
        case_id=case.id,
        entity_code=case.case_code,
        details={
            "case_id": str(case.id),
            "path": path,
            "method": method,
            "user_id": str(auth_ctx.user.id),
        },
        ip_address=ip_address,
    )
    db.commit()
    raise CaseAccessDeniedError("You do not have access to this investigation case.")


def _load_case_assignments(
    db: Session,
    case_id: uuid.UUID,
    *,
    include_revoked: bool = False,
) -> list[CaseAssignment]:
    stmt = (
        select(CaseAssignment)
        .options(
            selectinload(CaseAssignment.user),
            selectinload(CaseAssignment.assigned_by),
        )
        .where(CaseAssignment.case_id == case_id)
        .order_by(CaseAssignment.assigned_at.asc())
    )
    if not include_revoked:
        stmt = stmt.where(CaseAssignment.revoked_at.is_(None))
    return list(db.execute(stmt).scalars().all())


def _serialize_json_value(value: Any) -> Any:
    if isinstance(value, uuid.UUID):
        return str(value)
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value


def create_case(
    db: Session,
    *,
    payload: CaseCreateRequest,
    auth_ctx: AuthContext,
    ip_address: str | None,
) -> CaseOut:
    """Create a case, initial Lead assignment, and CASE_CREATED audit event atomically."""
    lead_user = _validate_target_user(
        db,
        payload.lead_investigator_id,
        assignment_role="Lead",
    )
    now = datetime.now(timezone.utc)

    try:
        case_code = _allocate_case_code(db, now)
        case = Case(
            id=uuid.uuid4(),
            case_code=case_code,
            title=payload.title,
            category=payload.category,
            incident_date=payload.incident_date,
            incident_time=payload.incident_time,
            incident_location=payload.incident_location,
            district=payload.district,
            state=payload.state,
            description=payload.description,
            lead_investigator_id=lead_user.id,
            priority=payload.priority,
            status=payload.status,
            created_at=now,
            updated_at=now,
        )
        case.lead_investigator = lead_user
        db.add(case)
        db.flush()

        lead_assignment = CaseAssignment(
            id=uuid.uuid4(),
            case_id=case.id,
            user_id=lead_user.id,
            assignment_role="Lead",
            assigned_by_id=auth_ctx.user.id,
            assigned_at=now,
        )
        db.add(lead_assignment)

        record_audit_event(
            db,
            action="CASE_CREATED",
            entity_type="case",
            actor_id=auth_ctx.user.id,
            case_id=case.id,
            entity_code=case.case_code,
            details={
                "case_code": case.case_code,
                "title": case.title,
                "category": case.category,
                "priority": case.priority,
                "status": case.status,
                "lead_investigator_id": str(lead_user.id),
                "lead_investigator_code": lead_user.investigator_code,
            },
            ip_address=ip_address,
        )
        db.commit()
        return _serialize_case(case)
    except (CaseValidationError, CaseConflictError, CaseAccessDeniedError, CaseNotFoundError):
        db.rollback()
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        raise CasePersistenceError("Unable to create investigation case.") from exc


def list_cases(
    db: Session,
    *,
    auth_ctx: AuthContext,
    page: int,
    page_size: int,
    search: str | None = None,
    category: str | None = None,
    priority: str | None = None,
    status_filter: str | None = None,
    lead_investigator_id: uuid.UUID | None = None,
    sort_by: CaseSortBy = "created_at",
    sort_order: SortOrder = "desc",
) -> CaseListResponse:
    """List active cases scoped to Administrator or assigned investigator."""
    conditions = [Case.deleted_at.is_(None)]

    if not _is_administrator(auth_ctx):
        assigned_case_ids = select(CaseAssignment.case_id).where(
            CaseAssignment.user_id == auth_ctx.user.id,
            CaseAssignment.revoked_at.is_(None),
        )
        conditions.append(
            or_(
                Case.lead_investigator_id == auth_ctx.user.id,
                Case.id.in_(assigned_case_ids),
            )
        )

    if category:
        conditions.append(Case.category == category)
    if priority:
        conditions.append(Case.priority == priority)
    if status_filter:
        conditions.append(Case.status == status_filter)
    if lead_investigator_id:
        conditions.append(Case.lead_investigator_id == lead_investigator_id)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        conditions.append(
            or_(
                Case.case_code.ilike(pattern),
                Case.title.ilike(pattern),
                Case.incident_location.ilike(pattern),
                Case.district.ilike(pattern),
            )
        )

    total = db.execute(select(func.count(Case.id)).where(*conditions)).scalar_one()

    sort_column_map = {
        "created_at": Case.created_at,
        "updated_at": Case.updated_at,
        "incident_date": Case.incident_date,
    }
    sort_col = sort_column_map[sort_by]
    order_expr = sort_col.asc() if sort_order == "asc" else sort_col.desc()

    stmt = (
        select(Case)
        .options(selectinload(Case.lead_investigator))
        .where(*conditions)
        .order_by(order_expr, Case.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = db.execute(stmt).scalars().all()
    total_pages = math.ceil(total / page_size) if total > 0 else 0

    return CaseListResponse(
        items=[_serialize_case(row) for row in rows],
        total=int(total),
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def get_case_details(
    db: Session,
    *,
    case_id: uuid.UUID,
    auth_ctx: AuthContext,
    ip_address: str | None,
    path: str,
    method: str,
) -> CaseDetailOut:
    """Retrieve a single active case and its active assignments."""
    case = _load_active_case(db, case_id)
    _ensure_case_access(
        db,
        case=case,
        auth_ctx=auth_ctx,
        ip_address=ip_address,
        path=path,
        method=method,
    )
    assignments = _load_case_assignments(db, case.id, include_revoked=False)
    base = _serialize_case(case)
    return CaseDetailOut(
        **base.model_dump(),
        assignments=[_serialize_assignment(a) for a in assignments],
    )


def update_case(
    db: Session,
    *,
    case_id: uuid.UUID,
    payload: CaseUpdateRequest,
    auth_ctx: AuthContext,
    ip_address: str | None,
    path: str,
    method: str,
) -> CaseOut:
    """Update case metadata/status/priority and synchronize Lead assignment if changed."""
    case = _load_active_case(db, case_id, for_update=True)
    _ensure_case_access(
        db,
        case=case,
        auth_ctx=auth_ctx,
        ip_address=ip_address,
        path=path,
        method=method,
    )

    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        return _serialize_case(case)

    now = datetime.now(timezone.utc)
    changed_fields: dict[str, dict[str, Any]] = {}

    if (
        "lead_investigator_id" in updates
        and updates["lead_investigator_id"] is not None
        and updates["lead_investigator_id"] != case.lead_investigator_id
    ):
        if "cases:assign" not in auth_ctx.permissions:
            record_audit_event(
                db,
                action="AUTHZ_PERMISSION_DENIED",
                entity_type="authorization",
                actor_id=auth_ctx.user.id,
                case_id=case.id,
                entity_code=case.case_code,
                details={
                    "missing_permissions": ["cases:assign"],
                    "path": path,
                    "method": method,
                    "user_id": str(auth_ctx.user.id),
                },
                ip_address=ip_address,
            )
            db.commit()
            raise CaseAccessDeniedError(
                "Insufficient permissions to reassign the lead investigator."
            )

        new_lead = _validate_target_user(
            db,
            updates["lead_investigator_id"],
            assignment_role="Lead",
        )
        old_lead_id = case.lead_investigator_id

        try:
            active_assignments = list(
                db.execute(
                    select(CaseAssignment)
                    .where(
                        CaseAssignment.case_id == case.id,
                        CaseAssignment.revoked_at.is_(None),
                    )
                    .with_for_update()
                )
                .scalars()
                .all()
            )
            for item in active_assignments:
                if item.assignment_role == "Lead" or item.user_id == new_lead.id:
                    item.revoked_at = now
            db.flush()

            db.add(
                CaseAssignment(
                    id=uuid.uuid4(),
                    case_id=case.id,
                    user_id=new_lead.id,
                    assignment_role="Lead",
                    assigned_by_id=auth_ctx.user.id,
                    assigned_at=now,
                )
            )
            case.lead_investigator_id = new_lead.id
            case.lead_investigator = new_lead
            changed_fields["lead_investigator_id"] = {
                "old": str(old_lead_id),
                "new": str(new_lead.id),
            }
        except SQLAlchemyError as exc:
            db.rollback()
            raise CasePersistenceError("Unable to reassign lead investigator.") from exc

    for field_name, new_value in updates.items():
        if field_name == "lead_investigator_id":
            continue
        old_value = getattr(case, field_name)
        if old_value != new_value:
            setattr(case, field_name, new_value)
            changed_fields[field_name] = {
                "old": _serialize_json_value(old_value),
                "new": _serialize_json_value(new_value),
            }

    if changed_fields:
        case.updated_at = now
        record_audit_event(
            db,
            action="CASE_UPDATED",
            entity_type="case",
            actor_id=auth_ctx.user.id,
            case_id=case.id,
            entity_code=case.case_code,
            details={"changed_fields": changed_fields},
            ip_address=ip_address,
        )

    try:
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise CasePersistenceError("Unable to update investigation case.") from exc

    return _serialize_case(case)


def list_case_assignments(
    db: Session,
    *,
    case_id: uuid.UUID,
    include_revoked: bool,
    auth_ctx: AuthContext,
    ip_address: str | None,
    path: str,
    method: str,
) -> CaseAssignmentListResponse:
    """List assignments for an active case."""
    case = _load_active_case(db, case_id)
    _ensure_case_access(
        db,
        case=case,
        auth_ctx=auth_ctx,
        ip_address=ip_address,
        path=path,
        method=method,
    )
    assignments = _load_case_assignments(db, case.id, include_revoked=include_revoked)
    return CaseAssignmentListResponse(
        case_id=case.id,
        items=[_serialize_assignment(a) for a in assignments],
    )


def add_case_assignment(
    db: Session,
    *,
    case_id: uuid.UUID,
    payload: CaseAssignmentCreateRequest,
    auth_ctx: AuthContext,
    ip_address: str | None,
    path: str,
    method: str,
) -> CaseAssignmentOut:
    """Assign an eligible investigator/reviewer to a case in a single transaction."""
    case = _load_active_case(db, case_id, for_update=True)
    _ensure_case_access(
        db,
        case=case,
        auth_ctx=auth_ctx,
        ip_address=ip_address,
        path=path,
        method=method,
    )

    target_user = _validate_target_user(
        db,
        payload.user_id,
        assignment_role=payload.assignment_role,
    )
    now = datetime.now(timezone.utc)

    try:
        active_assignments = list(
            db.execute(
                select(CaseAssignment)
                .where(
                    CaseAssignment.case_id == case.id,
                    CaseAssignment.revoked_at.is_(None),
                )
                .with_for_update()
            )
            .scalars()
            .all()
        )

        if payload.assignment_role == "Lead":
            if case.lead_investigator_id == target_user.id:
                raise CaseConflictError(
                    "User is already the active Lead investigator for this case."
                )
            for item in active_assignments:
                if item.assignment_role == "Lead" or item.user_id == target_user.id:
                    item.revoked_at = now
            db.flush()
            case.lead_investigator_id = target_user.id
            case.lead_investigator = target_user
            case.updated_at = now
        else:
            if any(item.user_id == target_user.id for item in active_assignments):
                raise CaseConflictError(
                    "User already has an active assignment on this case."
                )

        new_assignment = CaseAssignment(
            id=uuid.uuid4(),
            case_id=case.id,
            user_id=target_user.id,
            assignment_role=payload.assignment_role,
            assigned_by_id=auth_ctx.user.id,
            assigned_at=now,
        )
        new_assignment.user = target_user
        new_assignment.assigned_by = auth_ctx.user
        db.add(new_assignment)

        record_audit_event(
            db,
            action="CASE_ASSIGNMENT_ADDED",
            entity_type="case_assignment",
            actor_id=auth_ctx.user.id,
            case_id=case.id,
            entity_code=case.case_code,
            details={
                "assignment_id": str(new_assignment.id),
                "user_id": str(target_user.id),
                "investigator_code": target_user.investigator_code,
                "assignment_role": payload.assignment_role,
            },
            ip_address=ip_address,
        )
        db.commit()
        return _serialize_assignment(new_assignment)
    except (CaseConflictError, CaseValidationError, CaseNotFoundError, CaseAccessDeniedError):
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        raise CaseConflictError(
            "User already has an active assignment on this case."
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise CasePersistenceError("Unable to assign investigator to case.") from exc


def revoke_case_assignment(
    db: Session,
    *,
    case_id: uuid.UUID,
    assignment_id: uuid.UUID,
    auth_ctx: AuthContext,
    ip_address: str | None,
    path: str,
    method: str,
) -> CaseAssignmentOut:
    """Soft-revoke a non-Lead case assignment without deleting historical rows."""
    case = _load_active_case(db, case_id, for_update=True)
    _ensure_case_access(
        db,
        case=case,
        auth_ctx=auth_ctx,
        ip_address=ip_address,
        path=path,
        method=method,
    )

    assignment = db.execute(
        select(CaseAssignment)
        .options(
            selectinload(CaseAssignment.user),
            selectinload(CaseAssignment.assigned_by),
        )
        .where(
            CaseAssignment.id == assignment_id,
            CaseAssignment.case_id == case.id,
            CaseAssignment.revoked_at.is_(None),
        )
        .with_for_update()
    ).scalar_one_or_none()

    if assignment is None:
        raise CaseNotFoundError("Active case assignment not found.")

    if (
        assignment.assignment_role == "Lead"
        or assignment.user_id == case.lead_investigator_id
    ):
        raise CaseConflictError(
            "Cannot revoke the active Lead assignment without assigning a replacement Lead."
        )

    now = datetime.now(timezone.utc)
    try:
        assignment.revoked_at = now
        record_audit_event(
            db,
            action="CASE_ASSIGNMENT_REVOKED",
            entity_type="case_assignment",
            actor_id=auth_ctx.user.id,
            case_id=case.id,
            entity_code=case.case_code,
            details={
                "assignment_id": str(assignment.id),
                "user_id": str(assignment.user_id),
                "investigator_code": assignment.user.investigator_code,
                "assignment_role": assignment.assignment_role,
                "revoked_at": now.isoformat(),
            },
            ip_address=ip_address,
        )
        db.commit()
        return _serialize_assignment(assignment)
    except SQLAlchemyError as exc:
        db.rollback()
        raise CasePersistenceError("Unable to revoke case assignment.") from exc


def soft_delete_case(
    db: Session,
    *,
    case_id: uuid.UUID,
    auth_ctx: AuthContext,
    ip_address: str | None,
    path: str,
    method: str,
) -> CaseDeleteResponse:
    """Soft-delete an active case by setting deleted_at and deleted_by_id atomically."""
    case = _load_active_case(db, case_id, for_update=True)
    _ensure_case_access(
        db,
        case=case,
        auth_ctx=auth_ctx,
        ip_address=ip_address,
        path=path,
        method=method,
    )

    now = datetime.now(timezone.utc)
    try:
        case.deleted_at = now
        case.deleted_by_id = auth_ctx.user.id
        case.updated_at = now

        record_audit_event(
            db,
            action="CASE_SOFT_DELETED",
            entity_type="case",
            actor_id=auth_ctx.user.id,
            case_id=case.id,
            entity_code=case.case_code,
            details={
                "case_code": case.case_code,
                "deleted_at": now.isoformat(),
                "deleted_by_id": str(auth_ctx.user.id),
            },
            ip_address=ip_address,
        )
        db.commit()
        return CaseDeleteResponse(
            id=case.id,
            case_code=case.case_code,
            deleted_at=now,
            deleted_by_id=auth_ctx.user.id,
        )
    except SQLAlchemyError as exc:
        db.rollback()
        raise CasePersistenceError("Unable to soft-delete investigation case.") from exc


def list_eligible_investigators(
    db: Session,
    *,
    search: str | None = None,
    eligible_for_lead: bool = False,
) -> list[InvestigatorLookupOut]:
    """Return minimal user records eligible for case assignment or lead selection."""
    allowed_statuses = (
        ("Active",) if eligible_for_lead else ("Active", "Restricted Reviewer")
    )
    conditions = [User.account_status.in_(allowed_statuses)]

    if search and search.strip():
        pattern = f"%{search.strip()}%"
        conditions.append(
            or_(
                User.investigator_code.ilike(pattern),
                User.full_name.ilike(pattern),
                User.department.ilike(pattern),
            )
        )

    stmt = (
        select(User)
        .where(*conditions)
        .order_by(User.full_name.asc())
        .limit(100)
    )
    users = db.execute(stmt).scalars().all()
    return [_serialize_user(user) for user in users]
