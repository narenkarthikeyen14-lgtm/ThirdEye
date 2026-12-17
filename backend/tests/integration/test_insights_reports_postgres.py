"""Isolated PostgreSQL integration tests for Task 6.5 Insights & Investigation Reports.

Strictly targets `thirdeye_test_db` via `THIRDEYE_TEST_DATABASE_URL` and an
isolated temporary LocalVaultStorageBackend. Never touches `thirdeye_db`.
"""

from __future__ import annotations

import hashlib
import os
import tempfile
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.orm import Session, sessionmaker

from app.api.dependencies.auth import AuthContext
from app.api.routes.reports import get_report_storage_backend
from app.core.database import get_db
from app.core.rbac_catalog import INITIAL_ADMIN_ROLE_NAME
from app.core.security import create_access_token
from app.core.storage import LocalVaultStorageBackend
from app.main import app
from app.models.audit import AuditLog
from app.models.biometrics import DnaRecord, FingerprintRecord
from app.models.case import Case, CaseAssignment
from app.models.evidence import EvidenceItem
from app.models.intelligence import InvestigationReportVersion
from app.models.rbac import Permission, Role, RolePermission
from app.models.user import User, UserRole, UserSession
from app.schemas.insights_reports import ReportVersionCreateRequest
from app.services.report_service import create_report_version, export_report_version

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


