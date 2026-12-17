"""Isolated PostgreSQL integration tests for Task 7.2 Templates & 22-Section Assembler.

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
from app.models.analysis import AiAnalysisRecord
from app.models.biometrics import DnaRecord, FingerprintRecord
from app.models.case import Case, CaseAssignment
from app.models.evidence import EvidenceItem
from app.models.intelligence import EvidenceCorrelation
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


class ReportTemplatesPostgresTests(unittest.TestCase):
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
        self._tmp_dir = tempfile.TemporaryDirectory(prefix="thirdeye_t72_")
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
                investigator_code=f"T72-A-{tag[:4]}",
                full_name="T72 Admin",
                official_email=f"t72-a-{tag}@thirdeye-forensics.com",
                password_hash="not-used",
                department="Forensics",
                account_status="Active",
            )
            self.reviewer = User(
                id=uuid.uuid4(),
                investigator_code=f"T72-R-{tag[:4]}",
                full_name="T72 Reviewer",
                official_email=f"t72-r-{tag}@thirdeye-forensics.com",
                password_hash="not-used",
                department="Forensics",
                account_status="Restricted Reviewer",
            )
            db.add_all([self.admin, self.reviewer])
            db.flush()
            db.add(UserRole(user_id=self.admin.id, role_id=admin_role.id))
            db.add(UserRole(user_id=self.reviewer.id, role_id=admin_role.id))

            now = datetime.now(timezone.utc)
            self.s_adm = UserSession(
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
            db.add_all([self.s_adm, s_rev])

            seq1 = db.execute(text("SELECT nextval('public.seq_case_code')")).scalar_one()
            seq2 = db.execute(text("SELECT nextval('public.seq_case_code')")).scalar_one()
            self.case_full = Case(
                id=uuid.uuid4(),
                case_code=f"TE-2026-{seq1:04d}",
                title=f"T72 Full Case {tag}",
                category="Cybercrime",
                priority="High",
                status="Open",
                incident_date=now.date(),
                incident_location="Lab",
                district="Test",
                state="Karnataka",
                description="Full case",
                lead_investigator_id=self.admin.id,
            )
            self.case_empty = Case(
                id=uuid.uuid4(),
                case_code=f"TE-2026-{seq2:04d}",
                title=f"T72 Empty Case {tag}",
                category="Cybercrime",
                priority="Low",
                status="Open",
                incident_date=now.date(),
                incident_location="Lab",
                district="Test",
                state="Karnataka",
                description="Empty case",
                lead_investigator_id=self.admin.id,
            )
            db.add_all([self.case_full, self.case_empty])
            db.flush()
            db.add_all([
                CaseAssignment(
                    case_id=self.case_full.id,
                    user_id=self.admin.id,
                    assignment_role="Lead",
                    assigned_by_id=self.admin.id,
                ),
                CaseAssignment(
                    case_id=self.case_full.id,
                    user_id=self.reviewer.id,
                    assignment_role="Reviewer",
                    assigned_by_id=self.admin.id,
                ),
            ])

            seq_e = db.execute(text("SELECT nextval('public.seq_evidence_code')")).scalar_one()
            ev = EvidenceItem(
                id=uuid.uuid4(),
                evidence_code=f"TE-EVD-{seq_e:04d}",
                case_id=self.case_full.id,
                capture_source="MANUAL_UPLOAD",
                evidence_name="Scene Photo",
                original_filename="scene.png",
                file_extension="png",
                mime_type="image/png",
                evidence_type="Image",
                description="Photo",
                collection_location="Lab",
                collection_datetime=now,
                file_size_bytes=256,
                sha256_hash="a" * 64,
                storage_backend="LOCAL_VAULT",
                storage_object_key=f"evidence/{self.case_full.id}/{uuid.uuid4()}.png",
                uploaded_by_id=self.admin.id,
                status="Registered",
            )
            db.add(ev)
            db.flush()

            seq_img = db.execute(text("SELECT nextval('public.seq_img_analysis_code')")).scalar_one()
            db.add(
                AiAnalysisRecord(
                    analysis_code=f"TE-IMG-{seq_img:04d}",
                    modality="Image",
                    case_id=self.case_full.id,
                    evidence_id=ev.id,
                    source_filename="scene.png",
                    source_sha256="a" * 64,
                    file_size_bytes=256,
                    ai_inference_mode="AI_ENGINE_PRELIMINARY",
                    processing_status="Completed",
                    preliminary_results_json={
                        "observations": [{"detection_class": "person", "confidence": 0.9}],
                        "authenticity": {"overall_status": "NO_ANOMALY_DETECTED"},
                        "human_review_required": True,
                    },
                    created_by_id=self.admin.id,
                )
            )

            seq_fp = db.execute(text("SELECT nextval('public.seq_fingerprint_code')")).scalar_one()
            fp = FingerprintRecord(
                record_code=f"TE-FP-{seq_fp:04d}",
                case_id=self.case_full.id,
                evidence_id=ev.id,
                category="Latent",
                collection_location="Desk",
                collection_datetime=now,
                collected_by="Tech A",
                description="Latent",
                created_by_id=self.admin.id,
            )
            seq_dna = db.execute(text("SELECT nextval('public.seq_dna_code')")).scalar_one()
            dna = DnaRecord(
                record_code=f"TE-DNA-{seq_dna:04d}",
                case_id=self.case_full.id,
                evidence_id=ev.id,
                sample_type="Blood",
                collection_location="Desk",
                collection_datetime=now,
                collected_by="Tech A",
                laboratory_name="Lab",
                description="DNA",
                created_by_id=self.admin.id,
            )
            db.add_all([fp, dna])
            db.flush()

            # Correlation referencing Fingerprint (must be filtered out if biometrics:fingerprint missing)
            seq_cor = db.execute(text("SELECT nextval('public.seq_correlation_code')")).scalar_one()
            db.add(
                EvidenceCorrelation(
                    correlation_code=f"TE-COR-{seq_cor:04d}",
                    case_id=self.case_full.id,
                    source_entity_type="EVIDENCE_ITEM",
                    source_entity_id=ev.id,
                    target_entity_type="FINGERPRINT_RECORD",
                    target_entity_id=fp.id,
                    correlation_type="BIOMETRIC_LINK",
                    source_origin="INVESTIGATOR_CREATED",
                    rationale="Linked evidence to fingerprint.",
                    created_by_id=self.admin.id,
                )
            )
            db.commit()

            self.admin_token, _ = create_access_token(user_id=self.admin.id, session_id=self.s_adm.id)
            self.rev_token, _ = create_access_token(user_id=self.reviewer.id, session_id=s_rev.id)

    def test_01_template_assembly_investigator_sections_and_version_immutability(self) -> None:
        client = TestClient(app)
        adm_h = {"Authorization": f"Bearer {self.admin_token}"}

        # Create v1 with CRIME_SCENE_IMAGE template + investigator sections
        r1 = client.post(
            "/api/v1/investigation-reports",
            json={
                "case_id": str(self.case_full.id),
                "title": "Crime Scene Report",
                "template_id": "CRIME_SCENE_IMAGE",
                "investigator_sections": {
                    "executive_summary": "Investigator authored summary.",
                    "investigator_observations": "Preliminary visual inspection noted.",
                },
            },
            headers=adm_h,
        )
        self.assertEqual(r1.status_code, 201, r1.text)
        rpt_id = r1.json()["id"]

        # Create v2 with COMPREHENSIVE_FORENSIC template (v1 remains CRIME_SCENE_IMAGE)
        r_v2 = client.post(
            f"/api/v1/investigation-reports/{rpt_id}/versions",
            json={"template_id": "COMPREHENSIVE_FORENSIC"},
            headers=adm_h,
        )
        self.assertEqual(r_v2.status_code, 201, r_v2.text)

        vers = client.get(f"/api/v1/investigation-reports/{rpt_id}/versions", headers=adm_h).json()["items"]
        self.assertEqual(vers[0]["content_json"]["template_id"], "CRIME_SCENE_IMAGE")
        self.assertEqual(vers[1]["content_json"]["template_id"], "COMPREHENSIVE_FORENSIC")

        sec_keys_v2 = [s["key"] for s in vers[1]["content_json"]["sections"]]
        self.assertIn("crime_scene_image_analysis", sec_keys_v2)
        self.assertIn("fingerprint_examination", sec_keys_v2)
        self.assertIn("dna_records_and_lab_reports", sec_keys_v2)
        self.assertIn("limitations_and_uncertainty", sec_keys_v2)

        # Incomplete/empty case omits optional empty sections
        r_empty = client.post(
            "/api/v1/investigation-reports",
            json={
                "case_id": str(self.case_empty.id),
                "title": "Empty Case Report",
                "template_id": "COMPREHENSIVE_FORENSIC",
            },
            headers=adm_h,
        )
        self.assertEqual(r_empty.status_code, 201)
        empty_id = r_empty.json()["id"]
        empty_vers = client.get(f"/api/v1/investigation-reports/{empty_id}/versions", headers=adm_h).json()["items"]
        empty_keys = [s["key"] for s in empty_vers[0]["content_json"]["sections"]]
        self.assertNotIn("evidence_register", empty_keys)
        self.assertIn("limitations_and_uncertainty", empty_keys)

    def test_02_indirect_biometric_leakage_prevented_and_exports_work(self) -> None:
        client = TestClient(app)
        adm_h = {"Authorization": f"Bearer {self.admin_token}"}
        rev_h = {"Authorization": f"Bearer {self.rev_token}"}

        # Create comprehensive report as admin (includes fingerprint & DNA)
        r1 = client.post(
            "/api/v1/investigation-reports",
            json={
                "case_id": str(self.case_full.id),
                "title": "Biometric Leakage Test",
                "template_id": "COMPREHENSIVE_FORENSIC",
            },
            headers=adm_h,
        )
        rpt_id = r1.json()["id"]
        v1_id = client.get(f"/api/v1/investigation-reports/{rpt_id}/versions", headers=adm_h).json()["items"][0]["id"]

        # Non-admin without biometric permissions must not see fingerprint/DNA sections or biometric correlations
        no_bio_ctx = AuthContext(
            user=self.admin,
            session=self.s_adm,
            roles=frozenset({"Investigator"}),
            permissions=frozenset({"reports:view", "reports:generate"}),
        )
        app.dependency_overrides[get_current_auth_context] = lambda: no_bio_ctx
        try:
            r_no_bio = client.post(
                f"/api/v1/investigation-reports/{rpt_id}/versions",
                json={"template_id": "COMPREHENSIVE_FORENSIC"},
            )
            self.assertEqual(r_no_bio.status_code, 201)
            v_no_bio = r_no_bio.json()
            sec_keys = [s["key"] for s in v_no_bio["content_json"]["sections"]]
            self.assertNotIn("fingerprint_examination", sec_keys)
            self.assertNotIn("dna_records_and_lab_reports", sec_keys)
            # Indirect correlation referencing FINGERPRINT_RECORD must be excluded
            self.assertNotIn("evidence_correlations", sec_keys)
            self.assertEqual(v_no_bio["content_json"]["correlations"], [])
        finally:
            app.dependency_overrides.pop(get_current_auth_context, None)

        # JSON & Markdown exports still work
        self.assertEqual(
            client.get(
                f"/api/v1/investigation-reports/{rpt_id}/versions/{v1_id}/export?format=json",
                headers=adm_h,
            ).status_code,
            200,
        )
        self.assertEqual(
            client.get(
                f"/api/v1/investigation-reports/{rpt_id}/versions/{v1_id}/export?format=markdown",
                headers=adm_h,
            ).status_code,
            200,
        )
        # Restricted Reviewer cannot create/export
        self.assertEqual(
            client.post(
                "/api/v1/investigation-reports",
                json={"case_id": str(self.case_full.id), "title": "Denied"},
                headers=rev_h,
            ).status_code,
            403,
        )


if __name__ == "__main__":
    unittest.main()
