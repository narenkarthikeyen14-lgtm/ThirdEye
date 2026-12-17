"""Append-only AuditLog ORM model (Batch 1 + Batch 2 case_id integration)."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import BigInteger, DateTime, ForeignKey, Identity, Index, String, desc, func
from sqlalchemy.dialects.postgresql import INET, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.case import Case
    from app.models.user import User


class AuditLog(Base):
    """Centralized immutable platform security and forensic audit event record."""

    __tablename__ = "audit_logs"
    __table_args__ = (
        Index(
            "ix_audit_case_occurred",
            "case_id",
            desc("occurred_at"),
        ),
        Index(
            "ix_audit_entity_action",
            "entity_type",
            "entity_code",
            desc("occurred_at"),
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        Identity(always=True),
        primary_key=True,
    )
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    case_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cases.id", ondelete="RESTRICT"),
        nullable=True,
    )
    entity_type: Mapped[str] = mapped_column(String(48), nullable=False)
    entity_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    details_json: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB,
        nullable=True,
    )
    ip_address: Mapped[str | None] = mapped_column(INET, nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    actor: Mapped["User | None"] = relationship(
        "User",
        foreign_keys=[actor_id],
        back_populates="audit_logs",
    )
    case: Mapped["Case | None"] = relationship(
        "Case",
        foreign_keys=[case_id],
        back_populates="audit_logs",
    )
