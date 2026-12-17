"""EvidenceItem and append-only EvidenceCustodyEvent ORM models (Batch 2)."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    desc,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import CHAR, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.case import Case
    from app.models.live_capture import LiveCaptureSession
    from app.models.user import User

# Architecture v2.1 explicit column classification for future DB trigger enforcement:
# - Permanently immutable provenance & cryptographic fields:
IMMUTABLE_EVIDENCE_COLUMNS = frozenset(
    {
        "id",
        "evidence_code",
        "case_id",
        "capture_source",
        "live_session_id",
        "original_filename",
        "file_extension",
        "mime_type",
        "evidence_type",
        "file_size_bytes",
        "sha256_hash",
        "storage_backend",
        "storage_object_key",
        "uploaded_by_id",
        "uploaded_at",
        "created_at",
    }
)
# - Audited descriptive/lifecycle fields (only via audited custody+audit transaction):
AUDITED_EVIDENCE_METADATA_COLUMNS = frozenset(
    {
        "evidence_name",
        "description",
        "collection_location",
        "collection_datetime",
        "status",
        "updated_at",
    }
)
# - Controlled soft-delete fields (requires elevated RBAC + custody+audit logging):
SOFT_DELETE_EVIDENCE_COLUMNS = frozenset({"deleted_at", "deleted_by_id"})


class EvidenceItem(Base):
    """Master immutable forensic evidence vault metadata record."""

    __tablename__ = "evidence_items"
    __table_args__ = (
        CheckConstraint(
            "evidence_type IN ('Image', 'Video', 'Document', 'Audio')",
            name="ck_evidence_items_type",
        ),
        CheckConstraint(
            "capture_source IN ('MANUAL_UPLOAD', 'LIVE_SPOT_CAPTURE')",
            name="ck_evidence_items_capture_source",
        ),
        CheckConstraint(
            "storage_backend IN ('LOCAL_VAULT', 'S3_MINIO')",
            name="ck_evidence_items_storage_backend",
        ),
        CheckConstraint(
            "status IN ('Registered', 'Under Review', 'Verified', 'Archived')",
            name="ck_evidence_items_status",
        ),
        CheckConstraint(
            "file_size_bytes > 0",
            name="ck_evidence_items_positive_size",
        ),
        CheckConstraint(
            "sha256_hash ~ '^[0-9a-f]{64}$'",
            name="ck_evidence_items_sha256_hex",
        ),
        CheckConstraint(
            "(deleted_at IS NULL) = (deleted_by_id IS NULL)",
            name="ck_evidence_items_soft_delete_pair",
        ),
        UniqueConstraint(
            "id",
            "case_id",
            name="uq_evidence_items_id_case_id",
        ),
        Index(
            "ix_evidence_items_case_type_status_active",
            "case_id",
            "evidence_type",
            "status",
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index("ix_evidence_items_sha256", "sha256_hash"),
    )

    # Permanently immutable identifier & provenance FKs
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        info={"immutability_tier": "immutable"},
    )
    evidence_code: Mapped[str] = mapped_column(
        String(24),
        unique=True,
        nullable=False,
        info={"immutability_tier": "immutable"},
    )
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cases.id", ondelete="RESTRICT"),
        nullable=False,
        info={"immutability_tier": "immutable"},
    )
    live_session_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("live_capture_sessions.id", ondelete="RESTRICT"),
        nullable=True,
        info={"immutability_tier": "immutable"},
    )

    # Audited descriptive & lifecycle metadata
    evidence_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        info={"immutability_tier": "audited_metadata"},
    )

    # Permanently immutable file provenance & cryptographic integrity fields
    original_filename: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        info={"immutability_tier": "immutable"},
    )
    file_extension: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        info={"immutability_tier": "immutable"},
    )
    mime_type: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
        info={"immutability_tier": "immutable"},
    )
    evidence_type: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        info={"immutability_tier": "immutable"},
    )
    capture_source: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="MANUAL_UPLOAD",
        server_default=text("'MANUAL_UPLOAD'"),
        info={"immutability_tier": "immutable"},
    )

    # Audited descriptive metadata
    description: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        info={"immutability_tier": "audited_metadata"},
    )
    collection_location: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        info={"immutability_tier": "audited_metadata"},
    )
    collection_datetime: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        info={"immutability_tier": "audited_metadata"},
    )

    # Permanently immutable uploader, binary integrity & storage coordinates
    uploaded_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        info={"immutability_tier": "immutable"},
    )
    file_size_bytes: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        info={"immutability_tier": "immutable"},
    )
    sha256_hash: Mapped[str] = mapped_column(
        CHAR(64),
        nullable=False,
        info={"immutability_tier": "immutable"},
    )
    storage_backend: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        info={"immutability_tier": "immutable"},
    )
    storage_object_key: Mapped[str] = mapped_column(
        String(512),
        unique=True,
        nullable=False,
        info={"immutability_tier": "immutable"},
    )

    # Audited lifecycle status & controlled soft-delete metadata
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        info={"immutability_tier": "audited_metadata"},
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        info={"immutability_tier": "soft_delete"},
    )
    deleted_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
        info={"immutability_tier": "soft_delete"},
    )

    # Permanently immutable upload/creation timestamps & audited updated_at
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        info={"immutability_tier": "immutable"},
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        info={"immutability_tier": "immutable"},
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
        info={"immutability_tier": "audited_metadata"},
    )

    case: Mapped["Case"] = relationship(
        "Case",
        foreign_keys=[case_id],
        back_populates="evidence_items",
    )
    live_session: Mapped["LiveCaptureSession | None"] = relationship(
        "LiveCaptureSession",
        foreign_keys=[live_session_id],
        back_populates="evidence_items",
    )
    uploaded_by: Mapped["User"] = relationship(
        "User",
        foreign_keys=[uploaded_by_id],
    )
    deleted_by: Mapped["User | None"] = relationship(
        "User",
        foreign_keys=[deleted_by_id],
    )
    custody_events: Mapped[list["EvidenceCustodyEvent"]] = relationship(
        "EvidenceCustodyEvent",
        foreign_keys="EvidenceCustodyEvent.evidence_id",
        back_populates="evidence_item",
        order_by="EvidenceCustodyEvent.occurred_at.desc()",
    )


class EvidenceCustodyEvent(Base):
    """Strict append-only forensic chain-of-custody ledger entry."""

    __tablename__ = "evidence_custody_events"
    __table_args__ = (
        Index(
            "ix_evidence_custody_evidence_occurred",
            "evidence_id",
            desc("occurred_at"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    evidence_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("evidence_items.id", ondelete="RESTRICT"),
        nullable=False,
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    actor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    description: Mapped[str] = mapped_column(Text, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    evidence_item: Mapped["EvidenceItem"] = relationship(
        "EvidenceItem",
        foreign_keys=[evidence_id],
        back_populates="custody_events",
    )
    actor: Mapped["User"] = relationship(
        "User",
        foreign_keys=[actor_id],
    )
