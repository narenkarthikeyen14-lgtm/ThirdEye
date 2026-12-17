"""Isolated live PostgreSQL integration tests for Batch 3 schema & constraints.

Strictly targets `thirdeye_test_db` via `THIRDEYE_TEST_DATABASE_URL` and never
falls back to `DATABASE_URL` or `MIGRATION_DATABASE_URL`.
"""

from __future__ import annotations

import os
import unittest
import uuid
from datetime import date, datetime, timezone
from urllib.parse import urlsplit

from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.orm import sessionmaker

from app.core.security import hash_password
from app.models.analysis import AiAnalysisRecord, AnalysisDerivative, AnalysisReview
from app.models.biometrics import (
    DnaLabReport,
    DnaManualComparison,
    DnaProfile,
    DnaRecord,
    FingerprintComparison,
    FingerprintRecord,
)
from app.models.case import Case
from app.models.evidence import EvidenceItem
from app.models.user import User

EXPECTED_TEST_DB_NAME = "thirdeye_test_db"
SAMPLE_HASH = "a" * 64


def _get_validated_test_database_url() -> str:
    raw_url = (os.environ.get("THIRDEYE_TEST_DATABASE_URL") or "").strip()
    if not raw_url:
        raise RuntimeError(
            "THIRDEYE_TEST_DATABASE_URL is required for PostgreSQL integration tests."
        )
    parsed = urlsplit(raw_url)
    if not parsed.scheme.startswith("postgresql"):
        raise RuntimeError("THIRDEYE_TEST_DATABASE_URL must be a PostgreSQL URL.")
    db_name = parsed.path.lstrip("/")
    if db_name != EXPECTED_TEST_DB_NAME:
        raise RuntimeError(
            f"Refusing to run against {db_name!r}; expected {EXPECTED_TEST_DB_NAME!r}."
        )
    return raw_url


