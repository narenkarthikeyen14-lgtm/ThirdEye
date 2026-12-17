"""Isolated live PostgreSQL integration tests for /api/v1/fingerprints (Phase 4, Task 3.4).

Strictly targets `thirdeye_test_db` via `THIRDEYE_TEST_DATABASE_URL`.
"""

from __future__ import annotations

import hashlib
import os
import tempfile
import unittest
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import sessionmaker

from app.api.routes.fingerprints import get_biometrics_storage_backend
from app.core.database import get_db
from app.core.rbac_catalog import INITIAL_ADMIN_ROLE_NAME
from app.core.security import create_access_token, hash_password
from app.core.storage import LocalVaultStorageBackend
from app.main import app
from app.models.case import Case, CaseAssignment
from app.models.rbac import Permission, Role, RolePermission
from app.models.user import User, UserRole, UserSession

EXPECTED_TEST_DB_NAME = "thirdeye_test_db"
VALID_PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
VALID_PNG_HASH = hashlib.sha256(VALID_PNG_BYTES).hexdigest()


def _get_validated_test_database_url() -> str:
    raw_url = (os.environ.get("THIRDEYE_TEST_DATABASE_URL") or "").strip()
    if not raw_url:
        raise RuntimeError("THIRDEYE_TEST_DATABASE_URL is required.")
    parsed = urlsplit(raw_url)
    if parsed.path.lstrip("/") != EXPECTED_TEST_DB_NAME:
        raise RuntimeError(f"Expected {EXPECTED_TEST_DB_NAME}, got {parsed.path!r}.")
    return raw_url


class TestFingerprintsPostgres(unittest.TestCase):
    """End-to-end API tests against thirdeye_test_db for /api/v1/fingerprints."""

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
            perm = db.query(Permission).filter(Permission.code == "biometrics:fingerprint").first()
            if not perm:
                perm = Permission(code="biometrics:fingerprint", description="biometrics:fingerprint")
                db.add(perm)
                db.flush()

            admin_role = db.query(Role).filter(Role.name == INITIAL_ADMIN_ROLE_NAME).first()
            if not admin_role:
                admin_role = Role(name=INITIAL_ADMIN_ROLE_NAME, description="Admin")
                db.add(admin_role)
                db.flush()
            has_rp = (
                db.query(RolePermission)
                .filter(RolePermission.role_id == admin_role.id, RolePermission.permission_id == perm.id)
                .first()
            )
            if not has_rp:
                db.add(RolePermission(role_id=admin_role.id, permission_id=perm.id))

            admin = User(
                investigator_code=f"FP-ADM-{self.tag}",
                full_name="FP PG Admin",
                official_email=f"fp-adm-{self.tag.lower()}@thirdeye-forensics.com",
                password_hash=hash_password("FP-PG-Pass!2026"),
                department="Biometrics",
                account_status="Active",
            )
            db.add(admin)
            db.flush()
            db.add(UserRole(user_id=admin.id, role_id=admin_role.id))
            sess = UserSession(
                user_id=admin.id,
                refresh_token_hash=uuid.uuid4().hex,
                expires_at=datetime.now(timezone.utc) + timedelta(hours=2),
            )
            db.add(sess)
            seq_c = db.execute(text("SELECT nextval('public.seq_case_code')")).scalar()
            case_obj = Case(
                case_code=f"TE-2026-{seq_c:04d}",
                title=f"FP PG Case {self.tag}",
                category="Murder",
                incident_date=date(2026, 12, 16),
                incident_location="PG Lab",
                district="Test",
                state="Karnataka",
                description="FP PG",
                lead_investigator_id=admin.id,
                priority="High",
                status="Open",
            )
            db.add(case_obj)
            db.flush()
            db.add(
                CaseAssignment(
                    case_id=case_obj.id,
                    user_id=admin.id,
                    assignment_role="Lead",
                    assigned_by_id=admin.id,
                )
            )
            db.commit()
            self.admin_id = admin.id
            self.sess_id = sess.id
            self.case_id = case_obj.id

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
        app.dependency_overrides[get_biometrics_storage_backend] = lambda: self.storage
        self.client = TestClient(app)

    def _headers(self) -> dict[str, str]:
        tok, _ = create_access_token(user_id=self.admin_id, session_id=self.sess_id)
        return {"Authorization": f"Bearer {tok}"}

    def test_postgres_fingerprint_lifecycle_storage_and_append_only_comparison(self) -> None:
        payload = {
            "case_id": str(self.case_id),
            "category": "Latent",
            "collection_location": "PG Safe",
            "collection_datetime": datetime.now(timezone.utc).isoformat(),
            "collected_by": "PG Examiner",
            "description": "PG latent print",
        }
        r1 = self.client.post("/api/v1/fingerprints", headers=self._headers(), json=payload)
        r2 = self.client.post("/api/v1/fingerprints", headers=self._headers(), json=payload)
        self.assertEqual(r1.status_code, 201)
        self.assertEqual(r2.status_code, 201)
        fp1_id = r1.json()["id"]
        fp2_id = r2.json()["id"]
        self.assertTrue(r1.json()["record_code"].startswith("TE-FP-"))

        # Upload image & verify SHA-256
        r_img = self.client.post(
            f"/api/v1/fingerprints/{fp1_id}/image",
            headers=self._headers(),
            files={"file": ("fp.png", VALID_PNG_BYTES, "image/png")},
        )
        self.assertEqual(r_img.status_code, 200)
        self.assertEqual(r_img.json()["image_sha256"], VALID_PNG_HASH)

        # Manual comparison + append-only trigger check
        r_cmp = self.client.post(
            f"/api/v1/fingerprints/{fp1_id}/comparisons",
            headers=self._headers(),
            json={
                "record_b_id": fp2_id,
                "comparison_outcome": "Inconclusive",
                "observations": "PG comparison",
            },
        )
        self.assertEqual(r_cmp.status_code, 201)
        cmp_id = r_cmp.json()["id"]

        with self.SessionLocal() as db:
            with self.assertRaises(ProgrammingError):
                db.execute(
                    text("UPDATE fingerprint_comparisons SET observations = 'Tamper' WHERE id = :cid"),
                    {"cid": uuid.UUID(cmp_id)},
                )
                db.commit()
            db.rollback()

        self.assertEqual(
            self.client.delete(f"/api/v1/fingerprints/{fp1_id}", headers=self._headers()).status_code,
            200,
        )
        self.assertEqual(
            self.client.delete(f"/api/v1/fingerprints/{fp2_id}", headers=self._headers()).status_code,
            200,
        )


if __name__ == "__main__":
    unittest.main()
