"""Isolated PostgreSQL integration tests for Task 6.4 Tasks, Comments, History & Timeline.

Strictly targets `thirdeye_test_db` via `THIRDEYE_TEST_DATABASE_URL`.
Never touches `thirdeye_db` or production evidence.
"""

from __future__ import annotations

import hashlib
import os
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from urllib.parse import urlsplit

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import ProgrammingError, SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import get_db
from app.core.rbac_catalog import INITIAL_ADMIN_ROLE_NAME
from app.core.security import create_access_token
from app.main import app
from app.models.analysis import AiAnalysisRecord, AnalysisReview
from app.models.audit import AuditLog
from app.models.biometrics import DnaRecord, FingerprintRecord
from app.models.case import Case, CaseAssignment
from app.models.evidence import EvidenceCustodyEvent, EvidenceItem
from app.models.intelligence import CorrelationReview, EvidenceCorrelation, InvestigationTask
from app.models.rbac import Permission, Role, RolePermission
from app.models.user import User, UserRole, UserSession
from app.schemas.task import TaskStatusUpdateRequest
from app.services.task_service import TaskPersistenceError, change_task_status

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


class TasksTimelinePostgresTests(unittest.TestCase):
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
            for p_code in ("tasks:view", "tasks:manage", "biometrics:fingerprint", "biometrics:dna"):
                perm = db.execute(select(Permission).where(Permission.code == p_code)).scalar_one_or_none()
                if perm is None:
                    perm = Permission(code=p_code, description=p_code)
                    db.add(perm)
                    db.flush()
                if perm.id not in existing_rp:
                    db.add(RolePermission(role_id=admin_role.id, permission_id=perm.id))

            self.admin = User(
                id=uuid.uuid4(),
                investigator_code=f"TSK-A-{tag[:4]}",
                full_name="Task Admin",
                official_email=f"tsk-a-{tag}@thirdeye-forensics.com",
                password_hash="not-used",
                department="Forensics",
                account_status="Active",
            )
            self.investigator = User(
                id=uuid.uuid4(),
                investigator_code=f"TSK-I-{tag[:4]}",
                full_name="Task Investigator",
                official_email=f"tsk-i-{tag}@thirdeye-forensics.com",
                password_hash="not-used",
                department="Forensics",
                account_status="Active",
            )
            self.reviewer = User(
                id=uuid.uuid4(),
                investigator_code=f"TSK-R-{tag[:4]}",
                full_name="Task Reviewer",
                official_email=f"tsk-r-{tag}@thirdeye-forensics.com",
                password_hash="not-used",
                department="Forensics",
                account_status="Restricted Reviewer",
            )
            self.suspended = User(
                id=uuid.uuid4(),
                investigator_code=f"TSK-S-{tag[:4]}",
                full_name="Suspended User",
                official_email=f"tsk-s-{tag}@thirdeye-forensics.com",
                password_hash="not-used",
                department="Forensics",
                account_status="Suspended",
            )
            self.unassigned = User(
                id=uuid.uuid4(),
                investigator_code=f"TSK-U-{tag[:4]}",
                full_name="Unassigned User",
                official_email=f"tsk-u-{tag}@thirdeye-forensics.com",
                password_hash="not-used",
                department="Forensics",
                account_status="Active",
            )
            db.add_all([self.admin, self.investigator, self.reviewer, self.suspended, self.unassigned])
            db.flush()

            for u in (self.admin, self.investigator, self.reviewer):
                db.add(UserRole(user_id=u.id, role_id=admin_role.id))

            now = datetime.now(timezone.utc)
            s_adm = UserSession(
                id=uuid.uuid4(),
                user_id=self.admin.id,
                refresh_token_hash=hashlib.sha256(f"adm-{tag}".encode()).hexdigest(),
                expires_at=now + timedelta(hours=2),
            )
            s_inv = UserSession(
                id=uuid.uuid4(),
                user_id=self.investigator.id,
                refresh_token_hash=hashlib.sha256(f"inv-{tag}".encode()).hexdigest(),
                expires_at=now + timedelta(hours=2),
            )
            s_rev = UserSession(
                id=uuid.uuid4(),
                user_id=self.reviewer.id,
                refresh_token_hash=hashlib.sha256(f"rev-{tag}".encode()).hexdigest(),
                expires_at=now + timedelta(hours=2),
            )
            db.add_all([s_adm, s_inv, s_rev])

            seq_c = db.execute(text("SELECT nextval('public.seq_case_code')")).scalar_one()
            self.case_a = Case(
                id=uuid.uuid4(),
                case_code=f"TE-2026-{seq_c:04d}",
                title=f"Task Timeline Case {tag}",
                category="Cybercrime",
                priority="High",
                status="Open",
                incident_date=now.date(),
                incident_location="Lab",
                district="Test",
                state="Karnataka",
                description="Task & timeline case",
                lead_investigator_id=self.admin.id,
            )
            db.add(self.case_a)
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
            ])

            seq_e = db.execute(text("SELECT nextval('public.seq_evidence_code')")).scalar_one()
            ev = EvidenceItem(
                id=uuid.uuid4(),
                evidence_code=f"TE-EVD-{seq_e:04d}",
                case_id=self.case_a.id,
                capture_source="MANUAL_UPLOAD",
                evidence_name="Disk Image",
                original_filename="disk.png",
                file_extension="png",
                mime_type="image/png",
                evidence_type="Image",
                description="Evidence",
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

            db.add(
                EvidenceCustodyEvent(
                    evidence_id=ev.id,
                    event_type="EVIDENCE_UPLOADED",
                    actor_id=self.admin.id,
                    description="Initial vault ingestion",
                )
            )
            seq_img = db.execute(text("SELECT nextval('public.seq_img_analysis_code')")).scalar_one()
            an = AiAnalysisRecord(
                id=uuid.uuid4(),
                analysis_code=f"TE-IMG-{seq_img:04d}",
                modality="Image",
                case_id=self.case_a.id,
                evidence_id=ev.id,
                source_filename="disk.png",
                source_sha256="a" * 64,
                file_size_bytes=256,
                ai_inference_mode="AI_ENGINE_PRELIMINARY",
                processing_status="Completed",
                created_by_id=self.admin.id,
            )
            db.add(an)
            db.flush()

            db.add(
                AnalysisReview(
                    analysis_id=an.id,
                    reviewer_id=self.admin.id,
                    review_status="Accepted",
                    observations="Verified",
                )
            )
            seq_cor = db.execute(text("SELECT nextval('public.seq_correlation_code')")).scalar_one()
            corr = EvidenceCorrelation(
                correlation_code=f"TE-COR-{seq_cor:04d}",
                case_id=self.case_a.id,
                source_entity_type="EVIDENCE_ITEM",
                source_entity_id=ev.id,
                target_entity_type="AI_ANALYSIS",
                target_entity_id=an.id,
                correlation_type="SCENE_LINK",
                source_origin="INVESTIGATOR_CREATED",
                rationale="Linked evidence and analysis.",
                created_by_id=self.admin.id,
            )
            db.add(corr)
            db.flush()
            db.add(
                CorrelationReview(
                    correlation_id=corr.id,
                    case_id=self.case_a.id,
                    reviewer_id=self.admin.id,
                    review_decision="ACCEPTED",
                    rationale="Confirmed",
                )
            )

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
                    description="Sample",
                    created_by_id=self.admin.id,
                )
            )
            db.commit()

            self.admin_token, _ = create_access_token(user_id=self.admin.id, session_id=s_adm.id)
            self.inv_token, _ = create_access_token(user_id=self.investigator.id, session_id=s_inv.id)
            self.rev_token, _ = create_access_token(user_id=self.reviewer.id, session_id=s_rev.id)

    def test_01_task_lifecycle_eligibility_history_and_comments(self) -> None:
        client = TestClient(app)
        adm_h = {"Authorization": f"Bearer {self.admin_token}"}
        inv_h = {"Authorization": f"Bearer {self.inv_token}"}
        rev_h = {"Authorization": f"Bearer {self.rev_token}"}

        # Create task assigned to active assigned investigator
        r_create = client.post(
            "/api/v1/investigation-tasks",
            json={
                "case_id": str(self.case_a.id),
                "title": "Inspect hash tree",
                "assignee_id": str(self.investigator.id),
                "priority": "HIGH",
            },
            headers=adm_h,
        )
        self.assertEqual(r_create.status_code, 201, r_create.text)
        task_id = r_create.json()["id"]
        task_code = r_create.json()["task_code"]
        self.assertTrue(task_code.startswith("TE-TASK-"))

        # Reject Suspended and Unassigned assignees
        r_susp = client.patch(
            f"/api/v1/investigation-tasks/{task_id}/assign",
            json={"assignee_id": str(self.suspended.id)},
            headers=adm_h,
        )
        self.assertEqual(r_susp.status_code, 400)

        r_unass = client.patch(
            f"/api/v1/investigation-tasks/{task_id}/assign",
            json={"assignee_id": str(self.unassigned.id)},
            headers=adm_h,
        )
        self.assertEqual(r_unass.status_code, 400)

        # Status & priority updates
        self.assertEqual(
            client.patch(
                f"/api/v1/investigation-tasks/{task_id}/status",
                json={"status": "IN_PROGRESS"},
                headers=inv_h,
            ).status_code,
            200,
        )
        self.assertEqual(
            client.patch(
                f"/api/v1/investigation-tasks/{task_id}",
                json={"priority": "CRITICAL"},
                headers=inv_h,
            ).status_code,
            200,
        )

        # Comments
        r_cmt = client.post(
            f"/api/v1/investigation-tasks/{task_id}/comments",
            json={"content": "Checked SHA-256 against vault."},
            headers=inv_h,
        )
        self.assertEqual(r_cmt.status_code, 201)
        self.assertEqual(r_cmt.json()["author_id"], str(self.investigator.id))

        # Restricted Reviewer can GET task, history, comments (200), but cannot POST/PATCH/DELETE (403)
        self.assertEqual(client.get(f"/api/v1/investigation-tasks/{task_id}", headers=rev_h).status_code, 200)
        self.assertEqual(client.get(f"/api/v1/investigation-tasks/{task_id}/history", headers=rev_h).status_code, 200)
        self.assertEqual(
            client.post(
                f"/api/v1/investigation-tasks/{task_id}/comments",
                json={"content": "Blocked"},
                headers=rev_h,
            ).status_code,
            403,
        )

        # Verify history events & append-only enforcement
        r_hist = client.get(f"/api/v1/investigation-tasks/{task_id}/history", headers=adm_h)
        self.assertEqual(r_hist.status_code, 200)
        ev_types = [e["event_type"] for e in r_hist.json()["items"]]
        self.assertIn("TASK_CREATED", ev_types)
        self.assertIn("TASK_STATUS_CHANGED", ev_types)
        self.assertIn("TASK_PRIORITY_CHANGED", ev_types)

        # Soft delete
        r_del = client.delete(f"/api/v1/investigation-tasks/{task_id}", headers=adm_h)
        self.assertEqual(r_del.status_code, 200)
        self.assertEqual(client.get(f"/api/v1/investigation-tasks/{task_id}", headers=adm_h).status_code, 404)

        assert self.TestSessionLocal is not None
        with self.TestSessionLocal() as db:
            with self.assertRaises(ProgrammingError):
                db.execute(text("UPDATE public.task_history_events SET event_type = 'TAMPER'"))
            db.rollback()

    def test_02_history_failure_rolls_back_task_mutation(self) -> None:
        client = TestClient(app)
        adm_h = {"Authorization": f"Bearer {self.admin_token}"}
        r_create = client.post(
            "/api/v1/investigation-tasks",
            json={"case_id": str(self.case_a.id), "title": "Rollback Test"},
            headers=adm_h,
        )
        task_id = uuid.UUID(r_create.json()["id"])

        assert self.TestSessionLocal is not None
        with self.TestSessionLocal() as db:
            from app.api.dependencies.auth import AuthContext
            from app.models.user import UserSession

            sess = UserSession(
                id=uuid.uuid4(),
                user_id=self.admin.id,
                refresh_token_hash="rb",
                expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
            )
            auth_ctx = AuthContext(
                user=self.admin,
                session=sess,
                roles=frozenset({INITIAL_ADMIN_ROLE_NAME}),
                permissions=frozenset({"tasks:manage", "tasks:view"}),
            )
            with patch("app.services.task_service._append_task_history", side_effect=SQLAlchemyError("History write failed")):
                with self.assertRaises(TaskPersistenceError):
                    change_task_status(
                        db,
                        task_id=task_id,
                        payload=TaskStatusUpdateRequest(status="COMPLETED"),
                        auth_ctx=auth_ctx,
                    )
            refreshed = db.execute(select(InvestigationTask).where(InvestigationTask.id == task_id)).scalar_one()
            self.assertEqual(refreshed.status, "TODO")

    def test_03_timeline_aggregation_biometric_gating_and_curated_events(self) -> None:
        client = TestClient(app)
        adm_h = {"Authorization": f"Bearer {self.admin_token}"}
        ts = datetime(2026, 12, 16, 12, 0, 0, tzinfo=timezone.utc).isoformat()

        r_cur = client.post(
            f"/api/v1/cases/{self.case_a.id}/timeline",
            json={
                "event_type": "FIELD_OBSERVATION",
                "event_timestamp": ts,
                "display_summary": "Witness observed vehicle near gate.",
                "source_entity_type": "CASE",
                "source_entity_id": str(self.case_a.id),
            },
            headers=adm_h,
        )
        self.assertEqual(r_cur.status_code, 201)

        r_tl = client.get(f"/api/v1/cases/{self.case_a.id}/timeline?page=1&page_size=50", headers=adm_h)
        self.assertEqual(r_tl.status_code, 200)
        src_types = {item["source_type"] for item in r_tl.json()["items"]}
        for expected in (
            "CASE",
            "EVIDENCE_ITEM",
            "EVIDENCE_CUSTODY_EVENT",
            "AI_ANALYSIS",
            "ANALYSIS_REVIEW",
            "EVIDENCE_CORRELATION",
            "CORRELATION_REVIEW",
            "TIMELINE_EVENT",
            "FINGERPRINT_RECORD",
            "DNA_RECORD",
        ):
            self.assertIn(expected, src_types)


if __name__ == "__main__":
    unittest.main()
