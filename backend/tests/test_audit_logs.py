"""Unit and endpoint tests for ThirdEye Audit Log retrieval API."""

import os
import unittest
import uuid
from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.dialects import postgresql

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


class FakeAuditQueryDB:
    """In-memory read-only fake DB for Audit Log API tests."""

    def __init__(
        self,
        *,
        users: list[User],
        sessions: list[UserSession],
        cases: list[Case],
        assignments: list[CaseAssignment],
        audit_logs: list[AuditLog],
    ):
        self.users = list(users)
        self.sessions = list(sessions)
        self.cases = list(cases)
        self.assignments = list(assignments)
        self.audit_logs = list(audit_logs)

    def add(self, obj) -> None:
        if isinstance(obj, AuditLog):
            if obj.id is None:
                obj.id = len(self.audit_logs) + 1
            if obj.occurred_at is None:
                obj.occurred_at = datetime.now(timezone.utc)
            self.audit_logs.append(obj)

    def commit(self) -> None:
        return None

    def rollback(self) -> None:
        return None

    def close(self) -> None:
        return None

    def execute(self, stmt):
        compiled = stmt.compile(dialect=postgresql.dialect())
        sql = str(compiled)
        params = compiled.params

        if getattr(stmt, "is_update", False) or getattr(stmt, "is_delete", False):
            raise AssertionError(f"Audit API must never execute UPDATE/DELETE: {sql}")

        if "FROM user_sessions" in sql:
            sess_id = params.get("id_1")
            user_id = params.get("user_id_1")
            found = next(
                (s for s in self.sessions if s.id == sess_id and s.user_id == user_id),
                None,
            )
            return _ScalarResult(found)

        if "FROM users" in sql:
            uid = params.get("id_1")
            found = next((u for u in self.users if u.id == uid), None)
            return _ScalarResult(found)

        if "SELECT count(audit_logs.id)" in sql:
            return _ScalarResult(len(self._filter_logs(sql, params)))

        if "FROM audit_logs" in sql:
            rows = self._filter_logs(sql, params)
            rows.sort(key=lambda a: (a.occurred_at, a.id), reverse=True)
            limit = stmt._limit if stmt._limit is not None else 20
            offset = stmt._offset if stmt._offset is not None else 0
            return _ListResult(rows[offset : offset + limit])

        raise NotImplementedError(f"Unhandled SQL in FakeAuditQueryDB: {sql}")

    def _filter_logs(self, sql: str, params: dict) -> list[AuditLog]:
        rows = list(self.audit_logs)

        # Case-level scoping for non-administrator
        if "audit_logs.case_id IN (SELECT cases.id" in sql:
            scoped_uid = params.get("lead_investigator_id_1")
            assigned_case_ids = {
                a.case_id
                for a in self.assignments
                if a.user_id == scoped_uid and a.revoked_at is None
            }
            accessible_case_ids = {
                c.id
                for c in self.cases
                if c.deleted_at is None
                and (c.lead_investigator_id == scoped_uid or c.id in assigned_case_ids)
            }
            rows = [
                r
                for r in rows
                if (r.case_id is not None and r.case_id in accessible_case_ids)
                or (r.case_id is None and r.actor_id == scoped_uid)
            ]

        if "audit_logs.action =" in sql:
            act = params.get("action_1")
            rows = [r for r in rows if r.action == act]
        if "audit_logs.entity_type =" in sql:
            et = params.get("entity_type_1")
            rows = [r for r in rows if r.entity_type == et]
        if "audit_logs.actor_id =" in sql:
            aid = params.get("actor_id_1")
            rows = [r for r in rows if r.actor_id == aid]
        if "audit_logs.case_id =" in sql:
            cid = params.get("case_id_1")
            rows = [r for r in rows if r.case_id == cid]
        if "audit_logs.occurred_at >=" in sql:
            df = params.get("occurred_at_1")
            rows = [r for r in rows if r.occurred_at >= df]
        if "audit_logs.occurred_at <=" in sql:
            dt = params.get("occurred_at_2") or params.get("occurred_at_1")
            rows = [r for r in rows if r.occurred_at <= dt]

        return rows


