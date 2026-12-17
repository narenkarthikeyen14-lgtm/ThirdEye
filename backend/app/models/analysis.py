"""Batch 3 AI Analysis, Derivative, and Append-Only Review ORM models."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    desc,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import CHAR, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.case import Case
    from app.models.evidence import EvidenceItem
    from app.models.user import User


class AiAnalysisRecord(Base):
    """Forensic AI/simulated analysis record tied to a case and evidence item."""

    __tablename__ = "ai_analysis_records"
    __table_args__ = (
        CheckConstraint(
            "modality IN ('Image', 'Video')",
            name="ck_ai_analysis_records_modality",
        ),
        CheckConstraint(
            "ai_inference_mode IN ('SIMULATED_DEMO', 'AI_ENGINE_PRELIMINARY')",
            name="ck_ai_analysis_records_inference_mode",
        ),
        CheckConstraint(
            "processing_status IN ('Queued', 'Processing', 'Completed', 'Failed', 'Cancelled')",
            name="ck_ai_analysis_records_processing_status",
        ),
        CheckConstraint(
            "review_status IN ('Pending Review', 'Under Review', 'Reviewed')",
            name="ck_ai_analysis_records_review_status",
        ),
        CheckConstraint(
            "file_size_bytes > 0",
            name="ck_ai_analysis_records_positive_size",
        ),
        CheckConstraint(
            "duration_seconds IS NULL OR duration_seconds >= 0",
            name="ck_ai_analysis_records_nonneg_duration",
        ),
        CheckConstraint(
            "source_sha256 ~ '^[0-9a-f]{64}$'",
            name="ck_ai_analysis_records_sha256_hex",
        ),
        CheckConstraint(
            "(deleted_at IS NULL) = (deleted_by_id IS NULL)",
            name="ck_ai_analysis_records_soft_delete_pair",
        ),
        ForeignKeyConstraint(
            ["evidence_id", "case_id"],
            ["evidence_items.id", "evidence_items.case_id"],
            ondelete="RESTRICT",
            name="fk_ai_analysis_records_evidence_case",
        ),
        Index(
            "ix_ai_analysis_case_modality_active",
            "case_id",
            "modality",
            "processing_status",
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index(
            "ix_ai_analysis_evidence_active",
            "evidence_id",
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    analysis_code: Mapped[str] = mapped_column(String(24), unique=True, nullable=False)
    modality: Mapped[str] = mapped_column(String(16), nullable=False)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cases.id", ondelete="RESTRICT"),
        nullable=False,
    )
    evidence_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("evidence_items.id", ondelete="RESTRICT"),
        nullable=False,
    )
    source_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    source_sha256: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    dimensions_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    roi_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    enhancements_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    ai_inference_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    model_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    processing_status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="Queued",
        server_default=text("'Queued'"),
    )
    processing_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    preliminary_results_json: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB,
        nullable=True,
    )
    review_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="Pending Review",
        server_default=text("'Pending Review'"),
    )
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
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

    case: Mapped[Case] = relationship("Case")
    evidence_item: Mapped[EvidenceItem] = relationship(
        "EvidenceItem",
        foreign_keys=[evidence_id],
    )
    created_by: Mapped[User] = relationship("User", foreign_keys=[created_by_id])
    deleted_by: Mapped[User | None] = relationship("User", foreign_keys=[deleted_by_id])
    derivatives: Mapped[list[AnalysisDerivative]] = relationship(
        "AnalysisDerivative",
        back_populates="analysis",
        cascade="all, delete-orphan",
    )
    reviews: Mapped[list[AnalysisReview]] = relationship(
        "AnalysisReview",
        back_populates="analysis",
        order_by="AnalysisReview.reviewed_at.asc()",
    )


class AnalysisDerivative(Base):
    """Separate working-copy binary derivative or metadata-only timeline event."""

    __tablename__ = "analysis_derivatives"
    __table_args__ = (
        CheckConstraint(
            "derivative_type IN ('ENHANCED_IMAGE', 'EXTRACTED_FRAME', 'CROPPED_ROI', 'TRANSCODED_CLIP', 'TIMELINE_EVENT')",
            name="ck_analysis_derivatives_type",
        ),
        CheckConstraint(
            "source_origin IN ('SYSTEM_GENERATED', 'INVESTIGATOR_CAPTURED', 'MANUAL_EVENT')",
            name="ck_analysis_derivatives_source_origin",
        ),
        CheckConstraint(
            "review_status IN ('Pending Review', 'Under Review', 'Reviewed')",
            name="ck_analysis_derivatives_review_status",
        ),
        CheckConstraint(
            "timestamp_seconds IS NULL OR timestamp_seconds >= 0",
            name="ck_analysis_derivatives_nonneg_ts",
        ),
        CheckConstraint(
            "storage_backend IS NULL OR storage_backend IN ('LOCAL_VAULT', 'S3_MINIO')",
            name="ck_analysis_derivatives_storage_backend",
        ),
        CheckConstraint(
            "sha256_hash IS NULL OR sha256_hash ~ '^[0-9a-f]{64}$'",
            name="ck_analysis_derivatives_sha256_hex",
        ),
        CheckConstraint(
            "file_size_bytes IS NULL OR file_size_bytes > 0",
            name="ck_analysis_derivatives_positive_size",
        ),
        CheckConstraint(
            "(derivative_type = 'TIMELINE_EVENT') OR ("
            "storage_backend IS NOT NULL AND "
            "storage_object_key IS NOT NULL AND "
            "sha256_hash IS NOT NULL AND "
            "file_size_bytes IS NOT NULL AND "
            "file_size_bytes > 0 AND "
            "mime_type IS NOT NULL"
            ")",
            name="ck_analysis_derivatives_binary_metadata",
        ),
        Index(
            "ix_analysis_derivatives_analysis_type",
            "analysis_id",
            "derivative_type",
        ),
        Index(
            "uq_analysis_derivatives_object_key",
            "storage_object_key",
            unique=True,
            postgresql_where=text("storage_object_key IS NOT NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    analysis_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ai_analysis_records.id", ondelete="CASCADE"),
        nullable=False,
    )
    derivative_type: Mapped[str] = mapped_column(String(32), nullable=False)
    frame_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    timestamp_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    timestamp_formatted: Mapped[str | None] = mapped_column(String(16), nullable=True)
    event_category: Mapped[str | None] = mapped_column(String(48), nullable=True)
    storage_backend: Mapped[str | None] = mapped_column(String(24), nullable=True)
    storage_object_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    sha256_hash: Mapped[str | None] = mapped_column(CHAR(64), nullable=True)
    file_size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    mime_type: Mapped[str | None] = mapped_column(String(128), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_origin: Mapped[str] = mapped_column(String(32), nullable=False)
    review_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="Pending Review",
        server_default=text("'Pending Review'"),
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

    analysis: Mapped[AiAnalysisRecord] = relationship(
        "AiAnalysisRecord",
        back_populates="derivatives",
    )


class AnalysisReview(Base):
    """Append-only human forensic review record for an AI analysis."""

    __tablename__ = "analysis_reviews"
    __table_args__ = (
        CheckConstraint(
            "review_status IN ('Accepted', 'Rejected', 'Requires Further Analysis', 'Reviewed')",
            name="ck_analysis_reviews_status",
        ),
        Index(
            "ix_analysis_reviews_analysis_reviewed",
            "analysis_id",
            desc("reviewed_at"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    analysis_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ai_analysis_records.id", ondelete="RESTRICT"),
        nullable=False,
    )
    reviewer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    review_status: Mapped[str] = mapped_column(String(32), nullable=False)
    observations: Mapped[str | None] = mapped_column(Text, nullable=True)
    comments: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    analysis: Mapped[AiAnalysisRecord] = relationship(
        "AiAnalysisRecord",
        back_populates="reviews",
    )
    reviewer: Mapped[User] = relationship("User")
