"""Transactional RBAC and initial administrator bootstrap service."""

import re
import uuid
from dataclasses import dataclass

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.rbac_catalog import (
    INITIAL_ADMIN_PERMISSION_CODES,
    INITIAL_ADMIN_ROLE_DESCRIPTION,
    INITIAL_ADMIN_ROLE_NAME,
    INITIAL_PERMISSIONS,
)
from app.core.security import hash_password
from app.models.rbac import Permission, Role, RolePermission
from app.models.user import User, UserRole
from app.services.audit_service import record_audit_event

MIN_ADMIN_PASSWORD_LENGTH = 12
MAX_ADMIN_PASSWORD_LENGTH = 256
_EMAIL_ADAPTER = TypeAdapter(EmailStr)
_ADMIN_CODE_PREFIX = "TE-ADM-"
_ADMIN_CODE_PATTERN = re.compile(r"^TE-ADM-(\d+)$")


class BootstrapError(Exception):
    """Base error for initial administrator bootstrap failures."""


class BootstrapValidationError(BootstrapError):
    """Raised when administrator input or password strength validation fails."""


class DuplicateEmailError(BootstrapError):
    """Raised when an account with the supplied official email already exists."""


@dataclass(frozen=True)
class RbacSyncResult:
    """Summary of idempotent initial RBAC role and permission synchronization."""

    role_id: uuid.UUID
    role_name: str
    role_created: bool
    permissions_created: int
    mappings_created: int
    total_permissions: int


@dataclass(frozen=True)
class BootstrapAdminResult:
    """Sanitized result returned after creating the initial administrator."""

    user_id: uuid.UUID
    investigator_code: str
    full_name: str
    official_email: str
    department: str
    role_name: str
    permissions_assigned: int
    rbac_sync: RbacSyncResult


def validate_password_strength(password: str, email: str | None = None) -> None:
    """Enforce strong password rules without exposing the password in errors."""
    if not password or not password.strip():
        raise BootstrapValidationError("Password cannot be empty or whitespace only.")
    if len(password) < MIN_ADMIN_PASSWORD_LENGTH:
        raise BootstrapValidationError(
            f"Password must be at least {MIN_ADMIN_PASSWORD_LENGTH} characters long."
        )
    if len(password) > MAX_ADMIN_PASSWORD_LENGTH:
        raise BootstrapValidationError(
            f"Password must not exceed {MAX_ADMIN_PASSWORD_LENGTH} characters."
        )
    if not any(ch.isupper() for ch in password):
        raise BootstrapValidationError(
            "Password must include at least one uppercase letter."
        )
    if not any(ch.islower() for ch in password):
        raise BootstrapValidationError(
            "Password must include at least one lowercase letter."
        )
    if not any(ch.isdigit() for ch in password):
        raise BootstrapValidationError("Password must include at least one digit.")
    if not any(not ch.isalnum() and not ch.isspace() for ch in password):
        raise BootstrapValidationError(
            "Password must include at least one special character."
        )
    if email:
        local_part = email.split("@", 1)[0].strip().lower()
        if len(local_part) >= 4 and local_part in password.lower():
            raise BootstrapValidationError(
                "Password must not contain your email local-part."
            )


def normalize_and_validate_profile(
    *,
    full_name: str,
    official_email: str,
    department: str,
) -> tuple[str, str, str]:
    """Normalize profile strings and validate official email format and column bounds."""
    clean_name = " ".join((full_name or "").split())
    if not clean_name:
        raise BootstrapValidationError("Full name is required.")
    if len(clean_name) > 150:
        raise BootstrapValidationError("Full name must not exceed 150 characters.")

    raw_email = (official_email or "").strip().lower()
    if len(raw_email) > 255:
        raise BootstrapValidationError("Official email must not exceed 255 characters.")
    try:
        validated_email = str(_EMAIL_ADAPTER.validate_python(raw_email)).lower()
    except ValidationError as exc:
        raise BootstrapValidationError("Official email address is not valid.") from exc

    clean_department = " ".join((department or "").split())
    if not clean_department:
        raise BootstrapValidationError("Department is required.")
    if len(clean_department) > 120:
        raise BootstrapValidationError("Department must not exceed 120 characters.")

    return clean_name, validated_email, clean_department


def _next_admin_code(db: Session) -> str:
    """Compute the next unused TE-ADM-NNN investigator code."""
    existing_codes = db.execute(
        select(User.investigator_code).where(
            User.investigator_code.like(f"{_ADMIN_CODE_PREFIX}%")
        )
    ).scalars().all()

    max_seq = 0
    for code in existing_codes:
        match = _ADMIN_CODE_PATTERN.match(str(code))
        if match:
            max_seq = max(max_seq, int(match.group(1)))
    return f"{_ADMIN_CODE_PREFIX}{max_seq + 1:03d}"