def _make_user(
    *,
    code: str,
    name: str,
    email: str,
    role_name: str,
    permissions: tuple[str, ...],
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
        account_status="Active",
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


class AuditLogAPITests(unittest.TestCase):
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
        self.auditor_inv = _make_user(
            code="TE-INV-001",
            name="Scoped Auditor",
            email="auditor@thirdeye.local",
            role_name="Auditor",
            permissions=("audit:view", "cases:view"),
        )
        self.no_audit_user = _make_user(
            code="TE-INV-002",
            name="Investigator",
            email="inv@thirdeye.local",
            role_name="Investigator",
            permissions=("cases:view",),
        )

        self.sessions = [
            _make_session(u)
            for u in (self.admin, self.auditor_inv, self.no_audit_user)
        ]

        now = datetime.now(timezone.utc)
        self.case_accessible = Case(
            id=uuid.uuid4(),
            case_code="TE-2026-0001",
            title="Accessible Case",
            category="Cybercrime",
            incident_date=date(2026, 12, 10),
            incident_location="Bengaluru",
            district="Bengaluru Urban",
            state="Karnataka",
            description="Test accessible case description.",
            lead_investigator_id=self.auditor_inv.id,
            priority="High",
            status="Open",
            created_at=now,
            updated_at=now,
        )
        self.case_inaccessible = Case(
            id=uuid.uuid4(),
            case_code="TE-2026-0002",
            title="Restricted Case",
            category="Fraud",
            incident_date=date(2026, 12, 11),
            incident_location="Mysuru",
            district="Mysuru",
            state="Karnataka",
            description="Test restricted case description.",
            lead_investigator_id=self.admin.id,
            priority="Low",
            status="Open",
            created_at=now,
            updated_at=now,
        )

        self.logs = [
            AuditLog(
                id=1,
                actor_id=self.auditor_inv.id,
                case_id=self.case_accessible.id,
                entity_type="case",
                entity_code="TE-2026-0001",
                action="CASE_CREATED",
                details_json={
                    "title": "Accessible Case",
                    "secret_token": "should-never-appear",
                    "ip_address": "10.0.0.1",
                },
                ip_address="10.0.0.1",
                occurred_at=now - timedelta(minutes=10),
            ),
            AuditLog(
                id=2,
                actor_id=self.admin.id,
                case_id=self.case_inaccessible.id,
                entity_type="case",
                entity_code="TE-2026-0002",
                action="CASE_UPDATED",
                details_json={"changed_fields": {"status": {"old": "Open", "new": "Closed"}}},
                occurred_at=now - timedelta(minutes=5),
            ),
            AuditLog(
                id=3,
                actor_id=self.admin.id,
                case_id=None,
                entity_type="user",
                entity_code="TE-ADM-001",
                action="AUTH_LOGIN_SUCCESS",
                details_json={"remember_me": False},
                occurred_at=now - timedelta(minutes=1),
            ),
        ]
        self.logs[0].actor = self.auditor_inv
        self.logs[1].actor = self.admin
        self.logs[2].actor = self.admin

        self.db = FakeAuditQueryDB(
            users=[self.admin, self.auditor_inv, self.no_audit_user],
            sessions=self.sessions,
            cases=[self.case_accessible, self.case_inaccessible],
            assignments=[],
            audit_logs=self.logs,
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

    def test_unauthenticated_and_unauthorized_access(self):
        self.assertEqual(self.client.get("/api/v1/audit-logs").status_code, 401)
        forbidden = self.client.get(
            "/api/v1/audit-logs",
            headers=self._auth_header(self.no_audit_user),
        )
        self.assertEqual(forbidden.status_code, 403)

    def test_admin_sees_all_and_sensitive_fields_redacted(self):
        resp = self.client.get(
            "/api/v1/audit-logs?page=1&page_size=10",
            headers=self._auth_header(self.admin),
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["total"], 3)
        self.assertEqual(body["items"][0]["action"], "AUTH_LOGIN_SUCCESS")

        # Sensitive detail keys & ip_address are stripped
        case_log = next(i for i in body["items"] if i["action"] == "CASE_CREATED")
        self.assertNotIn("ip_address", case_log)
        self.assertNotIn("secret_token", case_log["details"])
        self.assertNotIn("ip_address", case_log["details"])
        self.assertEqual(case_log["details"]["title"], "Accessible Case")

    def test_non_admin_case_level_visibility_scoping(self):
        resp = self.client.get(
            "/api/v1/audit-logs",
            headers=self._auth_header(self.auditor_inv),
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["total"], 1)
        self.assertEqual(body["items"][0]["entity_code"], "TE-2026-0001")

    def test_filters_and_pagination(self):
        resp = self.client.get(
            f"/api/v1/audit-logs?action=CASE_UPDATED&entity_type=case&case_id={self.case_inaccessible.id}",
            headers=self._auth_header(self.admin),
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["total"], 1)

        page2 = self.client.get(
            "/api/v1/audit-logs?page=2&page_size=2",
            headers=self._auth_header(self.admin),
        )
        self.assertEqual(page2.status_code, 200)
        self.assertEqual(page2.json()["total_pages"], 2)
        self.assertEqual(len(page2.json()["items"]), 1)

    def test_read_only_methods_enforced(self):
        self.assertEqual(
            self.client.post(
                "/api/v1/audit-logs",
                json={},
                headers=self._auth_header(self.admin),
            ).status_code,
            405,
        )
        self.assertEqual(
            self.client.delete(
                "/api/v1/audit-logs",
                headers=self._auth_header(self.admin),
            ).status_code,
            405,
        )


if __name__ == "__main__":
    unittest.main()
