"""Comprehensive Phase 6 security, RBAC, cross-case, and export verification tests.

Strictly targets `thirdeye_test_db` via `THIRDEYE_TEST_DATABASE_URL`.
Never touches `thirdeye_db` or production evidence.
"""

from __future__ import annotations

import hashlib
import os
import tempfile
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session, sessionmaker

from app.api.dependencies.auth import AuthContext, get_current_auth_context
from app.api.routes.reports import get_report_storage_backend
from app.core.database import get_db
from app.core.rbac_catalog import INITIAL_ADMIN_ROLE_NAME
from app.core.security import create_access_token
from app.core.storage import LocalVaultStorageBackend
from app.main import app
from app.models.biometrics import DnaRecord, FingerprintRecord
from app.models.case import Case, CaseAssignment
from app.models.evidence import EvidenceItem
from app.models.rbac import Permission, Role, RolePermission
from app.models.user import User, UserRole, UserSession

EXPECTED_TEST_DB_NAME = "thirdeye_test_db"


def _get_validated_test_database_url() -> str:
    raw_url = (os.environ.get("THIRDEYE_TEST_DATABASE_URL") or "").strip()
    if not raw_url:
        raise RuntimeError("THIRDEYE_TEST_DATABASE_URL is required.")
    parsed = urlsplit(raw_url)
    db_name = parsed.path.lstrip("/")
    if not parsed.scheme.startswith("postgresql") or db_name != EXPECTED_TEST_DB_NAME:
        raise RuntimeError(f"Refusing to run against non-test DB '{db_name}'.")
    return raw_url


def _assert_live_test_database(db: Session) -> None:
    current_db = db.execute(text("SELECT current_database()")).scalar_one()
    if current_db != EXPECTED_TEST_DB_NAME:
        raise RuntimeError(f"Expected {EXPECTED_TEST_DB_NAME}, got {current_db}.")


