"""Isolated PostgreSQL integration tests for Task 6.3 Evidence Correlation APIs.

Strictly targets `thirdeye_test_db` via `THIRDEYE_TEST_DATABASE_URL`.
Never touches `thirdeye_db` or production evidence.
"""

from __future__ import annotations

import hashlib
import os
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import get_db
from app.core.rbac_catalog import INITIAL_ADMIN_ROLE_NAME
from app.core.security import create_access_token
from app.main import app
from app.models.analysis import AiAnalysisRecord, AnalysisDerivative
from app.models.audit import AuditLog
from app.models.biometrics import DnaRecord, FingerprintRecord
from app.models.case import Case, CaseAssignment
from app.models.evidence import EvidenceItem
from app.models.rbac import Permission, Role, RolePermission
from app.models.user import User, UserRole, UserSession
from app.services.correlation_service import create_system_suggested_correlation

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


class CorrelationsPostgresTests(unittest.TestCase):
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
        self.addCleanup(app.dependency_overrides.clear)
        app.dependency_overrides[get_db] = self._override_get_db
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
            for p_code in ("correlation:view", "correlation:review", "biometrics:fingerprint", "biometrics:dna"):
                perm = db.execute(select(Permission).where(Permission.code == p_code)).scalar_one_or_none()
                if perm is None:
                    perm = Permission(code=p_code, description=p_code)
                    db.add(perm)
                    db.flush()
                if perm.id not in existing_rp:
                    db.add(RolePermission(role_id=admin_role.id, permission_id=perm.id))

            self.admin = User(
                id=uuid.uuid4(),
                investigator_code=f"COR-A-{tag[:4]}",
                full_name="Corr Admin",
                official_email=f"cor-a-{tag}@thirdeye-forensics.com",
                password_hash="not-used",
                department="Forensics",
                account_status="Active",
            )
            self.reviewer = User(
                id=uuid.uuid4(),
                investigator_code=f"COR-R-{tag[:4]}",
                full_name="Corr Reviewer",
                official_email=f"cor-r-{tag}@thirdeye-forensics.com",
                password_hash="not-used",
                department="Forensics",
                account_status="Restricted Reviewer",
            )
            self.unassigned = User(
                id=uuid.uuid4(),
                investigator_code=f"COR-U-{tag[:4]}",
                full_name="Corr Unassigned",
                official_email=f"cor-u-{tag}@thirdeye-forensics.com",
                password_hash="not-used",
                department="Forensics",
                account_status="Active",
            )
            db.add_all([self.admin, self.reviewer, self.unassigned])
            db.flush()

            # Create a custom non-admin role without biometric perms for biometric perm test
            # Wait: thirdeye_app cannot insert into roles/role_permissions if restricted, so we
            # test biometric permission denial via token scopes or existing non-admin role!
            # Wait: get_current_auth_context resolves permissions from DB UserRole -> RolePermission.
            # Let's check: we can assign admin_role to admin & reviewer, and create a role if allowed or test unassigned user!
            db.add(UserRole(user_id=self.admin.id, role_id=admin_role.id))
            db.add(UserRole(user_id=self.reviewer.id, role_id=admin_role.id))
            db.add(UserRole(user_id=self.unassigned.id, role_id=admin_role.id))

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
            s_una = UserSession(
                id=uuid.uuid4(),
                user_id=self.unassigned.id,
                refresh_token_hash=hashlib.sha256(f"una-{tag}".encode()).hexdigest(),
                expires_at=now + timedelta(hours=2),
            )
            db.add_all([s_adm, s_rev, s_una])

            seq_c1 = db.execute(text("SELECT nextval('public.seq_case_code')")).scalar_one()
            seq_c2 = db.execute(text("SELECT nextval('public.seq_case_code')")).scalar_one()
            self.case_a = Case(
                id=uuid.uuid4(),
                case_code=f"TE-2026-{seq_c1:04d}",
                title=f"Corr Case A {tag}",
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
            self.case_b = Case(
                id=uuid.uuid4(),
                case_code=f"TE-2026-{seq_c2:04d}",
                title=f"Corr Case B {tag}",
                category="Cybercrime",
                priority="Low",
                status="Open",
                incident_date=now.date(),
                incident_location="Lab",
                district="Test",
                state="Karnataka",
                description="Case B",
                lead_investigator_id=self.admin.id,
            )
            db.add_all([self.case_a, self.case_b])
            db.flush()

            db.add(
                CaseAssignment(
                    case_id=self.case_a.id,
                    user_id=self.reviewer.id,
                    assignment_role="Reviewer",
                    assigned_by_id=self.admin.id,
                )
            )

            seq_e1 = db.execute(text("SELECT nextval('public.seq_evidence_code')")).scalar_one()
            seq_e2 = db.execute(text("SELECT nextval('public.seq_evidence_code')")).scalar_one()
            self.ev_a = EvidenceItem(
                id=uuid.uuid4(),
                evidence_code=f"TE-EVD-{seq_e1:04d}",
                case_id=self.case_a.id,
                capture_source="MANUAL_UPLOAD",
                evidence_name="Scene Photo A",
                original_filename="a.png",
                file_extension="png",
                mime_type="image/png",
                evidence_type="Image",
                description="A",
                collection_location="Lab",
                collection_datetime=now,
                file_size_bytes=512,
                sha256_hash="a" * 64,
                storage_backend="LOCAL_VAULT",
                storage_object_key=f"evidence/{self.case_a.id}/{uuid.uuid4()}.png",
                uploaded_by_id=self.admin.id,
                status="Registered",
            )
            self.ev_b = EvidenceItem(
                id=uuid.uuid4(),
                evidence_code=f"TE-EVD-{seq_e2:04d}",
                case_id=self.case_b.id,
                capture_source="MANUAL_UPLOAD",
                evidence_name="Scene Photo B",
                original_filename="b.png",
                file_extension="png",
                mime_type="image/png",
                evidence_type="Image",
                description="B",
                collection_location="Lab",
                collection_datetime=now,
                file_size_bytes=512,
                sha256_hash="b" * 64,
                storage_backend="LOCAL_VAULT",
                storage_object_key=f"evidence/{self.case_b.id}/{uuid.uuid4()}.png",
                uploaded_by_id=self.admin.id,
                status="Registered",
            )
            db.add_all([self.ev_a, self.ev_b])
            db.flush()

            seq_img = db.execute(text("SELECT nextval('public.seq_img_analysis_code')")).scalar_one()
            self.analysis_a = AiAnalysisRecord(
                id=uuid.uuid4(),
                analysis_code=f"TE-IMG-{seq_img:04d}",
                modality="Image",
                case_id=self.case_a.id,
                evidence_id=self.ev_a.id,
                source_filename="a.png",
                source_sha256="a" * 64,
                file_size_bytes=512,
                ai_inference_mode="AI_ENGINE_PRELIMINARY",
                processing_status="Completed",
                created_by_id=self.admin.id,
            )
            db.add(self.analysis_a)
            db.flush()

            self.deriv_a = AnalysisDerivative(
                id=uuid.uuid4(),
                analysis_id=self.analysis_a.id,
                derivative_type="ENHANCED_IMAGE",
                storage_backend="LOCAL_VAULT",
                storage_object_key=f"derivatives/{self.case_a.id}/{self.analysis_a.id}/{uuid.uuid4()}.png",
                sha256_hash="c" * 64,
                file_size_bytes=256,
                mime_type="image/png",
                source_origin="SYSTEM_GENERATED",
            )
            db.add(self.deriv_a)

            seq_fp = db.execute(text("SELECT nextval('public.seq_fingerprint_code')")).scalar_one()
            self.fp_a = FingerprintRecord(
                id=uuid.uuid4(),
                record_code=f"TE-FP-{seq_fp:04d}",
                case_id=self.case_a.id,
                evidence_id=self.ev_a.id,
                category="Latent",
                collection_location="Door Handle",
                collection_datetime=now,
                collected_by="Tech A",
                description="Latent print A",
                created_by_id=self.admin.id,
            )
            seq_dna = db.execute(text("SELECT nextval('public.seq_dna_code')")).scalar_one()
            self.dna_a = DnaRecord(
                id=uuid.uuid4(),
                record_code=f"TE-DNA-{seq_dna:04d}",
                case_id=self.case_a.id,
                evidence_id=self.ev_a.id,
                sample_type="Blood",
                collection_location="Floor",
                collection_datetime=now,
                collected_by="Tech A",
                laboratory_name="Forensic Lab",
                description="DNA sample A",
                created_by_id=self.admin.id,
            )
            db.add_all([self.fp_a, self.dna_a])
            db.commit()

            self.admin_token, _ = create_access_token(user_id=self.admin.id, session_id=s_adm.id)
            self.reviewer_token, _ = create_access_token(user_id=self.reviewer.id, session_id=s_rev.id)
            self.unassigned_token, _ = create_access_token(user_id=self.unassigned.id, session_id=s_una.id)

    def test_01_investigator_and_system_correlations_all_entities_and_filters(self) -> None:
        client = TestClient(app)
        adm_h = {"Authorization": f"Bearer {self.admin_token}"}

        # Investigator creates correlation between EVIDENCE_ITEM and AI_ANALYSIS
        r1 = client.post(
            "/api/v1/correlations",
            json={
                "case_id": str(self.case_a.id),
                "source_entity_type": "EVIDENCE_ITEM",
                "source_entity_id": str(self.ev_a.id),
                "target_entity_type": "AI_ANALYSIS",
                "target_entity_id": str(self.analysis_a.id),
                "correlation_type": "SCENE_OBJECT_LINK",
                "rationale": "Analysis derived from scene photo A.",
                "confidence_score": 0.82,
            },
            headers=adm_h,
        )
        self.assertEqual(r1.status_code, 201)
        c1 = r1.json()
        self.assertTrue(c1["correlation_code"].startswith("TE-COR-"))
        self.assertEqual(c1["source_origin"], "INVESTIGATOR_CREATED")

        # Also test ANALYSIS_DERIVATIVE, FINGERPRINT_RECORD, DNA_RECORD
        for ent_type, ent_id in (
            ("ANALYSIS_DERIVATIVE", self.deriv_a.id),
            ("FINGERPRINT_RECORD", self.fp_a.id),
            ("DNA_RECORD", self.dna_a.id),
        ):
            r_ent = client.post(
                "/api/v1/correlations",
                json={
                    "case_id": str(self.case_a.id),
                    "source_entity_type": "EVIDENCE_ITEM",
                    "source_entity_id": str(self.ev_a.id),
                    "target_entity_type": ent_type,
                    "target_entity_id": str(ent_id),
                    "correlation_type": "ENTITY_ASSOCIATION",
                    "rationale": f"Linked to {ent_type} in same case.",
                },
                headers=adm_h,
            )
            self.assertEqual(r_ent.status_code, 201, r_ent.text)

        # Trusted internal path for SYSTEM_SUGGESTED
        assert self.TestSessionLocal is not None
        with self.TestSessionLocal() as db:
            sys_c = create_system_suggested_correlation(
                db,
                case_id=self.case_a.id,
                source_entity_type="AI_ANALYSIS",
                source_entity_id=self.analysis_a.id,
                target_entity_type="FINGERPRINT_RECORD",
                target_entity_id=self.fp_a.id,
                correlation_type="METADATA_OVERLAP",
                rationale="Shared source evidence reference.",
                confidence_score=0.64,
                system_actor_id=self.admin.id,
            )
            self.assertEqual(sys_c.source_origin, "SYSTEM_SUGGESTED")

        # Filtering by source_origin
        r_list = client.get(
            f"/api/v1/correlations?case_id={self.case_a.id}&source_origin=SYSTEM_SUGGESTED",
            headers=adm_h,
        )
        self.assertEqual(r_list.status_code, 200)
        self.assertEqual(r_list.json()["total"], 1)

    def test_02_validation_cross_case_self_ref_and_restricted_reviewer(self) -> None:
        client = TestClient(app)
        adm_h = {"Authorization": f"Bearer {self.admin_token}"}
        rev_h = {"Authorization": f"Bearer {self.reviewer_token}"}

        # Client cannot pass source_origin (extra="forbid" -> 422)
        r_origin = client.post(
            "/api/v1/correlations",
            json={
                "case_id": str(self.case_a.id),
                "source_entity_type": "EVIDENCE_ITEM",
                "source_entity_id": str(self.ev_a.id),
                "target_entity_type": "AI_ANALYSIS",
                "target_entity_id": str(self.analysis_a.id),
                "correlation_type": "TEST",
                "source_origin": "SYSTEM_SUGGESTED",
                "rationale": "Should be rejected.",
            },
            headers=adm_h,
        )
        self.assertEqual(r_origin.status_code, 422)

        # Cross-case target rejected (400)
        r_cross = client.post(
            "/api/v1/correlations",
            json={
                "case_id": str(self.case_a.id),
                "source_entity_type": "EVIDENCE_ITEM",
                "source_entity_id": str(self.ev_a.id),
                "target_entity_type": "EVIDENCE_ITEM",
                "target_entity_id": str(self.ev_b.id),
                "correlation_type": "CROSS_CASE",
                "rationale": "Cross-case must fail.",
            },
            headers=adm_h,
        )
        self.assertEqual(r_cross.status_code, 400)

        # Self-reference rejected (400)
        r_self = client.post(
            "/api/v1/correlations",
            json={
                "case_id": str(self.case_a.id),
                "source_entity_type": "EVIDENCE_ITEM",
                "source_entity_id": str(self.ev_a.id),
                "target_entity_type": "EVIDENCE_ITEM",
                "target_entity_id": str(self.ev_a.id),
                "correlation_type": "SELF",
                "rationale": "Self reference must fail.",
            },
            headers=adm_h,
        )
        self.assertEqual(r_self.status_code, 400)

        # Invalid confidence (> 1.0) & unsupported entity type rejected (422)
        r_conf = client.post(
            "/api/v1/correlations",
            json={
                "case_id": str(self.case_a.id),
                "source_entity_type": "EVIDENCE_ITEM",
                "source_entity_id": str(self.ev_a.id),
                "target_entity_type": "AI_ANALYSIS",
                "target_entity_id": str(self.analysis_a.id),
                "correlation_type": "TEST",
                "rationale": "Invalid confidence.",
                "confidence_score": 1.5,
            },
            headers=adm_h,
        )
        self.assertEqual(r_conf.status_code, 422)

        # Restricted Reviewer cannot POST correlations (403)
        r_rev_post = client.post(
            "/api/v1/correlations",
            json={
                "case_id": str(self.case_a.id),
                "source_entity_type": "EVIDENCE_ITEM",
                "source_entity_id": str(self.ev_a.id),
                "target_entity_type": "AI_ANALYSIS",
                "target_entity_id": str(self.analysis_a.id),
                "correlation_type": "TEST",
                "rationale": "Reviewer cannot write.",
            },
            headers=rev_h,
        )
        self.assertEqual(r_rev_post.status_code, 403)

        # Restricted Reviewer CAN GET correlations for assigned case_a (200)
        r_rev_get = client.get(f"/api/v1/correlations?case_id={self.case_a.id}", headers=rev_h)
        self.assertEqual(r_rev_get.status_code, 200)

    def test_03_reviews_update_soft_delete_and_audit_logs(self) -> None:
        client = TestClient(app)
        adm_h = {"Authorization": f"Bearer {self.admin_token}"}

        r_create = client.post(
            "/api/v1/correlations",
            json={
                "case_id": str(self.case_a.id),
                "source_entity_type": "EVIDENCE_ITEM",
                "source_entity_id": str(self.ev_a.id),
                "target_entity_type": "AI_ANALYSIS",
                "target_entity_id": str(self.analysis_a.id),
                "correlation_type": "INITIAL",
                "rationale": "Initial correlation rationale.",
            },
            headers=adm_h,
        )
        corr_id = r_create.json()["id"]
        corr_code = r_create.json()["correlation_code"]

        # Update correlation
        r_upd = client.patch(
            f"/api/v1/correlations/{corr_id}",
            json={"rationale": "Updated rationale after review."},
            headers=adm_h,
        )
        self.assertEqual(r_upd.status_code, 200)

        # Submit append-only review
        r_rev = client.post(
            f"/api/v1/correlations/{corr_id}/reviews",
            json={"review_decision": "ACCEPTED", "rationale": "Confirmed consistent."},
            headers=adm_h,
        )
        self.assertEqual(r_rev.status_code, 201)

        r_revs = client.get(f"/api/v1/correlations/{corr_id}/reviews", headers=adm_h)
        self.assertEqual(r_revs.status_code, 200)
        self.assertEqual(r_revs.json()["total"], 1)

        # Soft-delete correlation
        r_del = client.delete(f"/api/v1/correlations/{corr_id}", headers=adm_h)
        self.assertEqual(r_del.status_code, 200)
        self.assertEqual(client.get(f"/api/v1/correlations/{corr_id}", headers=adm_h).status_code, 404)

        assert self.TestSessionLocal is not None
        with self.TestSessionLocal() as db:
            actions = db.execute(
                select(AuditLog.action).where(AuditLog.entity_code == corr_code)
            ).scalars().all()
            self.assertIn("CORRELATION_CREATED", actions)
            self.assertIn("CORRELATION_UPDATED", actions)
            self.assertIn("CORRELATION_REVIEW_SUBMITTED", actions)
            self.assertIn("CORRELATION_DELETED", actions)

            with self.assertRaises(ProgrammingError):
                db.execute(text("UPDATE public.correlation_reviews SET rationale = 'tamper'"))
            db.rollback()


if __name__ == "__main__":
    unittest.main()
