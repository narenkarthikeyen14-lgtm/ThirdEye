"""Isolated PostgreSQL integration tests for Task 5.6 AI Worker & Backend Integration.

Strictly targets `thirdeye_test_db` via `THIRDEYE_TEST_DATABASE_URL` and uses an
isolated temporary LocalVaultStorageBackend. Never touches `thirdeye_db` or
production evidence.
"""

from __future__ import annotations

import hashlib
import os
import struct
import tempfile
import unittest
import uuid
import zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, select, text
from sqlalchemy.orm import Session, sessionmaker

from app.api.routes.analyses import get_analysis_storage_backend
from app.core.database import get_db
from app.core.rbac_catalog import INITIAL_ADMIN_ROLE_NAME
from app.core.security import create_access_token
from app.core.storage import LocalVaultStorageBackend
from app.main import app
from app.models.analysis import AiAnalysisRecord, AnalysisDerivative
from app.models.audit import AuditLog
from app.models.case import Case, CaseAssignment
from app.models.evidence import EvidenceItem
from app.models.rbac import Permission, Role, RolePermission
from app.models.user import User, UserRole, UserSession
from app.services.ai_worker_service import (
    claim_next_queued_analysis,
    process_claimed_analysis,
    run_once,
)
from app.services.analysis_service import (
    create_image_analysis,
    create_video_analysis,
    transition_processing_status,
)
from app.schemas.analysis import AnalysisImageCreateRequest, AnalysisVideoCreateRequest
from app.api.dependencies.auth import AuthContext

EXPECTED_TEST_DB_NAME = "thirdeye_test_db"


def _get_validated_test_database_url() -> str:
    raw_url = (os.environ.get("THIRDEYE_TEST_DATABASE_URL") or "").strip()
    if not raw_url:
        raise RuntimeError(
            "THIRDEYE_TEST_DATABASE_URL is required for PostgreSQL integration tests."
        )
    parsed = urlsplit(raw_url)
    db_name = parsed.path.lstrip("/")
    if not parsed.scheme.startswith("postgresql") or db_name != EXPECTED_TEST_DB_NAME:
        raise RuntimeError(
            f"Refusing to run: THIRDEYE_TEST_DATABASE_URL must target '{EXPECTED_TEST_DB_NAME}'."
        )
    return raw_url


def _assert_live_test_database(db: Session) -> None:
    current_db = db.execute(text("SELECT current_database()")).scalar_one()
    if current_db != EXPECTED_TEST_DB_NAME:
        raise RuntimeError(f"Connected to '{current_db}', expected '{EXPECTED_TEST_DB_NAME}'.")


def _make_stdlib_png(width: int = 96, height: int = 96) -> bytes:
    """Create a valid 8-bit RGB PNG using Python stdlib only."""
    raw_rows = bytearray()
    for y in range(height):
        raw_rows.append(0)  # filter type 0
        for x in range(width):
            raw_rows.extend(((x * 3) % 256, (y * 3) % 256, 140))

    def _chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack("!I", len(data)) + tag + data + struct.pack("!I", crc)

    ihdr = struct.pack("!IIBBBBB", width, height, 8, 2, 0, 0, 0)
    idat = zlib.compress(bytes(raw_rows))
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", idat)
        + _chunk(b"IEND", b"")
    )


def _make_synthetic_avi_via_ai_venv(out_path: Path) -> bytes:
    """Generate a tiny synthetic AVI using ai-engine/.venv's cv2 so backend/.venv needs no cv2."""
    import subprocess

    repo_root = Path(__file__).resolve().parents[3]
    ai_py = repo_root / "ai-engine" / ".venv" / "Scripts" / "python.exe"
    script = (
        "import cv2, numpy as np, sys; "
        "w = cv2.VideoWriter(sys.argv[1], cv2.VideoWriter_fourcc(*'MJPG'), 5.0, (128, 96)); "
        "[w.write(np.full((96, 128, 3), (i*25)%255, dtype=np.uint8)) for i in range(10)]; "
        "w.release()"
    )
    proc = subprocess.run([str(ai_py), "-c", script, str(out_path)], capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"Failed to generate synthetic AVI: {proc.stderr}")
    return out_path.read_bytes()