class InsightsReportsPostgresTests(unittest.TestCase):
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
        self._tmp_dir = tempfile.TemporaryDirectory(prefix="thirdeye_rpt_vault_")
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
                investigator_code=f"RPT-A-{tag[:4]}",
                full_name="Report Admin",
                official_email=f"rpt-a-{tag}@thirdeye-forensics.com",
                password_hash="not-used",
                department="Forensics",
                account_status="Active",
            )
            self.reviewer = User(
                id=uuid.uuid4(),
                investigator_code=f"RPT-R-{tag[:4]}",
                full_name="Restricted Reviewer",
                official_email=f"rpt-r-{tag}@thirdeye-forensics.com",
                password_hash="not-used",
                department="Forensics",
                account_status="Restricted Reviewer",
            )
            db.add_all([self.admin, self.reviewer])
            db.flush()
            db.add(UserRole(user_id=self.admin.id, role_id=admin_role.id))
            db.add(UserRole(user_id=self.reviewer.id, role_id=admin_role.id))

            now = datetime.now(timezone.utc)
            s_adm = UserSession(
                id=uuid.uuid4(),
                user_id=self.admin.id,
                refresh_token_hash=hashlib.sha256(f"adm-{tag}".encode()).hexdigest(),
                expires_at=now + timedelta(hours=2),
            )
            s_rev = UserSession(
                id=uuid.uuid4(),
                user_id=self.reviewer.id,
                refresh_token_hash=hashlib.sha256(f"rev-{tag}".encode()).hexdigest(),
                expires_at=now + timedelta(hours=2),
            )
            db.add_all([s_adm, s_rev])

            seq_c = db.execute(text("SELECT nextval('public.seq_case_code')")).scalar_one()
            self.case_a = Case(
                id=uuid.uuid4(),
                case_code=f"TE-2026-{seq_c:04d}",
                title=f"Insights Reports Case {tag}",
                category="Cybercrime",
                priority="High",
                status="Open",
                incident_date=now.date(),
                incident_location="Lab",
                district="Test",
                state="Karnataka",
                description="Case for insights and reports",
                lead_investigator_id=self.admin.id,
            )
            db.add(self.case_a)
            db.flush()

            db.add(
                CaseAssignment(
                    case_id=self.case_a.id,
                    user_id=self.reviewer.id,
                    assignment_role="Reviewer",
                    assigned_by_id=self.admin.id,
                )
            )

            seq_e = db.execute(text("SELECT nextval('public.seq_evidence_code')")).scalar_one()
            ev = EvidenceItem(
                id=uuid.uuid4(),
                evidence_code=f"TE-EVD-{seq_e:04d}",
                case_id=self.case_a.id,
                capture_source="MANUAL_UPLOAD",
                evidence_name="Device Capture",
                original_filename="cap.png",
                file_extension="png",
                mime_type="image/png",
                evidence_type="Image",
                description="Capture",
                collection_location="Lab",
                collection_datetime=now,
                file_size_bytes=256,
                sha256_hash="a" * 64,
                storage_backend="LOCAL_VAULT",
                storage_object_key=f"evidence/{self.case_a.id}/{uuid.uuid4()}.png",
                uploaded_by_id=self.admin.id,
                status="Registered",
            )
            db.add(ev)
            db.flush()

            seq_fp = db.execute(text("SELECT nextval('public.seq_fingerprint_code')")).scalar_one()
            db.add(
                FingerprintRecord(
                    record_code=f"TE-FP-{seq_fp:04d}",
                    case_id=self.case_a.id,
                    evidence_id=ev.id,
                    category="Latent",
                    collection_location="Desk",
                    collection_datetime=now,
                    collected_by="Tech A",
                    description="Latent print",
                    created_by_id=self.admin.id,
                )
            )
            seq_dna = db.execute(text("SELECT nextval('public.seq_dna_code')")).scalar_one()
            db.add(
                DnaRecord(
                    record_code=f"TE-DNA-{seq_dna:04d}",
                    case_id=self.case_a.id,
                    evidence_id=ev.id,
                    sample_type="Blood",
                    collection_location="Desk",
                    collection_datetime=now,
                    collected_by="Tech A",
                    laboratory_name="Lab",
                    description="DNA sample",
                    created_by_id=self.admin.id,
                )
            )
            db.commit()

            self.admin_session = s_adm
            self.admin_token, _ = create_access_token(user_id=self.admin.id, session_id=s_adm.id)
            self.rev_token, _ = create_access_token(user_id=self.reviewer.id, session_id=s_rev.id)

    def test_01_insights_creation_generation_filtering_and_append_only(self) -> None:
        client = TestClient(app)
        adm_h = {"Authorization": f"Bearer {self.admin_token}"}
        rev_h = {"Authorization": f"Bearer {self.rev_token}"}

        # Investigator-authored insight
        r_inv = client.post(
            f"/api/v1/cases/{self.case_a.id}/insights",
            json={
                "insight_category": "INVESTIGATOR_NOTE",
                "insight_data_json": {"summary": "Need secondary hash check."},
                "uncertainty_statement": "Preliminary investigator note pending lab confirmation.",
            },
            headers=adm_h,
        )
        self.assertEqual(r_inv.status_code, 201)
        self.assertEqual(r_inv.json()["source_origin"], "INVESTIGATOR_AUTHORED")

        # System insight snapshot
        r_sys = client.post(f"/api/v1/cases/{self.case_a.id}/insights/generate", headers=adm_h)
        self.assertEqual(r_sys.status_code, 201)
        sys_data = r_sys.json()
        self.assertEqual(sys_data["source_origin"], "SYSTEM_GENERATED")
        self.assertTrue(sys_data["insight_data_json"]["human_review_required"])

        # Filtering & Restricted Reviewer read-only
        r_list = client.get(
            f"/api/v1/cases/{self.case_a.id}/insights?source_origin=SYSTEM_GENERATED",
            headers=rev_h,
        )
        self.assertEqual(r_list.status_code, 200)
        self.assertEqual(r_list.json()["total"], 1)
        self.assertEqual(
            client.post(f"/api/v1/cases/{self.case_a.id}/insights/generate", headers=rev_h).status_code,
            403,
        )

        # Guilt claim rejected (422)
        self.assertEqual(
            client.post(
                f"/api/v1/cases/{self.case_a.id}/insights",
                json={
                    "insight_category": "INVESTIGATOR_NOTE",
                    "insight_data_json": {"note": "test"},
                    "uncertainty_statement": "Subject is proven guilty.",
                },
                headers=adm_h,
            ).status_code,
            422,
        )

        assert self.TestSessionLocal is not None
        with self.TestSessionLocal() as db:
            with self.assertRaises(ProgrammingError):
                db.execute(text("UPDATE public.case_insights_snapshots SET uncertainty_statement = 'tamper'"))
            db.rollback()

        # Verify insights:view ONLY cannot POST /insights or POST /insights/generate (403)
        from app.api.dependencies.auth import get_current_auth_context

        view_only_ctx = AuthContext(
            user=self.admin,
            session=self.admin_session,
            roles=frozenset({INITIAL_ADMIN_ROLE_NAME}),
            permissions=frozenset({"insights:view"}),
        )
        app.dependency_overrides[get_current_auth_context] = lambda: view_only_ctx
        try:
            self.assertEqual(
                client.get(f"/api/v1/cases/{self.case_a.id}/insights").status_code,
                200,
            )
            self.assertEqual(
                client.post(
                    f"/api/v1/cases/{self.case_a.id}/insights",
                    json={
                        "insight_category": "INVESTIGATOR_NOTE",
                        "insight_data_json": {"note": "Should fail"},
                        "uncertainty_statement": "Preliminary note without create permission.",
                    },
                ).status_code,
                403,
            )
            self.assertEqual(
                client.post(f"/api/v1/cases/{self.case_a.id}/insights/generate").status_code,
                403,
            )
        finally:
            app.dependency_overrides.pop(get_current_auth_context, None)

    def test_02_report_lifecycle_concurrent_versions_immutability_and_reviews(self) -> None:
        client = TestClient(app)
        adm_h = {"Authorization": f"Bearer {self.admin_token}"}
        rev_h = {"Authorization": f"Bearer {self.rev_token}"}

        # Create draft + v1 with persisted artifact
        r_create = client.post(
            "/api/v1/investigation-reports",
            json={
                "case_id": str(self.case_a.id),
                "title": "Forensic Findings Draft",
                "initial_content_json": {"section": "Initial summary"},
                "persist_artifact": True,
            },
            headers=adm_h,
        )
        self.assertEqual(r_create.status_code, 201, r_create.text)
        rpt_id = r_create.json()["id"]
        rpt_code = r_create.json()["report_code"]
        self.assertTrue(rpt_code.startswith("TE-RPT-"))
        self.assertEqual(r_create.json()["status"], "DRAFT")

        # Concurrent version creation (2 threads -> distinct sequential v2, v3)
        def _add_ver(idx: int) -> int:
            assert self.TestSessionLocal is not None
            with self.TestSessionLocal() as s:
                auth_ctx = AuthContext(
                    user=self.admin,
                    session=self.admin_session,
                    roles=frozenset({INITIAL_ADMIN_ROLE_NAME}),
                    permissions=frozenset({"reports:generate", "biometrics:fingerprint", "biometrics:dna"}),
                )
                v = create_report_version(
                    s,
                    report_id=uuid.UUID(rpt_id),
                    payload=ReportVersionCreateRequest(content_json={"seq": idx}),
                    storage=self.vault,
                    auth_ctx=auth_ctx,
                )
                return v.version_number

        with ThreadPoolExecutor(max_workers=2) as pool:
            nums = sorted(list(pool.map(_add_ver, [1, 2])))
        self.assertEqual(nums, [2, 3])

        # Submit -> Attempt review of older v1 rejected (400) -> Request changes on v3 -> New v4 -> Submit -> Approve
        self.assertEqual(client.post(f"/api/v1/investigation-reports/{rpt_id}/submit", headers=adm_h).status_code, 200)
        vers = client.get(f"/api/v1/investigation-reports/{rpt_id}/versions", headers=adm_h).json()["items"]
        v1_id = vers[0]["id"]
        v3_id = vers[-1]["id"]

        self.assertEqual(
            client.post(
                f"/api/v1/investigation-reports/{rpt_id}/reviews",
                json={"version_id": v1_id, "review_decision": "APPROVED", "rationale": "Old version"},
                headers=adm_h,
            ).status_code,
            400,
        )
        self.assertEqual(
            client.post(
                f"/api/v1/investigation-reports/{rpt_id}/reviews",
                json={"version_id": v3_id, "review_decision": "CHANGES_REQUESTED", "rationale": "Add details."},
                headers=adm_h,
            ).status_code,
            201,
        )

        # Create v4 (transitions CHANGES_REQUESTED -> DRAFT), submit, approve
        v4 = client.post(
            f"/api/v1/investigation-reports/{rpt_id}/versions",
            json={"content_json": {"final": "Revised"}},
            headers=adm_h,
        )
        self.assertEqual(v4.status_code, 201)
        v4_id = v4.json()["id"]
        self.assertEqual(client.post(f"/api/v1/investigation-reports/{rpt_id}/submit", headers=adm_h).status_code, 200)
        self.assertEqual(
            client.post(
                f"/api/v1/investigation-reports/{rpt_id}/reviews",
                json={"version_id": v4_id, "review_decision": "APPROVED", "rationale": "Approved v4."},
                headers=adm_h,
            ).status_code,
            201,
        )

        # Approved report cannot be updated, versioned, or deleted (409)
        self.assertEqual(
            client.patch(f"/api/v1/investigation-reports/{rpt_id}", json={"title": "Mutate"}, headers=adm_h).status_code,
            409,
        )
        self.assertEqual(client.delete(f"/api/v1/investigation-reports/{rpt_id}", headers=adm_h).status_code, 409)
        self.assertEqual(
            client.get(f"/api/v1/investigation-reports/{rpt_id}/versions/{v4_id}/export", headers=rev_h).status_code,
            403,
        )

    def test_03_biometric_permission_filtering_and_exports(self) -> None:
        client = TestClient(app)
        adm_h = {"Authorization": f"Bearer {self.admin_token}"}
        r_create = client.post(
            "/api/v1/investigation-reports",
            json={"case_id": str(self.case_a.id), "title": "Biometric Export Test"},
            headers=adm_h,
        )
        rpt_id = r_create.json()["id"]
        v1_id = client.get(f"/api/v1/investigation-reports/{rpt_id}/versions", headers=adm_h).json()["items"][0]["id"]

        # JSON & Markdown export with full permissions includes fingerprints and dna_records
        r_json = client.get(
            f"/api/v1/investigation-reports/{rpt_id}/versions/{v1_id}/export?format=json",
            headers=adm_h,
        )
        self.assertEqual(r_json.status_code, 200)
        content = r_json.json()["content_json"]["content"]
        self.assertIn("fingerprints", content)
        self.assertIn("dna_records", content)
        self.assertNotIn("storage_object_key", str(r_json.json()))

        r_md = client.get(
            f"/api/v1/investigation-reports/{rpt_id}/versions/{v1_id}/export?format=markdown",
            headers=adm_h,
        )
        self.assertEqual(r_md.status_code, 200)
        self.assertIn("Preliminary", r_md.json()["markdown_content"])

        # Export WITHOUT biometric permissions strips fingerprints & dna_records
        assert self.TestSessionLocal is not None
        with self.TestSessionLocal() as db:
            no_bio_ctx = AuthContext(
                user=self.admin,
                session=self.admin_session,
                roles=frozenset({INITIAL_ADMIN_ROLE_NAME}),
                permissions=frozenset({"reports:generate", "reports:view"}),
            )
            exp_no_bio = export_report_version(
                db,
                report_id=uuid.UUID(rpt_id),
                version_id=uuid.UUID(v1_id),
                export_format="json",
                auth_ctx=no_bio_ctx,
            )
            assert exp_no_bio.content_json is not None
            self.assertNotIn("fingerprints", exp_no_bio.content_json["content"])
            self.assertNotIn("dna_records", exp_no_bio.content_json["content"])

            with self.assertRaises(ProgrammingError):
                db.execute(text("UPDATE public.investigation_report_versions SET version_number = 99"))
            db.rollback()
            with self.assertRaises(ProgrammingError):
                db.execute(text("DELETE FROM public.report_reviews"))
            db.rollback()


if __name__ == "__main__":
    unittest.main()
