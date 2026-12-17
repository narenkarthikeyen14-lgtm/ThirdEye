"""Isolated live PostgreSQL integration tests for DNA APIs (Phase 4, Task 3.5).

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
VALID_PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF\n"
VALID_PDF_HASH = hashlib.sha256(VALID_PDF_BYTES).hexdigest()


def _get_validated_test_database_url() -> str:
    raw_url = (os.environ.get("THIRDEYE_TEST_DATABASE_URL") or "").strip()
    if not raw_url:
        raise RuntimeError("THIRDEYE_TEST_DATABASE_URL is required.")
    parsed = urlsplit(raw_url)
    if parsed.path.lstrip("/") != EXPECTED_TEST_DB_NAME:
        raise RuntimeError(f"Expected {EXPECTED_TEST_DB_NAME}, got {parsed.path!r}.")
    return raw_url


class TestDnaPostgres(unittest.TestCase):
    """End-to-end API tests against thirdeye_test_db for DNA endpoints."""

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
            perm = db.query(Permission).filter(Permission.code == "biometrics:dna").first()
            if not perm:
                perm = Permission(code="biometrics:dna", description="biometrics:dna")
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
                investigator_code=f"DNA-ADM-{self.tag}",
                full_name="DNA PG Admin",
                official_email=f"dna-adm-{self.tag.lower()}@thirdeye-forensics.com",
                password_hash=hash_password("DNA-PG-Pass!2026"),
                department="Genetics",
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
                title=f"DNA PG Case {self.tag}",
                category="Murder",
                incident_date=date(2026, 12, 16),
                incident_location="PG Lab",
                district="Test",
                state="Karnataka",
                description="DNA PG",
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

    def test_postgres_dna_lifecycle_report_profiles_and_append_only_comparison(self) -> None:
        payload = {
            "case_id": str(self.case_id),
            "sample_type": "Blood",
            "collection_location": "PG Lab",
            "collection_datetime": datetime.now(timezone.utc).isoformat(),
            "collected_by": "PG Tech",
            "laboratory_name": "State Lab",
            "description": "PG DNA sample",
        }
        r1 = self.client.post("/api/v1/dna-records", headers=self._headers(), json=payload)
        r2 = self.client.post("/api/v1/dna-records", headers=self._headers(), json=payload)
        self.assertEqual(r1.status_code, 201)
        self.assertEqual(r2.status_code, 201)
        did1, did2 = r1.json()["id"], r2.json()["id"]
        self.assertTrue(r1.json()["record_code"].startswith("TE-DNA-"))

        # Upload PDF lab report
        r_rep = self.client.post(
            f"/api/v1/dna-records/{did1}/lab-reports",
            headers=self._headers(),
            data={"report_title": "PG Assay", "laboratory_name": "State Lab"},
            files={"file": ("pg_assay.pdf", VALID_PDF_BYTES, "application/pdf")},
        )
        self.assertEqual(r_rep.status_code, 201)
        self.assertEqual(r_rep.json()["sha256_hash"], VALID_PDF_HASH)
        rid = r_rep.json()["id"]

        # Create two profiles & manual comparison
        p1 = self.client.post(
            f"/api/v1/dna-records/{did1}/profiles",
            headers=self._headers(),
            json={
                "lab_report_id": rid,
                "profile_label": "PG Profile 1",
                "profile_type": "Autosomal STR",
                "examiner_summary": "PG summary 1",
            },
        )
        p2 = self.client.post(
            f"/api/v1/dna-records/{did2}/profiles",
            headers=self._headers(),
            json={
                "profile_label": "PG Profile 2",
                "profile_type": "Autosomal STR",
                "examiner_summary": "PG summary 2",
            },
        )
        self.assertEqual(p1.status_code, 201)
        self.assertEqual(p2.status_code, 201)

        r_cmp = self.client.post(
            "/api/v1/dna-comparisons",
            headers=self._headers(),
            json={
                "profile_a_id": p1.json()["id"],
                "profile_b_id": p2.json()["id"],
                "comparison_outcome": "Inconclusive",
                "observations": "PG DNA comparison",
            },
        )
        self.assertEqual(r_cmp.status_code, 201)
        cmp_id = r_cmp.json()["id"]

        # Append-only trigger check
        with self.SessionLocal() as db:
            with self.assertRaises(ProgrammingError):
                db.execute(
                    text("UPDATE dna_manual_comparisons SET observations = 'Tamper' WHERE id = :cid"),
                    {"cid": uuid.UUID(cmp_id)},
                )
                db.commit()
            db.rollback()

        self.assertEqual(
            self.client.delete(f"/api/v1/dna-records/{did1}", headers=self._headers()).status_code,
            200,
        )
        self.assertEqual(
            self.client.delete(f"/api/v1/dna-records/{did2}", headers=self._headers()).status_code,
            200,
        )


if __name__ == "__main__":
    unittest.main()
