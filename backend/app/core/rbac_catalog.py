"""Initial RBAC permission catalogue and Administrator role definition for ThirdEye."""

from dataclasses import dataclass


@dataclass(frozen=True)
class PermissionSpec:
    """Immutable specification for an initial RBAC permission code."""

    code: str
    description: str


INITIAL_ADMIN_ROLE_NAME = "Administrator"
INITIAL_ADMIN_ROLE_DESCRIPTION = (
    "Platform system administrator with full RBAC, user, audit, and "
    "investigative oversight permissions."
)

INITIAL_PERMISSIONS: tuple[PermissionSpec, ...] = (
    # Dashboard
    PermissionSpec("dashboard:view", "View investigation dashboard overview and metrics"),
    # Cases
    PermissionSpec("cases:view", "View investigation cases and case details"),
    PermissionSpec("cases:create", "Register new investigation cases"),
    PermissionSpec("cases:update", "Update case metadata, priority, and status"),
    PermissionSpec("cases:assign", "Assign or revoke case investigators and reviewers"),
    # Evidence
    PermissionSpec("evidence:view", "View evidence repository items and chain of custody"),
    PermissionSpec("evidence:upload", "Upload and register original forensic evidence"),
    PermissionSpec("evidence:update", "Update audited evidence descriptive metadata and status"),
    # Image & Video Analysis
    PermissionSpec("analysis:image", "Run crime scene image analysis and save human reviews"),
    PermissionSpec("analysis:video", "Run CCTV video intelligence, frame capture, and event reviews"),
    # Fingerprint & DNA
    PermissionSpec("biometrics:fingerprint", "Access, examine, and compare fingerprint records"),
    PermissionSpec("biometrics:dna", "Access DNA records, lab reports, and profile comparisons"),
    # Correlation
    PermissionSpec("correlation:view", "View evidence correlation graphs and metadata links"),
    PermissionSpec("correlation:review", "Review, accept, or reject suggested evidence correlations"),
    # Tasks & Timeline
    PermissionSpec("tasks:view", "View investigation tasks and case timelines"),
    PermissionSpec("tasks:manage", "Create, assign, update tasks and add timeline entries"),
    # Insights & Reports
    PermissionSpec("insights:view", "View AI-assisted case insights and completeness checks"),
    PermissionSpec("insights:create", "Create investigator insights and generate system insight snapshots"),
    PermissionSpec("reports:view", "View investigation reports and immutable versions"),
    PermissionSpec("reports:generate", "Draft, edit, and export investigation reports"),
    PermissionSpec("reports:review", "Submit, approve, request changes, or archive reports"),
    # Administration & Audit
    PermissionSpec("users:view", "View authorized user accounts and investigator directory"),
    PermissionSpec("users:manage", "Create users and manage account status"),
    PermissionSpec("rbac:manage", "Manage roles, permissions, and user role assignments"),
    PermissionSpec("audit:view", "View immutable security and forensic audit logs"),
)

INITIAL_ADMIN_PERMISSION_CODES: tuple[str, ...] = tuple(
    spec.code for spec in INITIAL_PERMISSIONS
)
