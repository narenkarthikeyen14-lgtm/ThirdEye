"""Isolated PostgreSQL verification tests for Batch 4 (Phase 6, Task 6.2).

Strictly targets `thirdeye_test_db` via `THIRDEYE_TEST_DATABASE_URL`.
Never connects to or modifies `thirdeye_db`.
"""

from __future__ import annotations

import os
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.parse import urlsplit

from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.orm import Session, sessionmaker

from app.models.case import Case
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
from app.models.user import User

EXPECTED_TEST_DB_NAME = "thirdeye_test_db"

BATCH4_TABLES = (
    "evidence_correlations",
    "correlation_reviews",
    "investigation_tasks",
    "task_comments",
    "task_history_events",
    "timeline_events",
    "case_insights_snapshots",
    "investigation_reports",
    "investigation_report_versions",
    "report_reviews",
)

APPEND_ONLY_BATCH4_TABLES = (
    "correlation_reviews",
    "task_history_events",
    "case_insights_snapshots",
    "investigation_report_versions",
    "report_reviews",
)


def _get_validated_test_database_url() -> str:
    raw_url = (os.environ.get("THIRDEYE_TEST_DATABASE_URL") or "").strip()
    if not raw_url:
        raise RuntimeError("THIRDEYE_TEST_DATABASE_URL is required.")
    parsed = urlsplit(raw_url)
    db_name = parsed.path.lstrip("/")
    if not parsed.scheme.startswith("postgresql") or db_name != EXPECTED_TEST_DB_NAME:
        raise RuntimeError(f"Refusing to run against non-test DB '{db_name}'.")
    return raw_url


def _assert_live_test_database(db: Session) -> None:
    current_db = db.execute(text("SELECT current_database()")).scalar_one()
    if current_db != EXPECTED_TEST_DB_NAME:
        raise RuntimeError(f"Expected {EXPECTED_TEST_DB_NAME}, got {current_db}.")


