"""Unit tests for Batch 3 Fingerprint and DNA Biometric ORM models."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

from sqlalchemy.orm import configure_mappers

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import app.models  # noqa: F401
from app.models.biometrics import (
    DnaLabReport,
    DnaManualComparison,
    DnaProfile,
    DnaRecord,
    FingerprintComparison,
    FingerprintRecord,
)


class TestBiometricsModels(unittest.TestCase):
    """Verify Batch 3 biometric ORM mappers, storage pairing, and cross-case FKs."""

    def test_mappers_configure_cleanly(self) -> None:
        configure_mappers()
        self.assertEqual(FingerprintRecord.__tablename__, "fingerprint_records")
        self.assertEqual(FingerprintComparison.__tablename__, "fingerprint_comparisons")
        self.assertEqual(DnaRecord.__tablename__, "dna_records")
        self.assertEqual(DnaLabReport.__tablename__, "dna_lab_reports")
        self.assertEqual(DnaProfile.__tablename__, "dna_profiles")
        self.assertEqual(DnaManualComparison.__tablename__, "dna_manual_comparisons")

    def test_fingerprint_storage_integrity_and_cross_case_constraints(self) -> None:
        fp_constraints = {c.name for c in FingerprintRecord.__table__.constraints}
        for name in (
            "ck_fingerprint_records_image_pair",
            "ck_fingerprint_records_doc_pair",
            "ck_fingerprint_records_backend_pair",
            "ck_fingerprint_records_soft_delete_pair",
            "uq_fingerprint_records_id_case_id",
            "fk_fingerprint_records_evidence_case",
        ):
            self.assertIn(name, fp_constraints)

        cmp_constraints = {c.name for c in FingerprintComparison.__table__.constraints}
        for name in (
            "ck_fingerprint_comparisons_distinct_records",
            "fk_fingerprint_comparisons_record_a_case",
            "fk_fingerprint_comparisons_record_b_case",
        ):
            self.assertIn(name, cmp_constraints)

    def test_dna_cross_case_and_self_comparison_constraints(self) -> None:
        dna_rec_constraints = {c.name for c in DnaRecord.__table__.constraints}
        self.assertIn("uq_dna_records_id_case_id", dna_rec_constraints)
        self.assertIn("fk_dna_records_evidence_case", dna_rec_constraints)

        rep_constraints = {c.name for c in DnaLabReport.__table__.constraints}
        self.assertIn("uq_dna_lab_reports_id_case_id", rep_constraints)
        self.assertIn("uq_dna_lab_reports_id_rec_case", rep_constraints)
        self.assertIn("fk_dna_lab_reports_record_case", rep_constraints)

        prof_constraints = {c.name for c in DnaProfile.__table__.constraints}
        self.assertIn("uq_dna_profiles_id_case_id", prof_constraints)
        self.assertIn("fk_dna_profiles_record_case", prof_constraints)
        self.assertIn("fk_dna_profiles_report_record_case", prof_constraints)

        cmp_constraints = {c.name for c in DnaManualComparison.__table__.constraints}
        self.assertIn("ck_dna_manual_comparisons_distinct_profiles", cmp_constraints)
        self.assertIn("fk_dna_manual_comparisons_profile_a_case", cmp_constraints)
        self.assertIn("fk_dna_manual_comparisons_profile_b_case", cmp_constraints)


if __name__ == "__main__":
    unittest.main()
