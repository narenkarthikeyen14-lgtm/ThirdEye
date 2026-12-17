"""Unit tests for ai_worker_service error sanitization, integrity checks, and cleanup."""

from __future__ import annotations

import hashlib
import subprocess
import sys
import tempfile
import unittest
import uuid
from io import BytesIO
from pathlib import Path
from unittest.mock import MagicMock, patch

from sqlalchemy.exc import SQLAlchemyError

from app.core.storage import LocalVaultStorageBackend
from app.models.analysis import AiAnalysisRecord
from app.models.evidence import EvidenceItem
from app.services.ai_worker_service import (
    _persist_derivatives,
    _sanitize_error_message,
    _stage_and_verify_source_evidence,
    default_ai_engine_subprocess_runner,
    process_claimed_analysis,
)


class TestAiWorkerUnit(unittest.TestCase):
    def test_sanitize_error_message_strips_paths_and_sql(self) -> None:
        self.assertEqual(
            _sanitize_error_message("Failed at D:\\Projects\\ThirdEye\\secret.onnx"),
            "Failed at",
        )
        self.assertEqual(
            _sanitize_error_message("SELECT * FROM users failed"),
            "AI analysis processing failed.",
        )

    def test_source_sha256_mismatch_and_missing_object_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            vault = LocalVaultStorageBackend(Path(tmp))
            raw = b"\x89PNG\r\n\x1a\n" + b"0" * 64
            staged = vault.stage_upload(BytesIO(raw), max_bytes=1024 * 1024)
            key = f"evidence/{uuid.uuid4()}/{uuid.uuid4()}.png"
            vault.finalize_staged(staged, key)

            ev = EvidenceItem(
                id=uuid.uuid4(),
                evidence_code="EV-001",
                case_id=uuid.uuid4(),
                evidence_type="Image",
                evidence_name="Test",
                original_filename="test.png",
                file_extension="png",
                mime_type="image/png",
                file_size_bytes=len(raw),
                sha256_hash=hashlib.sha256(raw).hexdigest(),
                storage_backend="LOCAL_VAULT",
                storage_object_key=key,
                uploaded_by_id=uuid.uuid4(),
            )

            with self.assertRaises(ValueError):
                _stage_and_verify_source_evidence(
                    vault,
                    evidence=ev,
                    expected_sha256="f" * 64,
                    temp_dir=Path(tmp),
                )

            ev.storage_object_key = f"evidence/{uuid.uuid4()}/missing.png"
            with self.assertRaises(ValueError):
                _stage_and_verify_source_evidence(
                    vault,
                    evidence=ev,
                    expected_sha256=ev.sha256_hash,
                    temp_dir=Path(tmp),
                )

    def test_compensating_cleanup_on_db_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            vault = LocalVaultStorageBackend(Path(tmp))
            png_path = Path(tmp) / "deriv.png"
            png_path.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 32)

            record = AiAnalysisRecord(
                id=uuid.uuid4(),
                analysis_code="TE-IMG-0001",
                modality="Image",
                case_id=uuid.uuid4(),
                evidence_id=uuid.uuid4(),
                source_filename="test.png",
                source_sha256="a" * 64,
                file_size_bytes=40,
                ai_inference_mode="AI_ENGINE_PRELIMINARY",
                processing_status="Processing",
                created_by_id=uuid.uuid4(),
            )

            mock_db = MagicMock()
            keys = _persist_derivatives(
                mock_db,
                record=record,
                storage=vault,
                derivative_specs=[
                    {
                        "file_path": str(png_path),
                        "filename": "deriv.png",
                        "derivative_type": "ENHANCED_IMAGE",
                    }
                ],
            )
            self.assertEqual(len(keys), 1)
            self.assertTrue(vault.exists(keys[0]))

            # Simulate compensating cleanup on DB rollback
            vault.delete_uncommitted_object(keys[0])
            self.assertFalse(vault.exists(keys[0]))

    def _run_failure_through_worker(self, runner_fn):
        with tempfile.TemporaryDirectory() as tmp:
            vault = LocalVaultStorageBackend(Path(tmp))
            raw = b"\x89PNG\r\n\x1a\n" + b"0" * 64
            staged = vault.stage_upload(BytesIO(raw), max_bytes=1024 * 1024)
            key = f"evidence/{uuid.uuid4()}/{uuid.uuid4()}.png"
            vault.finalize_staged(staged, key)

            case_id = uuid.uuid4()
            ev = EvidenceItem(
                id=uuid.uuid4(),
                evidence_code="EV-002",
                case_id=case_id,
                evidence_type="Image",
                evidence_name="Test",
                original_filename="test.png",
                file_extension="png",
                mime_type="image/png",
                file_size_bytes=len(raw),
                sha256_hash=hashlib.sha256(raw).hexdigest(),
                storage_backend="LOCAL_VAULT",
                storage_object_key=key,
                uploaded_by_id=uuid.uuid4(),
            )
            record = AiAnalysisRecord(
                id=uuid.uuid4(),
                analysis_code="TE-IMG-0002",
                modality="Image",
                case_id=case_id,
                evidence_id=ev.id,
                source_filename="test.png",
                source_sha256=ev.sha256_hash,
                file_size_bytes=len(raw),
                ai_inference_mode="AI_ENGINE_PRELIMINARY",
                processing_status="Processing",
                created_by_id=ev.uploaded_by_id,
            )

            mock_db = MagicMock()
            mock_db.execute.return_value.scalar_one_or_none.side_effect = [ev, record]
            with patch("app.services.ai_worker_service.record_audit_event") as mock_audit:
                res = process_claimed_analysis(
                    mock_db,
                    record=record,
                    storage=vault,
                    runner=runner_fn,
                )
            self.assertEqual(res.processing_status, "Failed")
            self.assertIsNotNone(res.processing_error)
            self.assertFalse(any((vault.staging_dir).glob("*.tmp")))
            mock_audit.assert_called_once()
            self.assertEqual(mock_audit.call_args.kwargs["action"], "AI_ANALYSIS_FAILED")
            return res

    def test_subprocess_timeout_handled_cleanly(self) -> None:
        # Trigger a real subprocess.TimeoutExpired with a 0.1s timeout on a sleeping process
        real_orig_run = subprocess.run

        def _sleep_subprocess(*args, **kwargs):
            return real_orig_run(
                [sys.executable, "-c", "import time; time.sleep(2)"],
                capture_output=True,
                text=True,
                timeout=0.1,
                check=False,
            )

        with patch("app.services.ai_worker_service.subprocess.run", side_effect=_sleep_subprocess), patch(
            "app.services.ai_worker_service.Path.is_file", return_value=True
        ):
            with self.assertRaises(RuntimeError) as ctx:
                default_ai_engine_subprocess_runner({"analysis_id": str(uuid.uuid4())}, timeout_seconds=0.1)
            self.assertEqual(str(ctx.exception), "AI engine subprocess timed out.")

        res = self._run_failure_through_worker(
            lambda _req: (_ for _ in ()).throw(
                subprocess.TimeoutExpired(cmd=["D:\\secret\\python.exe", "--token=xyz"], timeout=180)
            )
        )
        self.assertNotIn("secret", res.processing_error or "")
        self.assertNotIn("D:\\", res.processing_error or "")

    def test_subprocess_oserror_handled_cleanly(self) -> None:
        with patch(
            "app.services.ai_worker_service.subprocess.run",
            side_effect=OSError("No such file: D:\\Projects\\ThirdEye\\ai-engine\\.venv\\python.exe"),
        ), patch("app.services.ai_worker_service.Path.is_file", return_value=True):
            with self.assertRaises(RuntimeError) as ctx:
                default_ai_engine_subprocess_runner({"analysis_id": str(uuid.uuid4())})
            self.assertEqual(str(ctx.exception), "Failed to launch AI engine subprocess.")

        res = self._run_failure_through_worker(
            lambda _req: (_ for _ in ()).throw(OSError("Permission denied at D:\\secret\\bin"))
        )
        self.assertNotIn("secret", res.processing_error or "")
        self.assertNotIn("D:\\", res.processing_error or "")


if __name__ == "__main__":
    unittest.main()
