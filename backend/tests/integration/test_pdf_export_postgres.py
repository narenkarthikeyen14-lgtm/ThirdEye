"""Isolated PostgreSQL integration tests for Phase 7 Task 7.4 PDF Export & Artifact Management.

Strictly targets `thirdeye_test_db` via `THIRDEYE_TEST_DATABASE_URL`.
Never touches `thirdeye_db` or production evidence.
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
from unittest.mock import patch
from urllib.parse import urlsplit

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.api.dependencies.auth import AuthContext, get_current_auth_context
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
from app.models.intelligence import EvidenceCorrelation, InvestigationReportVersion
from app.models.rbac import Permission, Role, RolePermission
from app.models.user import User, UserRole, UserSession
from app.schemas.insights_reports import ReportVersionCreateRequest
from app.services.report_service import create_report_version
from app.services.report_templates import default_template_registry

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


class PdfExportPostgresTests(unittest.TestCase):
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
        self._tmp_dir = tempfile.TemporaryDirectory(prefix="thirdeye_t74_")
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
            for perm_name in (
                "reports:view",
                "reports:generate",
                "reports:review",
                "biometrics:fingerprint",
                "biometrics:dna",
            ):
                perm = db.execute(
                    select(Permission).where(Permission.code == perm_name)
                ).scalar_one()
                if perm.id not in existing_rp:
                    db.add(RolePermission(role_id=admin_role.id, permission_id=perm.id))

            self.admin = User(
                id=uuid.uuid4(),
                investigator_code=f"T74A-{tag[:4]}",
                full_name="PDF Admin",
                official_email=f"pdfadm.{tag}@thirdeye.local",
                password_hash="$argon2id$v=19$m=65536,t=3,p=4$dummy$dummy",
                department="Forensics",
                account_status="Active",
            )
            self.reviewer = User(
                id=uuid.uuid4(),
                investigator_code=f"T74R-{tag[:4]}",
                full_name="PDF Restricted Reviewer",
                official_email=f"pdfrev.{tag}@thirdeye.local",
                password_hash="$argon2id$v=19$m=65536,t=3,p=4$dummy$dummy",
                department="Forensics",
                account_status="Restricted Reviewer",
            )
            self.outsider = User(
                id=uuid.uuid4(),
                investigator_code=f"T74O-{tag[:4]}",
                full_name="PDF Outsider",
                official_email=f"pdfout.{tag}@thirdeye.local",
                password_hash="$argon2id$v=19$m=65536,t=3,p=4$dummy$dummy",
                department="Forensics",
                account_status="Active",
            )
            db.add_all([self.admin, self.reviewer, self.outsider])
            db.flush()
            db.add(UserRole(user_id=self.admin.id, role_id=admin_role.id))
            db.add(UserRole(user_id=self.reviewer.id, role_id=admin_role.id))
            db.add(UserRole(user_id=self.outsider.id, role_id=admin_role.id))

            now = datetime.now(timezone.utc)
            self.s_adm = UserSession(
                id=uuid.uuid4(),
                user_id=self.admin.id,
                refresh_token_hash=hashlib.sha256(f"adm_{tag}".encode()).hexdigest(),
                expires_at=now + timedelta(hours=2),
            )
            self.s_rev = UserSession(
                id=uuid.uuid4(),
                user_id=self.reviewer.id,
                refresh_token_hash=hashlib.sha256(f"rev_{tag}".encode()).hexdigest(),
                expires_at=now + timedelta(hours=2),
            )
            self.s_revoked = UserSession(
                id=uuid.uuid4(),
                user_id=self.admin.id,
                refresh_token_hash=hashlib.sha256(f"revk_{tag}".encode()).hexdigest(),
                expires_at=now + timedelta(hours=2),
                revoked_at=now,
            )
            db.add_all([self.s_adm, self.s_rev, self.s_revoked])

            self.case_a = Case(
                id=uuid.uuid4(),
                case_code=f"TE-2026-P{tag[:5]}",
                title="PDF Export Integration Case",
                category="Cybercrime",
                incident_date=now.date(),
                incident_location="Bengaluru",
                district="Bengaluru Urban",
                description="PDF export integration test case",
                priority="High",
                status="Open",
                lead_investigator_id=self.admin.id,
            )
            self.case_other = Case(
                id=uuid.uuid4(),
                case_code=f"TE-2026-O{tag[:5]}",
                title="Other Unassigned Case",
                category="Cybercrime",
                incident_date=now.date(),
                incident_location="Mysuru",
                district="Mysuru",
                description="Other unassigned test case",
                priority="Medium",
                status="Open",
                lead_investigator_id=self.outsider.id,
            )
            db.add_all([self.case_a, self.case_other])
            db.flush()
            db.add(
                CaseAssignment(
                    id=uuid.uuid4(),
                    case_id=self.case_a.id,
                    user_id=self.admin.id,
                    assignment_role="Lead",
                    assigned_by_id=self.admin.id,
                )
            )
            db.add(
                CaseAssignment(
                    id=uuid.uuid4(),
                    case_id=self.case_a.id,
                    user_id=self.reviewer.id,
                    assignment_role="Reviewer",
                    assigned_by_id=self.admin.id,
                )
            )

            ev = EvidenceItem(
                id=uuid.uuid4(),
                evidence_code=f"TE-EV-{tag[:5]}",
                case_id=self.case_a.id,
                evidence_type="Image",
                evidence_name="Crime Scene Photo",
                original_filename="scene.jpg",
                file_extension=".jpg",
                mime_type="image/jpeg",
                description="Photo",
                collection_location="Lab",
                collection_datetime=now,
                file_size_bytes=2048,
                sha256_hash=hashlib.sha256(b"scene").hexdigest(),
                storage_backend="LOCAL_VAULT",
                storage_object_key=f"evidence/{self.case_a.id}/scene.jpg",
                uploaded_by_id=self.admin.id,
                status="Registered",
            )
            db.add(ev)
            db.flush()

            seq_fp = db.execute(text("SELECT nextval('public.seq_fingerprint_code')")).scalar_one()
            self.fp = FingerprintRecord(
                id=uuid.uuid4(),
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
            seq_dna = db.execute(text("SELECT nextval('public.seq_dna_code')")).scalar_one()
            self.dna = DnaRecord(
                id=uuid.uuid4(),
                record_code=f"TE-DNA-{seq_dna:04d}",
                case_id=self.case_a.id,
                evidence_id=ev.id,
                sample_type="Blood",
                collection_location="Entry door handle",
                collection_datetime=now,
                collected_by="Tech A",
                laboratory_name="Lab",
                description="DNA swab",
                created_by_id=self.admin.id,
            )
            db.add_all([self.fp, self.dna])
            db.flush()

            seq_cor = db.execute(text("SELECT nextval('public.seq_correlation_code')")).scalar_one()
            db.add(
                EvidenceCorrelation(
                    id=uuid.uuid4(),
                    correlation_code=f"TE-COR-{seq_cor:04d}",
                    case_id=self.case_a.id,
                    correlation_type="BIOMETRIC_LINK",
                    source_origin="INVESTIGATOR_CREATED",
                    source_entity_type="EVIDENCE_ITEM",
                    source_entity_id=ev.id,
                    target_entity_type="FINGERPRINT_RECORD",
                    target_entity_id=self.fp.id,
                    confidence_score=0.72,
                    rationale=f"Latent print {self.fp.record_code} linked to scene evidence",
                    created_by_id=self.admin.id,
                )
            )
            db.commit()

            self.admin_token, _ = create_access_token(
                user_id=self.admin.id, session_id=self.s_adm.id
            )
            self.rev_token, _ = create_access_token(
                user_id=self.reviewer.id, session_id=self.s_rev.id
            )
            self.revoked_token, _ = create_access_token(
                user_id=self.admin.id, session_id=self.s_revoked.id
            )

    def test_01_all_seven_templates_pdf_export_headers_and_regression(self) -> None:
        client = TestClient(app)
        adm_h = {"Authorization": f"Bearer {self.admin_token}"}
        for spec in default_template_registry.list_templates():
            r_create = client.post(
                "/api/v1/investigation-reports",
                json={
                    "case_id": str(self.case_a.id),
                    "title": f"PDF Export {spec.template_id}",
                    "template_id": spec.template_id,
                },
                headers=adm_h,
            )
            self.assertEqual(r_create.status_code, 201, r_create.text)
            rpt_id = r_create.json()["id"]
            rpt_code = r_create.json()["report_code"]
            v1_id = client.get(f"/api/v1/investigation-reports/{rpt_id}/versions", headers=adm_h).json()["items"][0]["id"]

            # Export via nested route
            res_pdf = client.get(
                f"/api/v1/investigation-reports/{rpt_id}/versions/{v1_id}/export?format=pdf",
                headers=adm_h,
            )
            self.assertEqual(res_pdf.status_code, 200)
            self.assertEqual(res_pdf.headers.get("content-type"), "application/pdf")
            self.assertEqual(res_pdf.headers.get("x-content-type-options"), "nosniff")
            self.assertEqual(
                res_pdf.headers.get("content-disposition"),
                f'attachment; filename="{rpt_code}-v1.pdf"',
            )
            self.assertTrue(res_pdf.content.startswith(b"%PDF-"))
            self.assertNotIn(b"storage_object_key", res_pdf.content)
            self.assertNotIn(b"thirdeye_t74_", res_pdf.content)

            # Export via version-id route
            res_pdf_alias = client.get(
                f"/api/v1/investigation-reports/versions/{v1_id}/export?format=pdf",
                headers=adm_h,
            )
            self.assertEqual(res_pdf_alias.status_code, 200)
            self.assertTrue(res_pdf_alias.content.startswith(b"%PDF-"))

        # JSON & Markdown regression on last report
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

    def test_02_canonical_pdf_persistence_hash_verification_corruption_and_missing(self) -> None:
        client = TestClient(app)
        adm_h = {"Authorization": f"Bearer {self.admin_token}"}
        r_create = client.post(
            "/api/v1/investigation-reports",
            json={
                "case_id": str(self.case_a.id),
                "title": "Canonical PDF Persistence",
                "template_id": "COMPREHENSIVE_FORENSIC",
                "persist_artifact": True,
            },
            headers=adm_h,
        )
        self.assertEqual(r_create.status_code, 201, r_create.text)
        rpt_id = r_create.json()["id"]
        ver_list = client.get(f"/api/v1/investigation-reports/{rpt_id}/versions", headers=adm_h).json()["items"]
        v1_id = ver_list[0]["id"]
        self.assertTrue(ver_list[0]["has_artifact"])
        stored_sha = ver_list[0]["artifact_sha256"]
        self.assertIsNotNone(stored_sha)
        self.assertNotIn("artifact_storage_key", ver_list[0])

        assert self.TestSessionLocal is not None
        with self.TestSessionLocal() as db:
            ver_row = db.execute(
                select(InvestigationReportVersion).where(InvestigationReportVersion.id == uuid.UUID(v1_id))
            ).scalar_one()
            self.assertIsNotNone(ver_row.artifact_storage_key)
            assert ver_row.artifact_storage_key is not None
            self.assertTrue(ver_row.artifact_storage_key.endswith(".pdf"))
            artifact_path = self.vault.resolve_safe_path(ver_row.artifact_storage_key)
            self.assertTrue(artifact_path.is_file())
            disk_bytes = artifact_path.read_bytes()
            self.assertEqual(hashlib.sha256(disk_bytes).hexdigest(), stored_sha)

            # Append-only trigger enforcement on investigation_report_versions
            with self.assertRaises(SQLAlchemyError):
                db.execute(
                    text("UPDATE investigation_report_versions SET artifact_sha256 = '0' WHERE id = :id"),
                    {"id": ver_row.id},
                )
            db.rollback()
            with self.assertRaises(SQLAlchemyError):
                db.execute(
                    text("DELETE FROM investigation_report_versions WHERE id = :id"),
                    {"id": ver_row.id},
                )
            db.rollback()

        # Export canonical PDF -> matches disk bytes and stored SHA-256
        res_pdf = client.get(
            f"/api/v1/investigation-reports/{rpt_id}/versions/{v1_id}/export?format=pdf",
            headers=adm_h,
        )
        self.assertEqual(res_pdf.status_code, 200)
        self.assertEqual(hashlib.sha256(res_pdf.content).hexdigest(), stored_sha)

        # Corrupt stored file -> 500 integrity failure, no partial bytes, hash unchanged
        artifact_path.write_bytes(b"%PDF-1.4\n%tampered\n")
        res_corrupt = client.get(
            f"/api/v1/investigation-reports/{rpt_id}/versions/{v1_id}/export?format=pdf",
            headers=adm_h,
        )
        self.assertEqual(res_corrupt.status_code, 500)
        self.assertNotIn(b"%tampered", res_corrupt.content)
        with self.TestSessionLocal() as db:
            ver_after = db.execute(
                select(InvestigationReportVersion).where(InvestigationReportVersion.id == uuid.UUID(v1_id))
            ).scalar_one()
            self.assertEqual(ver_after.artifact_sha256, stored_sha)

        # Missing stored file -> 404 safe error
        artifact_path.unlink()
        res_missing = client.get(
            f"/api/v1/investigation-reports/{rpt_id}/versions/{v1_id}/export?format=pdf",
            headers=adm_h,
        )
        self.assertEqual(res_missing.status_code, 404)

    def test_03_biometric_permissions_indirect_leakage_and_audit_safety(self) -> None:
        client = TestClient(app)
        adm_h = {"Authorization": f"Bearer {self.admin_token}"}
        r_create = client.post(
            "/api/v1/investigation-reports",
            json={
                "case_id": str(self.case_a.id),
                "title": "Biometric PDF Matrix",
                "template_id": "COMPREHENSIVE_FORENSIC",
                "persist_artifact": True,
            },
            headers=adm_h,
        )
        rpt_id = r_create.json()["id"]
        v1_id = client.get(f"/api/v1/investigation-reports/{rpt_id}/versions", headers=adm_h).json()["items"][0]["id"]
        canonical_sha = client.get(f"/api/v1/investigation-reports/{rpt_id}/versions", headers=adm_h).json()["items"][0]["artifact_sha256"]

        profiles = [
            ("both", frozenset({"reports:generate", "biometrics:fingerprint", "biometrics:dna"})),
            ("fp_only", frozenset({"reports:generate", "biometrics:fingerprint"})),
            ("dna_only", frozenset({"reports:generate", "biometrics:dna"})),
            ("neither", frozenset({"reports:generate"})),
        ]
        hashes: dict[str, str] = {}
        for label, perms in profiles:
            ctx = AuthContext(
                user=self.admin,
                session=self.s_adm,
                roles=frozenset({"Investigator"}),
                permissions=perms,
            )
            app.dependency_overrides[get_current_auth_context] = lambda c=ctx: c
            try:
                res = client.get(
                    f"/api/v1/investigation-reports/{rpt_id}/versions/{v1_id}/export?format=pdf"
                )
                self.assertEqual(res.status_code, 200, label)
                self.assertTrue(res.content.startswith(b"%PDF-"))
                hashes[label] = hashlib.sha256(res.content).hexdigest()
                if label == "neither":
                    exp_json = client.get(
                        f"/api/v1/investigation-reports/{rpt_id}/versions/{v1_id}/export?format=json"
                    ).json()
                    self.assertEqual(exp_json["content_json"]["content"]["correlations"], [])
            finally:
                app.dependency_overrides.pop(get_current_auth_context, None)

        self.assertEqual(hashes["both"], canonical_sha)
        self.assertNotEqual(hashes["fp_only"], canonical_sha)
        self.assertNotEqual(hashes["dna_only"], canonical_sha)
        self.assertNotEqual(hashes["neither"], canonical_sha)

        # Verify audit logs contain safe metadata and zero storage paths / biometric contents
        assert self.TestSessionLocal is not None
        with self.TestSessionLocal() as db:
            logs = db.execute(
                select(AuditLog)
                .where(AuditLog.action == "REPORT_EXPORTED", AuditLog.case_id == self.case_a.id)
                .order_by(AuditLog.occurred_at.desc())
            ).scalars().all()
            pdf_logs = [l for l in logs if (l.details_json or {}).get("export_format") == "pdf"]
            self.assertGreaterEqual(len(pdf_logs), 4)
            modes = {(l.details_json or {}).get("artifact_mode") for l in pdf_logs}
            self.assertIn("canonical", modes)
            self.assertIn("sanitized_on_demand", modes)
            for log in pdf_logs:
                serialized = str(log.details_json)
                self.assertNotIn("artifact_storage_key", serialized)
                self.assertNotIn("thirdeye_t74_", serialized)
                self.assertNotIn("str_vector", serialized)

    def test_04_authorization_sessions_restricted_reviewer_cross_case_concurrency_and_rollback(self) -> None:
        client = TestClient(app)
        adm_h = {"Authorization": f"Bearer {self.admin_token}"}
        rev_h = {"Authorization": f"Bearer {self.rev_token}"}
        revoked_h = {"Authorization": f"Bearer {self.revoked_token}"}

        r_create = client.post(
            "/api/v1/investigation-reports",
            json={
                "case_id": str(self.case_a.id),
                "title": "Auth & Concurrency PDF",
                "persist_artifact": True,
            },
            headers=adm_h,
        )
        rpt_id = r_create.json()["id"]
        v1_id = client.get(f"/api/v1/investigation-reports/{rpt_id}/versions", headers=adm_h).json()["items"][0]["id"]

        # Unauthenticated & revoked session -> 401
        self.assertEqual(
            client.get(f"/api/v1/investigation-reports/{rpt_id}/versions/{v1_id}/export?format=pdf").status_code,
            401,
        )
        self.assertEqual(
            client.get(
                f"/api/v1/investigation-reports/{rpt_id}/versions/{v1_id}/export?format=pdf",
                headers=revoked_h,
            ).status_code,
            401,
        )
        # Restricted Reviewer -> 403
        self.assertEqual(
            client.get(
                f"/api/v1/investigation-reports/{rpt_id}/versions/{v1_id}/export?format=pdf",
                headers=rev_h,
            ).status_code,
            403,
        )

        # Cross-case unassigned investigator -> 403
        outsider_ctx = AuthContext(
            user=self.outsider,
            session=self.s_adm,
            roles=frozenset({"Investigator"}),
            permissions=frozenset({"reports:generate", "reports:view"}),
        )
        app.dependency_overrides[get_current_auth_context] = lambda: outsider_ctx
        try:
            self.assertEqual(
                client.get(
                    f"/api/v1/investigation-reports/{rpt_id}/versions/{v1_id}/export?format=pdf"
                ).status_code,
                403,
            )
            self.assertEqual(
                client.get(
                    f"/api/v1/investigation-reports/versions/{v1_id}/export?format=pdf"
                ).status_code,
                403,
            )
        finally:
            app.dependency_overrides.pop(get_current_auth_context, None)

        # Concurrent version creation with persist_artifact=True
        def _add_ver(idx: int) -> int:
            assert self.TestSessionLocal is not None
            with self.TestSessionLocal() as s:
                auth_ctx = AuthContext(
                    user=self.admin,
                    session=self.s_adm,
                    roles=frozenset({INITIAL_ADMIN_ROLE_NAME}),
                    permissions=frozenset({"reports:generate", "biometrics:fingerprint", "biometrics:dna"}),
                )
                v = create_report_version(
                    s,
                    report_id=uuid.UUID(rpt_id),
                    payload=ReportVersionCreateRequest(
                        content_json={"seq": idx},
                        persist_artifact=True,
                    ),
                    storage=self.vault,
                    auth_ctx=auth_ctx,
                )
                return v.version_number

        with ThreadPoolExecutor(max_workers=2) as pool:
            nums = sorted(list(pool.map(_add_ver, [1, 2])))
        self.assertEqual(nums, [2, 3])

        # Transaction failure cleanup: DB failure after artifact finalization removes uncommitted PDF
        before_pdfs = set(Path(self._tmp_dir.name).rglob("*.pdf"))
        with patch(
            "app.services.report_service.record_audit_event",
            side_effect=SQLAlchemyError("simulated commit audit failure"),
        ):
            res_fail = client.post(
                f"/api/v1/investigation-reports/{rpt_id}/versions",
                json={"content_json": {"fail": True}, "persist_artifact": True},
                headers=adm_h,
            )
            self.assertEqual(res_fail.status_code, 500)
        after_pdfs = set(Path(self._tmp_dir.name).rglob("*.pdf"))
        self.assertEqual(before_pdfs, after_pdfs)


if __name__ == "__main__":
    unittest.main()
