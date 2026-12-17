"""LiveCaptureSession ORM model (Batch 2)."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    desc,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.case import Case
    from app.models.evidence import EvidenceItem
    from app.models.user import User


class LiveCaptureSession(Base):
    """Authorized live crime-spot camera/video evidence capture session."""

    __tablename__ = "live_capture_sessions"
    __table_args__ = (
        CheckConstraint(
            "capture_purpose IN ('CRIME_SCENE_STILLS', 'PERIMETER_SURVEILLANCE', "
            "'FIRST_RESPONDER_WALKTHROUGH', 'EVIDENCE_DOCUMENTATION')",
            name="ck_live_capture_sessions_purpose",
        ),
        CheckConstraint(
            "stream_mode IN ('Camera Frame', 'Video Segment')",
            name="ck_live_capture_sessions_stream_mode",
        ),
        CheckConstraint(
            "status IN ('Authorized', 'Active', 'Ended', 'Aborted')",
            name="ck_live_capture_sessions_status",
        ),
        CheckConstraint(
            "ended_at IS NULL OR ended_at >= started_at",
            name="ck_live_capture_sessions_ended_after_started",
        ),
        CheckConstraint(
            "frames_captured_count >= 0 AND segments_saved_count >= 0",
            name="ck_live_capture_sessions_non_negative_counts",
        ),
        CheckConstraint(
            "status <> 'Active' OR consent_or_authority_verified = true",
            name="ck_live_capture_sessions_authorization_verified",
        ),
        Index(
            "ix_live_capture_sessions_case_started",
            "case_id",
            desc("started_at"),
        ),
        Index("ix_live_capture_sessions_operator", "operator_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    session_code: Mapped[str] = mapped_column(String(28), unique=True, nullable=False)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cases.id", ondelete="RESTRICT"),
        nullable=False,
    )
    operator_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    authorized_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    authorization_ref: Mapped[str] = mapped_column(String(120), nullable=False)
    capture_purpose: Mapped[str] = mapped_column(String(64), nullable=False)
    purpose_notes: Mapped[str] = mapped_column(Text, nullable=False)
    device_label: Mapped[str] = mapped_column(String(120), nullable=False)
    device_identifier: Mapped[str | None] = mapped_column(String(120), nullable=True)
    capture_location: Mapped[str] = mapped_column(String(255), nullable=False)
    stream_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    consent_or_authority_verified: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    frames_captured_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )
    segments_saved_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    ended_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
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

    case: Mapped["Case"] = relationship(
        "Case",
        foreign_keys=[case_id],
        back_populates="live_capture_sessions",
    )
    operator: Mapped["User"] = relationship(
        "User",
        foreign_keys=[operator_id],
    )
    authorized_by: Mapped["User"] = relationship(
        "User",
        foreign_keys=[authorized_by_id],
    )
    evidence_items: Mapped[list["EvidenceItem"]] = relationship(
        "EvidenceItem",
        foreign_keys="EvidenceItem.live_session_id",
        back_populates="live_session",
    )
