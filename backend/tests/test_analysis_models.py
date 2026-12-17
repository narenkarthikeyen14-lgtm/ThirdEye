"""Unit tests for Batch 3 AI Analysis, Derivative, and Review ORM models."""

from __future__ import annotations

import sys
import unittest
import uuid
from pathlib import Path

from sqlalchemy.orm import configure_mappers

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import app.models  # noqa: F401
from app.models.analysis import AiAnalysisRecord, AnalysisDerivative, AnalysisReview


class TestAnalysisModels(unittest.TestCase):
    """Verify Batch 3 analysis ORM mappers, constraints, and column metadata."""

    def test_mappers_configure_cleanly(self) -> None:
        configure_mappers()
        self.assertEqual(AiAnalysisRecord.__tablename__, "ai_analysis_records")
        self.assertEqual(AnalysisDerivative.__tablename__, "analysis_derivatives")
        self.assertEqual(AnalysisReview.__tablename__, "analysis_reviews")

    def test_ai_analysis_record_columns_and_constraints(self) -> None:
        cols = set(AiAnalysisRecord.__table__.columns.keys())
        expected = {
            "id",
            "analysis_code",
            "modality",
            "case_id",
            "evidence_id",
            "source_filename",
            "source_sha256",
            "file_size_bytes",
            "duration_seconds",
            "dimensions_json",
            "roi_json",
            "enhancements_json",
            "ai_inference_mode",
            "model_version",
            "processing_status",
            "processing_error",
            "preliminary_results_json",
            "review_status",
            "created_by_id",
            "deleted_at",
            "deleted_by_id",
            "created_at",
            "updated_at",
        }
        self.assertTrue(expected.issubset(cols))

        constraint_names = {c.name for c in AiAnalysisRecord.__table__.constraints}
        for name in (
            "ck_ai_analysis_records_modality",
            "ck_ai_analysis_records_inference_mode",
            "ck_ai_analysis_records_processing_status",
            "ck_ai_analysis_records_review_status",
            "ck_ai_analysis_records_positive_size",
            "ck_ai_analysis_records_nonneg_duration",
            "ck_ai_analysis_records_sha256_hex",
            "ck_ai_analysis_records_soft_delete_pair",
            "fk_ai_analysis_records_evidence_case",
        ):
            self.assertIn(name, constraint_names)

    def test_analysis_derivative_includes_four_storage_integrity_fields(self) -> None:
        cols = set(AnalysisDerivative.__table__.columns.keys())
        for col in ("storage_backend", "sha256_hash", "file_size_bytes", "mime_type"):
            self.assertIn(col, cols)

        constraint_names = {c.name for c in AnalysisDerivative.__table__.constraints}
        self.assertIn("ck_analysis_derivatives_binary_metadata", constraint_names)
        self.assertIn("ck_analysis_derivatives_sha256_hex", constraint_names)
        self.assertIn("ck_analysis_derivatives_positive_size", constraint_names)

        idx_names = {idx.name for idx in AnalysisDerivative.__table__.indexes}
        self.assertIn("uq_analysis_derivatives_object_key", idx_names)

    def test_analysis_review_fields_and_fk_restrict(self) -> None:
        cols = set(AnalysisReview.__table__.columns.keys())
        self.assertEqual(
            cols,
            {
                "id",
                "analysis_id",
                "reviewer_id",
                "review_status",
                "observations",
                "comments",
                "reviewed_at",
            },
        )
        for fk in AnalysisReview.__table__.foreign_keys:
            self.assertEqual(fk.ondelete, "RESTRICT")

    def test_instantiation_accepts_expected_fields(self) -> None:
        rec = AiAnalysisRecord(
            analysis_code="TE-IMG-0001",
            modality="Image",
            case_id=uuid.uuid4(),
            evidence_id=uuid.uuid4(),
            source_filename="scene.png",
            source_sha256="a" * 64,
            file_size_bytes=1024,
            ai_inference_mode="SIMULATED_DEMO",
            processing_status="Queued",
            review_status="Pending Review",
            created_by_id=uuid.uuid4(),
        )
        self.assertEqual(rec.modality, "Image")
        self.assertEqual(rec.processing_status, "Queued")


if __name__ == "__main__":
    unittest.main()
