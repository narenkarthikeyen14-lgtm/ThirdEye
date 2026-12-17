"""Unit and endpoint tests for ThirdEye Case Management APIs (Task 4)."""

import os
import unittest
import uuid
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import SQLAlchemyError

from app.core.database import get_db
from app.core.rbac_catalog import INITIAL_ADMIN_PERMISSION_CODES, INITIAL_ADMIN_ROLE_NAME
from app.core.security import create_access_token
from app.main import app
from app.models.audit import AuditLog
from app.models.case import Case, CaseAssignment
from app.models.rbac import Permission, Role
from app.models.user import User, UserSession

TEST_JWT_SECRET = "TestOnly-ThirdEye-JWT-Secret-Key-At-Least-32-Chars-Long-2026"


class _ScalarResult:
    def __init__(self, value):
        self._value = value

    def scalar_one_or_none(self):
        return self._value

    def scalar_one(self):
        return self._value


class _ListResult:
    def __init__(self, values: list):
        self._values = values

    def scalars(self):
        return self

    def all(self):
        return list(self._values)


class FakeCaseDB:
    """In-memory transactional fake SQLAlchemy Session for Case Management tests."""

    def __init__(
        self,
        *,
        users: list[User] | None = None,
        sessions: list[UserSession] | None = None,
        cases: list[Case] | None = None,
        assignments: list[CaseAssignment] | None = None,
    ):
        self.users: list[User] = list(users or [])
        self.sessions: list[UserSession] = list(sessions or [])
        self.cases: list[Case] = list(cases or [])
        self.assignments: list[CaseAssignment] = list(assignments or [])
        self.audit_logs: list[AuditLog] = []
        self.seq_counter = 0
        self.seq_calls: list[str] = []
        self.commit_count = 0
        self.rollback_count = 0
        self.raise_on_commit = False
        self.executed_deletes: list[str] = []

    def add(self, obj) -> None:
        if isinstance(obj, Case):
            if obj.id is None:
                obj.id = uuid.uuid4()
            self.cases.append(obj)
        elif isinstance(obj, CaseAssignment):
            if obj.id is None:
                obj.id = uuid.uuid4()
            self.assignments.append(obj)
        elif isinstance(obj, AuditLog):
            if obj.occurred_at is None:
                obj.occurred_at = datetime.now(timezone.utc)
            self.audit_logs.append(obj)
        elif isinstance(obj, User):
            self.users.append(obj)
        elif isinstance(obj, UserSession):
            self.sessions.append(obj)

    def flush(self) -> None:
        return None

    def commit(self) -> None:
        if self.raise_on_commit:
            raise SQLAlchemyError("simulated sensitive db constraint failure")
        self.commit_count += 1

    def rollback(self) -> None:
        self.rollback_count += 1

    def close(self) -> None:
        return None

    def _compile(self, stmt):
        compiled = stmt.compile(dialect=postgresql.dialect())
        return str(compiled), compiled.params

    def execute(self, stmt):
        sql, params = self._compile(stmt)

        if "nextval('public.seq_case_code')" in sql:
            self.seq_calls.append(sql)
            self.seq_counter += 1
            return _ScalarResult(self.seq_counter)

        if getattr(stmt, "is_delete", False):
            self.executed_deletes.append(sql)
            raise AssertionError(f"Hard DELETE is forbidden: {sql}")

        if getattr(stmt, "is_update", False) and "audit_logs" in sql:
            raise AssertionError("audit_logs must never be updated")

        # Auth session lookup
        if "FROM user_sessions" in sql:
            sess_id = params.get("id_1")
            user_id = params.get("user_id_1")
            found = next(
                (s for s in self.sessions if s.id == sess_id and s.user_id == user_id),
                None,
            )
            return _ScalarResult(found)

        # User lookup
        if "FROM users" in sql:
            if "WHERE users.id =" in sql:
                uid = params.get("id_1")
                found = next((u for u in self.users if u.id == uid), None)
                return _ScalarResult(found)
            # Investigator directory lookup
            statuses = params.get("account_status_1") or []
            filtered = [u for u in self.users if u.account_status in statuses]
            ilike_patterns = [
                v for k, v in params.items() if k.startswith(("investigator_code_", "full_name_", "department_"))
            ]
            if ilike_patterns:
                term = ilike_patterns[0].strip("%").lower()
                filtered = [
                    u
                    for u in filtered
                    if term in u.investigator_code.lower()
                    or term in u.full_name.lower()
                    or term in u.department.lower()
                ]
            filtered.sort(key=lambda u: u.full_name)
            return _ListResult(filtered[:100])

        # CaseAssignment queries
        if "FROM case_assignments" in sql and "FROM cases" not in sql:
            if "case_assignments.case_id," not in sql and "SELECT case_assignments.id" in sql:
                cid = params.get("case_id_1")
                uid = params.get("user_id_1")
                found = next(
                    (
                        a.id
                        for a in self.assignments
                        if a.case_id == cid and a.user_id == uid and a.revoked_at is None
                    ),
                    None,
                )
                return _ScalarResult(found)

            if "WHERE case_assignments.id =" in sql:
                aid = params.get("id_1")
                cid = params.get("case_id_1")
                found = next(
                    (
                        a
                        for a in self.assignments
                        if a.id == aid and a.case_id == cid and a.revoked_at is None
                    ),
                    None,
                )
                return _ScalarResult(found)

            cid = params.get("case_id_1")
            only_active = "revoked_at IS NULL" in sql
            rows = [
                a
                for a in self.assignments
                if a.case_id == cid and (not only_active or a.revoked_at is None)
            ]
            rows.sort(key=lambda a: a.assigned_at)
            return _ListResult(rows)

        # Case COUNT query
        if "SELECT count(cases.id)" in sql:
            return _ScalarResult(len(self._filter_cases(sql, params)))

        # Single Case lookup by ID
        if "FROM cases" in sql and "WHERE cases.id =" in sql:
            cid = params.get("id_1")
            found = next(
                (c for c in self.cases if c.id == cid and c.deleted_at is None),
                None,
            )
            return _ScalarResult(found)

        # Case list query
        if "FROM cases" in sql:
            rows = self._filter_cases(sql, params)
            if "ORDER BY cases.created_at ASC" in sql:
                rows.sort(key=lambda c: c.created_at)
            elif "ORDER BY cases.updated_at DESC" in sql:
                rows.sort(key=lambda c: c.updated_at, reverse=True)
            elif "ORDER BY cases.incident_date ASC" in sql:
                rows.sort(key=lambda c: c.incident_date)
            else:
                rows.sort(key=lambda c: c.created_at, reverse=True)

            offset = params.get("param_1", 0)
            limit = params.get("param_2", 20)
            # Handle sqlalchemy offset/limit param naming variations
            if "OFFSET" in sql and "LIMIT" in sql:
                limit = stmt._limit if stmt._limit is not None else 20
                offset = stmt._offset if stmt._offset is not None else 0
            return _ListResult(rows[offset : offset + limit])

        raise NotImplementedError(f"Unhandled SQL in FakeCaseDB: {sql}")

    def _filter_cases(self, sql: str, params: dict) -> list[Case]:
        rows = [c for c in self.cases if c.deleted_at is None]

        # Investigator scoping: non-admin filter puts lead_investigator_id_1 in OR clause
        if "cases.id IN (SELECT case_assignments.case_id" in sql:
            scoped_uid = params.get("lead_investigator_id_1")
            assigned_ids = {
                a.case_id
                for a in self.assignments
                if a.user_id == scoped_uid and a.revoked_at is None
            }
            rows = [
                c
                for c in rows
                if c.lead_investigator_id == scoped_uid or c.id in assigned_ids
            ]

        if "cases.category =" in sql:
            cat = params.get("category_1")
            rows = [c for c in rows if c.category == cat]
        if "cases.priority =" in sql:
            prio = params.get("priority_1")
            rows = [c for c in rows if c.priority == prio]
        if "cases.status =" in sql:
            st = params.get("status_1")
            rows = [c for c in rows if c.status == st]

        search_vals = [
            v
            for k, v in params.items()
            if k.startswith(("case_code_", "title_", "incident_location_", "district_"))
        ]
        if search_vals:
            term = search_vals[0].strip("%").lower()
            rows = [
                c
                for c in rows
                if term in c.case_code.lower()
                or term in c.title.lower()
                or term in c.incident_location.lower()
                or term in c.district.lower()
            ]
        return rows


