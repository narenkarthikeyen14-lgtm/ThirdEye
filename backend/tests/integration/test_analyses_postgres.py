"""Isolated live PostgreSQL integration tests for /api/v1/analyses (Phase 4, Task 3.2).

Strictly targets `thirdeye_test_db` via `THIRDEYE_TEST_DATABASE_URL`.
"""

from __future__ import annotations

import os
import tempfile
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import sessionmaker

from app.api.routes.analyses import get_analysis_storage_backend
from app.core.database import get_db
from app.core.rbac_catalog import INITIAL_ADMIN_ROLE_NAME
from app.core.security import create_access_token, hash_password
from app.core.storage import LocalVaultStorageBackend
from app.main import app
from app.models.case import Case, CaseAssignment
from app.models.evidence import EvidenceItem
from app.models.rbac import Permission, Role, RolePermission
from app.models.user import User, UserRole, UserSession

EXPECTED_TEST_DB_NAME = "thirdeye_test_db"
SAMPLE_HASH = "e" * 64


def _get_validated_test_database_url() -> str:
    raw_url = (os.environ.get("THIRDEYE_TEST_DATABASE_URL") or "").strip()
    if not raw_url:
        raise RuntimeError("THIRDEYE_TEST_DATABASE_URL is required.")
    parsed = urlsplit(raw_url)
    if parsed.path.lstrip("/") != EXPECTED_TEST_DB_NAME:
        raise RuntimeError(f"Expected {EXPECTED_TEST_DB_NAME}, got {parsed.path!r}.")
    return raw_url


