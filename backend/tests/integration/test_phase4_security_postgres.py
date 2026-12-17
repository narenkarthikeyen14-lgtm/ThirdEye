"""Comprehensive security, concurrency, audit-sanitization & schema verification for Phase 4.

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
from sqlalchemy.orm import sessionmaker

from app.api.routes.analyses import get_analysis_storage_backend
from app.api.routes.fingerprints import get_biometrics_storage_backend
from app.core.database import get_db
from app.core.rbac_catalog import INITIAL_ADMIN_ROLE_NAME
from app.core.security import create_access_token, hash_password
from app.core.storage import LocalVaultStorageBackend
from app.main import app
from app.models.audit import AuditLog
from app.models.case import Case, CaseAssignment
from app.models.evidence import EvidenceItem
from app.models.rbac import Permission, Role, RolePermission
from app.models.user import User, UserRole, UserSession

EXPECTED_TEST_DB_NAME = "thirdeye_test_db"
SAMPLE_HASH = "a" * 64


def _get_validated_test_database_url() -> str:
    raw_url = (os.environ.get("THIRDEYE_TEST_DATABASE_URL") or "").strip()
    if not raw_url:
        raise RuntimeError("THIRDEYE_TEST_DATABASE_URL is required.")
    parsed = urlsplit(raw_url)
    if parsed.path.lstrip("/") != EXPECTED_TEST_DB_NAME:
        raise RuntimeError(f"Expected {EXPECTED_TEST_DB_NAME}, got {parsed.path!r}.")
    return raw_url


class TestPhase4SecurityPostgres(unittest.TestCase):
    """Comprehensive security, RBAC, concurrency, and audit verification on thirdeye_test_db."""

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
        now = datetime.now(timezone.utc)
        with self.SessionLocal() as db:
            perms = {}
            for code in (
                "analysis:image",
                "analysis:video",
                "biometrics:fingerprint",
                "biometrics:dna",
            ):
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
            rev_role = Role(name=f"P4_Reviewer_{self.tag}", description="Reviewer")
            db.add(rev_role)
            db.flush()

            existing_admin_rp = {
                rp.permission_id
                for rp in db.query(RolePermission).filter(RolePermission.role_id == admin_role.id).all()
            }
            for p in perms.values():
                if p.id not in existing_admin_rp:
                    db.add(RolePermission(role_id=admin_role.id, permission_id=p.id))
                db.add(RolePermission(role_id=rev_role.id, permission_id=p.id))

            admin = User(
                investigator_code=f"S4-ADM-{self.tag}",
                full_name="Sec4 Admin",
                official_email=f"s4-adm-{self.tag.lower()}@thirdeye-forensics.com",
                password_hash=hash_password("Sec4-Admin-Pass!2026"),
                department="Security",
                account_status="Active",
            )
            reviewer = User(
                investigator_code=f"S4-REV-{self.tag}",
                full_name="Sec4 Reviewer",
                official_email=f"s4-rev-{self.tag.lower()}@thirdeye-forensics.com",
                password_hash=hash_password("Sec4-Rev-Pass!2026"),
                department="Security",
                account_status="Restricted Reviewer",
            )
            db.add_all([admin, reviewer])
            db.flush()
            db.add(UserRole(user_id=admin.id, role_id=admin_role.id))
            db.add(UserRole(user_id=reviewer.id, role_id=rev_role.id))

            adm_sess = UserSession(
                user_id=admin.id,
                refresh_token_hash=uuid.uuid4().hex,
                expires_at=now + timedelta(hours=2),
            )
            rev_sess = UserSession(
                user_id=reviewer.id,
                refresh_token_hash=uuid.uuid4().hex,
                expires_at=now + timedelta(hours=2),
            )
            revoked_sess = UserSession(
                user_id=admin.id,
                refresh_token_hash=uuid.uuid4().hex,
                expires_at=now + timedelta(hours=2),
                revoked_at=now - timedelta(minutes=1),
            )
            expired_sess = UserSession(
                user_id=admin.id,
                refresh_token_hash=uuid.uuid4().hex,
                created_at=now - timedelta(hours=2),
                expires_at=now - timedelta(minutes=1),
            )
            db.add_all([adm_sess, rev_sess, revoked_sess, expired_sess])

            seq_c = db.execute(text("SELECT nextval('public.seq_case_code')")).scalar()
            case_obj = Case(
                case_code=f"TE-2026-{seq_c:04d}",
                title=f"Sec4 Case {self.tag}",
                category="Cybercrime",
                incident_date=date(2026, 12, 16),
                incident_location="Sec4 Lab",
                district="Test",
                state="Karnataka",
                description="Sec4",
                lead_investigator_id=admin.id,
                priority="High",
                status="Open",
            )
            db.add(case_obj)
            db.flush()
            db.add_all(
                [
                    CaseAssignment(
                        case_id=case_obj.id,
                        user_id=admin.id,
                        assignment_role="Lead",
                        assigned_by_id=admin.id,
                    ),
                    CaseAssignment(
                        case_id=case_obj.id,
                        user_id=reviewer.id,
                        assignment_role="Reviewer",
                        assigned_by_id=admin.id,
                    ),
                ]
            )
            seq_e = db.execute(text("SELECT nextval('public.seq_evidence_code')")).scalar()
            ev = EvidenceItem(
                evidence_code=f"TE-EVD-{seq_e:04d}",
                case_id=case_obj.id,
                capture_source="MANUAL_UPLOAD",
                evidence_name="Sec4 Img",
                original_filename="s4.png",
                file_extension="png",
                mime_type="image/png",
                evidence_type="Image",
                description="Sec4",
                collection_location="Lab",
                collection_datetime=now,
                file_size_bytes=64,
                sha256_hash=SAMPLE_HASH,
                storage_backend="LOCAL_VAULT",
                storage_object_key=f"cases/{case_obj.id}/{uuid.uuid4()}.png",
                uploaded_by_id=admin.id,
                status="Registered",
            )
            db.add(ev)
            db.commit()

            self.admin_id = admin.id
            self.reviewer_id = reviewer.id
            self.adm_sess_id = adm_sess.id
            self.rev_sess_id = rev_sess.id
            self.revoked_sess_id = revoked_sess.id
            self.expired_sess_id = expired_sess.id
            self.case_id = case_obj.id
            self.ev_id = ev.id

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
        app.dependency_overrides[get_biometrics_storage_backend] = lambda: self.storage
        self.client = TestClient(app)

    def _hdr(self, uid: uuid.UUID, sid: uuid.UUID) -> dict[str, str]:
        tok, _ = create_access_token(user_id=uid, session_id=sid)
        return {"Authorization": f"Bearer {tok}"}

    def test_01_revoked_expired_sessions_and_malformed_inputs(self) -> None:
        revoked_hdr = self._hdr(self.admin_id, self.revoked_sess_id)
        expired_hdr = self._hdr(self.admin_id, self.expired_sess_id)
        adm_hdr = self._hdr(self.admin_id, self.adm_sess_id)

        for path in ("/api/v1/analyses", "/api/v1/fingerprints", "/api/v1/dna-records"):
            self.assertEqual(self.client.get(path, headers=revoked_hdr).status_code, 401)
            self.assertEqual(self.client.get(path, headers=expired_hdr).status_code, 401)

        # Malformed UUID & invalid pagination return 422 without stack traces
        r_uuid = self.client.get("/api/v1/analyses/not-a-uuid", headers=adm_hdr)
        self.assertEqual(r_uuid.status_code, 422)
        self.assertNotIn("Traceback", r_uuid.text)
        self.assertEqual(
            self.client.get("/api/v1/dna-records?page=0&page_size=500", headers=adm_hdr).status_code,
            422,
        )

    def test_02_restricted_reviewer_read_only_across_phase4(self) -> None:
        adm_hdr = self._hdr(self.admin_id, self.adm_sess_id)
        rev_hdr = self._hdr(self.reviewer_id, self.rev_sess_id)

        # Admin creates baseline records
        ana_id = self.client.post(
            "/api/v1/analyses/image",
            headers=adm_hdr,
            json={"case_id": str(self.case_id), "evidence_id": str(self.ev_id)},
        ).json()["id"]
        fp_id = self.client.post(
            "/api/v1/fingerprints",
            headers=adm_hdr,
            json={
                "case_id": str(self.case_id),
                "category": "Latent",
                "collection_location": "Door",
                "collection_datetime": datetime.now(timezone.utc).isoformat(),
                "collected_by": "Admin",
                "description": "FP",
            },
        ).json()["id"]
        dna_id = self.client.post(
            "/api/v1/dna-records",
            headers=adm_hdr,
            json={
                "case_id": str(self.case_id),
                "sample_type": "Blood",
                "collection_location": "Floor",
                "collection_datetime": datetime.now(timezone.utc).isoformat(),
                "collected_by": "Admin",
                "laboratory_name": "Lab",
                "description": "DNA",
            },
        ).json()["id"]

        # Reviewer CAN read
        for path in (
            f"/api/v1/analyses/{ana_id}",
            f"/api/v1/fingerprints/{fp_id}",
            f"/api/v1/dna-records/{dna_id}",
        ):
            self.assertEqual(self.client.get(path, headers=rev_hdr).status_code, 200)

        # Reviewer CANNOT mutate records or upload files
        self.assertEqual(
            self.client.post(
                "/api/v1/analyses/image",
                headers=rev_hdr,
                json={"case_id": str(self.case_id), "evidence_id": str(self.ev_id)},
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.patch(
                f"/api/v1/fingerprints/{fp_id}",
                headers=rev_hdr,
                json={"status": "Reviewed"},
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                f"/api/v1/dna-records/{dna_id}/profiles",
                headers=rev_hdr,
                json={
                    "profile_label": "Blocked",
                    "profile_type": "Autosomal STR",
                    "examiner_summary": "Blocked",
                },
            ).status_code,
            403,
        )

    def test_03_concurrent_dna_sequence_and_audit_sanitization(self) -> None:
        adm_hdr = self._hdr(self.admin_id, self.adm_sess_id)
        c1 = TestClient(app)
        c2 = TestClient(app)
        payload = {
            "case_id": str(self.case_id),
            "sample_type": "Saliva",
            "collection_location": "Cup",
            "collection_datetime": datetime.now(timezone.utc).isoformat(),
            "collected_by": "Admin",
            "laboratory_name": "Lab",
            "description": "Concurrent DNA",
        }

        def post_dna(cli):
            return cli.post("/api/v1/dna-records", headers=adm_hdr, json=payload)

        with ThreadPoolExecutor(max_workers=2) as pool:
            r1, r2 = pool.submit(post_dna, c1).result(), pool.submit(post_dna, c2).result()

        self.assertEqual(r1.status_code, 201)
        self.assertEqual(r2.status_code, 201)
        self.assertNotEqual(r1.json()["record_code"], r2.json()["record_code"])

        # Audit log sanitization check for this case
        with self.SessionLocal() as db:
            logs = (
                db.query(AuditLog)
                .filter(AuditLog.case_id == self.case_id)
                .all()
            )
            self.assertGreater(len(logs), 0)
            for log in logs:
                serialized = str(log.details_json or {}).lower()
                for forbidden in ("password", "token", "secret", "storage_object_key", "biometrics/"):
                    self.assertNotIn(forbidden, serialized)

    def test_04_all_batch_1_2_3_tables_and_sequences_present(self) -> None:
        with self.engine.connect() as conn:
            tables = {
                r[0]
                for r in conn.execute(
                    text("SELECT tablename FROM pg_tables WHERE schemaname='public'")
                ).fetchall()
            }
            expected_21 = {
                # Batch 1 (6)
                "users", "roles", "permissions", "user_roles", "role_permissions", "user_sessions",
                # Batch 1/2 Audit + Batch 2 (6)
                "audit_logs", "cases", "case_assignments", "live_capture_sessions",
                "evidence_items", "evidence_custody_events",
                # Batch 3 (9)
                "ai_analysis_records", "analysis_derivatives", "analysis_reviews",
                "fingerprint_records", "fingerprint_comparisons",
                "dna_records", "dna_lab_reports", "dna_profiles", "dna_manual_comparisons",
            }
            self.assertTrue(expected_21.issubset(tables))

            seqs = {
                r[0]
                for r in conn.execute(
                    text("SELECT sequencename FROM pg_sequences WHERE schemaname='public'")
                ).fetchall()
            }
            for s in (
                "seq_case_code",
                "seq_evidence_code",
                "seq_live_capture_session_code",
                "seq_img_analysis_code",
                "seq_vid_analysis_code",
                "seq_fingerprint_code",
                "seq_dna_code",
            ):
                self.assertIn(s, seqs)


if __name__ == "__main__":
    unittest.main()
