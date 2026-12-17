"""Batch 1, 2, 3 & 4 SQLAlchemy ORM models registry for ThirdEye and Alembic discovery."""

from app.models.analysis import AiAnalysisRecord, AnalysisDerivative, AnalysisReview
from app.models.audit import AuditLog
from app.models.biometrics import (
    DnaLabReport,
    DnaManualComparison,
    DnaProfile,
    DnaRecord,
    FingerprintComparison,
    FingerprintRecord,
)
from app.models.case import Case, CaseAssignment
from app.models.evidence import EvidenceCustodyEvent, EvidenceItem
from app.models.intelligence import (
    CaseInsightsSnapshot,
    CorrelationReview,
    EvidenceCorrelation,
    InvestigationReport,
    InvestigationReportVersion,
    InvestigationTask,
    ReportReview,
    TaskComment,
    TaskHistoryEvent,
    TimelineEvent,
)
from app.models.live_capture import LiveCaptureSession
from app.models.rbac import Permission, Role, RolePermission
from app.models.user import User, UserRole, UserSession

__all__ = [
    "AiAnalysisRecord",
    "AnalysisDerivative",
    "AnalysisReview",
    "AuditLog",
    "Case",
    "CaseAssignment",
    "CaseInsightsSnapshot",
    "CorrelationReview",
    "DnaLabReport",
    "DnaManualComparison",
    "DnaProfile",
    "DnaRecord",
    "EvidenceCorrelation",
    "EvidenceCustodyEvent",
    "EvidenceItem",
    "FingerprintComparison",
    "FingerprintRecord",
    "InvestigationReport",
    "InvestigationReportVersion",
    "InvestigationTask",
    "LiveCaptureSession",
    "Permission",
    "ReportReview",
    "Role",
    "RolePermission",
    "TaskComment",
    "TaskHistoryEvent",
    "TimelineEvent",
    "User",
    "UserRole",
    "UserSession",
]