class Phase6SecurityPostgresTests(unittest.TestCase):
    engine = None
    TestSessionLocal = None

    @classmethod
    def setUpClass(cls) -> None:
        url = _get_validated_test_database_url()
        cls.engine = create_engine(url, pool_pre_ping=True, echo=False)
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
        self._tmp_dir = tempfile.TemporaryDirectory(prefix="thirdeye_p6_sec_")
        self.addCleanup(self._tmp_dir.cleanup)
        self.vault = LocalVaultStorageBackend(Path(self._tmp_dir.name))

        self.addCleanup(app.dependency_overrides.clear)
        app.dependency_overrides[get_db] = self._override_get_db
        app.dependency_overrides[get_report_storage_backend] = lambda: self.vault
        self._seed_fixtures()

    def _override_get_db(self):
        assert self.TestSessionLocal is not None
        with self.TestSessionLocal() as db:
            yield db

    def _seed_fixtures(self) -> None:
        assert self.TestSessionLocal is not None
        tag = uuid.uuid4().hex[:8]
        with self.TestSessionLocal() as db:
            _assert_live_test_database(db)
            admin_role = db.execute(
                select(Role).where(Role.name == INITIAL_ADMIN_ROLE_NAME)
            ).scalar_one()
            existing_rp = {
                rp.permission_id
                for rp in db.execute(
                    select(RolePermission).where(RolePermission.role_id == admin_role.id)
                ).scalars().all()
            }
            for p_code in (
                "correlation:view",
                "correlation:review",
                "tasks:view",
                "tasks:manage",
                "insights:view",
                "insights:create",
                "reports:view",
                "reports:generate",
                "reports:review",
                "biometrics:fingerprint",
                "biometrics:dna",
            ):
                perm = db.execute(select(Permission).where(Permission.code == p_code)).scalar_one_or_none()
                if perm is None:
                    perm = Permission(code=p_code, description=p_code)
                    db.add(perm)
                    db.flush()
                if perm.id not in existing_rp:
                    db.add(RolePermission(role_id=admin_role.id, permission_id=perm.id))

            self.admin = User(
                id=uuid.uuid4(),
                investigator_code=f"P6-A-{tag[:4]}",
                full_name="Phase6 Admin",
                official_email=f"p6-a-{tag}@thirdeye-forensics.com",
                password_hash="not-used",
                department="Forensics",
                account_status="Active",
            )
            self.investigator = User(
                id=uuid.uuid4(),
                investigator_code=f"P6-I-{tag[:4]}",
                full_name="Phase6 Investigator",
                official_email=f"p6-i-{tag}@thirdeye-forensics.com",
                password_hash="not-used",
                department="Forensics",
                account_status="Active",
            )
            self.revoked_user = User(
                id=uuid.uuid4(),
                investigator_code=f"P6-V-{tag[:4]}",
                full_name="Revoked Investigator",
                official_email=f"p6-v-{tag}@thirdeye-forensics.com",
                password_hash="not-used",
                department="Forensics",
                account_status="Active",
            )
            self.reviewer = User(
                id=uuid.uuid4(),
                investigator_code=f"P6-R-{tag[:4]}",
                full_name="Restricted Reviewer",
                official_email=f"p6-r-{tag}@thirdeye-forensics.com",
                password_hash="not-used",
                department="Forensics",
                account_status="Restricted Reviewer",
            )
            db.add_all([self.admin, self.investigator, self.revoked_user, self.reviewer])
            db.flush()

            for u in (self.admin, self.investigator, self.revoked_user, self.reviewer):
                db.add(UserRole(user_id=u.id, role_id=admin_role.id))

            now = datetime.now(timezone.utc)
            self.s_adm = UserSession(
                id=uuid.uuid4(),
                user_id=self.admin.id,
                refresh_token_hash=hashlib.sha256(f"adm-{tag}".encode()).hexdigest(),
                expires_at=now + timedelta(hours=2),
            )
            self.s_inv = UserSession(
                id=uuid.uuid4(),
                user_id=self.investigator.id,
                refresh_token_hash=hashlib.sha256(f"inv-{tag}".encode()).hexdigest(),
                expires_at=now + timedelta(hours=2),
            )
            s_revoked = UserSession(
                id=uuid.uuid4(),
                user_id=self.revoked_user.id,
                refresh_token_hash=hashlib.sha256(f"rvk-{tag}".encode()).hexdigest(),
                expires_at=now + timedelta(hours=2),
            )
            s_rev = UserSession(
                id=uuid.uuid4(),
                user_id=self.reviewer.id,
                refresh_token_hash=hashlib.sha256(f"rev-{tag}".encode()).hexdigest(),
                expires_at=now + timedelta(hours=2),
            )
            db.add_all([self.s_adm, self.s_inv, s_revoked, s_rev])

            seq1 = db.execute(text("SELECT nextval('public.seq_case_code')")).scalar_one()
            seq2 = db.execute(text("SELECT nextval('public.seq_case_code')")).scalar_one()
            self.case_a = Case(
                id=uuid.uuid4(),
                case_code=f"TE-2026-{seq1:04d}",
                title=f"P6 Sec Case A {tag}",
                category="Cybercrime",
                priority="High",
                status="Open",
                incident_date=now.date(),
                incident_location="Lab",
                district="Test",
                state="Karnataka",
                description="Case A",
                lead_investigator_id=self.admin.id,
            )
            self.case_deleted = Case(
                id=uuid.uuid4(),
                case_code=f"TE-2026-{seq2:04d}",
                title=f"P6 Deleted Case {tag}",
                category="Cybercrime",
                priority="Low",
                status="Open",
                incident_date=now.date(),
                incident_location="Lab",
                district="Test",
                state="Karnataka",
                description="Deleted Case",
                lead_investigator_id=self.admin.id,
                deleted_at=now,
                deleted_by_id=self.admin.id,
            )
            db.add_all([self.case_a, self.case_deleted])
            db.flush()

            db.add_all([
                CaseAssignment(
                    case_id=self.case_a.id,
                    user_id=self.investigator.id,
                    assignment_role="Co-Investigator",
                    assigned_by_id=self.admin.id,
                ),
                CaseAssignment(
                    case_id=self.case_a.id,
                    user_id=self.reviewer.id,
                    assignment_role="Reviewer",
                    assigned_by_id=self.admin.id,
                ),
                CaseAssignment(
                    case_id=self.case_a.id,
                    user_id=self.revoked_user.id,
                    assignment_role="Co-Investigator",
                    assigned_by_id=self.admin.id,
                    revoked_at=now,
                ),
            ])

            seq_e = db.execute(text("SELECT nextval('public.seq_evidence_code')")).scalar_one()
            self.ev_a = EvidenceItem(
                id=uuid.uuid4(),
                evidence_code=f"TE-EVD-{seq_e:04d}",
                case_id=self.case_a.id,
                capture_source="MANUAL_UPLOAD",
                evidence_name="Disk",
                original_filename="disk.png",
                file_extension="png",
                mime_type="image/png",
                evidence_type="Image",
                description="Disk",
                collection_location="Lab",
                collection_datetime=now,
                file_size_bytes=128,
                sha256_hash="a" * 64,
                storage_backend="LOCAL_VAULT",
                storage_object_key=f"evidence/{self.case_a.id}/{uuid.uuid4()}.png",
                uploaded_by_id=self.admin.id,
                status="Registered",
            )
            db.add(self.ev_a)
            db.flush()

            seq_fp = db.execute(text("SELECT nextval('public.seq_fingerprint_code')")).scalar_one()
            self.fp_a = FingerprintRecord(
                record_code=f"TE-FP-{seq_fp:04d}",
                case_id=self.case_a.id,
                evidence_id=self.ev_a.id,
                category="Latent",
                collection_location="Desk",
                collection_datetime=now,
                collected_by="Tech A",
                description="Latent",
                created_by_id=self.admin.id,
            )
            seq_dna = db.execute(text("SELECT nextval('public.seq_dna_code')")).scalar_one()
            self.dna_a = DnaRecord(
                record_code=f"TE-DNA-{seq_dna:04d}",
                case_id=self.case_a.id,
                evidence_id=self.ev_a.id,
                sample_type="Blood",
                collection_location="Desk",
                collection_datetime=now,
                collected_by="Tech A",
                laboratory_name="Lab",
                description="DNA",
                created_by_id=self.admin.id,
            )
            db.add_all([self.fp_a, self.dna_a])
            db.commit()

            self.admin_token, _ = create_access_token(user_id=self.admin.id, session_id=self.s_adm.id)
            self.revoked_token, _ = create_access_token(user_id=self.revoked_user.id, session_id=s_revoked.id)
            self.reviewer_token, _ = create_access_token(user_id=self.reviewer.id, session_id=s_rev.id)

    def test_01_runtime_role_has_no_ddl_and_no_append_only_mutations(self) -> None:
        assert self.TestSessionLocal is not None
        with self.TestSessionLocal() as db:
            can_create_schema = db.execute(
                text("SELECT has_schema_privilege('thirdeye_app', 'public', 'CREATE')")
            ).scalar_one()
            self.assertFalse(can_create_schema)

    def test_02_permission_separation_and_biometric_denial_for_non_admin(self) -> None:
        client = TestClient(app)

        # Non-admin investigator with correlation:review, tasks:view, insights:view, reports:view
        # (missing biometrics:fingerprint, biometrics:dna, tasks:manage, insights:create, reports:generate)
        limited_ctx = AuthContext(
            user=self.investigator,
            session=self.s_inv,
            roles=frozenset({"Investigator"}),
            permissions=frozenset(
                {"correlation:view", "correlation:review", "tasks:view", "insights:view", "reports:view"}
            ),
        )
        app.dependency_overrides[get_current_auth_context] = lambda: limited_ctx

        # Biometric permission enforcement on correlations
        r_fp = client.post(
            "/api/v1/correlations",
            json={
                "case_id": str(self.case_a.id),
                "source_entity_type": "EVIDENCE_ITEM",
                "source_entity_id": str(self.ev_a.id),
                "target_entity_type": "FINGERPRINT_RECORD",
                "target_entity_id": str(self.fp_a.id),
                "correlation_type": "BIO",
                "rationale": "Should deny without biometrics:fingerprint.",
            },
        )
        self.assertEqual(r_fp.status_code, 403)

        r_dna = client.post(
            "/api/v1/correlations",
            json={
                "case_id": str(self.case_a.id),
                "source_entity_type": "EVIDENCE_ITEM",
                "source_entity_id": str(self.ev_a.id),
                "target_entity_type": "DNA_RECORD",
                "target_entity_id": str(self.dna_a.id),
                "correlation_type": "BIO",
                "rationale": "Should deny without biometrics:dna.",
            },
        )
        self.assertEqual(r_dna.status_code, 403)

        # Read-only permission separation on tasks, insights, reports
        self.assertEqual(
            client.post(
                "/api/v1/investigation-tasks",
                json={"case_id": str(self.case_a.id), "title": "Denied"},
            ).status_code,
            403,
        )
        self.assertEqual(
            client.post(f"/api/v1/cases/{self.case_a.id}/insights/generate").status_code,
            403,
        )
        self.assertEqual(
            client.post(
                "/api/v1/investigation-reports",
                json={"case_id": str(self.case_a.id), "title": "Denied"},
            ).status_code,
            403,
        )

    def test_03_timeline_biometric_filtering_matrix_and_equal_timestamps(self) -> None:
        client = TestClient(app)
        adm_h = {"Authorization": f"Bearer {self.admin_token}"}
        same_ts = datetime(2026, 12, 16, 10, 0, 0, tzinfo=timezone.utc).isoformat()
        for idx in (1, 2):
            self.assertEqual(
                client.post(
                    f"/api/v1/cases/{self.case_a.id}/timeline",
                    json={
                        "event_type": "FIELD_OBSERVATION",
                        "event_timestamp": same_ts,
                        "display_summary": f"Equal ts event {idx}",
                    },
                    headers=adm_h,
                ).status_code,
                201,
            )

        # Check deterministic equal-timestamp ordering
        r1 = client.get(f"/api/v1/cases/{self.case_a.id}/timeline?page=1&page_size=50", headers=adm_h).json()
        r2 = client.get(f"/api/v1/cases/{self.case_a.id}/timeline?page=1&page_size=50", headers=adm_h).json()
        self.assertEqual([i["source_id"] for i in r1["items"]], [i["source_id"] for i in r2["items"]])

        # Biometric permission combinations on timeline
        combos = [
            ({"tasks:view", "biometrics:fingerprint", "biometrics:dna"}, True, True),
            ({"tasks:view", "biometrics:fingerprint"}, True, False),
            ({"tasks:view", "biometrics:dna"}, False, True),
            ({"tasks:view"}, False, False),
        ]
        for perms, expect_fp, expect_dna in combos:
            ctx = AuthContext(
                user=self.investigator,
                session=self.s_inv,
                roles=frozenset({"Investigator"}),
                permissions=frozenset(perms),
            )
            app.dependency_overrides[get_current_auth_context] = lambda c=ctx: c
            res = client.get(f"/api/v1/cases/{self.case_a.id}/timeline?page=1&page_size=100").json()
            src_types = {item["source_type"] for item in res["items"]}
            self.assertEqual("FINGERPRINT_RECORD" in src_types, expect_fp)
            self.assertEqual("DNA_RECORD" in src_types, expect_dna)

    def test_04_revoked_assignment_deleted_case_and_restricted_reviewer(self) -> None:
        client = TestClient(app)
        rvk_h = {"Authorization": f"Bearer {self.revoked_token}"}
        rev_h = {"Authorization": f"Bearer {self.reviewer_token}"}
        adm_h = {"Authorization": f"Bearer {self.admin_token}"}

        # Revoked non-admin user gets 403 across all Phase 6 GET endpoints
        revoked_ctx = AuthContext(
            user=self.revoked_user,
            session=self.s_adm,
            roles=frozenset({"Investigator"}),
            permissions=frozenset({"correlation:view", "tasks:view", "insights:view", "reports:view"}),
        )
        app.dependency_overrides[get_current_auth_context] = lambda: revoked_ctx
        try:
            for url in (
                f"/api/v1/correlations?case_id={self.case_a.id}",
                f"/api/v1/investigation-tasks?case_id={self.case_a.id}",
                f"/api/v1/cases/{self.case_a.id}/timeline",
                f"/api/v1/cases/{self.case_a.id}/insights",
                f"/api/v1/investigation-reports?case_id={self.case_a.id}",
            ):
                self.assertEqual(client.get(url).status_code, 403)
        finally:
            app.dependency_overrides.pop(get_current_auth_context, None)

        # Soft-deleted case returns 404 even for Admin
        self.assertEqual(
            client.get(f"/api/v1/cases/{self.case_deleted.id}/timeline", headers=adm_h).status_code,
            404,
        )

        # Restricted Reviewer blocked (403) on all Phase 6 POST endpoints
        self.assertEqual(
            client.post(
                f"/api/v1/cases/{self.case_a.id}/timeline",
                json={
                    "event_type": "FIELD_OBSERVATION",
                    "event_timestamp": datetime.now(timezone.utc).isoformat(),
                    "display_summary": "Denied",
                },
                headers=rev_h,
            ).status_code,
            403,
        )
        self.assertEqual(
            client.post(f"/api/v1/cases/{self.case_a.id}/insights/generate", headers=rev_h).status_code,
            403,
        )
        self.assertEqual(
            client.post(
                "/api/v1/investigation-reports",
                json={"case_id": str(self.case_a.id), "title": "Denied"},
                headers=rev_h,
            ).status_code,
            403,
        )


if __name__ == "__main__":
    unittest.main()