class AiWorkerPostgresIntegrationTests(unittest.TestCase):
    engine = None
    TestSessionLocal = None

    @classmethod
    def setUpClass(cls) -> None:
        test_url = _get_validated_test_database_url()
        cls.engine = create_engine(test_url, pool_pre_ping=True, echo=False)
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
        self._tmp_dir = tempfile.TemporaryDirectory(prefix="thirdeye_test_vault_")
        self.addCleanup(self._tmp_dir.cleanup)
        self.vault = LocalVaultStorageBackend(Path(self._tmp_dir.name))

        self.addCleanup(app.dependency_overrides.clear)
        app.dependency_overrides[get_db] = self._override_get_db
        app.dependency_overrides[get_analysis_storage_backend] = lambda: self.vault

        self.created_case_ids: list[uuid.UUID] = []
        self.created_user_ids: list[uuid.UUID] = []
        self.created_role_ids: list[uuid.UUID] = []
        self.addCleanup(self._cleanup_fixtures)
        self._seed_fixtures()

    def _override_get_db(self):
        assert self.TestSessionLocal is not None
        with self.TestSessionLocal() as db:
            yield db

    def _seed_fixtures(self) -> None:
        assert self.TestSessionLocal is not None
        suffix = uuid.uuid4().hex[:8]
        with self.TestSessionLocal() as db:
            _assert_live_test_database(db)
            perms = {
                p.code: p
                for p in db.execute(select(Permission)).scalars().all()
            }
            for needed in ("analysis:image", "analysis:video", "cases:view", "evidence:view"):
                if needed not in perms:
                    p = Permission(id=uuid.uuid4(), code=needed, description=needed)
                    db.add(p)
                    db.flush()
                    perms[needed] = p

            admin_role = db.execute(
                select(Role).where(Role.name == INITIAL_ADMIN_ROLE_NAME)
            ).scalar_one()
            rev_role = admin_role

            self.admin_user = User(
                id=uuid.uuid4(),
                investigator_code=f"TE-ADM-{suffix[:4]}",
                official_email=f"adm_{suffix}@thirdeye-forensics.com",
                full_name="Test Admin",
                password_hash="not-used-in-token-test",
                department="Forensics",
                account_status="Active",
            )
            self.reviewer_user = User(
                id=uuid.uuid4(),
                investigator_code=f"TE-REV-{suffix[:4]}",
                official_email=f"rev_{suffix}@thirdeye-forensics.com",
                full_name="Restricted Reviewer",
                password_hash="not-used-in-token-test",
                department="Forensics",
                account_status="Restricted Reviewer",
            )
            db.add_all([self.admin_user, self.reviewer_user])
            db.flush()
            self.created_user_ids.extend([self.admin_user.id, self.reviewer_user.id])

            db.add(UserRole(user_id=self.admin_user.id, role_id=admin_role.id))
            db.add(UserRole(user_id=self.reviewer_user.id, role_id=rev_role.id))

            rev_session = UserSession(
                id=uuid.uuid4(),
                user_id=self.reviewer_user.id,
                refresh_token_hash=hashlib.sha256(f"rev-{suffix}".encode()).hexdigest(),
                expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
            )
            db.add(rev_session)

            seq_c = db.execute(text("SELECT nextval('public.seq_case_code')")).scalar()
            self.case = Case(
                id=uuid.uuid4(),
                case_code=f"TE-2026-{seq_c:04d}",
                title=f"AI Worker Integration Case {suffix}",
                category="Cybercrime",
                priority="High",
                status="Open",
                incident_date=datetime(2026, 12, 16, tzinfo=timezone.utc).date(),
                incident_location="Test Lab",
                district="Test",
                state="Karnataka",
                description="AI Worker Integration Test",
                lead_investigator_id=self.admin_user.id,
            )
            db.add(self.case)
            db.flush()
            self.created_case_ids.append(self.case.id)

            db.add(
                CaseAssignment(
                    id=uuid.uuid4(),
                    case_id=self.case.id,
                    user_id=self.admin_user.id,
                    assignment_role="Lead",
                    assigned_by_id=self.admin_user.id,
                )
            )

            db.add(
                CaseAssignment(
                    id=uuid.uuid4(),
                    case_id=self.case.id,
                    user_id=self.reviewer_user.id,
                    assignment_role="Reviewer",
                    assigned_by_id=self.admin_user.id,
                )
            )
            db.commit()

            self.admin_auth = AuthContext(
                user=self.admin_user,
                session=rev_session,
                roles=frozenset({INITIAL_ADMIN_ROLE_NAME}),
                permissions=frozenset({"analysis:image", "analysis:video", "cases:view", "evidence:view"}),
            )
            self.reviewer_token, _ = create_access_token(
                user_id=self.reviewer_user.id,
                session_id=rev_session.id,
            )

    def _cleanup_fixtures(self) -> None:
        # thirdeye_app has least-privilege grants (no DELETE on append-only/protected tables).
        # Test fixtures use unique UUIDs and sequence values inside thirdeye_test_db.
        return None

    def _store_evidence(self, raw_bytes: bytes, *, filename: str, evidence_type: str, mime_type: str) -> EvidenceItem:
        assert self.TestSessionLocal is not None
        staged = self.vault.stage_upload(BytesIO(raw_bytes), max_bytes=10_000_000)
        ev_id = uuid.uuid4()
        ext = filename.rsplit(".", 1)[-1]
        obj_key = f"evidence/{self.case.id}/{ev_id}.{ext}"
        self.vault.finalize_staged(staged, obj_key)

        with self.TestSessionLocal() as db:
            seq_e = db.execute(text("SELECT nextval('public.seq_evidence_code')")).scalar()
            ev = EvidenceItem(
                id=ev_id,
                evidence_code=f"TE-EVD-{seq_e:04d}",
                case_id=self.case.id,
                evidence_type=evidence_type,
                evidence_name=f"Synthetic {filename}",
                capture_source="MANUAL_UPLOAD",
                original_filename=filename,
                file_extension=ext,
                mime_type=mime_type,
                description="Synthetic test evidence",
                collection_location="Test Lab",
                collection_datetime=datetime.now(timezone.utc),
                file_size_bytes=len(raw_bytes),
                sha256_hash=hashlib.sha256(raw_bytes).hexdigest(),
                storage_backend=self.vault.backend_name,
                storage_object_key=obj_key,
                uploaded_by_id=self.admin_user.id,
                status="Registered",
            )
            db.add(ev)
            db.commit()
            db.refresh(ev)
            return ev

    def test_01_real_image_analysis_lifecycle_and_restricted_reviewer(self) -> None:
        assert self.TestSessionLocal is not None
        png_bytes = _make_stdlib_png()
        ev = self._store_evidence(
            png_bytes, filename="scene.png", evidence_type="Image", mime_type="image/png"
        )

        with self.TestSessionLocal() as db:
            queued = create_image_analysis(
                db,
                payload=AnalysisImageCreateRequest(
                    case_id=self.case.id,
                    evidence_id=ev.id,
                    ai_inference_mode="AI_ENGINE_PRELIMINARY",
                ),
                auth_ctx=self.admin_auth,
            )

        processed = run_once(self.TestSessionLocal, storage=self.vault)
        self.assertIsNotNone(processed)
        assert processed is not None
        self.assertEqual(processed.id, queued.id)
        self.assertEqual(processed.processing_status, "Completed")
        self.assertEqual(processed.model_version, "1.0.0")
        self.assertIsNotNone(processed.preliminary_results_json)
        assert processed.preliminary_results_json is not None
        self.assertEqual(processed.preliminary_results_json["inference_mode"], "AI_ENGINE_PRELIMINARY")
        self.assertTrue(processed.preliminary_results_json["human_review_required"])
        self.assertIn("authenticity", processed.preliminary_results_json)

        # Verify original evidence SHA-256 unchanged
        recomputed_ev_sha, _ = self.vault.compute_sha256_and_size(ev.storage_object_key)
        self.assertEqual(recomputed_ev_sha, ev.sha256_hash)

        with self.TestSessionLocal() as db:
            derivs = db.execute(
                select(AnalysisDerivative).where(AnalysisDerivative.analysis_id == queued.id)
            ).scalars().all()
            self.assertGreaterEqual(len(derivs), 3)  # annotated + ELA + noise residual
            for d in derivs:
                self.assertEqual(d.source_origin, "SYSTEM_GENERATED")
                self.assertTrue(self.vault.exists(d.storage_object_key))
                d_sha, d_size = self.vault.compute_sha256_and_size(d.storage_object_key)
                self.assertEqual(d_sha, d.sha256_hash)
                self.assertEqual(d_size, d.file_size_bytes)

            audits = db.execute(
                select(AuditLog.action).where(AuditLog.entity_code == queued.analysis_code)
            ).scalars().all()
            self.assertIn("AI_ANALYSIS_PROCESSING_STARTED", audits)
            self.assertIn("AI_ANALYSIS_COMPLETED", audits)

        # Restricted Reviewer read-only verification
        client = TestClient(app)
        headers = {"Authorization": f"Bearer {self.reviewer_token}"}
        r_get = client.get(f"/api/v1/analyses/{queued.id}", headers=headers)
        self.assertEqual(r_get.status_code, 200)
        r_create = client.post(
            "/api/v1/analyses/image",
            json={
                "case_id": str(self.case.id),
                "evidence_id": str(ev.id),
                "ai_inference_mode": "AI_ENGINE_PRELIMINARY",
            },
            headers=headers,
        )
        self.assertEqual(r_create.status_code, 403)

    def test_02_real_video_analysis_lifecycle(self) -> None:
        assert self.TestSessionLocal is not None
        avi_path = Path(self._tmp_dir.name) / "synthetic.avi"
        avi_bytes = _make_synthetic_avi_via_ai_venv(avi_path)
        ev = self._store_evidence(
            avi_bytes, filename="cctv.avi", evidence_type="Video", mime_type="video/x-msvideo"
        )

        with self.TestSessionLocal() as db:
            queued = create_video_analysis(
                db,
                payload=AnalysisVideoCreateRequest(
                    case_id=self.case.id,
                    evidence_id=ev.id,
                    duration_seconds=2.0,
                    ai_inference_mode="AI_ENGINE_PRELIMINARY",
                ),
                auth_ctx=self.admin_auth,
            )

        processed = run_once(self.TestSessionLocal, storage=self.vault)
        self.assertIsNotNone(processed)
        assert processed is not None
        self.assertEqual(processed.id, queued.id)
        self.assertEqual(processed.processing_status, "Completed")
        assert processed.preliminary_results_json is not None
        self.assertEqual(processed.preliminary_results_json["task_type"], "CCTV_VIDEO_INTELLIGENCE")
        self.assertGreater(processed.preliminary_results_json["sampled_frame_count"], 0)

        with self.TestSessionLocal() as db:
            derivs = db.execute(
                select(AnalysisDerivative).where(AnalysisDerivative.analysis_id == queued.id)
            ).scalars().all()
            self.assertTrue(any(d.derivative_type == "EXTRACTED_FRAME" for d in derivs))

    def test_03_failure_recovery_and_duplicate_claim_protection(self) -> None:
        assert self.TestSessionLocal is not None
        png_bytes = _make_stdlib_png()
        ev = self._store_evidence(
            png_bytes, filename="fail_case.png", evidence_type="Image", mime_type="image/png"
        )

        with self.TestSessionLocal() as db:
            queued = create_image_analysis(
                db,
                payload=AnalysisImageCreateRequest(
                    case_id=self.case.id,
                    evidence_id=ev.id,
                    ai_inference_mode="AI_ENGINE_PRELIMINARY",
                ),
                auth_ctx=self.admin_auth,
            )

        # Test concurrent claim protection: only 1 worker can claim the Queued record
        def _claim_worker():
            assert self.TestSessionLocal is not None
            with self.TestSessionLocal() as db:
                rec = claim_next_queued_analysis(db)
                return rec.id if rec else None

        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(_claim_worker)
            f2 = pool.submit(_claim_worker)
            results = [f1.result(), f2.result()]

        self.assertEqual(sorted(r is not None for r in results), [False, True])

        # Test mocked runner failure -> Processing -> Failed with sanitized error
        def _failing_runner(req):
            raise RuntimeError("Simulated missing checkpoint D:\\secret\\path")

        with self.TestSessionLocal() as db:
            rec = db.execute(select(AiAnalysisRecord).where(AiAnalysisRecord.id == queued.id)).scalar_one()
            from app.services.ai_worker_service import process_claimed_analysis

            failed = process_claimed_analysis(
                db,
                record=rec,
                storage=self.vault,
                runner=_failing_runner,
            )
            self.assertEqual(failed.processing_status, "Failed")
            self.assertIsNotNone(failed.processing_error)
            self.assertNotIn("D:\\", failed.processing_error or "")

    def test_04_mid_run_cancellation_preserves_cancelled_and_cleans_up(self) -> None:
        assert self.TestSessionLocal is not None
        png_bytes = _make_stdlib_png()
        ev = self._store_evidence(
            png_bytes, filename="cancel_midrun.png", evidence_type="Image", mime_type="image/png"
        )

        with self.TestSessionLocal() as db:
            queued = create_image_analysis(
                db,
                payload=AnalysisImageCreateRequest(
                    case_id=self.case.id,
                    evidence_id=ev.id,
                    ai_inference_mode="AI_ENGINE_PRELIMINARY",
                ),
                auth_ctx=self.admin_auth,
            )

        with self.TestSessionLocal() as db:
            claimed = claim_next_queued_analysis(db)
            self.assertIsNotNone(claimed)
            assert claimed is not None
            self.assertEqual(claimed.id, queued.id)
            self.assertEqual(claimed.processing_status, "Processing")

            def _cancelling_runner(req):
                # Simulate another request cancelling the analysis while inference is running
                assert self.TestSessionLocal is not None
                with self.TestSessionLocal() as cancel_db:
                    transition_processing_status(
                        cancel_db,
                        analysis_id=queued.id,
                        target_status="Cancelled",
                    )
                out_file = Path(req["output_dir"]) / "should_not_persist.png"
                out_file.write_bytes(png_bytes)
                return {
                    "model_name": "rtdetr_r18vd",
                    "model_version": "1.0.0",
                    "preliminary_results_json": {"inference_mode": "AI_ENGINE_PRELIMINARY"},
                    "derivatives": [
                        {
                            "file_path": str(out_file),
                            "filename": "should_not_persist.png",
                            "derivative_type": "ENHANCED_IMAGE",
                        }
                    ],
                }

            result = process_claimed_analysis(
                db,
                record=claimed,
                storage=self.vault,
                runner=_cancelling_runner,
            )
            self.assertEqual(result.processing_status, "Cancelled")

        with self.TestSessionLocal() as db:
            refreshed = db.execute(
                select(AiAnalysisRecord).where(AiAnalysisRecord.id == queued.id)
            ).scalar_one()
            self.assertEqual(refreshed.processing_status, "Cancelled")
            self.assertIsNone(refreshed.preliminary_results_json)

            derivs = db.execute(
                select(AnalysisDerivative).where(AnalysisDerivative.analysis_id == queued.id)
            ).scalars().all()
            self.assertEqual(len(derivs), 0)

        recomputed_ev_sha, _ = self.vault.compute_sha256_and_size(ev.storage_object_key)
        self.assertEqual(recomputed_ev_sha, ev.sha256_hash)
        self.assertFalse(any(self.vault.staging_dir.glob("*.tmp")))
        deriv_dir = self.vault.root_dir / "derivatives" / str(self.case.id) / str(queued.id)
        self.assertFalse(deriv_dir.exists())


if __name__ == "__main__":
    unittest.main()
