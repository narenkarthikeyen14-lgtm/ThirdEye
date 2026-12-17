"""create_batch_3_analysis_and_biometrics

Revision ID: b3a9c4d8e102
Revises: e615e2f5af07
Create Date: 2026-12-16 23:06:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "b3a9c4d8e102"
down_revision: Union[str, Sequence[str], None] = "e615e2f5af07"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema with Batch 3 sequences, composite FKs, 9 tables, and append-only triggers."""
    # 1. Monotonic non-reusable business code sequences
    for seq_name in (
        "seq_img_analysis_code",
        "seq_vid_analysis_code",
        "seq_fingerprint_code",
        "seq_dna_code",
    ):
        op.execute(
            f"CREATE SEQUENCE public.{seq_name} "
            "AS BIGINT INCREMENT BY 1 MINVALUE 1 NO MAXVALUE START WITH 1 CACHE 1"
        )

    # 2. Composite unique constraint on existing evidence_items for cross-case FK enforcement
    op.create_unique_constraint(
        "uq_evidence_items_id_case_id",
        "evidence_items",
        ["id", "case_id"],
    )

    # 3. Batch 3 Tables (9 tables)
    # 3a. ai_analysis_records
    op.create_table(
        "ai_analysis_records",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("analysis_code", sa.String(length=24), nullable=False),
        sa.Column("modality", sa.String(length=16), nullable=False),
        sa.Column("case_id", sa.UUID(), nullable=False),
        sa.Column("evidence_id", sa.UUID(), nullable=False),
        sa.Column("source_filename", sa.String(length=255), nullable=False),
        sa.Column("source_sha256", postgresql.CHAR(length=64), nullable=False),
        sa.Column("file_size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("duration_seconds", sa.Float(), nullable=True),
        sa.Column("dimensions_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("roi_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("enhancements_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("ai_inference_mode", sa.String(length=32), nullable=False),
        sa.Column("model_version", sa.String(length=64), nullable=True),
        sa.Column(
            "processing_status",
            sa.String(length=24),
            server_default=sa.text("'Queued'"),
            nullable=False,
        ),
        sa.Column("processing_error", sa.Text(), nullable=True),
        sa.Column(
            "preliminary_results_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column(
            "review_status",
            sa.String(length=32),
            server_default=sa.text("'Pending Review'"),
            nullable=False,
        ),
        sa.Column("created_by_id", sa.UUID(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by_id", sa.UUID(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("modality IN ('Image', 'Video')", name="ck_ai_analysis_records_modality"),
        sa.CheckConstraint(
            "ai_inference_mode IN ('SIMULATED_DEMO', 'AI_ENGINE_PRELIMINARY')",
            name="ck_ai_analysis_records_inference_mode",
        ),
        sa.CheckConstraint(
            "processing_status IN ('Queued', 'Processing', 'Completed', 'Failed', 'Cancelled')",
            name="ck_ai_analysis_records_processing_status",
        ),
        sa.CheckConstraint(
            "review_status IN ('Pending Review', 'Under Review', 'Reviewed')",
            name="ck_ai_analysis_records_review_status",
        ),
        sa.CheckConstraint("file_size_bytes > 0", name="ck_ai_analysis_records_positive_size"),
        sa.CheckConstraint(
            "duration_seconds IS NULL OR duration_seconds >= 0",
            name="ck_ai_analysis_records_nonneg_duration",
        ),
        sa.CheckConstraint(
            "source_sha256 ~ '^[0-9a-f]{64}$'",
            name="ck_ai_analysis_records_sha256_hex",
        ),
        sa.CheckConstraint(
            "(deleted_at IS NULL) = (deleted_by_id IS NULL)",
            name="ck_ai_analysis_records_soft_delete_pair",
        ),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["deleted_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["evidence_id"], ["evidence_items.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["evidence_id", "case_id"],
            ["evidence_items.id", "evidence_items.case_id"],
            ondelete="RESTRICT",
            name="fk_ai_analysis_records_evidence_case",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("analysis_code"),
    )
    op.create_index(
        "ix_ai_analysis_case_modality_active",
        "ai_analysis_records",
        ["case_id", "modality", "processing_status"],
        unique=False,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index(
        "ix_ai_analysis_evidence_active",
        "ai_analysis_records",
        ["evidence_id"],
        unique=False,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    # 3b. analysis_derivatives
    op.create_table(
        "analysis_derivatives",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("analysis_id", sa.UUID(), nullable=False),
        sa.Column("derivative_type", sa.String(length=32), nullable=False),
        sa.Column("frame_code", sa.String(length=32), nullable=True),
        sa.Column("timestamp_seconds", sa.Float(), nullable=True),
        sa.Column("timestamp_formatted", sa.String(length=16), nullable=True),
        sa.Column("event_category", sa.String(length=48), nullable=True),
        sa.Column("storage_backend", sa.String(length=24), nullable=True),
        sa.Column("storage_object_key", sa.String(length=512), nullable=True),
        sa.Column("sha256_hash", postgresql.CHAR(length=64), nullable=True),
        sa.Column("file_size_bytes", sa.BigInteger(), nullable=True),
        sa.Column("mime_type", sa.String(length=128), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("source_origin", sa.String(length=32), nullable=False),
        sa.Column(
            "review_status",
            sa.String(length=32),
            server_default=sa.text("'Pending Review'"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "derivative_type IN ('ENHANCED_IMAGE', 'EXTRACTED_FRAME', 'CROPPED_ROI', 'TRANSCODED_CLIP', 'TIMELINE_EVENT')",
            name="ck_analysis_derivatives_type",
        ),
        sa.CheckConstraint(
            "source_origin IN ('SYSTEM_GENERATED', 'INVESTIGATOR_CAPTURED', 'MANUAL_EVENT')",
            name="ck_analysis_derivatives_source_origin",
        ),
        sa.CheckConstraint(
            "review_status IN ('Pending Review', 'Under Review', 'Reviewed')",
            name="ck_analysis_derivatives_review_status",
        ),
        sa.CheckConstraint(
            "timestamp_seconds IS NULL OR timestamp_seconds >= 0",
            name="ck_analysis_derivatives_nonneg_ts",
        ),
        sa.CheckConstraint(
            "storage_backend IS NULL OR storage_backend IN ('LOCAL_VAULT', 'S3_MINIO')",
            name="ck_analysis_derivatives_storage_backend",
        ),
        sa.CheckConstraint(
            "sha256_hash IS NULL OR sha256_hash ~ '^[0-9a-f]{64}$'",
            name="ck_analysis_derivatives_sha256_hex",
        ),
        sa.CheckConstraint(
            "file_size_bytes IS NULL OR file_size_bytes > 0",
            name="ck_analysis_derivatives_positive_size",
        ),
        sa.CheckConstraint(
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
        sa.ForeignKeyConstraint(["analysis_id"], ["ai_analysis_records.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_analysis_derivatives_analysis_type",
        "analysis_derivatives",
        ["analysis_id", "derivative_type"],
        unique=False,
    )
    op.create_index(
        "uq_analysis_derivatives_object_key",
        "analysis_derivatives",
        ["storage_object_key"],
        unique=True,
        postgresql_where=sa.text("storage_object_key IS NOT NULL"),
    )

    # 3c. analysis_reviews (append-only)
    op.create_table(
        "analysis_reviews",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("analysis_id", sa.UUID(), nullable=False),
        sa.Column("reviewer_id", sa.UUID(), nullable=False),
        sa.Column("review_status", sa.String(length=32), nullable=False),
        sa.Column("observations", sa.Text(), nullable=True),
        sa.Column("comments", sa.Text(), nullable=True),
        sa.Column(
            "reviewed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "review_status IN ('Accepted', 'Rejected', 'Requires Further Analysis', 'Reviewed')",
            name="ck_analysis_reviews_status",
        ),
        sa.ForeignKeyConstraint(["analysis_id"], ["ai_analysis_records.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["reviewer_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_analysis_reviews_analysis_reviewed",
        "analysis_reviews",
        ["analysis_id", sa.literal_column("reviewed_at DESC")],
        unique=False,
    )

    # 3d. fingerprint_records
    op.create_table(
        "fingerprint_records",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("record_code", sa.String(length=24), nullable=False),
        sa.Column("case_id", sa.UUID(), nullable=False),
        sa.Column("evidence_id", sa.UUID(), nullable=True),
        sa.Column("category", sa.String(length=24), nullable=False),
        sa.Column("collection_location", sa.String(length=255), nullable=False),
        sa.Column("collection_datetime", sa.DateTime(timezone=True), nullable=False),
        sa.Column("collected_by", sa.String(length=150), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("storage_backend", sa.String(length=24), nullable=True),
        sa.Column("image_storage_key", sa.String(length=512), nullable=True),
        sa.Column("image_sha256", postgresql.CHAR(length=64), nullable=True),
        sa.Column("supporting_doc_key", sa.String(length=512), nullable=True),
        sa.Column("supporting_doc_sha256", postgresql.CHAR(length=64), nullable=True),
        sa.Column("enhancements_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("annotations_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("examination_notes_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "status",
            sa.String(length=32),
            server_default=sa.text("'Pending Examination'"),
            nullable=False,
        ),
        sa.Column("created_by_id", sa.UUID(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by_id", sa.UUID(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "category IN ('Latent', 'Patent', 'Plastic', 'Rolled')",
            name="ck_fingerprint_records_category",
        ),
        sa.CheckConstraint(
            "status IN ('Pending Examination', 'Under Examination', 'Awaiting Review', 'Reviewed')",
            name="ck_fingerprint_records_status",
        ),
        sa.CheckConstraint(
            "storage_backend IS NULL OR storage_backend IN ('LOCAL_VAULT', 'S3_MINIO')",
            name="ck_fingerprint_records_storage_backend",
        ),
        sa.CheckConstraint(
            "image_sha256 IS NULL OR image_sha256 ~ '^[0-9a-f]{64}$'",
            name="ck_fingerprint_records_image_sha256_hex",
        ),
        sa.CheckConstraint(
            "supporting_doc_sha256 IS NULL OR supporting_doc_sha256 ~ '^[0-9a-f]{64}$'",
            name="ck_fingerprint_records_doc_sha256_hex",
        ),
        sa.CheckConstraint(
            "(image_storage_key IS NULL) = (image_sha256 IS NULL)",
            name="ck_fingerprint_records_image_pair",
        ),
        sa.CheckConstraint(
            "(supporting_doc_key IS NULL) = (supporting_doc_sha256 IS NULL)",
            name="ck_fingerprint_records_doc_pair",
        ),
        sa.CheckConstraint(
            "(storage_backend IS NULL) = (image_storage_key IS NULL AND supporting_doc_key IS NULL)",
            name="ck_fingerprint_records_backend_pair",
        ),
        sa.CheckConstraint(
            "(deleted_at IS NULL) = (deleted_by_id IS NULL)",
            name="ck_fingerprint_records_soft_delete_pair",
        ),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["deleted_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["evidence_id"], ["evidence_items.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["evidence_id", "case_id"],
            ["evidence_items.id", "evidence_items.case_id"],
            ondelete="RESTRICT",
            name="fk_fingerprint_records_evidence_case",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "case_id", name="uq_fingerprint_records_id_case_id"),
        sa.UniqueConstraint("record_code"),
    )
    op.create_index(
        "ix_fingerprint_records_case_status_active",
        "fingerprint_records",
        ["case_id", "status"],
        unique=False,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index(
        "ix_fingerprint_records_evidence",
        "fingerprint_records",
        ["evidence_id"],
        unique=False,
    )

    # 3e. fingerprint_comparisons (append-only)
    op.create_table(
        "fingerprint_comparisons",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("case_id", sa.UUID(), nullable=False),
        sa.Column("record_a_id", sa.UUID(), nullable=False),
        sa.Column("record_b_id", sa.UUID(), nullable=False),
        sa.Column("compared_by_id", sa.UUID(), nullable=False),
        sa.Column("comparison_outcome", sa.String(length=48), nullable=False),
        sa.Column("observations", sa.Text(), nullable=False),
        sa.Column(
            "review_status",
            sa.String(length=32),
            server_default=sa.text("'Pending Review'"),
            nullable=False,
        ),
        sa.Column(
            "compared_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "record_a_id <> record_b_id",
            name="ck_fingerprint_comparisons_distinct_records",
        ),
        sa.CheckConstraint(
            "comparison_outcome IN ('Consistent Characteristics', 'Inconclusive', 'Excluded', 'Requires Further Examination')",
            name="ck_fingerprint_comparisons_outcome",
        ),
        sa.CheckConstraint(
            "review_status IN ('Pending Review', 'Under Review', 'Reviewed')",
            name="ck_fingerprint_comparisons_review_status",
        ),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["compared_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["record_a_id"], ["fingerprint_records.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["record_b_id"], ["fingerprint_records.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["record_a_id", "case_id"],
            ["fingerprint_records.id", "fingerprint_records.case_id"],
            ondelete="RESTRICT",
            name="fk_fingerprint_comparisons_record_a_case",
        ),
        sa.ForeignKeyConstraint(
            ["record_b_id", "case_id"],
            ["fingerprint_records.id", "fingerprint_records.case_id"],
            ondelete="RESTRICT",
            name="fk_fingerprint_comparisons_record_b_case",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_fingerprint_comparisons_case_compared",
        "fingerprint_comparisons",
        ["case_id", sa.literal_column("compared_at DESC")],
        unique=False,
    )
    op.create_index(
        "ix_fingerprint_comparisons_pair",
        "fingerprint_comparisons",
        ["record_a_id", "record_b_id"],
        unique=False,
    )

    # 3f. dna_records
    op.create_table(
        "dna_records",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("record_code", sa.String(length=24), nullable=False),
        sa.Column("case_id", sa.UUID(), nullable=False),
        sa.Column("evidence_id", sa.UUID(), nullable=True),
        sa.Column("sample_type", sa.String(length=32), nullable=False),
        sa.Column("collection_location", sa.String(length=255), nullable=False),
        sa.Column("collection_datetime", sa.DateTime(timezone=True), nullable=False),
        sa.Column("collected_by", sa.String(length=150), nullable=False),
        sa.Column("laboratory_name", sa.String(length=180), nullable=False),
        sa.Column("laboratory_ref_number", sa.String(length=120), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column(
            "report_status",
            sa.String(length=48),
            server_default=sa.text("'Awaiting Laboratory Results'"),
            nullable=False,
        ),
        sa.Column("created_by_id", sa.UUID(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by_id", sa.UUID(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "sample_type IN ('Blood', 'Saliva', 'Hair', 'Tissue', 'Bone', 'Other')",
            name="ck_dna_records_sample_type",
        ),
        sa.CheckConstraint(
            "report_status IN ('Awaiting Laboratory Results', 'Report Received', 'Under Investigator Review', 'Reviewed')",
            name="ck_dna_records_report_status",
        ),
        sa.CheckConstraint(
            "(deleted_at IS NULL) = (deleted_by_id IS NULL)",
            name="ck_dna_records_soft_delete_pair",
        ),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["deleted_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["evidence_id"], ["evidence_items.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["evidence_id", "case_id"],
            ["evidence_items.id", "evidence_items.case_id"],
            ondelete="RESTRICT",
            name="fk_dna_records_evidence_case",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "case_id", name="uq_dna_records_id_case_id"),
        sa.UniqueConstraint("record_code"),
    )
    op.create_index(
        "ix_dna_records_case_status_active",
        "dna_records",
        ["case_id", "report_status"],
        unique=False,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index(
        "ix_dna_records_evidence",
        "dna_records",
        ["evidence_id"],
        unique=False,
    )

    # 3g. dna_lab_reports
    op.create_table(
        "dna_lab_reports",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("dna_record_id", sa.UUID(), nullable=False),
        sa.Column("case_id", sa.UUID(), nullable=False),
        sa.Column("report_title", sa.String(length=255), nullable=False),
        sa.Column("laboratory_name", sa.String(length=180), nullable=False),
        sa.Column("laboratory_ref_number", sa.String(length=120), nullable=True),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("mime_type", sa.String(length=128), nullable=False),
        sa.Column("file_size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256_hash", postgresql.CHAR(length=64), nullable=False),
        sa.Column("storage_backend", sa.String(length=24), nullable=False),
        sa.Column("storage_object_key", sa.String(length=512), nullable=False),
        sa.Column("uploaded_by_id", sa.UUID(), nullable=False),
        sa.Column(
            "uploaded_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by_id", sa.UUID(), nullable=True),
        sa.CheckConstraint("file_size_bytes > 0", name="ck_dna_lab_reports_positive_size"),
        sa.CheckConstraint(
            "sha256_hash ~ '^[0-9a-f]{64}$'",
            name="ck_dna_lab_reports_sha256_hex",
        ),
        sa.CheckConstraint(
            "storage_backend IN ('LOCAL_VAULT', 'S3_MINIO')",
            name="ck_dna_lab_reports_storage_backend",
        ),
        sa.CheckConstraint(
            "(deleted_at IS NULL) = (deleted_by_id IS NULL)",
            name="ck_dna_lab_reports_soft_delete_pair",
        ),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["deleted_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["dna_record_id"], ["dna_records.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["uploaded_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["dna_record_id", "case_id"],
            ["dna_records.id", "dna_records.case_id"],
            ondelete="RESTRICT",
            name="fk_dna_lab_reports_record_case",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "case_id", name="uq_dna_lab_reports_id_case_id"),
        sa.UniqueConstraint(
            "id",
            "dna_record_id",
            "case_id",
            name="uq_dna_lab_reports_id_rec_case",
        ),
        sa.UniqueConstraint("storage_object_key"),
    )
    op.create_index(
        "ix_dna_lab_reports_record_active",
        "dna_lab_reports",
        ["dna_record_id"],
        unique=False,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    # 3h. dna_profiles
    op.create_table(
        "dna_profiles",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("dna_record_id", sa.UUID(), nullable=False),
        sa.Column("lab_report_id", sa.UUID(), nullable=True),
        sa.Column("case_id", sa.UUID(), nullable=False),
        sa.Column("profile_label", sa.String(length=120), nullable=False),
        sa.Column("profile_type", sa.String(length=48), nullable=False),
        sa.Column("laboratory_ref_number", sa.String(length=120), nullable=True),
        sa.Column("examiner_summary", sa.Text(), nullable=False),
        sa.Column(
            "review_status",
            sa.String(length=32),
            server_default=sa.text("'Pending Review'"),
            nullable=False,
        ),
        sa.Column("created_by_id", sa.UUID(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by_id", sa.UUID(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "profile_type IN ('Autosomal STR', 'Y-STR', 'Mitochondrial DNA (mtDNA)', 'X-STR', 'Other Validated Assay')",
            name="ck_dna_profiles_profile_type",
        ),
        sa.CheckConstraint(
            "review_status IN ('Pending Review', 'Under Review', 'Reviewed')",
            name="ck_dna_profiles_review_status",
        ),
        sa.CheckConstraint(
            "(deleted_at IS NULL) = (deleted_by_id IS NULL)",
            name="ck_dna_profiles_soft_delete_pair",
        ),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["deleted_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["dna_record_id"], ["dna_records.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["lab_report_id"], ["dna_lab_reports.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["dna_record_id", "case_id"],
            ["dna_records.id", "dna_records.case_id"],
            ondelete="RESTRICT",
            name="fk_dna_profiles_record_case",
        ),
        sa.ForeignKeyConstraint(
            ["lab_report_id", "dna_record_id", "case_id"],
            ["dna_lab_reports.id", "dna_lab_reports.dna_record_id", "dna_lab_reports.case_id"],
            ondelete="RESTRICT",
            name="fk_dna_profiles_report_record_case",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "case_id", name="uq_dna_profiles_id_case_id"),
    )
    op.create_index(
        "ix_dna_profiles_record_active",
        "dna_profiles",
        ["dna_record_id"],
        unique=False,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    # 3i. dna_manual_comparisons (append-only)
    op.create_table(
        "dna_manual_comparisons",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("case_id", sa.UUID(), nullable=False),
        sa.Column("profile_a_id", sa.UUID(), nullable=False),
        sa.Column("profile_b_id", sa.UUID(), nullable=False),
        sa.Column("compared_by_id", sa.UUID(), nullable=False),
        sa.Column("comparison_outcome", sa.String(length=48), nullable=False),
        sa.Column("observations", sa.Text(), nullable=False),
        sa.Column(
            "review_status",
            sa.String(length=32),
            server_default=sa.text("'Pending Review'"),
            nullable=False,
        ),
        sa.Column(
            "compared_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "profile_a_id <> profile_b_id",
            name="ck_dna_manual_comparisons_distinct_profiles",
        ),
        sa.CheckConstraint(
            "comparison_outcome IN ('Consistent Profile Summary', 'Inconclusive', 'Excluded', 'Requires Lab Confirmation')",
            name="ck_dna_manual_comparisons_outcome",
        ),
        sa.CheckConstraint(
            "review_status IN ('Pending Review', 'Under Review', 'Reviewed')",
            name="ck_dna_manual_comparisons_review_status",
        ),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["compared_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["profile_a_id"], ["dna_profiles.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["profile_b_id"], ["dna_profiles.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["profile_a_id", "case_id"],
            ["dna_profiles.id", "dna_profiles.case_id"],
            ondelete="RESTRICT",
            name="fk_dna_manual_comparisons_profile_a_case",
        ),
        sa.ForeignKeyConstraint(
            ["profile_b_id", "case_id"],
            ["dna_profiles.id", "dna_profiles.case_id"],
            ondelete="RESTRICT",
            name="fk_dna_manual_comparisons_profile_b_case",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_dna_manual_comparisons_case_compared",
        "dna_manual_comparisons",
        ["case_id", sa.literal_column("compared_at DESC")],
        unique=False,
    )
    op.create_index(
        "ix_dna_manual_comparisons_pair",
        "dna_manual_comparisons",
        ["profile_a_id", "profile_b_id"],
        unique=False,
    )

    # 4. Append-only triggers reusing public.fn_prevent_append_only_mutation()
    op.execute(
        """
        CREATE TRIGGER trg_analysis_reviews_append_only
        BEFORE UPDATE OR DELETE ON public.analysis_reviews
        FOR EACH ROW
        EXECUTE FUNCTION public.fn_prevent_append_only_mutation()
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_fingerprint_comparisons_append_only
        BEFORE UPDATE OR DELETE ON public.fingerprint_comparisons
        FOR EACH ROW
        EXECUTE FUNCTION public.fn_prevent_append_only_mutation()
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_dna_manual_comparisons_append_only
        BEFORE UPDATE OR DELETE ON public.dna_manual_comparisons
        FOR EACH ROW
        EXECUTE FUNCTION public.fn_prevent_append_only_mutation()
        """
    )


def downgrade() -> None:
    """Downgrade schema by removing Batch 3 triggers, tables, composite constraint, and sequences."""
    op.execute(
        "DROP TRIGGER IF EXISTS trg_dna_manual_comparisons_append_only ON public.dna_manual_comparisons"
    )
    op.execute(
        "DROP TRIGGER IF EXISTS trg_fingerprint_comparisons_append_only ON public.fingerprint_comparisons"
    )
    op.execute(
        "DROP TRIGGER IF EXISTS trg_analysis_reviews_append_only ON public.analysis_reviews"
    )

    op.drop_index("ix_dna_manual_comparisons_pair", table_name="dna_manual_comparisons")
    op.drop_index("ix_dna_manual_comparisons_case_compared", table_name="dna_manual_comparisons")
    op.drop_table("dna_manual_comparisons")

    op.drop_index("ix_dna_profiles_record_active", table_name="dna_profiles")
    op.drop_table("dna_profiles")

    op.drop_index("ix_dna_lab_reports_record_active", table_name="dna_lab_reports")
    op.drop_table("dna_lab_reports")

    op.drop_index("ix_dna_records_evidence", table_name="dna_records")
    op.drop_index("ix_dna_records_case_status_active", table_name="dna_records")
    op.drop_table("dna_records")

    op.drop_index("ix_fingerprint_comparisons_pair", table_name="fingerprint_comparisons")
    op.drop_index("ix_fingerprint_comparisons_case_compared", table_name="fingerprint_comparisons")
    op.drop_table("fingerprint_comparisons")

    op.drop_index("ix_fingerprint_records_evidence", table_name="fingerprint_records")
    op.drop_index("ix_fingerprint_records_case_status_active", table_name="fingerprint_records")
    op.drop_table("fingerprint_records")

    op.drop_index("ix_analysis_reviews_analysis_reviewed", table_name="analysis_reviews")
    op.drop_table("analysis_reviews")

    op.drop_index("uq_analysis_derivatives_object_key", table_name="analysis_derivatives")
    op.drop_index("ix_analysis_derivatives_analysis_type", table_name="analysis_derivatives")
    op.drop_table("analysis_derivatives")

    op.drop_index("ix_ai_analysis_evidence_active", table_name="ai_analysis_records")
    op.drop_index("ix_ai_analysis_case_modality_active", table_name="ai_analysis_records")
    op.drop_table("ai_analysis_records")

    op.drop_constraint("uq_evidence_items_id_case_id", "evidence_items", type_="unique")

    for seq_name in (
        "seq_dna_code",
        "seq_fingerprint_code",
        "seq_vid_analysis_code",
        "seq_img_analysis_code",
    ):
        op.execute(f"DROP SEQUENCE IF EXISTS public.{seq_name}")
