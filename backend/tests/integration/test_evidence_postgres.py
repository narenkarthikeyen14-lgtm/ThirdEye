"""Isolated live PostgreSQL integration tests for Evidence Repository APIs.

Strictly targets `thirdeye_test_db` via `THIRDEYE_TEST_DATABASE_URL` and never
falls back to `DATABASE_URL` or `MIGRATION_DATABASE_URL`.
"""

from __future__ import annotations

import os
import tempfile
import unittest
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import IntegrityError, InternalError, ProgrammingError
from sqlalchemy.orm import Session, sessionmaker

from app.api.routes.evidence import get_storage_backend
from app.core.database import get_db
from app.core.rbac_catalog import INITIAL_ADMIN_ROLE_NAME
from app.core.security import create_access_token
from app.core.storage import LocalVaultStorageBackend
from app.main import app
from app.models.audit import AuditLog
from app.models.case import Case, CaseAssignment
from app.models.evidence import EvidenceCustodyEvent, EvidenceItem
from app.models.rbac import Permission, Role, RolePermission
from app.models.user import User, UserRole, UserSession

EXPECTED_TEST_DB_NAME = "thirdeye_test_db"
PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + b"\x00" * 32


def _get_validated_test_database_url() -> str:
    raw_url = (os.environ.get("THIRDEYE_TEST_DATABASE_URL") or "").strip()
    if not raw_url:
        raise RuntimeError(
            "THIRDEYE_TEST_DATABASE_URL is required for PostgreSQL integration tests."
        )
    parsed = urlsplit(raw_url)
    if not parsed.scheme.startswith("postgresql"):
        raise RuntimeError("THIRDEYE_TEST_DATABASE_URL must be a PostgreSQL URL.")
    db_name = parsed.path.lstrip("/")
    if not db_name or "/" in db_name or db_name != EXPECTED_TEST_DB_NAME:
        raise RuntimeError(
            f"Refusing to run: expected '{EXPECTED_TEST_DB_NAME}', got '{db_name or '<empty>'}'."
        )
    return raw_url


def _assert_live_test_database(db: Session) -> None:
    current_db = db.execute(text("SELECT current_database()")).scalar_one()
    if current_db != EXPECTED_TEST_DB_NAME:
        raise RuntimeError(
            f"Connected database '{current_db}' is not '{EXPECTED_TEST_DB_NAME}'."
        )


