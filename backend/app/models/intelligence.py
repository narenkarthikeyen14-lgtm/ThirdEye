"""Batch 4 Investigation Intelligence ORM models (Correlations, Tasks, Timeline, Insights, Reports)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    desc,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import CHAR, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.case import Case
    from app.models.user import User


class EvidenceCorrelation(Base):
    """Case-scoped evidence or analysis correlation link (AI-suggested or investigator-created)."""

    __tablename__ = "evidence_correlations"
    __table_args__ = (
        UniqueConstraint("id", "case_id", name="uq_evidence_correlations_id_case_id"),
        CheckConstraint(
            "source_origin IN ('SYSTEM_SUGGESTED', 'INVESTIGATOR_CREATED')",
            name="ck_evidence_correlations_source_origin",
        ),
        CheckConstraint(
            "confidence_score IS NULL OR (confidence_score >= 0.0 AND confidence_score <= 1.0)",
            name="ck_evidence_correlations_confidence_range",
        ),
        CheckConstraint(
            "(deleted_at IS NULL) = (deleted_by_id IS NULL)",
            name="ck_evidence_correlations_soft_delete_pair",
        ),
        Index(
            "ix_evidence_correlations_case_active",
            "case_id",
            "created_at",
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index(
            "ix_evidence_correlations_entities",
            "case_id",
            "source_entity_type",
            "source_entity_id",
            "target_entity_type",
            "target_entity_id",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    correlation_code: Mapped[str] = mapped_column(String(24), unique=True, nullable=False)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cases.id", ondelete="RESTRICT"),
        nullable=False,
    )
    source_entity_type: Mapped[str] = mapped_column(String(48), nullable=False)
    source_entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    target_entity_type: Mapped[str] = mapped_column(String(48), nullable=False)
    target_entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    correlation_type: Mapped[str] = mapped_column(String(64), nullable=False)
    source_origin: Mapped[str] = mapped_column(String(32), nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    confidence_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    case: Mapped[Case] = relationship("Case")
    created_by: Mapped[User] = relationship("User", foreign_keys=[created_by_id])
    deleted_by: Mapped[User | None] = relationship("User", foreign_keys=[deleted_by_id])
    reviews: Mapped[list[CorrelationReview]] = relationship(
        "CorrelationReview",
        back_populates="correlation",
        foreign_keys="CorrelationReview.correlation_id",
        order_by="CorrelationReview.reviewed_at.asc()",
    )


class CorrelationReview(Base):
    """Append-only human review decision for an evidence correlation."""

    __tablename__ = "correlation_reviews"
    __table_args__ = (
        CheckConstraint(
            "review_decision IN ('ACCEPTED', 'REJECTED', 'NEEDS_MORE_INFORMATION')",
            name="ck_correlation_reviews_decision",
        ),
        ForeignKeyConstraint(
            ["correlation_id", "case_id"],
            ["evidence_correlations.id", "evidence_correlations.case_id"],
            ondelete="RESTRICT",
            name="fk_correlation_reviews_corr_case",
        ),
        Index(
            "ix_correlation_reviews_corr_reviewed",
            "correlation_id",
            desc("reviewed_at"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    correlation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("evidence_correlations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cases.id", ondelete="RESTRICT"),
        nullable=False,
    )
    reviewer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    review_decision: Mapped[str] = mapped_column(String(32), nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    reviewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    correlation: Mapped[EvidenceCorrelation] = relationship(
        "EvidenceCorrelation",
        back_populates="reviews",
        foreign_keys=[correlation_id],
    )
    reviewer: Mapped[User] = relationship("User")


class InvestigationTask(Base):
    """Case-scoped investigation task with priority, status, assignee, and soft-delete."""

    __tablename__ = "investigation_tasks"
    __table_args__ = (
        UniqueConstraint("id", "case_id", name="uq_investigation_tasks_id_case_id"),
        CheckConstraint(
            "priority IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')",
            name="ck_investigation_tasks_priority",
        ),
        CheckConstraint(
            "status IN ('TODO', 'IN_PROGRESS', 'BLOCKED', 'COMPLETED', 'CANCELLED')",
            name="ck_investigation_tasks_status",
        ),
        CheckConstraint(
            "(deleted_at IS NULL) = (deleted_by_id IS NULL)",
            name="ck_investigation_tasks_soft_delete_pair",
        ),
        Index(
            "ix_investigation_tasks_case_status_active",
            "case_id",
            "status",
            "priority",
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    task_code: Mapped[str] = mapped_column(String(24), unique=True, nullable=False)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cases.id", ondelete="RESTRICT"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    assignee_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    priority: Mapped[str] = mapped_column(
        String(16), nullable=False, default="MEDIUM", server_default=text("'MEDIUM'")
    )
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="TODO", server_default=text("'TODO'")
    )
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    case: Mapped[Case] = relationship("Case")
    assignee: Mapped[User | None] = relationship("User", foreign_keys=[assignee_id])
    created_by: Mapped[User] = relationship("User", foreign_keys=[created_by_id])
    deleted_by: Mapped[User | None] = relationship("User", foreign_keys=[deleted_by_id])
    comments: Mapped[list[TaskComment]] = relationship(
        "TaskComment",
        back_populates="task",
        foreign_keys="TaskComment.task_id",
        order_by="TaskComment.created_at.asc()",
    )
    history_events: Mapped[list[TaskHistoryEvent]] = relationship(
        "TaskHistoryEvent",
        back_populates="task",
        foreign_keys="TaskHistoryEvent.task_id",
        order_by="TaskHistoryEvent.occurred_at.asc()",
    )


class TaskComment(Base):
    """Case-scoped discussion comment on an investigation task."""

    __tablename__ = "task_comments"
    __table_args__ = (
        ForeignKeyConstraint(
            ["task_id", "case_id"],
            ["investigation_tasks.id", "investigation_tasks.case_id"],
            ondelete="RESTRICT",
            name="fk_task_comments_task_case",
        ),
        Index("ix_task_comments_task_created", "task_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("investigation_tasks.id", ondelete="RESTRICT"),
        nullable=False,
    )
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cases.id", ondelete="RESTRICT"),
        nullable=False,
    )
    author_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    task: Mapped[InvestigationTask] = relationship(
        "InvestigationTask",
        back_populates="comments",
        foreign_keys=[task_id],
    )
    author: Mapped[User] = relationship("User")


class TaskHistoryEvent(Base):
    """Append-only audit history of investigation task mutations."""

    __tablename__ = "task_history_events"
    __table_args__ = (
        ForeignKeyConstraint(
            ["task_id", "case_id"],
            ["investigation_tasks.id", "investigation_tasks.case_id"],
            ondelete="RESTRICT",
            name="fk_task_history_events_task_case",
        ),
        Index("ix_task_history_events_task_occurred", "task_id", desc("occurred_at")),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("investigation_tasks.id", ondelete="RESTRICT"),
        nullable=False,
    )
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cases.id", ondelete="RESTRICT"),
        nullable=False,
    )
    actor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    event_type: Mapped[str] = mapped_column(String(48), nullable=False)
    previous_value_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    new_value_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    task: Mapped[InvestigationTask] = relationship(
        "InvestigationTask",
        back_populates="history_events",
        foreign_keys=[task_id],
    )
    actor: Mapped[User] = relationship("User")


class TimelineEvent(Base):
    """Curated case-scoped timeline event without mutating audit or custody records."""

    __tablename__ = "timeline_events"
    __table_args__ = (
        Index("ix_timeline_events_case_ts", "case_id", desc("event_timestamp")),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cases.id", ondelete="RESTRICT"),
        nullable=False,
    )
    source_entity_type: Mapped[str] = mapped_column(String(48), nullable=False)
    source_entity_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    event_type: Mapped[str] = mapped_column(String(48), nullable=False)
    event_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    display_summary: Mapped[str] = mapped_column(String(500), nullable=False)
    provenance_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    case: Mapped[Case] = relationship("Case")
    created_by: Mapped[User | None] = relationship("User")


class CaseInsightsSnapshot(Base):
    """Append-only structured case insight snapshot with explicit uncertainty and provenance."""

    __tablename__ = "case_insights_snapshots"
    __table_args__ = (
        CheckConstraint(
            "insight_category IN ('CASE_COMPLETENESS', 'EVIDENCE_PATTERN', 'INVESTIGATION_GAP', 'SYSTEM_SUGGESTION', 'INVESTIGATOR_NOTE')",
            name="ck_case_insights_category",
        ),
        CheckConstraint(
            "source_origin IN ('SYSTEM_GENERATED', 'INVESTIGATOR_AUTHORED')",
            name="ck_case_insights_source_origin",
        ),
        Index(
            "ix_case_insights_case_created",
            "case_id",
            "insight_category",
            desc("created_at"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cases.id", ondelete="RESTRICT"),
        nullable=False,
    )
    insight_category: Mapped[str] = mapped_column(String(32), nullable=False)
    source_origin: Mapped[str] = mapped_column(String(32), nullable=False)
    insight_data_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    provenance_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    uncertainty_statement: Mapped[str] = mapped_column(Text, nullable=False)
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    case: Mapped[Case] = relationship("Case")
    created_by: Mapped[User] = relationship("User")


class InvestigationReport(Base):
    """Case-scoped investigation report header with lifecycle status and soft-delete."""

    __tablename__ = "investigation_reports"
    __table_args__ = (
        UniqueConstraint("id", "case_id", name="uq_investigation_reports_id_case_id"),
        CheckConstraint(
            "status IN ('DRAFT', 'SUBMITTED', 'APPROVED', 'CHANGES_REQUESTED')",
            name="ck_investigation_reports_status",
        ),
        CheckConstraint(
            "(deleted_at IS NULL) = (deleted_by_id IS NULL)",
            name="ck_investigation_reports_soft_delete_pair",
        ),
        Index(
            "ix_investigation_reports_case_active",
            "case_id",
            "status",
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    report_code: Mapped[str] = mapped_column(String(24), unique=True, nullable=False)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cases.id", ondelete="RESTRICT"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="DRAFT", server_default=text("'DRAFT'")
    )
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    case: Mapped[Case] = relationship("Case")
    created_by: Mapped[User] = relationship("User", foreign_keys=[created_by_id])
    deleted_by: Mapped[User | None] = relationship("User", foreign_keys=[deleted_by_id])
    versions: Mapped[list[InvestigationReportVersion]] = relationship(
        "InvestigationReportVersion",
        back_populates="report",
        foreign_keys="InvestigationReportVersion.report_id",
        order_by="InvestigationReportVersion.version_number.asc()",
    )


class InvestigationReportVersion(Base):
    """Append-only immutable version snapshot of an investigation report."""

    __tablename__ = "investigation_report_versions"
    __table_args__ = (
        UniqueConstraint("id", "case_id", name="uq_investigation_report_versions_id_case_id"),
        UniqueConstraint("report_id", "version_number", name="uq_report_versions_report_num"),
        CheckConstraint("version_number > 0", name="ck_report_versions_positive_num"),
        CheckConstraint(
            "artifact_sha256 IS NULL OR artifact_sha256 ~ '^[0-9a-f]{64}$'",
            name="ck_report_versions_sha256_hex",
        ),
        CheckConstraint(
            "(artifact_storage_key IS NULL) = (artifact_sha256 IS NULL)",
            name="ck_report_versions_artifact_pair",
        ),
        ForeignKeyConstraint(
            ["report_id", "case_id"],
            ["investigation_reports.id", "investigation_reports.case_id"],
            ondelete="RESTRICT",
            name="fk_report_versions_report_case",
        ),
        Index(
            "ix_report_versions_report_ver",
            "report_id",
            desc("version_number"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    report_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("investigation_reports.id", ondelete="RESTRICT"),
        nullable=False,
    )
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cases.id", ondelete="RESTRICT"),
        nullable=False,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    content_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    artifact_storage_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    artifact_sha256: Mapped[str | None] = mapped_column(CHAR(64), nullable=True)
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    report: Mapped[InvestigationReport] = relationship(
        "InvestigationReport",
        back_populates="versions",
        foreign_keys=[report_id],
    )
    created_by: Mapped[User] = relationship("User")
    reviews: Mapped[list[ReportReview]] = relationship(
        "ReportReview",
        back_populates="version",
        foreign_keys="ReportReview.version_id",
        order_by="ReportReview.reviewed_at.asc()",
    )


class ReportReview(Base):
    """Append-only review decision on a specific investigation report version."""

    __tablename__ = "report_reviews"
    __table_args__ = (
        CheckConstraint(
            "review_decision IN ('APPROVED', 'CHANGES_REQUESTED')",
            name="ck_report_reviews_decision",
        ),
        ForeignKeyConstraint(
            ["report_id", "case_id"],
            ["investigation_reports.id", "investigation_reports.case_id"],
            ondelete="RESTRICT",
            name="fk_report_reviews_report_case",
        ),
        ForeignKeyConstraint(
            ["version_id", "case_id"],
            ["investigation_report_versions.id", "investigation_report_versions.case_id"],
            ondelete="RESTRICT",
            name="fk_report_reviews_version_case",
        ),
        Index("ix_report_reviews_report_reviewed", "report_id", desc("reviewed_at")),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    report_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("investigation_reports.id", ondelete="RESTRICT"),
        nullable=False,
    )
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cases.id", ondelete="RESTRICT"),
        nullable=False,
    )
    version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("investigation_report_versions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    reviewer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    review_decision: Mapped[str] = mapped_column(String(24), nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    reviewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    version: Mapped[InvestigationReportVersion] = relationship(
        "InvestigationReportVersion",
        back_populates="reviews",
        foreign_keys=[version_id],
    )
    reviewer: Mapped[User] = relationship("User")
