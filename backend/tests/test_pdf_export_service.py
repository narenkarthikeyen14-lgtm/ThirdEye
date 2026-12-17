"""Unit tests for Task 7.4 PDF export service, sanitization, and error handling."""

from __future__ import annotations

import hashlib
import tempfile
import unittest
import uuid
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.core.storage import LocalVaultStorageBackend
from app.services.report_service import (
    ReportArtifactMissingError,
    ReportIntegrityError,
    ReportRenderError,
    ReportValidationError,
    _build_pdf_bytes_for_content,
    _safe_pdf_filename,
    _sanitize_content_for_viewer,
    _viewer_requires_biometric_redaction,
    export_report_version_pdf,
)


def _fake_auth_ctx(*perms: str) -> SimpleNamespace:
    return SimpleNamespace(
        user=SimpleNamespace(id=uuid.uuid4(), account_status="Active"),
        roles=frozenset({"Investigator"}),
        permissions=frozenset(perms),
    )


class TestPdfExportServiceUnit(unittest.TestCase):
    def test_safe_pdf_filename_sanitizes_characters(self) -> None:
        self.assertEqual(_safe_pdf_filename("TE-RPT-0001", 2), "TE-RPT-0001-v2.pdf")
        self.assertEqual(_safe_pdf_filename("../bad/code", 1), "bad_code-v1.pdf")

    def test_indirect_biometric_redaction_detection_and_sanitization(self) -> None:
        content = {
            "template_id": "COMPREHENSIVE_FORENSIC",
            "fingerprints": [{"fingerprint_code": "TE-FP-0001"}],
            "dna_records": [{"dna_code": "TE-DNA-0001"}],
            "correlations": [
                {
                    "correlation_code": "TE-COR-0001",
                    "source_entity_type": "FINGERPRINT_RECORD",
                    "target_entity_type": "EVIDENCE_ITEM",
                    "summary": "Latent print TE-FP-0001",
                },
                {
                    "correlation_code": "TE-COR-0002",
                    "source_entity_type": "EVIDENCE_ITEM",
                    "target_entity_type": "AI_ANALYSIS",
                    "summary": "Scene object correlation",
                },
            ],
            "timeline_events": [
                {"event_type": "DNA_RECORD", "title": "DNA sample TE-DNA-0001 logged"},
                {"event_type": "EVIDENCE_UPLOADED", "title": "Photo uploaded"},
            ],
            "sections": [
                {"key": "fingerprint_examination", "title": "Fingerprint"},
                {"key": "dna_records_and_lab_reports", "title": "DNA"},
                {"key": "evidence_correlations", "title": "Correlations"},
            ],
        }

        ctx_both = _fake_auth_ctx("reports:generate", "biometrics:fingerprint", "biometrics:dna")
        self.assertFalse(_viewer_requires_biometric_redaction(content, auth_ctx=ctx_both))

        ctx_fp_only = _fake_auth_ctx("reports:generate", "biometrics:fingerprint")
        self.assertTrue(_viewer_requires_biometric_redaction(content, auth_ctx=ctx_fp_only))
        san_fp = _sanitize_content_for_viewer(content, auth_ctx=ctx_fp_only)
        self.assertIn("fingerprints", san_fp)
        self.assertNotIn("dna_records", san_fp)
        self.assertEqual(len(san_fp["correlations"]), 2)
        self.assertEqual(len(san_fp["timeline_events"]), 1)

        ctx_none = _fake_auth_ctx("reports:generate")
        self.assertTrue(_viewer_requires_biometric_redaction(content, auth_ctx=ctx_none))
        san_none = _sanitize_content_for_viewer(content, auth_ctx=ctx_none)
        self.assertNotIn("fingerprints", san_none)
        self.assertNotIn("dna_records", san_none)
        self.assertEqual([c["correlation_code"] for c in san_none["correlations"]], ["TE-COR-0002"])
        self.assertEqual([s["key"] for s in san_none["sections"]], ["evidence_correlations"])

    def test_invalid_template_or_render_failure_raises_safe_errors(self) -> None:
        now = datetime.now(timezone.utc)
        with self.assertRaises(ReportValidationError):
            _build_pdf_bytes_for_content(
                {"template_id": "NONEXISTENT_TEMPLATE"},
                report_code="TE-RPT-0001",
                title="Test",
                status="DRAFT",
                version_number=1,
                created_at=now,
            )

        with patch(
            "app.services.report_service.render_forensic_report_pdf",
            side_effect=RuntimeError("boom /internal/secret/path"),
        ):
            with self.assertRaises(ReportRenderError) as ctx:
                _build_pdf_bytes_for_content(
                    {"template_id": "COMPREHENSIVE_FORENSIC"},
                    report_code="TE-RPT-0001",
                    title="Test",
                    status="DRAFT",
                    version_number=1,
                    created_at=now,
                )
            self.assertNotIn("/internal/secret/path", str(ctx.exception))

    def test_canonical_missing_and_corrupted_artifact_errors(self) -> None:
        with tempfile.TemporaryDirectory(prefix="te_unit_pdf_") as tmp:
            vault = LocalVaultStorageBackend(Path(tmp))
            case_id = uuid.uuid4()
            rpt_id = uuid.uuid4()
            ver_id = uuid.uuid4()
            key = f"reports/{case_id}/{rpt_id}/{ver_id}.pdf"
            good_bytes = b"%PDF-1.4\n%good\n"
            good_sha = hashlib.sha256(good_bytes).hexdigest()

            ver = SimpleNamespace(
                id=ver_id,
                report_id=rpt_id,
                case_id=case_id,
                version_number=1,
                content_json={"template_id": "COMPREHENSIVE_FORENSIC"},
                artifact_storage_key=key,
                artifact_sha256=good_sha,
                created_by_id=uuid.uuid4(),
                created_at=datetime.now(timezone.utc),
            )
            rpt = SimpleNamespace(
                id=rpt_id,
                report_code="TE-RPT-0001",
                case_id=case_id,
                title="Unit Test Report",
                status="DRAFT",
                versions=[ver],
            )
            db = MagicMock()
            ctx = _fake_auth_ctx("reports:generate")

            with patch(
                "app.services.report_service._resolve_accessible_report_and_version",
                return_value=(rpt, ver),
            ):
                # Missing artifact -> ReportArtifactMissingError
                with self.assertRaises(ReportArtifactMissingError):
                    export_report_version_pdf(
                        db,
                        report_id=rpt_id,
                        version_id=ver_id,
                        storage=vault,
                        auth_ctx=ctx,
                    )

                # Write corrupted bytes -> ReportIntegrityError
                target = vault.resolve_safe_path(key)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(b"%PDF-1.4\n%corrupted\n")
                with self.assertRaises(ReportIntegrityError):
                    export_report_version_pdf(
                        db,
                        report_id=rpt_id,
                        version_id=ver_id,
                        storage=vault,
                        auth_ctx=ctx,
                    )
                self.assertEqual(ver.artifact_sha256, good_sha)


if __name__ == "__main__":
    unittest.main()
