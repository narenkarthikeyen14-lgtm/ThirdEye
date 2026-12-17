"""create_batch_4_investigation_intelligence

Revision ID: c4d8e9f1a203
Revises: b3a9c4d8e102
Create Date: 2026-12-17 00:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "c4d8e9f1a203"
down_revision: Union[str, Sequence[str], None] = "b3a9c4d8e102"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema with Batch 4 sequences, 10 tables, composite FKs, and append-only triggers."""
    # 1. Monotonic non-reusable business code sequences
    for seq_name in (
        "seq_correlation_code",
        "seq_task_code",
        "seq_report_code",
    ):
        op.execute(
            f"CREATE SEQUENCE public.{seq_name} "
            "AS BIGINT INCREMENT BY 1 MINVALUE 1 NO MAXVALUE START WITH 1 CACHE 1"
        )

    # 2. Batch 4 Tables (10 tables)
    # 2a. evidence_correlations
    op.create_table(
        "evidence_correlations",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("correlation_code", sa.String(length=24), nullable=False),
        sa.Column("case_id", sa.UUID(), nullable=False),
        sa.Column("source_entity_type", sa.String(length=48), nullable=False),
        sa.Column("source_entity_id", sa.UUID(), nullable=False),
        sa.Column("target_entity_type", sa.String(length=48), nullable=False),
        sa.Column("target_entity_id", sa.UUID(), nullable=False),
        sa.Column("correlation_type", sa.String(length=64), nullable=False),
        sa.Column("source_origin", sa.String(length=32), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("confidence_score", sa.Float(), nullable=True),
        sa.Column("created_by_id", sa.UUID(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by_id", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "source_origin IN ('SYSTEM_SUGGESTED', 'INVESTIGATOR_CREATED')",
            name="ck_evidence_correlations_source_origin",
        ),
        sa.CheckConstraint(
            "confidence_score IS NULL OR (confidence_score >= 0.0 AND confidence_score <= 1.0)",
            name="ck_evidence_correlations_confidence_range",
        ),
        sa.CheckConstraint(
            "(deleted_at IS NULL) = (deleted_by_id IS NULL)",
            name="ck_evidence_correlations_soft_delete_pair",
        ),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["deleted_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("correlation_code"),
        sa.UniqueConstraint("id", "case_id", name="uq_evidence_correlations_id_case_id"),
    )
    op.create_index(
        "ix_evidence_correlations_case_active",
        "evidence_correlations",
        ["case_id", "created_at"],
        unique=False,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index(
        "ix_evidence_correlations_entities",
        "evidence_correlations",
        ["case_id", "source_entity_type", "source_entity_id", "target_entity_type", "target_entity_id"],
        unique=False,
    )

    # 2b. correlation_reviews (append-only)
    op.create_table(
        "correlation_reviews",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("correlation_id", sa.UUID(), nullable=False),
        sa.Column("case_id", sa.UUID(), nullable=False),
        sa.Column("reviewer_id", sa.UUID(), nullable=False),
        sa.Column("review_decision", sa.String(length=32), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "review_decision IN ('ACCEPTED', 'REJECTED', 'NEEDS_MORE_INFORMATION')",
            name="ck_correlation_reviews_decision",
        ),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["correlation_id"], ["evidence_correlations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["correlation_id", "case_id"],
            ["evidence_correlations.id", "evidence_correlations.case_id"],
            ondelete="RESTRICT",
            name="fk_correlation_reviews_corr_case",
        ),
        sa.ForeignKeyConstraint(["reviewer_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_correlation_reviews_corr_reviewed",
        "correlation_reviews",
        ["correlation_id", sa.literal_column("reviewed_at DESC")],
        unique=False,
    )

    # 2c. investigation_tasks
    op.create_table(
        "investigation_tasks",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("task_code", sa.String(length=24), nullable=False),
        sa.Column("case_id", sa.UUID(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("assignee_id", sa.UUID(), nullable=True),
        sa.Column("priority", sa.String(length=16), server_default=sa.text("'MEDIUM'"), nullable=False),
        sa.Column("status", sa.String(length=24), server_default=sa.text("'TODO'"), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("created_by_id", sa.UUID(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by_id", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "priority IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')",
            name="ck_investigation_tasks_priority",
        ),
        sa.CheckConstraint(
            "status IN ('TODO', 'IN_PROGRESS', 'BLOCKED', 'COMPLETED', 'CANCELLED')",
            name="ck_investigation_tasks_status",
        ),
        sa.CheckConstraint(
            "(deleted_at IS NULL) = (deleted_by_id IS NULL)",
            name="ck_investigation_tasks_soft_delete_pair",
        ),
        sa.ForeignKeyConstraint(["assignee_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["deleted_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("task_code"),
        sa.UniqueConstraint("id", "case_id", name="uq_investigation_tasks_id_case_id"),
    )
    op.create_index(
        "ix_investigation_tasks_case_status_active",
        "investigation_tasks",
        ["case_id", "status", "priority"],
        unique=False,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    # 2d. task_comments
    op.create_table(
        "task_comments",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("task_id", sa.UUID(), nullable=False),
        sa.Column("case_id", sa.UUID(), nullable=False),
        sa.Column("author_id", sa.UUID(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["author_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["task_id"], ["investigation_tasks.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["task_id", "case_id"],
            ["investigation_tasks.id", "investigation_tasks.case_id"],
            ondelete="RESTRICT",
            name="fk_task_comments_task_case",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_task_comments_task_created", "task_comments", ["task_id", "created_at"], unique=False)

    # 2e. task_history_events (append-only)
    op.create_table(
        "task_history_events",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("task_id", sa.UUID(), nullable=False),
        sa.Column("case_id", sa.UUID(), nullable=False),
        sa.Column("actor_id", sa.UUID(), nullable=False),
        sa.Column("event_type", sa.String(length=48), nullable=False),
        sa.Column("previous_value_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("new_value_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["task_id"], ["investigation_tasks.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["task_id", "case_id"],
            ["investigation_tasks.id", "investigation_tasks.case_id"],
            ondelete="RESTRICT",
            name="fk_task_history_events_task_case",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_task_history_events_task_occurred",
        "task_history_events",
        ["task_id", sa.literal_column("occurred_at DESC")],
        unique=False,
    )

    # 2f. timeline_events
    op.create_table(
        "timeline_events",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("case_id", sa.UUID(), nullable=False),
        sa.Column("source_entity_type", sa.String(length=48), nullable=False),
        sa.Column("source_entity_id", sa.UUID(), nullable=True),
        sa.Column("event_type", sa.String(length=48), nullable=False),
        sa.Column("event_timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("display_summary", sa.String(length=500), nullable=False),
        sa.Column("provenance_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_by_id", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_timeline_events_case_ts",
        "timeline_events",
        ["case_id", sa.literal_column("event_timestamp DESC")],
        unique=False,
    )

    # 2g. case_insights_snapshots (append-only)
    op.create_table(
        "case_insights_snapshots",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("case_id", sa.UUID(), nullable=False),
        sa.Column("insight_category", sa.String(length=32), nullable=False),
        sa.Column("source_origin", sa.String(length=32), nullable=False),
        sa.Column("insight_data_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("provenance_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("uncertainty_statement", sa.Text(), nullable=False),
        sa.Column("created_by_id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "insight_category IN ('CASE_COMPLETENESS', 'EVIDENCE_PATTERN', 'INVESTIGATION_GAP', 'SYSTEM_SUGGESTION', 'INVESTIGATOR_NOTE')",
            name="ck_case_insights_category",
        ),
        sa.CheckConstraint(
            "source_origin IN ('SYSTEM_GENERATED', 'INVESTIGATOR_AUTHORED')",
            name="ck_case_insights_source_origin",
        ),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_case_insights_case_created",
        "case_insights_snapshots",
        ["case_id", "insight_category", sa.literal_column("created_at DESC")],
        unique=False,
    )

    # 2h. investigation_reports
    op.create_table(
        "investigation_reports",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("report_code", sa.String(length=24), nullable=False),
        sa.Column("case_id", sa.UUID(), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=24), server_default=sa.text("'DRAFT'"), nullable=False),
        sa.Column("created_by_id", sa.UUID(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by_id", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'SUBMITTED', 'APPROVED', 'CHANGES_REQUESTED')",
            name="ck_investigation_reports_status",
        ),
        sa.CheckConstraint(
            "(deleted_at IS NULL) = (deleted_by_id IS NULL)",
            name="ck_investigation_reports_soft_delete_pair",
        ),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["deleted_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("report_code"),
        sa.UniqueConstraint("id", "case_id", name="uq_investigation_reports_id_case_id"),
    )
    op.create_index(
        "ix_investigation_reports_case_active",
        "investigation_reports",
        ["case_id", "status"],
        unique=False,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    # 2i. investigation_report_versions (append-only)
    op.create_table(
        "investigation_report_versions",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("report_id", sa.UUID(), nullable=False),
        sa.Column("case_id", sa.UUID(), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("content_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("artifact_storage_key", sa.String(length=512), nullable=True),
        sa.Column("artifact_sha256", postgresql.CHAR(length=64), nullable=True),
        sa.Column("created_by_id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("version_number > 0", name="ck_report_versions_positive_num"),
        sa.CheckConstraint(
            "artifact_sha256 IS NULL OR artifact_sha256 ~ '^[0-9a-f]{64}$'",
            name="ck_report_versions_sha256_hex",
        ),
        sa.CheckConstraint(
            "(artifact_storage_key IS NULL) = (artifact_sha256 IS NULL)",
            name="ck_report_versions_artifact_pair",
        ),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["report_id"], ["investigation_reports.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["report_id", "case_id"],
            ["investigation_reports.id", "investigation_reports.case_id"],
            ondelete="RESTRICT",
            name="fk_report_versions_report_case",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "case_id", name="uq_investigation_report_versions_id_case_id"),
        sa.UniqueConstraint("report_id", "version_number", name="uq_report_versions_report_num"),
    )
    op.create_index(
        "ix_report_versions_report_ver",
        "investigation_report_versions",
        ["report_id", sa.literal_column("version_number DESC")],
        unique=False,
    )

    # 2j. report_reviews (append-only)
    op.create_table(
        "report_reviews",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("report_id", sa.UUID(), nullable=False),
        sa.Column("case_id", sa.UUID(), nullable=False),
        sa.Column("version_id", sa.UUID(), nullable=False),
        sa.Column("reviewer_id", sa.UUID(), nullable=False),
        sa.Column("review_decision", sa.String(length=24), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "review_decision IN ('APPROVED', 'CHANGES_REQUESTED')",
            name="ck_report_reviews_decision",
        ),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["report_id"], ["investigation_reports.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["report_id", "case_id"],
            ["investigation_reports.id", "investigation_reports.case_id"],
            ondelete="RESTRICT",
            name="fk_report_reviews_report_case",
        ),
        sa.ForeignKeyConstraint(["reviewer_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["version_id"], ["investigation_report_versions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["version_id", "case_id"],
            ["investigation_report_versions.id", "investigation_report_versions.case_id"],
            ondelete="RESTRICT",
            name="fk_report_reviews_version_case",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_report_reviews_report_reviewed",
        "report_reviews",
        ["report_id", sa.literal_column("reviewed_at DESC")],
        unique=False,
    )

    # 3. Append-only triggers reusing public.fn_prevent_append_only_mutation()
    for tbl in (
        "correlation_reviews",
        "task_history_events",
        "case_insights_snapshots",
        "investigation_report_versions",
        "report_reviews",
    ):
        op.execute(
            f"""
            CREATE TRIGGER trg_{tbl}_append_only
            BEFORE UPDATE OR DELETE ON public.{tbl}
            FOR EACH ROW
            EXECUTE FUNCTION public.fn_prevent_append_only_mutation()
            """
        )


def downgrade() -> None:
    """Downgrade schema by removing Batch 4 triggers, tables, and sequences."""
    for tbl in (
        "report_reviews",
        "investigation_report_versions",
        "case_insights_snapshots",
        "task_history_events",
        "correlation_reviews",
    ):
        op.execute(f"DROP TRIGGER IF EXISTS trg_{tbl}_append_only ON public.{tbl}")

    op.drop_index("ix_report_reviews_report_reviewed", table_name="report_reviews")
    op.drop_table("report_reviews")

    op.drop_index("ix_report_versions_report_ver", table_name="investigation_report_versions")
    op.drop_table("investigation_report_versions")

    op.drop_index("ix_investigation_reports_case_active", table_name="investigation_reports")
    op.drop_table("investigation_reports")

    op.drop_index("ix_case_insights_case_created", table_name="case_insights_snapshots")
    op.drop_table("case_insights_snapshots")

    op.drop_index("ix_timeline_events_case_ts", table_name="timeline_events")
    op.drop_table("timeline_events")

    op.drop_index("ix_task_history_events_task_occurred", table_name="task_history_events")
    op.drop_table("task_history_events")

    op.drop_index("ix_task_comments_task_created", table_name="task_comments")
    op.drop_table("task_comments")

    op.drop_index("ix_investigation_tasks_case_status_active", table_name="investigation_tasks")
    op.drop_table("investigation_tasks")

    op.drop_index("ix_correlation_reviews_corr_reviewed", table_name="correlation_reviews")
    op.drop_table("correlation_reviews")

    op.drop_index("ix_evidence_correlations_entities", table_name="evidence_correlations")
    op.drop_index("ix_evidence_correlations_case_active", table_name="evidence_correlations")
    op.drop_table("evidence_correlations")

    for seq_name in ("seq_report_code", "seq_task_code", "seq_correlation_code"):
        op.execute(f"DROP SEQUENCE IF EXISTS public.{seq_name}")
