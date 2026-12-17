"""Isolated live PostgreSQL integration tests for Task 4 Case Management APIs.

Strictly targets `thirdeye_test_db` via `THIRDEYE_TEST_DATABASE_URL` and never
falls back to `DATABASE_URL` or `MIGRATION_DATABASE_URL`.
"""

from __future__ import annotations

import os
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import get_db
from app.core.rbac_catalog import INITIAL_ADMIN_ROLE_NAME
from app.core.security import create_access_token
from app.main import app
from app.models.audit import AuditLog
from app.models.case import Case, CaseAssignment
from app.models.rbac import Permission, Role, RolePermission
from app.models.user import User, UserRole, UserSession

EXPECTED_TEST_DB_NAME = "thirdeye_test_db"


def _get_validated_test_database_url() -> str:
    """Read THIRDEYE_TEST_DATABASE_URL exclusively and validate target DB name."""
    raw_url = (os.environ.get("THIRDEYE_TEST_DATABASE_URL") or "").strip()
    if not raw_url:
        raise RuntimeError(
            "THIRDEYE_TEST_DATABASE_URL is required for PostgreSQL integration tests. "
            "Refusing to run without an explicit isolated test database URL."
        )

    parsed = urlsplit(raw_url)
    if not parsed.scheme.startswith("postgresql"):
        raise RuntimeError(
            "THIRDEYE_TEST_DATABASE_URL must use a PostgreSQL SQLAlchemy URL."
        )

    db_name = parsed.path.lstrip("/")
    if not db_name or "/" in db_name or db_name != EXPECTED_TEST_DB_NAME:
        raise RuntimeError(
            f"Refusing to run: THIRDEYE_TEST_DATABASE_URL must target "
            f"'{EXPECTED_TEST_DB_NAME}', got '{db_name or '<empty>'}'."
        )

    return raw_url


def _assert_live_test_database(db: Session) -> None:
    """Verify the active PostgreSQL connection is strictly thirdeye_test_db."""
    current_db = db.execute(text("SELECT current_database()")).scalar_one()
    if current_db != EXPECTED_TEST_DB_NAME:
        raise RuntimeError(
            f"Refusing to proceed: connected database is '{current_db}', "
            f"expected '{EXPECTED_TEST_DB_NAME}'."
        )