def _make_user(
    *,
    code: str,
    name: str,
    email: str,
    role_name: str,
    permissions: tuple[str, ...],
    account_status: str = "Active",
) -> User:
    perm_objs = [
        Permission(id=uuid.uuid4(), code=p, description=p) for p in permissions
    ]
    role = Role(
        id=uuid.uuid4(),
        name=role_name,
        description=role_name,
        permissions=perm_objs,
    )
    user = User(
        id=uuid.uuid4(),
        investigator_code=code,
        full_name=name,
        official_email=email,
        password_hash="hashed",
        department="Forensics",
        account_status=account_status,
    )
    user.roles = [role]
    return user


def _make_session(user: User) -> UserSession:
    now = datetime.now(timezone.utc)
    return UserSession(
        id=uuid.uuid4(),
        user_id=user.id,
        refresh_token_hash=f"hash-{user.id}",
        remember_me=False,
        expires_at=now + timedelta(hours=8),
        created_at=now,
    )


class CaseManagementAPITests(unittest.TestCase):
    def setUp(self):
        self.env_patch = patch.dict(
            os.environ,
            {"THIRDEYE_JWT_SECRET_KEY": TEST_JWT_SECRET},
        )
        self.env_patch.start()

        self.admin = _make_user(
            code="TE-ADM-001",
            name="Admin User",
            email="admin@thirdeye.local",
            role_name=INITIAL_ADMIN_ROLE_NAME,
            permissions=INITIAL_ADMIN_PERMISSION_CODES,
        )
        self.lead_inv = _make_user(
            code="TE-INV-001",
            name="Dr. A. Menon",
            email="menon@thirdeye.local",
            role_name="Lead Investigator",
            permissions=("cases:view", "cases:create", "cases:update", "cases:assign"),
        )
        self.other_inv = _make_user(
            code="TE-INV-002",
            name="R. Kulkarni",
            email="kulkarni@thirdeye.local",
            role_name="Investigator",
            permissions=("cases:view", "cases:update"),
        )
        self.readonly_user = _make_user(
            code="TE-OBS-001",
            name="Observer",
            email="observer@thirdeye.local",
            role_name="Observer",
            permissions=("dashboard:view",),
        )
        self.restricted_reviewer = _make_user(
            code="TE-REV-001",
            name="S. Iyer",
            email="iyer@thirdeye.local",
            role_name="Reviewer",
            permissions=("cases:view",),
            account_status="Restricted Reviewer",
        )
        self.suspended_user = _make_user(
            code="TE-SUS-001",
            name="Suspended User",
            email="suspended@thirdeye.local",
            role_name="Investigator",
            permissions=("cases:view",),
            account_status="Suspended",
        )

        self.sessions = [
            _make_session(u)
            for u in (
                self.admin,
                self.lead_inv,
                self.other_inv,
                self.readonly_user,
                self.restricted_reviewer,
            )
        ]
        self.db = FakeCaseDB(
            users=[
                self.admin,
                self.lead_inv,
                self.other_inv,
                self.readonly_user,
                self.restricted_reviewer,
                self.suspended_user,
            ],
            sessions=self.sessions,
        )
        app.dependency_overrides[get_db] = lambda: self.db
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()
        self.env_patch.stop()

    def _auth_header(self, user: User) -> dict[str, str]:
        sess = next(s for s in self.sessions if s.user_id == user.id)
        token, _ = create_access_token(user_id=user.id, session_id=sess.id)
        return {"Authorization": f"Bearer {token}"}

    def _valid_case_payload(self, lead_id: uuid.UUID | None = None, **overrides) -> dict:
        data = {
            "title": "Koramangala ATM Skimming Investigation",
            "category": "Cybercrime",
            "incident_date": "2026-12-10",
            "incident_time": "22:15:00",
            "incident_location": "80 Feet Road, Koramangala 4th Block",
            "district": "Bengaluru Urban",
            "state": "Karnataka",
            "description": "Unauthorized card skimmer hardware suspected at bank kiosk.",
            "lead_investigator_id": str(lead_id or self.lead_inv.id),
            "priority": "Critical",
            "status": "Open",
        }
        data.update(overrides)
        return data

    def test_unauthenticated_requests_rejected(self):
        resp = self.client.get("/api/v1/cases")
        self.assertEqual(resp.status_code, 401)

    def test_permission_enforcement_and_audit(self):
        resp = self.client.post(
            "/api/v1/cases",
            json=self._valid_case_payload(),
            headers=self._auth_header(self.readonly_user),
        )
        self.assertEqual(resp.status_code, 403)
        self.assertTrue(
            any(log.action == "AUTHZ_PERMISSION_DENIED" for log in self.db.audit_logs)
        )

    def test_create_case_uses_sequence_creates_lead_assignment_and_audit(self):
        resp = self.client.post(
            "/api/v1/cases",
            json=self._valid_case_payload(),
            headers=self._auth_header(self.lead_inv),
        )
        self.assertEqual(resp.status_code, 201)
        body = resp.json()
        year = datetime.now(timezone.utc).year
        self.assertEqual(body["case_code"], f"TE-{year}-0001")
        self.assertEqual(len(self.db.seq_calls), 1)
        self.assertEqual(self.db.commit_count, 1)

        # Initial Lead assignment created in same transaction
        self.assertEqual(len(self.db.assignments), 1)
        self.assertEqual(self.db.assignments[0].assignment_role, "Lead")
        self.assertEqual(self.db.assignments[0].user_id, self.lead_inv.id)

        # Audit event recorded
        self.assertTrue(
            any(
                log.action == "CASE_CREATED" and log.entity_code == body["case_code"]
                for log in self.db.audit_logs
            )
        )

    def test_create_case_rejects_invalid_status_or_ineligible_lead(self):
        bad_status = self.client.post(
            "/api/v1/cases",
            json=self._valid_case_payload(status="Closed"),
            headers=self._auth_header(self.admin),
        )
        self.assertEqual(bad_status.status_code, 422)

        restricted_lead = self.client.post(
            "/api/v1/cases",
            json=self._valid_case_payload(lead_id=self.restricted_reviewer.id),
            headers=self._auth_header(self.admin),
        )
        self.assertEqual(restricted_lead.status_code, 400)

        suspended_lead = self.client.post(
            "/api/v1/cases",
            json=self._valid_case_payload(lead_id=self.suspended_user.id),
            headers=self._auth_header(self.admin),
        )
        self.assertEqual(suspended_lead.status_code, 400)

    def test_investigator_scoping_and_admin_override(self):
        create_resp = self.client.post(
            "/api/v1/cases",
            json=self._valid_case_payload(lead_id=self.lead_inv.id),
            headers=self._auth_header(self.admin),
        )
        case_id = create_resp.json()["id"]

        # Unassigned investigator cannot view or list the case
        list_other = self.client.get(
            "/api/v1/cases",
            headers=self._auth_header(self.other_inv),
        )
        self.assertEqual(list_other.status_code, 200)
        self.assertEqual(list_other.json()["total"], 0)

        detail_other = self.client.get(
            f"/api/v1/cases/{case_id}",
            headers=self._auth_header(self.other_inv),
        )
        self.assertEqual(detail_other.status_code, 403)
        self.assertTrue(
            any(log.action == "CASE_ACCESS_DENIED" for log in self.db.audit_logs)
        )

        # Admin can view all active cases
        list_admin = self.client.get(
            "/api/v1/cases",
            headers=self._auth_header(self.admin),
        )
        self.assertEqual(list_admin.status_code, 200)
        self.assertEqual(list_admin.json()["total"], 1)

    def test_list_pagination_search_filters_and_sorting(self):
        self.client.post(
            "/api/v1/cases",
            json=self._valid_case_payload(
                title="Alpha Cybercrime Case",
                category="Cybercrime",
                priority="High",
                status="Open",
            ),
            headers=self._auth_header(self.admin),
        )
        self.client.post(
            "/api/v1/cases",
            json=self._valid_case_payload(
                title="Beta Fraud Case",
                category="Fraud",
                priority="Low",
                status="Under Investigation",
            ),
            headers=self._auth_header(self.admin),
        )

        filtered = self.client.get(
            "/api/v1/cases?category=Fraud&search=Beta&page=1&page_size=10",
            headers=self._auth_header(self.admin),
        )
        self.assertEqual(filtered.status_code, 200)
        body = filtered.json()
        self.assertEqual(body["total"], 1)
        self.assertEqual(body["items"][0]["title"], "Beta Fraud Case")

    def test_patch_update_and_lead_reassignment_synchronization(self):
        create_resp = self.client.post(
            "/api/v1/cases",
            json=self._valid_case_payload(lead_id=self.lead_inv.id),
            headers=self._auth_header(self.admin),
        )
        case_id = create_resp.json()["id"]

        # case_code is immutable (extra="forbid")
        bad_patch = self.client.patch(
            f"/api/v1/cases/{case_id}",
            json={"case_code": "TE-2026-9999"},
            headers=self._auth_header(self.admin),
        )
        self.assertEqual(bad_patch.status_code, 422)

        # Reassign lead_investigator_id via PATCH
        patch_resp = self.client.patch(
            f"/api/v1/cases/{case_id}",
            json={
                "status": "Pending Review",
                "lead_investigator_id": str(self.other_inv.id),
            },
            headers=self._auth_header(self.admin),
        )
        self.assertEqual(patch_resp.status_code, 200)
        self.assertEqual(patch_resp.json()["status"], "Pending Review")
        self.assertEqual(
            patch_resp.json()["lead_investigator_id"], str(self.other_inv.id)
        )

        # Old Lead assignment revoked, new Lead assignment active
        active_leads = [
            a
            for a in self.db.assignments
            if a.case_id == uuid.UUID(case_id) and a.revoked_at is None
        ]
        self.assertEqual(len(active_leads), 1)
        self.assertEqual(active_leads[0].user_id, self.other_inv.id)
        self.assertEqual(active_leads[0].assignment_role, "Lead")
        self.assertTrue(
            any(log.action == "CASE_UPDATED" for log in self.db.audit_logs)
        )

    def test_assignments_eligibility_revocation_and_lead_protection(self):
        create_resp = self.client.post(
            "/api/v1/cases",
            json=self._valid_case_payload(lead_id=self.lead_inv.id),
            headers=self._auth_header(self.admin),
        )
        case_id = create_resp.json()["id"]

        # Restricted Reviewer cannot be Co-Investigator
        bad_assign = self.client.post(
            f"/api/v1/cases/{case_id}/assignments",
            json={
                "user_id": str(self.restricted_reviewer.id),
                "assignment_role": "Co-Investigator",
            },
            headers=self._auth_header(self.admin),
        )
        self.assertEqual(bad_assign.status_code, 400)

        # Restricted Reviewer CAN be Reviewer
        rev_assign = self.client.post(
            f"/api/v1/cases/{case_id}/assignments",
            json={
                "user_id": str(self.restricted_reviewer.id),
                "assignment_role": "Reviewer",
            },
            headers=self._auth_header(self.admin),
        )
        self.assertEqual(rev_assign.status_code, 201)
        rev_assignment_id = rev_assign.json()["id"]

        # Duplicate active assignment rejected (409)
        dup_assign = self.client.post(
            f"/api/v1/cases/{case_id}/assignments",
            json={
                "user_id": str(self.restricted_reviewer.id),
                "assignment_role": "Reviewer",
            },
            headers=self._auth_header(self.admin),
        )
        self.assertEqual(dup_assign.status_code, 409)

        # Cannot revoke active Lead directly (409)
        lead_assignment_id = str(self.db.assignments[0].id)
        revoke_lead = self.client.delete(
            f"/api/v1/cases/{case_id}/assignments/{lead_assignment_id}",
            headers=self._auth_header(self.admin),
        )
        self.assertEqual(revoke_lead.status_code, 409)

        # Revoke non-Lead assignment sets revoked_at (never hard-deletes)
        revoke_rev = self.client.delete(
            f"/api/v1/cases/{case_id}/assignments/{rev_assignment_id}",
            headers=self._auth_header(self.admin),
        )
        self.assertEqual(revoke_rev.status_code, 200)
        self.assertIsNotNone(revoke_rev.json()["revoked_at"])
        self.assertEqual(self.db.executed_deletes, [])
        self.assertTrue(
            any(log.action == "CASE_ASSIGNMENT_REVOKED" for log in self.db.audit_logs)
        )

    def test_soft_delete_hides_case_and_never_hard_deletes(self):
        create_resp = self.client.post(
            "/api/v1/cases",
            json=self._valid_case_payload(lead_id=self.lead_inv.id),
            headers=self._auth_header(self.lead_inv),
        )
        case_id = create_resp.json()["id"]

        del_resp = self.client.delete(
            f"/api/v1/cases/{case_id}",
            headers=self._auth_header(self.lead_inv),
        )
        self.assertEqual(del_resp.status_code, 200)
        self.assertEqual(del_resp.json()["deleted_by_id"], str(self.lead_inv.id))
        self.assertEqual(self.db.executed_deletes, [])
        self.assertTrue(
            any(log.action == "CASE_SOFT_DELETED" for log in self.db.audit_logs)
        )

        # Subsequent queries exclude soft-deleted case
        self.assertEqual(
            self.client.get(
                f"/api/v1/cases/{case_id}",
                headers=self._auth_header(self.admin),
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(
                "/api/v1/cases",
                headers=self._auth_header(self.admin),
            ).json()["total"],
            0,
        )

    def test_transaction_rollback_and_sanitized_error_on_db_failure(self):
        self.db.raise_on_commit = True
        resp = self.client.post(
            "/api/v1/cases",
            json=self._valid_case_payload(),
            headers=self._auth_header(self.admin),
        )
        self.assertEqual(resp.status_code, 500)
        self.assertEqual(resp.json()["detail"], "An internal server error occurred.")
        self.assertNotIn("simulated sensitive db", resp.text)
        self.assertGreaterEqual(self.db.rollback_count, 1)

    def test_investigator_lookup_endpoint(self):
        resp = self.client.get(
            "/api/v1/cases/investigators?eligible_for_lead=true",
            headers=self._auth_header(self.lead_inv),
        )
        self.assertEqual(resp.status_code, 200)
        codes = {item["investigator_code"] for item in resp.json()}
        self.assertIn("TE-INV-001", codes)
        self.assertNotIn("TE-REV-001", codes)
        self.assertNotIn("TE-SUS-001", codes)
        self.assertNotIn("official_email", resp.json()[0])


if __name__ == "__main__":
    unittest.main()
