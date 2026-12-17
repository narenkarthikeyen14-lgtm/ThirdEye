"""Case and CaseAssignment ORM models (Batch 2)."""

import uuid
from datetime import date, datetime, time
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    Time,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.audit import AuditLog
    from app.models.evidence import EvidenceItem
    from app.models.live_capture import LiveCaptureSession
    from app.models.user import User


class Case(Base):
    """Forensic investigation case master record with soft-delete protection."""

    __tablename__ = "cases"
    __table_args__ = (
        CheckConstraint(
            "category IN ('Murder', 'Theft', 'Cybercrime', 'Missing Person', 'Assault', 'Fraud', 'Other')",
            name="ck_cases_category",
        ),
        CheckConstraint(
            "priority IN ('Low', 'Medium', 'High', 'Critical')",
            name="ck_cases_priority",
        ),
        CheckConstraint(
            "status IN ('Open', 'Under Investigation', 'Pending Review', 'Closed')",
            name="ck_cases_status",
        ),
        CheckConstraint(
            "(deleted_at IS NULL) = (deleted_by_id IS NULL)",
            name="ck_cases_soft_delete_pair",
        ),
        Index(
            "ix_cases_status_priority_active",
            "status",
            "priority",
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index(
            "ix_cases_lead_investigator_active",
            "lead_investigator_id",
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    case_code: Mapped[str] = mapped_column(String(24), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(48), nullable=False)
    incident_date: Mapped[date] = mapped_column(Date, nullable=False)
    incident_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    incident_location: Mapped[str] = mapped_column(String(255), nullable=False)
    district: Mapped[str] = mapped_column(String(120), nullable=False)
    state: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
        default="Karnataka",
        server_default=text("'Karnataka'"),
    )
    description: Mapped[str] = mapped_column(Text, nullable=False)
    lead_investigator_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    priority: Mapped[str] = mapped_column(String(24), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    deleted_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    lead_investigator: Mapped["User"] = relationship(
        "User",
        foreign_keys=[lead_investigator_id],
    )
    deleted_by: Mapped["User | None"] = relationship(
        "User",
        foreign_keys=[deleted_by_id],
    )
    assignments: Mapped[list["CaseAssignment"]] = relationship(
        "CaseAssignment",
        foreign_keys="CaseAssignment.case_id",
        back_populates="case",
    )
    live_capture_sessions: Mapped[list["LiveCaptureSession"]] = relationship(
        "LiveCaptureSession",
        foreign_keys="LiveCaptureSession.case_id",
        back_populates="case",
    )
    evidence_items: Mapped[list["EvidenceItem"]] = relationship(
        "EvidenceItem",
        foreign_keys="EvidenceItem.case_id",
        back_populates="case",
    )
    audit_logs: Mapped[list["AuditLog"]] = relationship(
        "AuditLog",
        foreign_keys="AuditLog.case_id",
        back_populates="case",
    )


class CaseAssignment(Base):
    """Investigator/reviewer staffing assignment scoped to an investigation case."""

    __tablename__ = "case_assignments"
    __table_args__ = (
        CheckConstraint(
            "assignment_role IN ('Lead', 'Co-Investigator', 'Forensic Analyst', 'Reviewer')",
            name="ck_case_assignments_role",
        ),
        Index(
            "uq_case_assignments_active_member",
            "case_id",
            "user_id",
            unique=True,
            postgresql_where=text("revoked_at IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cases.id", ondelete="RESTRICT"),
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    assignment_role: Mapped[str] = mapped_column(String(48), nullable=False)
    assigned_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    case: Mapped["Case"] = relationship(
        "Case",
        foreign_keys=[case_id],
        back_populates="assignments",
    )
    user: Mapped["User"] = relationship(
        "User",
        foreign_keys=[user_id],
    )
    assigned_by: Mapped["User"] = relationship(
        "User",
        foreign_keys=[assigned_by_id],
    )
