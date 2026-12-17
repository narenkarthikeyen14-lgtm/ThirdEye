"""Comprehensive unit and endpoint tests for ThirdEye Auth & RBAC (Task 2)."""

import os
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

import jwt
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.dialects import postgresql

from app.api.dependencies.auth import AuthContext, require_permissions
from app.core.config import JWT_ISSUER, get_jwt_secret_key
from app.core.database import get_db
from app.core.security import (
    TokenValidationError,
    create_access_token,
    decode_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_dummy_password,
    verify_password,
)
from app.main import app
from app.models.audit import AuditLog
from app.models.rbac import Permission, Role
from app.models.user import User, UserSession

TEST_JWT_SECRET = "TestOnly-ThirdEye-JWT-Secret-Key-At-Least-32-Chars-Long-2026"


class _ScalarResult:
    def __init__(self, value):
        self._value = value

    def scalar_one_or_none(self):
        return self._value


class _UpdateResult:
    def __init__(self, rowcount: int):
        self.rowcount = rowcount


class FakeAuthDB:
    """In-memory transactional fake SQLAlchemy Session exercising Auth/RBAC without touching Postgres."""

    def __init__(self, users: list[User] | None = None, sessions: list[UserSession] | None = None):
        self.users: list[User] = list(users or [])
        self.sessions: list[UserSession] = list(sessions or [])
        self.audit_logs: list[AuditLog] = []
        self.commit_count = 0
        self.used_for_update = False
        self.mutated_audit_logs = False

    def add(self, obj) -> None:
        if isinstance(obj, UserSession):
            if obj.id is None:
                obj.id = uuid.uuid4()
            self.sessions.append(obj)
        elif isinstance(obj, AuditLog):
            if obj.occurred_at is None:
                obj.occurred_at = datetime.now(timezone.utc)
            self.audit_logs.append(obj)
        elif isinstance(obj, User):
            self.users.append(obj)

    def flush(self) -> None:
        return None

    def commit(self) -> None:
        self.commit_count += 1

    def rollback(self) -> None:
        return None

    def close(self) -> None:
        return None

    def execute(self, stmt):
        sql = str(stmt.compile(dialect=postgresql.dialect()))
        if "FOR UPDATE" in sql:
            self.used_for_update = True

        # Detect any forbidden UPDATE/DELETE targeting audit_logs
        if stmt.is_update or stmt.is_delete:
            if "audit_logs" in sql:
                self.mutated_audit_logs = True
                raise AssertionError("audit_logs must never be updated or deleted")
            if "user_sessions" in sql and stmt.is_update:
                params = stmt.compile().params
                now = params.get("revoked_at")
                user_id = params.get("user_id_1")
                count = 0
                for sess in self.sessions:
                    if (user_id is None or sess.user_id == user_id) and sess.revoked_at is None:
                        sess.revoked_at = now
                        count += 1
                return _UpdateResult(count)
            return _UpdateResult(0)

        params = stmt.compile().params
        froms = [getattr(f, "name", "") for f in stmt.get_final_froms()]

        if "users" in froms:
            if "lower_1" in params:
                email = str(params["lower_1"]).lower()
                match = next((u for u in self.users if u.official_email.lower() == email), None)
                return _ScalarResult(match)
            if "id_1" in params:
                uid = params["id_1"]
                match = next((u for u in self.users if u.id == uid), None)
                return _ScalarResult(match)

        if "user_sessions" in froms:
            if "refresh_token_hash_1" in params:
                h = params["refresh_token_hash_1"]
                match = next((s for s in self.sessions if s.refresh_token_hash == h), None)
                return _ScalarResult(match)
            if "id_1" in params and "user_id_1" in params:
                sid = params["id_1"]
                uid = params["user_id_1"]
                match = next((s for s in self.sessions if s.id == sid and s.user_id == uid), None)
                return _ScalarResult(match)

        return _ScalarResult(None)


def _make_user(
    *,
    email: str = "investigator@thirdeye.gov.in",
    password: str = "StrongForensicPass!2026",
    account_status: str = "Active",
    permission_codes: tuple[str, ...] = ("cases:read", "cases:write", "evidence:upload"),
    role_name: str = "investigator",
) -> User:
    perms = [
        Permission(id=uuid.uuid4(), code=code, description=f"Permission {code}")
        for code in permission_codes
    ]
    role = Role(id=uuid.uuid4(), name=role_name, description=f"Role {role_name}")
    role.permissions = perms
    user = User(
        id=uuid.uuid4(),
        investigator_code="TE-INV-001",
        full_name="Arjun Rao",
        official_email=email,
        password_hash=hash_password(password),
        department="Digital Forensics Division",
        account_status=account_status,
        last_login_at=None,
    )
    user.roles = [role]
    return user