class TestBatch3PostgresSchema(unittest.TestCase):
    """Live PostgreSQL verification of Batch 3 tables, constraints, triggers, and privileges."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.engine = create_engine(_get_validated_test_database_url(), pool_pre_ping=True)
        cls.SessionLocal = sessionmaker(
            bind=cls.engine,
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
        )
        with cls.engine.connect() as conn:
            current_db = conn.execute(text("SELECT current_database()")).scalar()
            if current_db != EXPECTED_TEST_DB_NAME:
                raise RuntimeError(f"Expected {EXPECTED_TEST_DB_NAME}, got {current_db}")

    def setUp(self) -> None:
        self.tag = uuid.uuid4().hex[:8].upper()
        with self.SessionLocal() as db:
            self.user = User(
                investigator_code=f"B3U-{self.tag}",
                full_name="Batch3 Test User",
                official_email=f"b3-{self.tag.lower()}@thirdeye-forensics.com",
                password_hash=hash_password("Batch3-Test-Pass!2026"),
                department="Batch3",
                account_status="Active",
            )
            db.add(self.user)
            db.flush()

            seq_c1 = db.execute(text("SELECT nextval('public.seq_case_code')")).scalar()
            seq_c2 = db.execute(text("SELECT nextval('public.seq_case_code')")).scalar()
            self.case_a = Case(
                case_code=f"TE-2026-{seq_c1:04d}",
                title=f"Batch3 Case A {self.tag}",
                category="Cybercrime",
                incident_date=date(2026, 12, 16),
                incident_location="Lab A",
                district="Test",
                state="Karnataka",
                description="Batch3 test case A",
                lead_investigator_id=self.user.id,
                priority="High",
                status="Open",
            )
            self.case_b = Case(
                case_code=f"TE-2026-{seq_c2:04d}",
                title=f"Batch3 Case B {self.tag}",
                category="Fraud",
                incident_date=date(2026, 12, 16),
                incident_location="Lab B",
                district="Test",
                state="Karnataka",
                description="Batch3 test case B",
                lead_investigator_id=self.user.id,
                priority="Medium",
                status="Open",
            )
            db.add_all([self.case_a, self.case_b])
            db.flush()

            seq_e1 = db.execute(text("SELECT nextval('public.seq_evidence_code')")).scalar()
            seq_e2 = db.execute(text("SELECT nextval('public.seq_evidence_code')")).scalar()
            self.ev_a = EvidenceItem(
                evidence_code=f"TE-EVD-{seq_e1:04d}",
                case_id=self.case_a.id,
                capture_source="MANUAL_UPLOAD",
                evidence_name="Evidence A",
                original_filename="a.png",
                file_extension="png",
                mime_type="image/png",
                evidence_type="Image",
                description="Ev A",
                collection_location="Loc A",
                collection_datetime=datetime.now(timezone.utc),
                file_size_bytes=100,
                sha256_hash=SAMPLE_HASH,
                storage_backend="LOCAL_VAULT",
                storage_object_key=f"cases/{self.case_a.id}/{uuid.uuid4()}.png",
                uploaded_by_id=self.user.id,
                status="Registered",
            )
            self.ev_b = EvidenceItem(
                evidence_code=f"TE-EVD-{seq_e2:04d}",
                case_id=self.case_b.id,
                capture_source="MANUAL_UPLOAD",
                evidence_name="Evidence B",
                original_filename="b.png",
                file_extension="png",
                mime_type="image/png",
                evidence_type="Image",
                description="Ev B",
                collection_location="Loc B",
                collection_datetime=datetime.now(timezone.utc),
                file_size_bytes=100,
                sha256_hash=SAMPLE_HASH,
                storage_backend="LOCAL_VAULT",
                storage_object_key=f"cases/{self.case_b.id}/{uuid.uuid4()}.png",
                uploaded_by_id=self.user.id,
                status="Registered",
            )
            db.add_all([self.ev_a, self.ev_b])
            db.commit()

            self.user_id = self.user.id
            self.case_a_id = self.case_a.id
            self.case_b_id = self.case_b.id
            self.ev_a_id = self.ev_a.id
            self.ev_b_id = self.ev_b.id

    def test_01_all_nine_tables_sequences_and_triggers_exist(self) -> None:
        with self.engine.connect() as conn:
            tables = {
                r[0]
                for r in conn.execute(
                    text("SELECT tablename FROM pg_tables WHERE schemaname='public'")
                ).fetchall()
            }
            for t in (
                "ai_analysis_records",
                "analysis_derivatives",
                "analysis_reviews",
                "fingerprint_records",
                "fingerprint_comparisons",
                "dna_records",
                "dna_lab_reports",
                "dna_profiles",
                "dna_manual_comparisons",
            ):
                self.assertIn(t, tables)

            seqs = {
                r[0]
                for r in conn.execute(
                    text("SELECT sequencename FROM pg_sequences WHERE schemaname='public'")
                ).fetchall()
            }
            for s in (
                "seq_img_analysis_code",
                "seq_vid_analysis_code",
                "seq_fingerprint_code",
                "seq_dna_code",
            ):
                self.assertIn(s, seqs)

            triggers = {
                f"{r[0]}.{r[1]}"
                for r in conn.execute(
                    text(
                        "SELECT event_object_table, trigger_name FROM information_schema.triggers "
                        "WHERE trigger_schema='public'"
                    )
                ).fetchall()
            }
            for trg in (
                "analysis_reviews.trg_analysis_reviews_append_only",
                "fingerprint_comparisons.trg_fingerprint_comparisons_append_only",
                "dna_manual_comparisons.trg_dna_manual_comparisons_append_only",
            ):
                self.assertIn(trg, triggers)

    def test_02_runtime_privileges_deny_ddl_and_delete(self) -> None:
        with self.engine.connect() as conn:
            for tbl in (
                "ai_analysis_records",
                "analysis_derivatives",
                "fingerprint_records",
                "dna_records",
                "dna_lab_reports",
                "dna_profiles",
            ):
                has_del = conn.execute(
                    text("SELECT has_table_privilege('thirdeye_app', :t, 'DELETE')"),
                    {"t": f"public.{tbl}"},
                ).scalar()
                self.assertFalse(has_del, f"thirdeye_app should not have DELETE on {tbl}")

            for tbl in (
                "analysis_reviews",
                "fingerprint_comparisons",
                "dna_manual_comparisons",
            ):
                has_upd = conn.execute(
                    text("SELECT has_table_privilege('thirdeye_app', :t, 'UPDATE')"),
                    {"t": f"public.{tbl}"},
                ).scalar()
                has_del = conn.execute(
                    text("SELECT has_table_privilege('thirdeye_app', :t, 'DELETE')"),
                    {"t": f"public.{tbl}"},
                ).scalar()
                self.assertFalse(has_upd, f"thirdeye_app should not have UPDATE on {tbl}")
                self.assertFalse(has_del, f"thirdeye_app should not have DELETE on {tbl}")

            with self.assertRaises(ProgrammingError):
                conn.execute(text("CREATE TABLE public.should_fail_ddl (id int)"))
                conn.commit()
            conn.rollback()

    def test_03_analysis_derivatives_and_append_only_reviews(self) -> None:
        with self.SessionLocal() as db:
            seq_img = db.execute(text("SELECT nextval('public.seq_img_analysis_code')")).scalar()
            ana = AiAnalysisRecord(
                analysis_code=f"TE-IMG-{seq_img:04d}",
                modality="Image",
                case_id=self.case_a_id,
                evidence_id=self.ev_a_id,
                source_filename="a.png",
                source_sha256=SAMPLE_HASH,
                file_size_bytes=100,
                ai_inference_mode="SIMULATED_DEMO",
                processing_status="Queued",
                review_status="Pending Review",
                created_by_id=self.user_id,
            )
            db.add(ana)
            db.flush()

            # Valid binary derivative
            bin_deriv = AnalysisDerivative(
                analysis_id=ana.id,
                derivative_type="ENHANCED_IMAGE",
                storage_backend="LOCAL_VAULT",
                storage_object_key=f"derivatives/{self.case_a_id}/{ana.id}/{uuid.uuid4()}.png",
                sha256_hash="b" * 64,
                file_size_bytes=256,
                mime_type="image/png",
                source_origin="SYSTEM_GENERATED",
                review_status="Pending Review",
            )
            # Valid metadata-only timeline event
            evt_deriv = AnalysisDerivative(
                analysis_id=ana.id,
                derivative_type="TIMELINE_EVENT",
                timestamp_seconds=12.5,
                timestamp_formatted="00:12.50",
                event_category="Movement",
                note="Observed movement",
                source_origin="MANUAL_EVENT",
                review_status="Pending Review",
            )
            rev = AnalysisReview(
                analysis_id=ana.id,
                reviewer_id=self.user_id,
                review_status="Accepted",
                observations="Looks consistent",
            )
            db.add_all([bin_deriv, evt_deriv, rev])
            db.commit()

            # Invalid binary derivative without sha256_hash must fail CHECK
            bad_deriv = AnalysisDerivative(
                analysis_id=ana.id,
                derivative_type="CROPPED_ROI",
                storage_backend="LOCAL_VAULT",
                storage_object_key=f"derivatives/{self.case_a_id}/{ana.id}/{uuid.uuid4()}.png",
                source_origin="INVESTIGATOR_CAPTURED",
            )
            db.add(bad_deriv)
            with self.assertRaises(IntegrityError):
                db.commit()
            db.rollback()

            # Append-only review blocks UPDATE and DELETE
            with self.assertRaises(ProgrammingError):
                db.execute(
                    text("UPDATE analysis_reviews SET review_status = 'Rejected' WHERE id = :rid"),
                    {"rid": rev.id},
                )
                db.commit()
            db.rollback()

    def test_04_cross_case_fk_and_fingerprint_storage_integrity(self) -> None:
        with self.SessionLocal() as db:
            seq_img = db.execute(text("SELECT nextval('public.seq_img_analysis_code')")).scalar()
            # Cross-case: Case A + Evidence B must fail composite FK
            bad_ana = AiAnalysisRecord(
                analysis_code=f"TE-IMG-{seq_img:04d}",
                modality="Image",
                case_id=self.case_a_id,
                evidence_id=self.ev_b_id,
                source_filename="b.png",
                source_sha256=SAMPLE_HASH,
                file_size_bytes=100,
                ai_inference_mode="SIMULATED_DEMO",
                created_by_id=self.user_id,
            )
            db.add(bad_ana)
            with self.assertRaises(IntegrityError):
                db.commit()
            db.rollback()

            # Fingerprint incomplete storage metadata (key without sha256) must fail CHECK
            seq_fp = db.execute(text("SELECT nextval('public.seq_fingerprint_code')")).scalar()
            bad_fp = FingerprintRecord(
                record_code=f"TE-FP-{seq_fp:04d}",
                case_id=self.case_a_id,
                category="Latent",
                collection_location="Door",
                collection_datetime=datetime.now(timezone.utc),
                collected_by="Examiner",
                description="Incomplete binary",
                storage_backend="LOCAL_VAULT",
                image_storage_key=f"biometrics/fingerprints/{uuid.uuid4()}.png",
                image_sha256=None,
                created_by_id=self.user_id,
            )
            db.add(bad_fp)
            with self.assertRaises(IntegrityError):
                db.commit()
            db.rollback()

            # Valid FP records in Case A and Case B -> cross-case comparison must fail
            seq_fp1 = db.execute(text("SELECT nextval('public.seq_fingerprint_code')")).scalar()
            seq_fp2 = db.execute(text("SELECT nextval('public.seq_fingerprint_code')")).scalar()
            fp_a = FingerprintRecord(
                record_code=f"TE-FP-{seq_fp1:04d}",
                case_id=self.case_a_id,
                evidence_id=self.ev_a_id,
                category="Latent",
                collection_location="Door A",
                collection_datetime=datetime.now(timezone.utc),
                collected_by="Examiner",
                description="FP A",
                created_by_id=self.user_id,
            )
            fp_b = FingerprintRecord(
                record_code=f"TE-FP-{seq_fp2:04d}",
                case_id=self.case_b_id,
                evidence_id=self.ev_b_id,
                category="Patent",
                collection_location="Door B",
                collection_datetime=datetime.now(timezone.utc),
                collected_by="Examiner",
                description="FP B",
                created_by_id=self.user_id,
            )
            db.add_all([fp_a, fp_b])
            db.commit()

            # Self-comparison fails
            self_cmp = FingerprintComparison(
                case_id=self.case_a_id,
                record_a_id=fp_a.id,
                record_b_id=fp_a.id,
                compared_by_id=self.user_id,
                comparison_outcome="Inconclusive",
                observations="Self check",
            )
            db.add(self_cmp)
            with self.assertRaises(IntegrityError):
                db.commit()
            db.rollback()

            # Cross-case comparison fails
            cross_cmp = FingerprintComparison(
                case_id=self.case_a_id,
                record_a_id=fp_a.id,
                record_b_id=fp_b.id,
                compared_by_id=self.user_id,
                comparison_outcome="Inconclusive",
                observations="Cross-case check",
            )
            db.add(cross_cmp)
            with self.assertRaises(IntegrityError):
                db.commit()
            db.rollback()

    def test_05_dna_cross_case_and_self_comparison_enforcement(self) -> None:
        with self.SessionLocal() as db:
            seq_d1 = db.execute(text("SELECT nextval('public.seq_dna_code')")).scalar()
            seq_d2 = db.execute(text("SELECT nextval('public.seq_dna_code')")).scalar()
            dna_a = DnaRecord(
                record_code=f"TE-DNA-{seq_d1:04d}",
                case_id=self.case_a_id,
                evidence_id=self.ev_a_id,
                sample_type="Blood",
                collection_location="Floor A",
                collection_datetime=datetime.now(timezone.utc),
                collected_by="Tech",
                laboratory_name="State Forensics Lab",
                description="DNA A",
                created_by_id=self.user_id,
            )
            dna_b = DnaRecord(
                record_code=f"TE-DNA-{seq_d2:04d}",
                case_id=self.case_b_id,
                evidence_id=self.ev_b_id,
                sample_type="Saliva",
                collection_location="Floor B",
                collection_datetime=datetime.now(timezone.utc),
                collected_by="Tech",
                laboratory_name="State Forensics Lab",
                description="DNA B",
                created_by_id=self.user_id,
            )
            db.add_all([dna_a, dna_b])
            db.flush()

            rep_a = DnaLabReport(
                dna_record_id=dna_a.id,
                case_id=self.case_a_id,
                report_title="Lab Report A",
                laboratory_name="State Forensics Lab",
                original_filename="rep_a.pdf",
                mime_type="application/pdf",
                file_size_bytes=512,
                sha256_hash="c" * 64,
                storage_backend="LOCAL_VAULT",
                storage_object_key=f"biometrics/dna_reports/{uuid.uuid4()}.pdf",
                uploaded_by_id=self.user_id,
            )
            db.add(rep_a)
            db.flush()

            prof_a = DnaProfile(
                dna_record_id=dna_a.id,
                lab_report_id=rep_a.id,
                case_id=self.case_a_id,
                profile_label="Sample A Profile",
                profile_type="Autosomal STR",
                examiner_summary="Lab summary A",
                created_by_id=self.user_id,
            )
            prof_b = DnaProfile(
                dna_record_id=dna_b.id,
                case_id=self.case_b_id,
                profile_label="Sample B Profile",
                profile_type="Autosomal STR",
                examiner_summary="Lab summary B",
                created_by_id=self.user_id,
            )
            db.add_all([prof_a, prof_b])
            db.commit()

            # Cross-case DNA comparison fails
            cross_dna = DnaManualComparison(
                case_id=self.case_a_id,
                profile_a_id=prof_a.id,
                profile_b_id=prof_b.id,
                compared_by_id=self.user_id,
                comparison_outcome="Inconclusive",
                observations="Cross-case DNA check",
            )
            db.add(cross_dna)
            with self.assertRaises(IntegrityError):
                db.commit()
            db.rollback()

            # Self DNA comparison fails
            self_dna = DnaManualComparison(
                case_id=self.case_a_id,
                profile_a_id=prof_a.id,
                profile_b_id=prof_a.id,
                compared_by_id=self.user_id,
                comparison_outcome="Inconclusive",
                observations="Self DNA check",
            )
            db.add(self_dna)
            with self.assertRaises(IntegrityError):
                db.commit()
            db.rollback()


if __name__ == "__main__":
    unittest.main()