class CaseManagementPostgresIntegrationTests(unittest.TestCase):
    """Live PostgreSQL integration suite for Case Management APIs."""

    engine = None
    TestSessionLocal = None

    @classmethod
    def setUpClass(cls) -> None:
        test_url = _get_validated_test_database_url()
        cls.engine = create_engine(test_url, pool_pre_ping=True, echo=False)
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
        assert self.TestSessionLocal is not None
        self.run_tag = uuid.uuid4().hex[:8].upper()
        self.created_case_ids: list[uuid.UUID] = []
        self.created_user_ids: list[uuid.UUID] = []
        self.created_session_ids: list[uuid.UUID] = []

        def _override_get_db():
            db = self.TestSessionLocal()
            try:
                _assert_live_test_database(db)
                yield db
            finally:
                db.close()

        self.addCleanup(app.dependency_overrides.clear)
        app.dependency_overrides[get_db] = _override_get_db
        self.client = TestClient(app)

        with self.TestSessionLocal() as db:
            _assert_live_test_database(db)
            self._seed_test_fixtures(db)

    def tearDown(self) -> None:
        app.dependency_overrides.clear()
        if self.TestSessionLocal is None:
            return

        now = datetime.now(timezone.utc)
        with self.TestSessionLocal() as db:
            _assert_live_test_database(db)
            try:
                if self.created_case_ids:
                    active_cases = (
                        db.execute(
                            select(Case).where(
                                Case.id.in_(self.created_case_ids),
                                Case.deleted_at.is_(None),
                            )
                        )
                        .scalars()
                        .all()
                    )
                    actor_id = getattr(self, "admin_id", None)
                    if actor_id is not None:
                        for case in active_cases:
                            case.deleted_at = now
                            case.deleted_by_id = actor_id
                            case.updated_at = now

                if self.created_session_ids:
                    sessions = (
                        db.execute(
                            select(UserSession).where(
                                UserSession.id.in_(self.created_session_ids),
                                UserSession.revoked_at.is_(None),
                            )
                        )
                        .scalars()
                        .all()
                    )
                    for sess in sessions:
                        sess.revoked_at = now

                if self.created_user_ids:
                    users = (
                        db.execute(
                            select(User).where(User.id.in_(self.created_user_ids))
                        )
                        .scalars()
                        .all()
                    )
                    for user in users:
                        user.account_status = "Deactivated"

                db.commit()
            except Exception:
                db.rollback()
                raise

    def _get_or_create_permission(self, db: Session, code: str) -> Permission:
        perm = db.execute(
            select(Permission).where(Permission.code == code)
        ).scalar_one_or_none()
        if perm is None:
            perm = Permission(
                id=uuid.uuid4(),
                code=code,
                description=f"Test permission {code}",
            )
            db.add(perm)
            db.flush()
        return perm

    def _get_or_create_role(
        self,
        db: Session,
        name: str,
        perm_codes: tuple[str, ...],
    ) -> Role:
        role = db.execute(select(Role).where(Role.name == name)).scalar_one_or_none()
        if role is None:
            role = Role(
                id=uuid.uuid4(),
                name=name,
                description=f"Test role {name}",
            )
            db.add(role)
            db.flush()
        for code in perm_codes:
            perm = self._get_or_create_permission(db, code)
            link = db.execute(
                select(RolePermission).where(
                    RolePermission.role_id == role.id,
                    RolePermission.permission_id == perm.id,
                )
            ).scalar_one_or_none()
            if link is None:
                db.add(RolePermission(role_id=role.id, permission_id=perm.id))
        db.flush()
        return role

    def _create_user_with_session(
        self,
        db: Session,
        *,
        code_prefix: str,
        full_name: str,
        role: Role,
        account_status: str = "Active",
    ) -> tuple[User, UserSession]:
        now = datetime.now(timezone.utc)
        uid = uuid.uuid4()
        code = f"{code_prefix}-{self.run_tag}-{uid.hex[:4].upper()}"
        user = User(
            id=uid,
            investigator_code=code,
            full_name=full_name,
            official_email=f"{code.lower()}@thirdeye-test.local",
            password_hash="test-only-non-login-hash",
            department="Forensics",
            account_status=account_status,
        )
        db.add(user)
        db.flush()
        db.add(UserRole(user_id=user.id, role_id=role.id))

        sess = UserSession(
            id=uuid.uuid4(),
            user_id=user.id,
            refresh_token_hash=f"test-refresh-{uid}",
            remember_me=False,
            expires_at=now + timedelta(hours=4),
            created_at=now,
        )
        db.add(sess)
        db.flush()

        self.created_user_ids.append(user.id)
        self.created_session_ids.append(sess.id)
        return user, sess

    def _seed_test_fixtures(self, db: Session) -> None:
        admin_role = self._get_or_create_role(
            db,
            INITIAL_ADMIN_ROLE_NAME,
            ("cases:view", "cases:create", "cases:update", "cases:assign", "users:view"),
        )
        lead_role = self._get_or_create_role(
            db,
            f"TestLead_{self.run_tag}",
            ("cases:view", "cases:create", "cases:update", "cases:assign"),
        )
        inv_role = self._get_or_create_role(
            db,
            f"TestInvestigator_{self.run_tag}",
            ("cases:view", "cases:update"),
        )
        reviewer_role = self._get_or_create_role(
            db,
            f"TestReviewer_{self.run_tag}",
            ("cases:view",),
        )

        self.admin, self.admin_sess = self._create_user_with_session(
            db, code_prefix="ADM", full_name="Test Admin", role=admin_role
        )
        self.lead_inv, self.lead_sess = self._create_user_with_session(
            db, code_prefix="LED", full_name="Test Lead", role=lead_role
        )
        self.co_inv, self.co_sess = self._create_user_with_session(
            db, code_prefix="INV", full_name="Test Co-Investigator", role=inv_role
        )
        self.outsider, self.outsider_sess = self._create_user_with_session(
            db, code_prefix="OUT", full_name="Test Outsider", role=inv_role
        )
        self.restricted_reviewer, self.reviewer_sess = self._create_user_with_session(
            db,
            code_prefix="REV",
            full_name="Test Restricted Reviewer",
            role=reviewer_role,
            account_status="Restricted Reviewer",
        )
        self.suspended_user, _ = self._create_user_with_session(
            db,
            code_prefix="SUS",
            full_name="Test Suspended User",
            role=inv_role,
            account_status="Suspended",
        )
        # Capture scalar UUIDs before commit/session closure so no test or teardown
        # relies on expired/detached ORM attributes.
        self.admin_id = self.admin.id
        self.admin_sess_id = self.admin_sess.id
        self.lead_inv_id = self.lead_inv.id
        self.lead_sess_id = self.lead_sess.id
        self.co_inv_id = self.co_inv.id
        self.co_sess_id = self.co_sess.id
        self.outsider_id = self.outsider.id
        self.outsider_sess_id = self.outsider_sess.id
        self.restricted_reviewer_id = self.restricted_reviewer.id
        self.reviewer_sess_id = self.reviewer_sess.id
        self.suspended_user_id = self.suspended_user.id
        db.commit()

    def _auth_header(self, user: User, sess: UserSession) -> dict[str, str]:
        token, _ = create_access_token(user_id=user.id, session_id=sess.id)
        return {"Authorization": f"Bearer {token}"}

    def _case_payload(self, **overrides) -> dict:
        payload = {
            "title": f"[{self.run_tag}] ATM Skimming Investigation",
            "category": "Cybercrime",
            "incident_date": "2026-12-10",
            "incident_time": "22:15:00",
            "incident_location": "80 Feet Road, Koramangala",
            "district": "Bengaluru Urban",
            "state": "Karnataka",
            "description": "Unauthorized card skimmer hardware suspected at bank kiosk.",
            "lead_investigator_id": str(self.lead_inv_id),
            "priority": "Critical",
            "status": "Open",
        }
        payload.update(overrides)
        return payload

    def _create_case_via_api(self, user: User, sess: UserSession, **overrides) -> dict:
        resp = self.client.post(
            "/api/v1/cases",
            json=self._case_payload(**overrides),
            headers=self._auth_header(user, sess),
        )
        self.assertEqual(resp.status_code, 201, resp.text)
        data = resp.json()
        self.created_case_ids.append(uuid.UUID(data["id"]))
        return data

    def test_01_sequence_allocation_and_non_transactional_rollback(self) -> None:
        first = self._create_case_via_api(self.lead_inv, self.lead_sess)
        first_seq = int(first["case_code"].split("-")[-1])

        # Consume sequence inside a rolled-back DB transaction
        with self.TestSessionLocal() as db:
            _assert_live_test_database(db)
            rolled_back_seq = int(
                db.execute(text("SELECT nextval('public.seq_case_code')")).scalar_one()
            )
            db.rollback()
        self.assertEqual(rolled_back_seq, first_seq + 1)

        second = self._create_case_via_api(self.lead_inv, self.lead_sess)
        second_seq = int(second["case_code"].split("-")[-1])
        self.assertEqual(second_seq, first_seq + 2)

    def test_02_duplicate_active_assignment_and_reassignment_after_revoke(self) -> None:
        case = self._create_case_via_api(self.admin, self.admin_sess)
        case_id = case["id"]

        add1 = self.client.post(
            f"/api/v1/cases/{case_id}/assignments",
            json={"user_id": str(self.co_inv.id), "assignment_role": "Co-Investigator"},
            headers=self._auth_header(self.admin, self.admin_sess),
        )
        self.assertEqual(add1.status_code, 201)
        assign_id = add1.json()["id"]

        dup = self.client.post(
            f"/api/v1/cases/{case_id}/assignments",
            json={"user_id": str(self.co_inv.id), "assignment_role": "Forensic Analyst"},
            headers=self._auth_header(self.admin, self.admin_sess),
        )
        self.assertEqual(dup.status_code, 409)

        rev = self.client.delete(
            f"/api/v1/cases/{case_id}/assignments/{assign_id}",
            headers=self._auth_header(self.admin, self.admin_sess),
        )
        self.assertEqual(rev.status_code, 200)

        re_add = self.client.post(
            f"/api/v1/cases/{case_id}/assignments",
            json={"user_id": str(self.co_inv.id), "assignment_role": "Forensic Analyst"},
            headers=self._auth_header(self.admin, self.admin_sess),
        )
        self.assertEqual(re_add.status_code, 201)

    def test_03_concurrent_assignment_conflicts_separate_sessions(self) -> None:
        case = self._create_case_via_api(self.admin, self.admin_sess)
        case_id = case["id"]
        client1 = TestClient(app)
        client2 = TestClient(app)

        def _assign_worker(local_client: TestClient) -> int:
            resp = local_client.post(
                f"/api/v1/cases/{case_id}/assignments",
                json={
                    "user_id": str(self.co_inv.id),
                    "assignment_role": "Co-Investigator",
                },
                headers=self._auth_header(self.admin, self.admin_sess),
            )
            return resp.status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [
                pool.submit(_assign_worker, client1),
                pool.submit(_assign_worker, client2),
            ]
            statuses = sorted(f.result() for f in futures)

        self.assertEqual(statuses, [201, 409])

    def test_04_lead_replacement_and_co_investigator_promotion(self) -> None:
        case = self._create_case_via_api(self.admin, self.admin_sess)
        case_id = case["id"]

        # Assign co_inv first, then promote to Lead via PATCH
        self.client.post(
            f"/api/v1/cases/{case_id}/assignments",
            json={"user_id": str(self.co_inv.id), "assignment_role": "Co-Investigator"},
            headers=self._auth_header(self.admin, self.admin_sess),
        )

        patch_resp = self.client.patch(
            f"/api/v1/cases/{case_id}",
            json={"lead_investigator_id": str(self.co_inv.id)},
            headers=self._auth_header(self.admin, self.admin_sess),
        )
        self.assertEqual(patch_resp.status_code, 200)
        self.assertEqual(patch_resp.json()["lead_investigator_id"], str(self.co_inv.id))

        assignments_resp = self.client.get(
            f"/api/v1/cases/{case_id}/assignments",
            headers=self._auth_header(self.admin, self.admin_sess),
        )
        active = assignments_resp.json()["items"]
        self.assertEqual(len(active), 1)
        self.assertEqual(active[0]["user_id"], str(self.co_inv.id))
        self.assertEqual(active[0]["assignment_role"], "Lead")

    def test_05_foreign_key_and_check_constraints_enforced_by_postgres(self) -> None:
        case = self._create_case_via_api(self.admin, self.admin_sess)
        case_uuid = uuid.UUID(case["id"])

        with self.TestSessionLocal() as db:
            _assert_live_test_database(db)
            bad_case = db.execute(select(Case).where(Case.id == case_uuid)).scalar_one()
            bad_case.status = "InvalidStatus"
            with self.assertRaises(IntegrityError):
                db.commit()
            db.rollback()

            # Soft-delete pair constraint
            bad_case = db.execute(select(Case).where(Case.id == case_uuid)).scalar_one()
            bad_case.deleted_at = datetime.now(timezone.utc)
            bad_case.deleted_by_id = None
            with self.assertRaises(IntegrityError):
                db.commit()
            db.rollback()

            # Foreign-key constraint (nonexistent user_id on CaseAssignment)
            db.add(
                CaseAssignment(
                    id=uuid.uuid4(),
                    case_id=case_uuid,
                    user_id=uuid.uuid4(),
                    assignment_role="Co-Investigator",
                    assigned_by_id=self.admin.id,
                )
            )
            with self.assertRaises(IntegrityError):
                db.commit()
            db.rollback()

    def test_06_append_only_audit_log_privileges(self) -> None:
        case = self._create_case_via_api(self.admin, self.admin_sess)
        case_uuid = uuid.UUID(case["id"])

        with self.TestSessionLocal() as db:
            _assert_live_test_database(db)
            logs = (
                db.execute(select(AuditLog).where(AuditLog.case_id == case_uuid))
                .scalars()
                .all()
            )
            self.assertGreaterEqual(len(logs), 1)

            with self.assertRaises(ProgrammingError):
                db.execute(
                    text("UPDATE audit_logs SET action = 'TAMPERED' WHERE case_id = :cid"),
                    {"cid": case_uuid},
                )
            db.rollback()

            with self.assertRaises(ProgrammingError):
                db.execute(
                    text("DELETE FROM audit_logs WHERE case_id = :cid"),
                    {"cid": case_uuid},
                )
            db.rollback()

    def test_07_ilike_search_filtering_pagination_and_sorting(self) -> None:
        self._create_case_via_api(
            self.admin,
            self.admin_sess,
            title=f"[{self.run_tag}] Alpha Cyber Case",
            category="Cybercrime",
            priority="High",
            incident_date="2026-12-12",
        )
        self._create_case_via_api(
            self.admin,
            self.admin_sess,
            title=f"[{self.run_tag}] Beta Fraud Case",
            category="Fraud",
            priority="Low",
            incident_date="2026-12-08",
        )

        resp = self.client.get(
            f"/api/v1/cases?search={self.run_tag.lower()}&category=Fraud&page=1&page_size=5",
            headers=self._auth_header(self.admin, self.admin_sess),
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["total"], 1)
        self.assertIn("Beta Fraud Case", body["items"][0]["title"])

        # Verify sorting by incident_date ascending and page 2 pagination
        sorted_page_2 = self.client.get(
            f"/api/v1/cases?search={self.run_tag.lower()}&sort_by=incident_date&sort_order=asc&page=2&page_size=1",
            headers=self._auth_header(self.admin, self.admin_sess),
        )
        self.assertEqual(sorted_page_2.status_code, 200)
        page_2_body = sorted_page_2.json()
        self.assertEqual(page_2_body["total"], 2)
        self.assertEqual(page_2_body["total_pages"], 2)
        self.assertEqual(len(page_2_body["items"]), 1)
        self.assertIn("Alpha Cyber Case", page_2_body["items"][0]["title"])

    def test_08_runtime_hard_delete_denied_and_soft_delete_works(self) -> None:
        case = self._create_case_via_api(self.admin, self.admin_sess)
        case_uuid = uuid.UUID(case["id"])

        with self.TestSessionLocal() as db:
            _assert_live_test_database(db)
            with self.assertRaises(ProgrammingError):
                db.execute(
                    text("DELETE FROM cases WHERE id = :cid"),
                    {"cid": case_uuid},
                )
            db.rollback()

        soft_del = self.client.delete(
            f"/api/v1/cases/{case_uuid}",
            headers=self._auth_header(self.admin, self.admin_sess),
        )
        self.assertEqual(soft_del.status_code, 200)
        self.assertEqual(
            self.client.get(
                f"/api/v1/cases/{case_uuid}",
                headers=self._auth_header(self.admin, self.admin_sess),
            ).status_code,
            404,
        )

    def test_09_investigator_eligibility_and_case_level_authorization(self) -> None:
        case = self._create_case_via_api(self.lead_inv, self.lead_sess)
        case_id = case["id"]

        # Suspended cannot be assigned
        self.assertEqual(
            self.client.post(
                f"/api/v1/cases/{case_id}/assignments",
                json={"user_id": str(self.suspended_user.id), "assignment_role": "Reviewer"},
                headers=self._auth_header(self.lead_inv, self.lead_sess),
            ).status_code,
            400,
        )

        # Restricted Reviewer can only be Reviewer
        self.assertEqual(
            self.client.post(
                f"/api/v1/cases/{case_id}/assignments",
                json={
                    "user_id": str(self.restricted_reviewer.id),
                    "assignment_role": "Co-Investigator",
                },
                headers=self._auth_header(self.lead_inv, self.lead_sess),
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(
                f"/api/v1/cases/{case_id}/assignments",
                json={
                    "user_id": str(self.restricted_reviewer.id),
                    "assignment_role": "Reviewer",
                },
                headers=self._auth_header(self.lead_inv, self.lead_sess),
            ).status_code,
            201,
        )

        # Outsider gets 403; Reviewer gets 200
        self.assertEqual(
            self.client.get(
                f"/api/v1/cases/{case_id}",
                headers=self._auth_header(self.outsider, self.outsider_sess),
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(
                f"/api/v1/cases/{case_id}",
                headers=self._auth_header(self.restricted_reviewer, self.reviewer_sess),
            ).status_code,
            200,
        )

    def test_10_audit_persistence_and_transaction_rollback_consistency(self) -> None:
        with self.TestSessionLocal() as db:
            _assert_live_test_database(db)
            bad_case_id = uuid.uuid4()
            db.add(
                Case(
                    id=bad_case_id,
                    case_code=f"TE-ROLLBACK-{self.run_tag}",
                    title="Rollback Test Case",
                    category="Fraud",
                    incident_date=datetime.now(timezone.utc).date(),
                    incident_location="Test Location",
                    district="Bengaluru Urban",
                    state="Karnataka",
                    description="Testing atomic rollback with audit log.",
                    lead_investigator_id=self.lead_inv.id,
                    priority="Low",
                    status="InvalidStatusShouldFailCheck",
                )
            )
            db.add(
                AuditLog(
                    actor_id=self.lead_inv.id,
                    case_id=bad_case_id,
                    entity_type="case",
                    entity_code=f"TE-ROLLBACK-{self.run_tag}",
                    action="CASE_CREATED",
                )
            )
            with self.assertRaises(IntegrityError):
                db.commit()
            db.rollback()

            persisted_audit = db.execute(
                select(AuditLog).where(
                    AuditLog.entity_code == f"TE-ROLLBACK-{self.run_tag}"
                )
            ).scalar_one_or_none()
            self.assertIsNone(persisted_audit)


if __name__ == "__main__":
    unittest.main()
