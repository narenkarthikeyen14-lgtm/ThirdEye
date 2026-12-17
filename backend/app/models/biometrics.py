"""Batch 3 Fingerprint and DNA Biometric ORM models."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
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
    from app.models.evidence import EvidenceItem
    from app.models.user import User


class FingerprintRecord(Base):
    """Forensic fingerprint examination record (no raw biometric templates)."""

    __tablename__ = "fingerprint_records"
    __table_args__ = (
        CheckConstraint(
            "category IN ('Latent', 'Patent', 'Plastic', 'Rolled')",
            name="ck_fingerprint_records_category",
        ),
        CheckConstraint(
            "status IN ('Pending Examination', 'Under Examination', 'Awaiting Review', 'Reviewed')",
            name="ck_fingerprint_records_status",
        ),
        CheckConstraint(
            "storage_backend IS NULL OR storage_backend IN ('LOCAL_VAULT', 'S3_MINIO')",
            name="ck_fingerprint_records_storage_backend",
        ),
        CheckConstraint(
            "image_sha256 IS NULL OR image_sha256 ~ '^[0-9a-f]{64}$'",
            name="ck_fingerprint_records_image_sha256_hex",
        ),
        CheckConstraint(
            "supporting_doc_sha256 IS NULL OR supporting_doc_sha256 ~ '^[0-9a-f]{64}$'",
            name="ck_fingerprint_records_doc_sha256_hex",
        ),
        CheckConstraint(
            "(image_storage_key IS NULL) = (image_sha256 IS NULL)",
            name="ck_fingerprint_records_image_pair",
        ),
        CheckConstraint(
            "(supporting_doc_key IS NULL) = (supporting_doc_sha256 IS NULL)",
            name="ck_fingerprint_records_doc_pair",
        ),
        CheckConstraint(
            "(storage_backend IS NULL) = (image_storage_key IS NULL AND supporting_doc_key IS NULL)",
            name="ck_fingerprint_records_backend_pair",
        ),
        CheckConstraint(
            "(deleted_at IS NULL) = (deleted_by_id IS NULL)",
            name="ck_fingerprint_records_soft_delete_pair",
        ),
        UniqueConstraint("id", "case_id", name="uq_fingerprint_records_id_case_id"),
        ForeignKeyConstraint(
            ["evidence_id", "case_id"],
            ["evidence_items.id", "evidence_items.case_id"],
            ondelete="RESTRICT",
            name="fk_fingerprint_records_evidence_case",
        ),
        Index(
            "ix_fingerprint_records_case_status_active",
            "case_id",
            "status",
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index("ix_fingerprint_records_evidence", "evidence_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    record_code: Mapped[str] = mapped_column(String(24), unique=True, nullable=False)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cases.id", ondelete="RESTRICT"),
        nullable=False,
    )
    evidence_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("evidence_items.id", ondelete="RESTRICT"),
        nullable=True,
    )
    category: Mapped[str] = mapped_column(String(24), nullable=False)
    collection_location: Mapped[str] = mapped_column(String(255), nullable=False)
    collection_datetime: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    collected_by: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    storage_backend: Mapped[str | None] = mapped_column(String(24), nullable=True)
    image_storage_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    image_sha256: Mapped[str | None] = mapped_column(CHAR(64), nullable=True)
    supporting_doc_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    supporting_doc_sha256: Mapped[str | None] = mapped_column(CHAR(64), nullable=True)
    enhancements_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    annotations_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    examination_notes_json: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB,
        nullable=True,
    )
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="Pending Examination",
        server_default=text("'Pending Examination'"),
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
    evidence_item: Mapped[EvidenceItem | None] = relationship(
        "EvidenceItem",
        foreign_keys=[evidence_id],
    )
    created_by: Mapped[User] = relationship("User", foreign_keys=[created_by_id])
    deleted_by: Mapped[User | None] = relationship("User", foreign_keys=[deleted_by_id])


class FingerprintComparison(Base):
    """Append-only manual side-by-side fingerprint comparison record."""

    __tablename__ = "fingerprint_comparisons"
    __table_args__ = (
        CheckConstraint(
            "record_a_id <> record_b_id",
            name="ck_fingerprint_comparisons_distinct_records",
        ),
        CheckConstraint(
            "comparison_outcome IN ('Consistent Characteristics', 'Inconclusive', 'Excluded', 'Requires Further Examination')",
            name="ck_fingerprint_comparisons_outcome",
        ),
        CheckConstraint(
            "review_status IN ('Pending Review', 'Under Review', 'Reviewed')",
            name="ck_fingerprint_comparisons_review_status",
        ),
        ForeignKeyConstraint(
            ["record_a_id", "case_id"],
            ["fingerprint_records.id", "fingerprint_records.case_id"],
            ondelete="RESTRICT",
            name="fk_fingerprint_comparisons_record_a_case",
        ),
        ForeignKeyConstraint(
            ["record_b_id", "case_id"],
            ["fingerprint_records.id", "fingerprint_records.case_id"],
            ondelete="RESTRICT",
            name="fk_fingerprint_comparisons_record_b_case",
        ),
        Index(
            "ix_fingerprint_comparisons_case_compared",
            "case_id",
            desc("compared_at"),
        ),
        Index(
            "ix_fingerprint_comparisons_pair",
            "record_a_id",
            "record_b_id",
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
    record_a_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("fingerprint_records.id", ondelete="RESTRICT"),
        nullable=False,
    )
    record_b_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("fingerprint_records.id", ondelete="RESTRICT"),
        nullable=False,
    )
    compared_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    comparison_outcome: Mapped[str] = mapped_column(String(48), nullable=False)
    observations: Mapped[str] = mapped_column(Text, nullable=False)
    # Immutable at insertion on append-only comparison rows
    review_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="Pending Review",
        server_default=text("'Pending Review'"),
    )
    compared_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    case: Mapped[Case] = relationship("Case")
    record_a: Mapped[FingerprintRecord] = relationship(
        "FingerprintRecord",
        foreign_keys=[record_a_id],
    )
    record_b: Mapped[FingerprintRecord] = relationship(
        "FingerprintRecord",
        foreign_keys=[record_b_id],
    )
    compared_by: Mapped[User] = relationship("User")


class DnaRecord(Base):
    """Biological DNA sample tracking record (separate from lab reports & profiles)."""

    __tablename__ = "dna_records"
    __table_args__ = (
        CheckConstraint(
            "sample_type IN ('Blood', 'Saliva', 'Hair', 'Tissue', 'Bone', 'Other')",
            name="ck_dna_records_sample_type",
        ),
        CheckConstraint(
            "report_status IN ('Awaiting Laboratory Results', 'Report Received', 'Under Investigator Review', 'Reviewed')",
            name="ck_dna_records_report_status",
        ),
        CheckConstraint(
            "(deleted_at IS NULL) = (deleted_by_id IS NULL)",
            name="ck_dna_records_soft_delete_pair",
        ),
        UniqueConstraint("id", "case_id", name="uq_dna_records_id_case_id"),
        ForeignKeyConstraint(
            ["evidence_id", "case_id"],
            ["evidence_items.id", "evidence_items.case_id"],
            ondelete="RESTRICT",
            name="fk_dna_records_evidence_case",
        ),
        Index(
            "ix_dna_records_case_status_active",
            "case_id",
            "report_status",
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index("ix_dna_records_evidence", "evidence_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    record_code: Mapped[str] = mapped_column(String(24), unique=True, nullable=False)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cases.id", ondelete="RESTRICT"),
        nullable=False,
    )
    evidence_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("evidence_items.id", ondelete="RESTRICT"),
        nullable=True,
    )
    sample_type: Mapped[str] = mapped_column(String(32), nullable=False)
    collection_location: Mapped[str] = mapped_column(String(255), nullable=False)
    collection_datetime: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    collected_by: Mapped[str] = mapped_column(String(150), nullable=False)
    laboratory_name: Mapped[str] = mapped_column(String(180), nullable=False)
    laboratory_ref_number: Mapped[str | None] = mapped_column(String(120), nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    report_status: Mapped[str] = mapped_column(
        String(48),
        nullable=False,
        default="Awaiting Laboratory Results",
        server_default=text("'Awaiting Laboratory Results'"),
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
    evidence_item: Mapped[EvidenceItem | None] = relationship(
        "EvidenceItem",
        foreign_keys=[evidence_id],
    )
    created_by: Mapped[User] = relationship("User", foreign_keys=[created_by_id])
    deleted_by: Mapped[User | None] = relationship("User", foreign_keys=[deleted_by_id])
    lab_reports: Mapped[list[DnaLabReport]] = relationship(
        "DnaLabReport",
        back_populates="dna_record",
        foreign_keys="[DnaLabReport.dna_record_id]",
    )
    profiles: Mapped[list[DnaProfile]] = relationship(
        "DnaProfile",
        back_populates="dna_record",
        foreign_keys="[DnaProfile.dna_record_id]",
    )


class DnaLabReport(Base):
    """Vault-stored laboratory DNA report file metadata."""

    __tablename__ = "dna_lab_reports"
    __table_args__ = (
        CheckConstraint(
            "file_size_bytes > 0",
            name="ck_dna_lab_reports_positive_size",
        ),
        CheckConstraint(
            "sha256_hash ~ '^[0-9a-f]{64}$'",
            name="ck_dna_lab_reports_sha256_hex",
        ),
        CheckConstraint(
            "storage_backend IN ('LOCAL_VAULT', 'S3_MINIO')",
            name="ck_dna_lab_reports_storage_backend",
        ),
        CheckConstraint(
            "(deleted_at IS NULL) = (deleted_by_id IS NULL)",
            name="ck_dna_lab_reports_soft_delete_pair",
        ),
        UniqueConstraint("id", "case_id", name="uq_dna_lab_reports_id_case_id"),
        UniqueConstraint(
            "id",
            "dna_record_id",
            "case_id",
            name="uq_dna_lab_reports_id_rec_case",
        ),
        ForeignKeyConstraint(
            ["dna_record_id", "case_id"],
            ["dna_records.id", "dna_records.case_id"],
            ondelete="RESTRICT",
            name="fk_dna_lab_reports_record_case",
        ),
        Index(
            "ix_dna_lab_reports_record_active",
            "dna_record_id",
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    dna_record_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("dna_records.id", ondelete="RESTRICT"),
        nullable=False,
    )
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cases.id", ondelete="RESTRICT"),
        nullable=False,
    )
    report_title: Mapped[str] = mapped_column(String(255), nullable=False)
    laboratory_name: Mapped[str] = mapped_column(String(180), nullable=False)
    laboratory_ref_number: Mapped[str | None] = mapped_column(String(120), nullable=True)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(128), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256_hash: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    storage_backend: Mapped[str] = mapped_column(String(24), nullable=False)
    storage_object_key: Mapped[str] = mapped_column(
        String(512),
        unique=True,
        nullable=False,
    )
    uploaded_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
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

    dna_record: Mapped[DnaRecord] = relationship(
        "DnaRecord",
        back_populates="lab_reports",
        foreign_keys=[dna_record_id],
    )
    case: Mapped[Case] = relationship("Case")
    uploaded_by: Mapped[User] = relationship("User", foreign_keys=[uploaded_by_id])
    deleted_by: Mapped[User | None] = relationship("User", foreign_keys=[deleted_by_id])


class DnaProfile(Base):
    """Structured DNA profile metadata (no raw STR alleles or genetic vectors)."""

    __tablename__ = "dna_profiles"
    __table_args__ = (
        CheckConstraint(
            "profile_type IN ('Autosomal STR', 'Y-STR', 'Mitochondrial DNA (mtDNA)', 'X-STR', 'Other Validated Assay')",
            name="ck_dna_profiles_profile_type",
        ),
        CheckConstraint(
            "review_status IN ('Pending Review', 'Under Review', 'Reviewed')",
            name="ck_dna_profiles_review_status",
        ),
        CheckConstraint(
            "(deleted_at IS NULL) = (deleted_by_id IS NULL)",
            name="ck_dna_profiles_soft_delete_pair",
        ),
        UniqueConstraint("id", "case_id", name="uq_dna_profiles_id_case_id"),
        ForeignKeyConstraint(
            ["dna_record_id", "case_id"],
            ["dna_records.id", "dna_records.case_id"],
            ondelete="RESTRICT",
            name="fk_dna_profiles_record_case",
        ),
        ForeignKeyConstraint(
            ["lab_report_id", "dna_record_id", "case_id"],
            ["dna_lab_reports.id", "dna_lab_reports.dna_record_id", "dna_lab_reports.case_id"],
            ondelete="RESTRICT",
            name="fk_dna_profiles_report_record_case",
        ),
        Index(
            "ix_dna_profiles_record_active",
            "dna_record_id",
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    dna_record_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("dna_records.id", ondelete="RESTRICT"),
        nullable=False,
    )
    lab_report_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("dna_lab_reports.id", ondelete="RESTRICT"),
        nullable=True,
    )
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cases.id", ondelete="RESTRICT"),
        nullable=False,
    )
    profile_label: Mapped[str] = mapped_column(String(120), nullable=False)
    profile_type: Mapped[str] = mapped_column(String(48), nullable=False)
    laboratory_ref_number: Mapped[str | None] = mapped_column(String(120), nullable=True)
    examiner_summary: Mapped[str] = mapped_column(Text, nullable=False)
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

    dna_record: Mapped[DnaRecord] = relationship(
        "DnaRecord",
        back_populates="profiles",
        foreign_keys=[dna_record_id],
    )
    lab_report: Mapped[DnaLabReport | None] = relationship(
        "DnaLabReport",
        foreign_keys=[lab_report_id],
    )
    case: Mapped[Case] = relationship("Case")
    created_by: Mapped[User] = relationship("User", foreign_keys=[created_by_id])
    deleted_by: Mapped[User | None] = relationship("User", foreign_keys=[deleted_by_id])


class DnaManualComparison(Base):
    """Append-only manual comparison between two DNA profiles in the same case."""

    __tablename__ = "dna_manual_comparisons"
    __table_args__ = (
        CheckConstraint(
            "profile_a_id <> profile_b_id",
            name="ck_dna_manual_comparisons_distinct_profiles",
        ),
        CheckConstraint(
            "comparison_outcome IN ('Consistent Profile Summary', 'Inconclusive', 'Excluded', 'Requires Lab Confirmation')",
            name="ck_dna_manual_comparisons_outcome",
        ),
        CheckConstraint(
            "review_status IN ('Pending Review', 'Under Review', 'Reviewed')",
            name="ck_dna_manual_comparisons_review_status",
        ),
        ForeignKeyConstraint(
            ["profile_a_id", "case_id"],
            ["dna_profiles.id", "dna_profiles.case_id"],
            ondelete="RESTRICT",
            name="fk_dna_manual_comparisons_profile_a_case",
        ),
        ForeignKeyConstraint(
            ["profile_b_id", "case_id"],
            ["dna_profiles.id", "dna_profiles.case_id"],
            ondelete="RESTRICT",
            name="fk_dna_manual_comparisons_profile_b_case",
        ),
        Index(
            "ix_dna_manual_comparisons_case_compared",
            "case_id",
            desc("compared_at"),
        ),
        Index(
            "ix_dna_manual_comparisons_pair",
            "profile_a_id",
            "profile_b_id",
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
    profile_a_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("dna_profiles.id", ondelete="RESTRICT"),
        nullable=False,
    )
    profile_b_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("dna_profiles.id", ondelete="RESTRICT"),
        nullable=False,
    )
    compared_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    comparison_outcome: Mapped[str] = mapped_column(String(48), nullable=False)
    observations: Mapped[str] = mapped_column(Text, nullable=False)
    # Immutable at insertion on append-only comparison rows
    review_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="Pending Review",
        server_default=text("'Pending Review'"),
    )
    compared_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    case: Mapped[Case] = relationship("Case")
    profile_a: Mapped[DnaProfile] = relationship(
        "DnaProfile",
        foreign_keys=[profile_a_id],
    )
    profile_b: Mapped[DnaProfile] = relationship(
        "DnaProfile",
        foreign_keys=[profile_b_id],
    )
    compared_by: Mapped[User] = relationship("User")