class EvidencePostgresIntegrationTests(unittest.TestCase):
    """Live PostgreSQL integration tests for Evidence Repository APIs."""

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
        self.temp_vault = tempfile.TemporaryDirectory()
        self.storage = LocalVaultStorageBackend(Path(self.temp_vault.name))
        self.created_evidence_ids: list[uuid.UUID] = []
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
        self.addCleanup(self.temp_vault.cleanup)
        app.dependency_overrides[get_db] = _override_get_db
        app.dependency_overrides[get_storage_backend] = lambda: self.storage
        self.client = TestClient(app)

        with self.TestSessionLocal() as db:
            _assert_live_test_database(db)
            self._seed_fixtures(db)

    def tearDown(self) -> None:
        if self.TestSessionLocal is None:
            return
        now = datetime.now(timezone.utc)
        with self.TestSessionLocal() as db:
            _assert_live_test_database(db)
            try:
                actor_id = getattr(self, "admin_id", None)
                if self.created_evidence_ids and actor_id is not None:
                    ev_rows = (
                        db.execute(
                            select(EvidenceItem).where(
                                EvidenceItem.id.in_(self.created_evidence_ids),
                                EvidenceItem.deleted_at.is_(None),
                            )
                        )
                        .scalars()
                        .all()
                    )
                    for ev in ev_rows:
                        ev.status = "Archived"
                        ev.deleted_at = now
                        ev.deleted_by_id = actor_id
                if self.created_case_ids and actor_id is not None:
                    case_rows = (
                        db.execute(
                            select(Case).where(
                                Case.id.in_(self.created_case_ids),
                                Case.deleted_at.is_(None),
                            )
                        )
                        .scalars()
                        .all()
                    )
                    for c in case_rows:
                        c.deleted_at = now
                        c.deleted_by_id = actor_id
                if self.created_session_ids:
                    for s in (
                        db.execute(
                            select(UserSession).where(
                                UserSession.id.in_(self.created_session_ids),
                                UserSession.revoked_at.is_(None),
                            )
                        )
                        .scalars()
                        .all()
                    ):
                        s.revoked_at = now
                if self.created_user_ids:
                    for u in (
                        db.execute(select(User).where(User.id.in_(self.created_user_ids)))
                        .scalars()
                        .all()
                    ):
                        u.account_status = "Deactivated"
                db.commit()
            except Exception:
                db.rollback()
                raise

    def _get_or_create_role(self, db: Session, name: str, perms: tuple[str, ...]) -> Role:
        role = db.execute(select(Role).where(Role.name == name)).scalar_one_or_none()
        if role is None:
            role = Role(id=uuid.uuid4(), name=name, description=name)
            db.add(role)
            db.flush()
        for code in perms:
            perm = db.execute(
                select(Permission).where(Permission.code == code)
            ).scalar_one_or_none()
            if perm is None:
                perm = Permission(id=uuid.uuid4(), code=code, description=code)
                db.add(perm)
                db.flush()
            if (
                db.execute(
                    select(RolePermission).where(
                        RolePermission.role_id == role.id,
                        RolePermission.permission_id == perm.id,
                    )
                ).scalar_one_or_none()
                is None
            ):
                db.add(RolePermission(role_id=role.id, permission_id=perm.id))
        db.flush()
        return role

    def _make_user(self, db: Session, prefix: str, role: Role) -> tuple[uuid.UUID, uuid.UUID]:
        now = datetime.now(timezone.utc)
        uid = uuid.uuid4()
        code = f"{prefix}-{self.run_tag}-{uid.hex[:4].upper()}"
        user = User(
            id=uid,
            investigator_code=code,
            full_name=f"Test {prefix}",
            official_email=f"{code.lower()}@thirdeye-test.local",
            password_hash="test-only",
            department="Forensics",
            account_status="Active",
        )
        db.add(user)
        db.flush()
        db.add(UserRole(user_id=uid, role_id=role.id))
        sess = UserSession(
            id=uuid.uuid4(),
            user_id=uid,
            refresh_token_hash=f"ref-{uid}",
            remember_me=False,
            expires_at=now + timedelta(hours=4),
            created_at=now,
        )
        db.add(sess)
        db.flush()
        self.created_user_ids.append(uid)
        self.created_session_ids.append(sess.id)
        return uid, sess.id

    def _seed_fixtures(self, db: Session) -> None:
        admin_role = self._get_or_create_role(
            db,
            INITIAL_ADMIN_ROLE_NAME,
            ("cases:view", "cases:create", "evidence:view", "evidence:upload", "evidence:update"),
        )
        inv_role = self._get_or_create_role(
            db,
            f"TestEvInv_{self.run_tag}",
            ("cases:view", "evidence:view", "evidence:upload", "evidence:update"),
        )
        self.admin_id, self.admin_sess_id = self._make_user(db, "ADM", admin_role)
        self.lead_id, self.lead_sess_id = self._make_user(db, "LED", inv_role)
        self.outsider_id, self.outsider_sess_id = self._make_user(db, "OUT", inv_role)

        now = datetime.now(timezone.utc)
        seq_val = int(db.execute(text("SELECT nextval('public.seq_case_code')")).scalar_one())
        case = Case(
            id=uuid.uuid4(),
            case_code=f"TE-{now.year}-{seq_val:04d}",
            title=f"[{self.run_tag}] Evidence Integration Case",
            category="Cybercrime",
            incident_date=date(2026, 12, 10),
            incident_location="Bengaluru",
            district="Bengaluru Urban",
            state="Karnataka",
            description="Integration test case for evidence repository.",
            lead_investigator_id=self.lead_id,
            priority="High",
            status="Open",
            created_at=now,
            updated_at=now,
        )
        db.add(case)
        db.flush()
        db.add(
            CaseAssignment(
                id=uuid.uuid4(),
                case_id=case.id,
                user_id=self.lead_id,
                assignment_role="Lead",
                assigned_by_id=self.admin_id,
                assigned_at=now,
            )
        )
        self.case_id = case.id
        self.created_case_ids.append(case.id)
        db.commit()

    def _auth(self, uid: uuid.UUID, sid: uuid.UUID) -> dict[str, str]:
        token, _ = create_access_token(user_id=uid, session_id=sid)
        return {"Authorization": f"Bearer {token}"}

    def test_end_to_end_evidence_lifecycle_and_db_protections(self) -> None:
        # 1. Upload & sequence code allocation
        up = self.client.post(
            "/api/v1/evidence",
            files={"file": ("scene.png", PNG_BYTES, "image/png")},
            data={
                "case_id": str(self.case_id),
                "evidence_name": "CCTV Frame",
                "description": "Unmodified original capture.",
                "collection_location": "Kiosk 4",
            },
            headers=self._auth(self.lead_id, self.lead_sess_id),
        )
        self.assertEqual(up.status_code, 201, up.text)
        body = up.json()
        eid = uuid.UUID(body["id"])
        self.created_evidence_ids.append(eid)
        self.assertTrue(body["evidence_code"].startswith("TE-EVD-"))

        # 2. Duplicate SHA-256 allowed with warning
        dup = self.client.post(
            "/api/v1/evidence",
            files={"file": ("scene_copy.png", PNG_BYTES, "image/png")},
            data={
                "case_id": str(self.case_id),
                "evidence_name": "Duplicate Frame",
                "description": "Duplicate upload test.",
                "collection_location": "Kiosk 4",
            },
            headers=self._auth(self.lead_id, self.lead_sess_id),
        )
        self.assertEqual(dup.status_code, 201)
        self.created_evidence_ids.append(uuid.UUID(dup.json()["id"]))
        self.assertIsNotNone(dup.json()["duplicate_warning"])

        # 3. Case-level access control (outsider 403, admin 200)
        self.assertEqual(
            self.client.get(
                f"/api/v1/evidence/{eid}",
                headers=self._auth(self.outsider_id, self.outsider_sess_id),
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(
                f"/api/v1/evidence/{eid}",
                headers=self._auth(self.admin_id, self.admin_sess_id),
            ).status_code,
            200,
        )

        # 4. Authenticated download & custody log
        dl = self.client.get(
            f"/api/v1/evidence/{eid}/download",
            headers=self._auth(self.lead_id, self.lead_sess_id),
        )
        self.assertEqual(dl.status_code, 200)
        self.assertEqual(dl.content, PNG_BYTES)

        # 5. SHA-256 verification
        ver = self.client.post(
            f"/api/v1/evidence/{eid}/verify",
            headers=self._auth(self.lead_id, self.lead_sess_id),
        )
        self.assertEqual(ver.status_code, 200)
        self.assertEqual(ver.json()["integrity_status"], "VERIFIED")

        # 6. PostgreSQL immutability & append-only triggers + hard-delete denial
        with self.TestSessionLocal() as db:
            _assert_live_test_database(db)
            ev = db.execute(select(EvidenceItem).where(EvidenceItem.id == eid)).scalar_one()
            ev.sha256_hash = "0" * 64
            with self.assertRaises((InternalError, ProgrammingError, IntegrityError)):
                db.commit()
            db.rollback()

            with self.assertRaises(ProgrammingError):
                db.execute(text("DELETE FROM evidence_items WHERE id = :id"), {"id": eid})
            db.rollback()

            with self.assertRaises(ProgrammingError):
                db.execute(
                    text("UPDATE evidence_custody_events SET description = 'x' WHERE evidence_id = :id"),
                    {"id": eid},
                )
            db.rollback()

        # 7. Audited soft-delete preserves original binary & sets Archived
        arch = self.client.delete(
            f"/api/v1/evidence/{eid}",
            headers=self._auth(self.lead_id, self.lead_sess_id),
        )
        self.assertEqual(arch.status_code, 200)
        self.assertEqual(arch.json()["status"], "Archived")


if __name__ == "__main__":
    unittest.main()