class TestAnalysesPostgres(unittest.TestCase):
    """End-to-end API tests against thirdeye_test_db for /api/v1/analyses."""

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
            if conn.execute(text("SELECT current_database()")).scalar() != EXPECTED_TEST_DB_NAME:
                raise RuntimeError("Connected to wrong database.")

    def setUp(self) -> None:
        self.tag = uuid.uuid4().hex[:8].upper()
        with self.SessionLocal() as db:
            perms = {}
            for code in ("analysis:image", "analysis:video"):
                p = db.query(Permission).filter(Permission.code == code).first()
                if not p:
                    p = Permission(code=code, description=code)
                    db.add(p)
                    db.flush()
                perms[code] = p

            admin_role = db.query(Role).filter(Role.name == INITIAL_ADMIN_ROLE_NAME).first()
            if not admin_role:
                admin_role = Role(name=INITIAL_ADMIN_ROLE_NAME, description="Admin")
                db.add(admin_role)
                db.flush()
            existing_rp = {
                rp.permission_id
                for rp in db.query(RolePermission).filter(RolePermission.role_id == admin_role.id).all()
            }
            for p in perms.values():
                if p.id not in existing_rp:
                    db.add(RolePermission(role_id=admin_role.id, permission_id=p.id))

            self.admin = User(
                investigator_code=f"AN-ADM-{self.tag}",
                full_name="Analysis PG Admin",
                official_email=f"an-adm-{self.tag.lower()}@thirdeye-forensics.com",
                password_hash=hash_password("Analysis-PG-Pass!2026"),
                department="Forensics",
                account_status="Active",
            )
            db.add(self.admin)
            db.flush()
            db.add(UserRole(user_id=self.admin.id, role_id=admin_role.id))
            sess = UserSession(
                user_id=self.admin.id,
                refresh_token_hash=uuid.uuid4().hex,
                expires_at=datetime.now(timezone.utc) + timedelta(hours=2),
            )
            db.add(sess)
            db.flush()

            seq_c = db.execute(text("SELECT nextval('public.seq_case_code')")).scalar()
            case_obj = Case(
                case_code=f"TE-2026-{seq_c:04d}",
                title=f"Analysis PG Case {self.tag}",
                category="Cybercrime",
                incident_date=date(2026, 12, 16),
                incident_location="PG Lab",
                district="Test",
                state="Karnataka",
                description="Analysis PG",
                lead_investigator_id=self.admin.id,
                priority="High",
                status="Open",
            )
            db.add(case_obj)
            db.flush()
            db.add(
                CaseAssignment(
                    case_id=case_obj.id,
                    user_id=self.admin.id,
                    assignment_role="Lead",
                    assigned_by_id=self.admin.id,
                )
            )
            seq_e1 = db.execute(text("SELECT nextval('public.seq_evidence_code')")).scalar()
            seq_e2 = db.execute(text("SELECT nextval('public.seq_evidence_code')")).scalar()
            ev_img = EvidenceItem(
                evidence_code=f"TE-EVD-{seq_e1:04d}",
                case_id=case_obj.id,
                capture_source="MANUAL_UPLOAD",
                evidence_name="PG Img",
                original_filename="pg.png",
                file_extension="png",
                mime_type="image/png",
                evidence_type="Image",
                description="Img",
                collection_location="Lab",
                collection_datetime=datetime.now(timezone.utc),
                file_size_bytes=512,
                sha256_hash=SAMPLE_HASH,
                storage_backend="LOCAL_VAULT",
                storage_object_key=f"cases/{case_obj.id}/{uuid.uuid4()}.png",
                uploaded_by_id=self.admin.id,
                status="Registered",
            )
            ev_vid = EvidenceItem(
                evidence_code=f"TE-EVD-{seq_e2:04d}",
                case_id=case_obj.id,
                capture_source="MANUAL_UPLOAD",
                evidence_name="PG Vid",
                original_filename="pg.mp4",
                file_extension="mp4",
                mime_type="video/mp4",
                evidence_type="Video",
                description="Vid",
                collection_location="Lab",
                collection_datetime=datetime.now(timezone.utc),
                file_size_bytes=4096,
                sha256_hash="f" * 64,
                storage_backend="LOCAL_VAULT",
                storage_object_key=f"cases/{case_obj.id}/{uuid.uuid4()}.mp4",
                uploaded_by_id=self.admin.id,
                status="Registered",
            )
            db.add_all([ev_img, ev_vid])
            db.commit()

            self.admin_id = self.admin.id
            self.sess_id = sess.id
            self.case_id = case_obj.id
            self.ev_img_id = ev_img.id
            self.ev_vid_id = ev_vid.id

        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)
        self.storage = LocalVaultStorageBackend(Path(self.tmpdir.name))

        self.addCleanup(app.dependency_overrides.clear)

        def override_get_db():
            db = self.SessionLocal()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        app.dependency_overrides[get_analysis_storage_backend] = lambda: self.storage
        self.client = TestClient(app)

    def _headers(self) -> dict[str, str]:
        tok, _ = create_access_token(user_id=self.admin_id, session_id=self.sess_id)
        return {"Authorization": f"Bearer {tok}"}

    def test_postgres_sequence_crud_and_soft_delete(self) -> None:
        r_img = self.client.post(
            "/api/v1/analyses/image",
            headers=self._headers(),
            json={"case_id": str(self.case_id), "evidence_id": str(self.ev_img_id)},
        )
        self.assertEqual(r_img.status_code, 201)
        self.assertTrue(r_img.json()["analysis_code"].startswith("TE-IMG-"))
        img_id = r_img.json()["id"]

        r_vid = self.client.post(
            "/api/v1/analyses/video",
            headers=self._headers(),
            json={
                "case_id": str(self.case_id),
                "evidence_id": str(self.ev_vid_id),
                "duration_seconds": 12.5,
            },
        )
        self.assertEqual(r_vid.status_code, 201)
        self.assertTrue(r_vid.json()["analysis_code"].startswith("TE-VID-"))
        vid_id = r_vid.json()["id"]

        # Status & PATCH
        self.assertEqual(
            self.client.get(f"/api/v1/analyses/{img_id}/status", headers=self._headers()).json()["processing_status"],
            "Queued",
        )
        self.assertEqual(
            self.client.patch(
                f"/api/v1/analyses/{img_id}",
                headers=self._headers(),
                json={"enhancements_json": {"brightness": 110}},
            ).status_code,
            200,
        )

        # Soft-delete both
        self.assertEqual(
            self.client.delete(f"/api/v1/analyses/{img_id}", headers=self._headers()).status_code,
            200,
        )
        self.assertEqual(
            self.client.delete(f"/api/v1/analyses/{vid_id}", headers=self._headers()).status_code,
            200,
        )

    def test_postgres_derivatives_concurrent_reviews_and_append_only_trigger(self) -> None:
        r_img = self.client.post(
            "/api/v1/analyses/image",
            headers=self._headers(),
            json={"case_id": str(self.case_id), "evidence_id": str(self.ev_img_id)},
        )
        self.assertEqual(r_img.status_code, 201)
        img_id = r_img.json()["id"]

        png_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 24
        r_deriv = self.client.post(
            f"/api/v1/analyses/{img_id}/derivatives",
            headers=self._headers(),
            data={"derivative_type": "ENHANCED_IMAGE", "source_origin": "SYSTEM_GENERATED"},
            files={"file": ("enh.png", png_bytes, "image/png")},
        )
        self.assertEqual(r_deriv.status_code, 201)
        did = r_deriv.json()["id"]
        self.assertEqual(
            self.client.post(f"/api/v1/derivatives/{did}/verify", headers=self._headers()).json()["integrity_status"],
            "VERIFIED",
        )

        # Concurrent reviews from two separate TestClients
        c1 = TestClient(app)
        c2 = TestClient(app)
        hdrs = self._headers()

        def submit(client_obj, outcome):
            return client_obj.post(
                f"/api/v1/analyses/{img_id}/reviews",
                headers=hdrs,
                json={"review_status": outcome, "comments": f"Concurrent {outcome}"},
            ).status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(submit, c1, "Requires Further Analysis")
            f2 = pool.submit(submit, c2, "Accepted")
            codes = sorted([f1.result(), f2.result()])
        self.assertEqual(codes, [201, 201])

        r_hist = self.client.get(f"/api/v1/analyses/{img_id}/reviews", headers=hdrs)
        self.assertEqual(r_hist.status_code, 200)
        self.assertEqual(r_hist.json()["total"], 2)
        rev_id = r_hist.json()["items"][0]["id"]

        # Append-only trigger blocks UPDATE on analysis_reviews
        with self.SessionLocal() as db:
            with self.assertRaises(ProgrammingError):
                db.execute(
                    text("UPDATE analysis_reviews SET review_status = 'Rejected' WHERE id = :rid"),
                    {"rid": uuid.UUID(rev_id)},
                )
                db.commit()
            db.rollback()

        self.client.delete(f"/api/v1/analyses/{img_id}", headers=hdrs)


if __name__ == "__main__":
    unittest.main()