class SecurityUnitTests(unittest.TestCase):
    def setUp(self):
        self._env_patch = patch.dict(
            os.environ,
            {
                "JWT_SECRET_KEY": TEST_JWT_SECRET,
                "JWT_ALGORITHM": "HS256",
                "ACCESS_TOKEN_EXPIRE_MINUTES": "15",
                "REFRESH_TOKEN_EXPIRE_HOURS": "12",
                "REFRESH_TOKEN_REMEMBER_ME_DAYS": "14",
            },
            clear=False,
        )
        self._env_patch.start()

    def tearDown(self):
        self._env_patch.stop()

    def test_argon2id_hashing_and_verification(self):
        pw_hash = hash_password("ForensicVault!99")
        self.assertTrue(pw_hash.startswith("$argon2id$"))
        self.assertTrue(verify_password("ForensicVault!99", pw_hash))
        self.assertFalse(verify_password("WrongPassword", pw_hash))
        self.assertFalse(verify_password("", pw_hash))
        verify_dummy_password("anything")
        with self.assertRaises(ValueError):
            hash_password("")

    def test_jwt_secret_validation_rejects_missing_or_weak_secret(self):
        with patch.dict(os.environ, {"JWT_SECRET_KEY": ""}, clear=False):
            with self.assertRaises(RuntimeError):
                get_jwt_secret_key()
        with patch.dict(os.environ, {"JWT_SECRET_KEY": "REPLACE_WITH_STRONG_JWT_SECRET_AT_LEAST_32_CHARS"}, clear=False):
            with self.assertRaises(RuntimeError):
                get_jwt_secret_key()
        with patch.dict(os.environ, {"JWT_SECRET_KEY": "too-short"}, clear=False):
            with self.assertRaises(RuntimeError):
                get_jwt_secret_key()

    def test_jwt_lifecycle_and_tamper_rejection(self):
        uid = uuid.uuid4()
        sid = uuid.uuid4()
        token, expires_in = create_access_token(uid, sid)
        self.assertEqual(expires_in, 900)

        claims = decode_access_token(token)
        self.assertEqual(claims.user_id, uid)
        self.assertEqual(claims.session_id, sid)

        # Expired token
        past = datetime.now(timezone.utc) - timedelta(hours=2)
        expired_tok, _ = create_access_token(uid, sid, now=past)
        with self.assertRaises(TokenValidationError):
            decode_access_token(expired_tok)

        # Wrong signature
        bad_sig = jwt.encode(
            {
                "sub": str(uid),
                "sid": str(sid),
                "jti": str(uuid.uuid4()),
                "iss": JWT_ISSUER,
                "type": "access",
                "iat": int(datetime.now(timezone.utc).timestamp()),
                "exp": int((datetime.now(timezone.utc) + timedelta(minutes=10)).timestamp()),
            },
            "DifferentSecretKey-At-Least-32-Chars-Long-99999",
            algorithm="HS256",
        )
        with self.assertRaises(TokenValidationError):
            decode_access_token(bad_sig)

        # Wrong token type
        wrong_type = jwt.encode(
            {
                "sub": str(uid),
                "sid": str(sid),
                "jti": str(uuid.uuid4()),
                "iss": JWT_ISSUER,
                "type": "refresh",
                "iat": int(datetime.now(timezone.utc).timestamp()),
                "exp": int((datetime.now(timezone.utc) + timedelta(minutes=10)).timestamp()),
            },
            TEST_JWT_SECRET,
            algorithm="HS256",
        )
        with self.assertRaises(TokenValidationError):
            decode_access_token(wrong_type)

    def test_refresh_token_hmac_hash_format(self):
        raw = generate_refresh_token()
        digest = hash_refresh_token(raw)
        self.assertNotEqual(raw, digest)
        self.assertEqual(len(digest), 64)
        self.assertEqual(digest, hash_refresh_token(raw))

    def test_select_for_update_clause_compiled_for_postgres(self):
        stmt = (
            select(UserSession)
            .where(UserSession.refresh_token_hash == "abc")
            .with_for_update()
        )
        compiled = str(stmt.compile(dialect=postgresql.dialect()))
        self.assertIn("FOR UPDATE", compiled)


class AuthAndRbacEndpointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Register a test-only RBAC-protected route on a clean test dependency verification
        @app.get("/api/v1/_test/rbac-protected")
        def _rbac_probe(
            ctx: AuthContext = Depends(require_permissions("cases:write", "evidence:upload")),
        ):
            return {"ok": True, "user_id": str(ctx.user.id)}

    def setUp(self):
        self._env_patch = patch.dict(
            os.environ,
            {
                "JWT_SECRET_KEY": TEST_JWT_SECRET,
                "JWT_ALGORITHM": "HS256",
                "ACCESS_TOKEN_EXPIRE_MINUTES": "15",
                "REFRESH_TOKEN_EXPIRE_HOURS": "12",
                "REFRESH_TOKEN_REMEMBER_ME_DAYS": "14",
            },
            clear=False,
        )
        self._env_patch.start()
        self.fake_db = FakeAuthDB()

        def _override_get_db():
            yield self.fake_db

        app.dependency_overrides[get_db] = _override_get_db
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()
        self._env_patch.stop()

    def test_route_registration_and_no_public_signup(self):
        spec = self.client.get("/openapi.json").json()
        paths = set(spec["paths"].keys())
        for expected in (
            "/",
            "/api/v1/health",
            "/api/v1/health/database",
            "/api/v1/auth/login",
            "/api/v1/auth/refresh",
            "/api/v1/auth/logout",
            "/api/v1/auth/me",
        ):
            self.assertIn(expected, paths)
        for forbidden in ("/api/v1/auth/register", "/api/v1/auth/signup"):
            self.assertNotIn(forbidden, paths)

    def test_login_success_me_rbac_and_audit_log(self):
        user = _make_user()
        self.fake_db.users.append(user)

        resp = self.client.post(
            "/api/v1/auth/login",
            json={"email": "Investigator@ThirdEye.gov.in", "password": "StrongForensicPass!2026"},
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["token_type"], "bearer")
        self.assertIn("access_token", body)
        self.assertIn("refresh_token", body)
        self.assertNotIn("password_hash", body["user"])
        self.assertNotIn("refresh_token_hash", body)

        # Stored session contains only hashed refresh token
        self.assertEqual(len(self.fake_db.sessions), 1)
        stored_sess = self.fake_db.sessions[0]
        self.assertNotEqual(stored_sess.refresh_token_hash, body["refresh_token"])
        self.assertEqual(stored_sess.refresh_token_hash, hash_refresh_token(body["refresh_token"]))
        self.assertGreater(stored_sess.expires_at, stored_sess.created_at)

        # Audit log recorded AUTH_LOGIN_SUCCESS
        self.assertEqual(self.fake_db.audit_logs[-1].action, "AUTH_LOGIN_SUCCESS")
        self.assertFalse(self.fake_db.mutated_audit_logs)

        # /auth/me succeeds and returns roles/permissions without hashes
        me_resp = self.client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {body['access_token']}"},
        )
        self.assertEqual(me_resp.status_code, 200)
        me_json = me_resp.json()
        self.assertEqual(me_json["roles"], ["investigator"])
        self.assertEqual(me_json["permissions"], ["cases:read", "cases:write", "evidence:upload"])

        # Permission guard allows access
        perm_ok = self.client.get(
            "/api/v1/_test/rbac-protected",
            headers={"Authorization": f"Bearer {body['access_token']}"},
        )
        self.assertEqual(perm_ok.status_code, 200)

    def test_failed_login_does_not_leak_email_existence(self):
        user = _make_user()
        self.fake_db.users.append(user)

        r_unknown = self.client.post(
            "/api/v1/auth/login",
            json={"email": "nobody@thirdeye.gov.in", "password": "SomePassword!123"},
        )
        r_wrong_pw = self.client.post(
            "/api/v1/auth/login",
            json={"email": user.official_email, "password": "WrongPassword!123"},
        )
        self.assertEqual(r_unknown.status_code, 401)
        self.assertEqual(r_wrong_pw.status_code, 401)
        self.assertEqual(r_unknown.json(), r_wrong_pw.json())
        self.assertEqual([a.action for a in self.fake_db.audit_logs], ["AUTH_LOGIN_FAILED", "AUTH_LOGIN_FAILED"])

    def test_account_status_restrictions_and_permission_denial(self):
        suspended = _make_user(email="suspended@thirdeye.gov.in", account_status="Suspended")
        deactivated = _make_user(email="deactivated@thirdeye.gov.in", account_status="Deactivated")
        limited = _make_user(
            email="reviewer@thirdeye.gov.in",
            account_status="Restricted Reviewer",
            permission_codes=("cases:read",),
            role_name="auditor",
        )
        self.fake_db.users.extend([suspended, deactivated, limited])

        # Suspended wrong password -> still 401 (no email/status enumeration)
        r_susp_bad = self.client.post(
            "/api/v1/auth/login",
            json={"email": suspended.official_email, "password": "WrongPassword"},
        )
        self.assertEqual(r_susp_bad.status_code, 401)

        # Suspended/Deactivated valid password -> 403 + audit event
        for blocked in (suspended, deactivated):
            r_blk = self.client.post(
                "/api/v1/auth/login",
                json={"email": blocked.official_email, "password": "StrongForensicPass!2026"},
            )
            self.assertEqual(r_blk.status_code, 403)
        self.assertEqual(self.fake_db.audit_logs[-1].action, "AUTH_LOGIN_BLOCKED")

        # Restricted Reviewer can sign in & access /me, but fails RBAC guard missing cases:write & evidence:upload
        r_lim = self.client.post(
            "/api/v1/auth/login",
            json={"email": limited.official_email, "password": "StrongForensicPass!2026"},
        )
        self.assertEqual(r_lim.status_code, 200)
        tok = r_lim.json()["access_token"]

        r_denied = self.client.get(
            "/api/v1/_test/rbac-protected",
            headers={"Authorization": f"Bearer {tok}"},
        )
        self.assertEqual(r_denied.status_code, 403)
        self.assertEqual(self.fake_db.audit_logs[-1].action, "AUTHZ_PERMISSION_DENIED")

    def test_refresh_rotation_reuse_detection_and_logout(self):
        user = _make_user()
        self.fake_db.users.append(user)

        login_res = self.client.post(
            "/api/v1/auth/login",
            json={"email": user.official_email, "password": "StrongForensicPass!2026", "remember_me": True},
        ).json()
        refresh_1 = login_res["refresh_token"]

        # Valid rotation using SELECT FOR UPDATE
        ref_res = self.client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_1})
        self.assertEqual(ref_res.status_code, 200)
        self.assertTrue(self.fake_db.used_for_update)
        rotated = ref_res.json()
        refresh_2 = rotated["refresh_token"]
        access_2 = rotated["access_token"]
        self.assertNotEqual(refresh_1, refresh_2)
        self.assertIsNotNone(self.fake_db.sessions[0].revoked_at)
        self.assertIsNone(self.fake_db.sessions[1].revoked_at)
        self.assertEqual(self.fake_db.audit_logs[-1].action, "AUTH_TOKEN_REFRESHED")

        # Reuse of consumed refresh_1 -> revokes active session 2 + logs AUTH_REFRESH_REUSE_DETECTED
        reuse_res = self.client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_1})
        self.assertEqual(reuse_res.status_code, 401)
        self.assertIsNotNone(self.fake_db.sessions[1].revoked_at)
        self.assertEqual(self.fake_db.audit_logs[-1].action, "AUTH_REFRESH_REUSE_DETECTED")

        # Access token bound to revoked session 2 is now immediately rejected
        me_after_reuse = self.client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {access_2}"},
        )
        self.assertEqual(me_after_reuse.status_code, 401)

        # Fresh login + logout invalidates access token immediately
        login_2 = self.client.post(
            "/api/v1/auth/login",
            json={"email": user.official_email, "password": "StrongForensicPass!2026"},
        ).json()
        logout_res = self.client.post(
            "/api/v1/auth/logout",
            headers={"Authorization": f"Bearer {login_2['access_token']}"},
        )
        self.assertEqual(logout_res.status_code, 200)
        self.assertEqual(logout_res.json()["revoked_sessions"], 1)
        self.assertEqual(self.fake_db.audit_logs[-1].action, "AUTH_LOGOUT")

        me_after_logout = self.client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {login_2['access_token']}"},
        )
        self.assertEqual(me_after_logout.status_code, 401)

    def test_expired_refresh_token_rejected(self):
        user = _make_user()
        self.fake_db.users.append(user)
        raw_expired = generate_refresh_token()
        now = datetime.now(timezone.utc)
        expired_session = UserSession(
            id=uuid.uuid4(),
            user_id=user.id,
            refresh_token_hash=hash_refresh_token(raw_expired),
            remember_me=False,
            expires_at=now - timedelta(minutes=5),
            created_at=now - timedelta(hours=12),
        )
        self.fake_db.sessions.append(expired_session)

        resp = self.client.post("/api/v1/auth/refresh", json={"refresh_token": raw_expired})
        self.assertEqual(resp.status_code, 401)
        self.assertIsNotNone(expired_session.revoked_at)
        self.assertEqual(self.fake_db.audit_logs[-1].action, "AUTH_REFRESH_EXPIRED")


if __name__ == "__main__":
    unittest.main()