def sync_initial_rbac(db: Session) -> RbacSyncResult:
    """Idempotently ensure the Administrator role, permissions, and mappings exist."""
    role = db.execute(
        select(Role).where(Role.name == INITIAL_ADMIN_ROLE_NAME)
    ).scalar_one_or_none()
    role_created = False
    if role is None:
        role = Role(
            id=uuid.uuid4(),
            name=INITIAL_ADMIN_ROLE_NAME,
            description=INITIAL_ADMIN_ROLE_DESCRIPTION,
        )
        db.add(role)
        db.flush()
        role_created = True

    existing_permissions = {
        perm.code: perm
        for perm in db.execute(
            select(Permission).where(
                Permission.code.in_(INITIAL_ADMIN_PERMISSION_CODES)
            )
        ).scalars().all()
    }

    permissions_created = 0
    for spec in INITIAL_PERMISSIONS:
        if spec.code not in existing_permissions:
            perm = Permission(
                id=uuid.uuid4(),
                code=spec.code,
                description=spec.description,
            )
            db.add(perm)
            existing_permissions[spec.code] = perm
            permissions_created += 1

    if permissions_created:
        db.flush()

    existing_perm_ids = set(
        db.execute(
            select(RolePermission.permission_id).where(
                RolePermission.role_id == role.id
            )
        ).scalars().all()
    )

    mappings_created = 0
    for code in INITIAL_ADMIN_PERMISSION_CODES:
        perm_id = existing_permissions[code].id
        if perm_id not in existing_perm_ids:
            db.add(RolePermission(role_id=role.id, permission_id=perm_id))
            existing_perm_ids.add(perm_id)
            mappings_created += 1

    return RbacSyncResult(
        role_id=role.id,
        role_name=role.name,
        role_created=role_created,
        permissions_created=permissions_created,
        mappings_created=mappings_created,
        total_permissions=len(INITIAL_ADMIN_PERMISSION_CODES),
    )


def sync_rbac_only_transactional(db: Session) -> RbacSyncResult:
    """Synchronize the initial RBAC catalogue transactionally with audit logging."""
    try:
        result = sync_initial_rbac(db)
        record_audit_event(
            db,
            action="RBAC_CATALOG_SYNCED",
            entity_type="role",
            actor_id=None,
            entity_code=INITIAL_ADMIN_ROLE_NAME,
            details={
                "role_created": result.role_created,
                "permissions_created": result.permissions_created,
                "mappings_created": result.mappings_created,
                "total_permissions": result.total_permissions,
            },
        )
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise


def bootstrap_administrator(
    db: Session,
    *,
    full_name: str,
    official_email: str,
    department: str,
    password: str,
) -> BootstrapAdminResult:
    """Create the initial Administrator user and RBAC catalogue in one transaction."""
    try:
        clean_name, clean_email, clean_dept = normalize_and_validate_profile(
            full_name=full_name,
            official_email=official_email,
            department=department,
        )
        validate_password_strength(password, email=clean_email)

        existing_user = db.execute(
            select(User).where(func.lower(User.official_email) == clean_email)
        ).scalar_one_or_none()
        if existing_user is not None:
            raise DuplicateEmailError(
                "An account with this official email already exists; existing account was not modified."
            )

        rbac_result = sync_initial_rbac(db)
        investigator_code = _next_admin_code(db)
        password_hash = hash_password(password)

        admin_user = User(
            id=uuid.uuid4(),
            investigator_code=investigator_code,
            full_name=clean_name,
            official_email=clean_email,
            password_hash=password_hash,
            department=clean_dept,
            account_status="Active",
        )
        db.add(admin_user)
        db.flush()

        db.add(
            UserRole(
                user_id=admin_user.id,
                role_id=rbac_result.role_id,
                assigned_by_id=None,
            )
        )
        record_audit_event(
            db,
            action="ADMIN_BOOTSTRAPPED",
            entity_type="user",
            actor_id=admin_user.id,
            entity_code=admin_user.investigator_code,
            details={
                "role": rbac_result.role_name,
                "permissions_assigned": rbac_result.total_permissions,
                "user_id": str(admin_user.id),
            },
        )
        db.commit()

        return BootstrapAdminResult(
            user_id=admin_user.id,
            investigator_code=admin_user.investigator_code,
            full_name=admin_user.full_name,
            official_email=admin_user.official_email,
            department=admin_user.department,
            role_name=rbac_result.role_name,
            permissions_assigned=rbac_result.total_permissions,
            rbac_sync=rbac_result,
        )
    except Exception:
        db.rollback()
        raise