class Batch4PostgresTests(unittest.TestCase):
    engine = None
    TestSessionLocal = None

    @classmethod
    def setUpClass(cls) -> None:
        url = _get_validated_test_database_url()
        cls.engine = create_engine(url, pool_pre_ping=True, echo=False)
        cls.TestSessionLocal = sessionmaker(
            bind=cls.engine,
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
            class_=Session,
        )
        with cls.TestSessionLocal() as db:
            _assert_live_test_database(db)

    @classmethod
    def tearDownClass(cls) -> None:
        if cls.engine is not None:
            cls.engine.dispose()

    def setUp(self) -> None:
        assert self.TestSessionLocal is not None
        tag = uuid.uuid4().hex[:8]
        with self.TestSessionLocal() as db:
            _assert_live_test_database(db)
            self.user = User(
                id=uuid.uuid4(),
                investigator_code=f"B4-{tag[:5]}",
                full_name="Batch4 Tester",
                official_email=f"b4_{tag}@thirdeye-forensics.com",
                password_hash="not-used",
                department="Forensics",
                account_status="Active",
            )
            db.add(self.user)
            db.flush()

            seq1 = db.execute(text("SELECT nextval('public.seq_case_code')")).scalar_one()
            seq2 = db.execute(text("SELECT nextval('public.seq_case_code')")).scalar_one()
            self.case_a = Case(
                id=uuid.uuid4(),
                case_code=f"TE-2026-{seq1:04d}",
                title=f"Batch4 Case A {tag}",
                category="Cybercrime",
                priority="High",
                status="Open",
                incident_date=datetime(2026, 12, 16, tzinfo=timezone.utc).date(),
                incident_location="Lab",
                district="Test",
                state="Karnataka",
                description="Batch 4 test case A",
                lead_investigator_id=self.user.id,
            )
            self.case_b = Case(
                id=uuid.uuid4(),
                case_code=f"TE-2026-{seq2:04d}",
                title=f"Batch4 Case B {tag}",
                category="Cybercrime",
                priority="Medium",
                status="Open",
                incident_date=datetime(2026, 12, 16, tzinfo=timezone.utc).date(),
                incident_location="Lab",
                district="Test",
                state="Karnataka",
                description="Batch 4 test case B",
                lead_investigator_id=self.user.id,
            )
            db.add_all([self.case_a, self.case_b])
            db.commit()

    def test_01_all_10_tables_and_triggers_exist(self) -> None:
        assert self.TestSessionLocal is not None
        with self.TestSessionLocal() as db:
            rows = db.execute(
                text(
                    "SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema = 'public' AND table_name = ANY(:names)"
                ),
                {"names": list(BATCH4_TABLES)},
            ).scalars().all()
            self.assertEqual(set(rows), set(BATCH4_TABLES))

            triggers = db.execute(
                text(
                    "SELECT event_object_table FROM information_schema.triggers "
                    "WHERE trigger_schema = 'public' AND event_object_table = ANY(:names)"
                ),
                {"names": list(APPEND_ONLY_BATCH4_TABLES)},
            ).scalars().all()
            self.assertEqual(set(triggers), set(APPEND_ONLY_BATCH4_TABLES))

    def test_02_orm_relationships_unique_constraints_and_cross_case_fks(self) -> None:
        assert self.TestSessionLocal is not None
        with self.TestSessionLocal() as db:
            seq_cor = db.execute(text("SELECT nextval('public.seq_correlation_code')")).scalar_one()
            corr = EvidenceCorrelation(
                correlation_code=f"TE-COR-{seq_cor:04d}",
                case_id=self.case_a.id,
                source_entity_type="EVIDENCE",
                source_entity_id=uuid.uuid4(),
                target_entity_type="AI_ANALYSIS",
                target_entity_id=uuid.uuid4(),
                correlation_type="TEMPORAL_PROXIMITY",
                source_origin="SYSTEM_SUGGESTED",
                rationale="Timestamps within 5s window.",
                confidence_score=0.75,
                created_by_id=self.user.id,
            )
            db.add(corr)
            db.flush()

            rev = CorrelationReview(
                correlation_id=corr.id,
                case_id=self.case_a.id,
                reviewer_id=self.user.id,
                review_decision="ACCEPTED",
                rationale="Confirmed relevant to timeline.",
            )
            db.add(rev)

            seq_task = db.execute(text("SELECT nextval('public.seq_task_code')")).scalar_one()
            task = InvestigationTask(
                task_code=f"TE-TASK-{seq_task:04d}",
                case_id=self.case_a.id,
                title="Verify CCTV hash",
                priority="HIGH",
                status="TODO",
                assignee_id=self.user.id,
                created_by_id=self.user.id,
            )
            db.add(task)
            db.flush()

            comment = TaskComment(
                task_id=task.id,
                case_id=self.case_a.id,
                author_id=self.user.id,
                content="Starting hash check.",
            )
            hist = TaskHistoryEvent(
                task_id=task.id,
                case_id=self.case_a.id,
                actor_id=self.user.id,
                event_type="TASK_CREATED",
                previous_value_json=None,
                new_value_json={"status": "TODO"},
            )
            tl = TimelineEvent(
                case_id=self.case_a.id,
                source_entity_type="TASK",
                source_entity_id=task.id,
                event_type="TASK_CREATED",
                event_timestamp=datetime.now(timezone.utc),
                display_summary="Task created",
                provenance_json={"source": "batch4_test"},
                created_by_id=self.user.id,
            )
            insight = CaseInsightsSnapshot(
                case_id=self.case_a.id,
                insight_category="CASE_COMPLETENESS",
                source_origin="SYSTEM_GENERATED",
                insight_data_json={"open_tasks": 1},
                provenance_json={"generator": "test"},
                uncertainty_statement="Preliminary completeness summary requiring human review.",
                created_by_id=self.user.id,
            )

            seq_rpt = db.execute(text("SELECT nextval('public.seq_report_code')")).scalar_one()
            report = InvestigationReport(
                report_code=f"TE-RPT-{seq_rpt:04d}",
                case_id=self.case_a.id,
                title="Initial Case Report",
                status="DRAFT",
                created_by_id=self.user.id,
            )
            db.add(report)
            db.flush()

            ver = InvestigationReportVersion(
                report_id=report.id,
                case_id=self.case_a.id,
                version_number=1,
                content_json={"summary": "Draft v1"},
                created_by_id=self.user.id,
            )
            db.add(ver)
            db.flush()

            rpt_rev = ReportReview(
                report_id=report.id,
                case_id=self.case_a.id,
                version_id=ver.id,
                reviewer_id=self.user.id,
                review_decision="APPROVED",
                rationale="Accurate draft.",
            )
            db.add_all([comment, hist, tl, insight, rpt_rev])
            db.commit()

            # Verify ORM relationships
            db.refresh(corr)
            db.refresh(task)
            db.refresh(report)
            db.refresh(ver)
            self.assertEqual(len(corr.reviews), 1)
            self.assertEqual(len(task.comments), 1)
            self.assertEqual(len(task.history_events), 1)
            self.assertEqual(len(report.versions), 1)
            self.assertEqual(len(ver.reviews), 1)

            # Verify duplicate version_number rejected
            db.add(
                InvestigationReportVersion(
                    report_id=report.id,
                    case_id=self.case_a.id,
                    version_number=1,
                    content_json={"summary": "Duplicate"},
                    created_by_id=self.user.id,
                )
            )
            with self.assertRaises(IntegrityError):
                db.commit()
            db.rollback()

            # Verify cross-case FK enforcement on child tables
            db.add(
                CorrelationReview(
                    correlation_id=corr.id,
                    case_id=self.case_b.id,
                    reviewer_id=self.user.id,
                    review_decision="ACCEPTED",
                    rationale="Cross-case attempt",
                )
            )
            with self.assertRaises(IntegrityError):
                db.commit()
            db.rollback()

            db.add(
                TaskComment(
                    task_id=task.id,
                    case_id=self.case_b.id,
                    author_id=self.user.id,
                    content="Cross-case comment",
                )
            )
            with self.assertRaises(IntegrityError):
                db.commit()
            db.rollback()

            db.add(
                InvestigationReportVersion(
                    report_id=report.id,
                    case_id=self.case_b.id,
                    version_number=2,
                    content_json={"summary": "Cross-case version"},
                    created_by_id=self.user.id,
                )
            )
            with self.assertRaises(IntegrityError):
                db.commit()
            db.rollback()

    def test_03_append_only_privileges_and_runtime_grants(self) -> None:
        assert self.TestSessionLocal is not None
        with self.TestSessionLocal() as db:
            # Verify thirdeye_app has SELECT, INSERT (and NO UPDATE/DELETE) on append-only tables
            for tbl in APPEND_ONLY_BATCH4_TABLES:
                can_upd = db.execute(
                    text("SELECT has_table_privilege('thirdeye_app', :t, 'UPDATE')"),
                    {"t": f"public.{tbl}"},
                ).scalar_one()
                can_del = db.execute(
                    text("SELECT has_table_privilege('thirdeye_app', :t, 'DELETE')"),
                    {"t": f"public.{tbl}"},
                ).scalar_one()
                can_ins = db.execute(
                    text("SELECT has_table_privilege('thirdeye_app', :t, 'INSERT')"),
                    {"t": f"public.{tbl}"},
                ).scalar_one()
                self.assertFalse(can_upd, f"{tbl} must not grant UPDATE to thirdeye_app")
                self.assertFalse(can_del, f"{tbl} must not grant DELETE to thirdeye_app")
                self.assertTrue(can_ins, f"{tbl} must grant INSERT to thirdeye_app")

            # Attempting UPDATE via runtime role fails
            with self.assertRaises(ProgrammingError):
                db.execute(text("UPDATE public.correlation_reviews SET rationale = 'tamper'"))
            db.rollback()

            with self.assertRaises(ProgrammingError):
                db.execute(text("DELETE FROM public.report_reviews"))
            db.rollback()

    def test_04_concurrent_business_code_sequence_allocation(self) -> None:
        assert self.TestSessionLocal is not None

        def _alloc(seq_name: str) -> int:
            assert self.TestSessionLocal is not None
            with self.TestSessionLocal() as s:
                return int(s.execute(text(f"SELECT nextval('public.{seq_name}')")).scalar_one())

        for seq in ("seq_correlation_code", "seq_task_code", "seq_report_code"):
            with ThreadPoolExecutor(max_workers=4) as pool:
                vals = list(pool.map(lambda _: _alloc(seq), range(8)))
            self.assertEqual(len(set(vals)), 8)
            self.assertGreaterEqual(min(vals), 1)
            self.assertEqual(max(vals) - min(vals), 7)


if __name__ == "__main__":
    unittest.main()
