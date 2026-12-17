"""Unit and endpoint tests for ThirdEye Backend Storage & Evidence APIs."""

import hashlib
import io
import os
import tempfile
import unittest
import uuid
import zipfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import SQLAlchemyError

from app.api.routes.evidence import get_storage_backend
from app.core.database import get_db
from app.core.rbac_catalog import INITIAL_ADMIN_PERMISSION_CODES, INITIAL_ADMIN_ROLE_NAME
from app.core.security import create_access_token
from app.core.storage import (
    LocalVaultStorageBackend,
    StorageEmptyFileError,
    StorageObjectExistsError,
    StoragePathError,
    StoragePayloadTooLargeError,
)
from app.main import app
from app.models.audit import AuditLog
from app.models.case import Case, CaseAssignment
from app.models.evidence import EvidenceCustodyEvent, EvidenceItem
from app.models.rbac import Permission, Role
from app.models.user import User, UserSession
from app.services.evidence_service import (
    build_content_disposition,
    sanitize_original_filename,
)

TEST_JWT_SECRET = "TestOnly-ThirdEye-JWT-Secret-Key-At-Least-32-Chars-Long-2026"

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + b"\x00" * 32
JPEG_BYTES = b"\xff\xd8\xff\xe0\x00\x10JFIF" + b"\x00" * 32
PDF_BYTES = b"%PDF-1.7\n1 0 obj\n<<>>\nendobj\n%%EOF"
MP4_BYTES = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 32


def _make_docx_bytes() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types></Types>")
        zf.writestr("word/document.xml", "<document></document>")
    return buf.getvalue()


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


class FakeEvidenceDB:
    """In-memory fake SQLAlchemy Session for Evidence unit/endpoint tests."""

    def __init__(
        self,
        *,
        users: list[User],
        sessions: list[UserSession],
        cases: list[Case],
        assignments: list[CaseAssignment] | None = None,
    ):
        self.users = list(users)
        self.sessions = list(sessions)
        self.cases = list(cases)
        self.assignments = list(assignments or [])
        self.evidence_items: list[EvidenceItem] = []
        self.custody_events: list[EvidenceCustodyEvent] = []
        self.audit_logs: list[AuditLog] = []
        self.seq_counter = 0
        self.raise_on_commit = False
        self.rollback_count = 0

    def add(self, obj) -> None:
        if isinstance(obj, EvidenceItem):
            if obj.id is None:
                obj.id = uuid.uuid4()
            self.evidence_items.append(obj)
        elif isinstance(obj, EvidenceCustodyEvent):
            if obj.id is None:
                obj.id = uuid.uuid4()
            self.custody_events.append(obj)
        elif isinstance(obj, AuditLog):
            if obj.occurred_at is None:
                obj.occurred_at = datetime.now(timezone.utc)
            self.audit_logs.append(obj)

    def flush(self) -> None:
        return None

    def commit(self) -> None:
        if self.raise_on_commit:
            raise SQLAlchemyError("simulated commit failure")

    def rollback(self) -> None:
        self.rollback_count += 1

    def close(self) -> None:
        return None

    def execute(self, stmt):
        compiled = stmt.compile(dialect=postgresql.dialect())
        sql = str(compiled)
        params = compiled.params

        if "nextval('public.seq_evidence_code')" in sql:
            self.seq_counter += 1
            return _ScalarResult(self.seq_counter)

        if getattr(stmt, "is_delete", False):
            raise AssertionError(f"Hard DELETE forbidden: {sql}")

        if "FROM user_sessions" in sql:
            sid, uid = params.get("id_1"), params.get("user_id_1")
            return _ScalarResult(
                next((s for s in self.sessions if s.id == sid and s.user_id == uid), None)
            )

        if "FROM users" in sql and "FROM evidence_items" not in sql:
            uid = params.get("id_1")
            return _ScalarResult(next((u for u in self.users if u.id == uid), None))

        if "SELECT count(evidence_items.id)" in sql:
            if "evidence_items.sha256_hash =" in sql:
                sha = params.get("sha256_hash_1")
                rows = [
                    e
                    for e in self.evidence_items
                    if e.deleted_at is None and e.sha256_hash == sha
                ]
                if "evidence_items.case_id IN" in sql:
                    uid = params.get("lead_investigator_id_1")
                    allowed = self._accessible_case_ids(uid)
                    rows = [e for e in rows if e.case_id in allowed]
                return _ScalarResult(len(rows))
            return _ScalarResult(len(self._filter_evidence(sql, params)))

        if "FROM case_assignments" in sql and "FROM evidence_items" not in sql:
            cid, uid = params.get("case_id_1"), params.get("user_id_1")
            found = next(
                (
                    a.id
                    for a in self.assignments
                    if a.case_id == cid and a.user_id == uid and a.revoked_at is None
                ),
                None,
            )
            return _ScalarResult(found)

        if "FROM cases" in sql and "FROM evidence_items" not in sql:
            cid = params.get("id_1")
            return _ScalarResult(
                next((c for c in self.cases if c.id == cid and c.deleted_at is None), None)
            )

        if "FROM evidence_items" in sql and "WHERE evidence_items.id =" in sql:
            eid = params.get("id_1")
            found = next(
                (e for e in self.evidence_items if e.id == eid and e.deleted_at is None),
                None,
            )
            if found is not None:
                found.case = next((c for c in self.cases if c.id == found.case_id), None)
            return _ScalarResult(found)

        if "FROM evidence_items" in sql:
            rows = self._filter_evidence(sql, params)
            rows.sort(key=lambda e: e.uploaded_at, reverse=True)
            limit = stmt._limit if stmt._limit is not None else 20
            offset = stmt._offset if stmt._offset is not None else 0
            return _ListResult(rows[offset : offset + limit])

        if "SELECT count(evidence_custody_events.id)" in sql:
            eid = params.get("evidence_id_1")
            return _ScalarResult(
                sum(1 for ev in self.custody_events if ev.evidence_id == eid)
            )

        if "FROM evidence_custody_events" in sql:
            eid = params.get("evidence_id_1")
            rows = [ev for ev in self.custody_events if ev.evidence_id == eid]
            for ev in rows:
                ev.actor = next((u for u in self.users if u.id == ev.actor_id), None)
            rows.sort(
                key=lambda ev: ev.occurred_at,
                reverse="DESC" in sql,
            )
            return _ListResult(rows)

        raise NotImplementedError(f"Unhandled SQL in FakeEvidenceDB: {sql}")

    def _accessible_case_ids(self, uid: uuid.UUID) -> set[uuid.UUID]:
        assigned = {
            a.case_id
            for a in self.assignments
            if a.user_id == uid and a.revoked_at is None
        }
        return {
            c.id
            for c in self.cases
            if c.deleted_at is None
            and (c.lead_investigator_id == uid or c.id in assigned)
        }

    def _filter_evidence(self, sql: str, params: dict) -> list[EvidenceItem]:
        active_cases = {c.id for c in self.cases if c.deleted_at is None}
        rows = [
            e
            for e in self.evidence_items
            if e.deleted_at is None and e.case_id in active_cases
        ]
        if "evidence_items.case_id IN" in sql:
            uid = params.get("lead_investigator_id_1")
            allowed = self._accessible_case_ids(uid)
            rows = [e for e in rows if e.case_id in allowed]
        if "evidence_items.case_id =" in sql:
            cid = params.get("case_id_1")
            rows = [e for e in rows if e.case_id == cid]
        if "evidence_items.evidence_type =" in sql:
            et = params.get("evidence_type_1")
            rows = [e for e in rows if e.evidence_type == et]
        if "evidence_items.status =" in sql:
            st = params.get("status_1")
            rows = [e for e in rows if e.status == st]
        return rows


def _make_user(code: str, name: str, role_name: str, perms: tuple[str, ...]) -> User:
    perm_objs = [Permission(id=uuid.uuid4(), code=p, description=p) for p in perms]
    role = Role(id=uuid.uuid4(), name=role_name, description=role_name, permissions=perm_objs)
    user = User(
        id=uuid.uuid4(),
        investigator_code=code,
        full_name=name,
        official_email=f"{code.lower()}@thirdeye.local",
        password_hash="hashed",
        department="Forensics",
        account_status="Active",
    )
    user.roles = [role]
    return user


class StorageBackendUnitTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.storage = LocalVaultStorageBackend(Path(self.temp_dir.name))

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_stage_finalize_stream_and_verify(self):
        staged = self.storage.stage_upload(io.BytesIO(PNG_BYTES), max_bytes=1024)
        self.assertEqual(staged.file_size_bytes, len(PNG_BYTES))
        self.assertEqual(staged.sha256_hash, hashlib.sha256(PNG_BYTES).hexdigest())

        key = "cases/c1/e1.png"
        self.storage.finalize_staged(staged, key)
        self.assertTrue(self.storage.exists(key))
        self.assertFalse(staged.temp_path.exists())

        streamed = b"".join(self.storage.open_stream(key, chunk_size=8))
        self.assertEqual(streamed, PNG_BYTES)

        sha, size = self.storage.compute_sha256_and_size(key)
        self.assertEqual(sha, staged.sha256_hash)
        self.assertEqual(size, len(PNG_BYTES))

    def test_rejects_empty_oversized_collision_and_path_traversal(self):
        with self.assertRaises(StorageEmptyFileError):
            self.storage.stage_upload(io.BytesIO(b""), max_bytes=1024)

        with self.assertRaises(StoragePayloadTooLargeError):
            self.storage.stage_upload(io.BytesIO(b"x" * 200), max_bytes=100)

        for bad_key in ("../escape.png", "/abs/path.png", "a\\b.png", "C:/x.png", ".staging/x"):
            with self.assertRaises(StoragePathError):
                self.storage.resolve_safe_path(bad_key)

        s1 = self.storage.stage_upload(io.BytesIO(PNG_BYTES), max_bytes=1024)
        self.storage.finalize_staged(s1, "cases/c1/dup.png")
        s2 = self.storage.stage_upload(io.BytesIO(PNG_BYTES), max_bytes=1024)
        with self.assertRaises(StorageObjectExistsError):
            self.storage.finalize_staged(s2, "cases/c1/dup.png")
        self.storage.cleanup_staged(s2)

    def test_filename_sanitization_and_content_disposition(self):
        self.assertEqual(sanitize_original_filename("../../evil\r\n.png"), "evil.png")
        cd = build_content_disposition('photo "test";.png')
        self.assertTrue(cd.startswith("attachment; filename="))
        self.assertNotIn("\r", cd)
        self.assertNotIn("\n", cd)


class EvidenceRepositoryAPITests(unittest.TestCase):
    def setUp(self):
        self.env_patch = patch.dict(os.environ, {"THIRDEYE_JWT_SECRET_KEY": TEST_JWT_SECRET})
        self.env_patch.start()
        self.temp_dir = tempfile.TemporaryDirectory()
        self.storage = LocalVaultStorageBackend(Path(self.temp_dir.name))

        self.admin = _make_user(
            "TE-ADM-001", "Admin", INITIAL_ADMIN_ROLE_NAME, INITIAL_ADMIN_PERMISSION_CODES
        )
        self.lead = _make_user(
            "TE-INV-001",
            "Lead",
            "Investigator",
            ("evidence:view", "evidence:upload", "evidence:update"),
        )
        self.outsider = _make_user(
            "TE-INV-002",
            "Outsider",
            "Investigator",
            ("evidence:view", "evidence:upload", "evidence:update"),
        )
        now = datetime.now(timezone.utc)
        self.sessions = [
            UserSession(
                id=uuid.uuid4(),
                user_id=u.id,
                refresh_token_hash=f"r-{u.id}",
                remember_me=False,
                expires_at=now + timedelta(hours=8),
                created_at=now,
            )
            for u in (self.admin, self.lead, self.outsider)
        ]
        self.case = Case(
            id=uuid.uuid4(),
            case_code="TE-2026-0001",
            title="Test Case",
            category="Cybercrime",
            incident_date=date(2026, 12, 10),
            incident_location="Bengaluru",
            district="Bengaluru Urban",
            state="Karnataka",
            description="Test case description.",
            lead_investigator_id=self.lead.id,
            priority="High",
            status="Open",
            created_at=now,
            updated_at=now,
        )
        self.db = FakeEvidenceDB(
            users=[self.admin, self.lead, self.outsider],
            sessions=self.sessions,
            cases=[self.case],
        )
        app.dependency_overrides[get_db] = lambda: self.db
        app.dependency_overrides[get_storage_backend] = lambda: self.storage
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()
        self.temp_dir.cleanup()
        self.env_patch.stop()

    def _auth(self, user: User) -> dict[str, str]:
        sess = next(s for s in self.sessions if s.user_id == user.id)
        token, _ = create_access_token(user_id=user.id, session_id=sess.id)
        return {"Authorization": f"Bearer {token}"}

    def _upload(self, user: User, filename: str, content: bytes, content_type="application/octet-stream"):
        return self.client.post(
            "/api/v1/evidence",
            files={"file": (filename, content, content_type)},
            data={
                "case_id": str(self.case.id),
                "evidence_name": "Crime Scene Capture",
                "description": "Original forensic evidence item.",
                "collection_location": "ATM Kiosk",
            },
            headers=self._auth(user),
        )

    def test_upload_signatures_duplicate_warning_and_size_limit(self):
        for fname, data in (
            ("a.png", PNG_BYTES),
            ("b.jpg", JPEG_BYTES),
            ("c.pdf", PDF_BYTES),
            ("d.mp4", MP4_BYTES),
            ("e.docx", _make_docx_bytes()),
            ("f.txt", b"Forensic log line\n"),
        ):
            r = self._upload(self.lead, fname, data)
            self.assertEqual(r.status_code, 201, r.text)
            self.assertNotIn("storage_object_key", r.json())

        # Duplicate SHA-256 allowed with non-blocking warning
        dup = self._upload(self.lead, "copy.png", PNG_BYTES)
        self.assertEqual(dup.status_code, 201)
        self.assertIn("Identical SHA-256", dup.json()["duplicate_warning"])

        # Mismatched signature & unsupported extension rejected
        self.assertEqual(self._upload(self.lead, "fake.png", b"MZ\x90\x00" * 5).status_code, 400)
        self.assertEqual(self._upload(self.lead, "script.exe", b"MZ\x90\x00").status_code, 400)

        # Oversized upload rejected with 413
        with patch("app.services.evidence_service.get_max_evidence_upload_bytes", return_value=32):
            self.assertEqual(self._upload(self.lead, "big.png", PNG_BYTES).status_code, 413)

    def test_download_update_verify_archive_and_scoping(self):
        up = self._upload(self.lead, "scene.png", PNG_BYTES)
        eid = up.json()["id"]

        # Outsider denied
        self.assertEqual(
            self.client.get(f"/api/v1/evidence/{eid}", headers=self._auth(self.outsider)).status_code,
            403,
        )

        # Download streams original bytes
        dl = self.client.get(f"/api/v1/evidence/{eid}/download", headers=self._auth(self.lead))
        self.assertEqual(dl.status_code, 200)
        self.assertEqual(dl.content, PNG_BYTES)
        self.assertEqual(dl.headers.get("x-content-type-options"), "nosniff")

        # Immutable field update rejected (422)
        bad_patch = self.client.patch(
            f"/api/v1/evidence/{eid}",
            json={"sha256_hash": "0" * 64},
            headers=self._auth(self.lead),
        )
        self.assertEqual(bad_patch.status_code, 422)

        # Allowed metadata update
        ok_patch = self.client.patch(
            f"/api/v1/evidence/{eid}",
            json={"status": "Verified", "evidence_name": "Verified Scene"},
            headers=self._auth(self.lead),
        )
        self.assertEqual(ok_patch.status_code, 200)
        self.assertEqual(ok_patch.json()["status"], "Verified")

        # Verify integrity: VERIFIED -> MISMATCH -> MISSING
        v1 = self.client.post(f"/api/v1/evidence/{eid}/verify", headers=self._auth(self.lead))
        self.assertEqual(v1.status_code, 200)
        self.assertEqual(v1.json()["integrity_status"], "VERIFIED")

        stored_key = self.db.evidence_items[0].storage_object_key
        stored_path = self.storage.resolve_safe_path(stored_key)
        stored_path.write_bytes(b"tampered")
        v2 = self.client.post(f"/api/v1/evidence/{eid}/verify", headers=self._auth(self.lead))
        self.assertEqual(v2.json()["integrity_status"], "MISMATCH")

        stored_path.unlink()
        v3 = self.client.post(f"/api/v1/evidence/{eid}/verify", headers=self._auth(self.lead))
        self.assertEqual(v3.json()["integrity_status"], "MISSING")

        # Soft-delete archives and preserves DB row; repeated delete returns 404
        d1 = self.client.delete(f"/api/v1/evidence/{eid}", headers=self._auth(self.lead))
        self.assertEqual(d1.status_code, 200)
        self.assertEqual(d1.json()["status"], "Archived")
        self.assertEqual(
            self.client.delete(f"/api/v1/evidence/{eid}", headers=self._auth(self.lead)).status_code,
            404,
        )

    def test_db_failure_cleans_up_newly_finalized_object(self):
        self.db.raise_on_commit = True
        r = self._upload(self.lead, "rollback.png", PNG_BYTES)
        self.assertEqual(r.status_code, 500)
        self.assertGreaterEqual(self.db.rollback_count, 1)
        vault_files = [
            p for p in Path(self.temp_dir.name).rglob("*") if p.is_file()
        ]
        self.assertEqual(vault_files, [])


if __name__ == "__main__":
    unittest.main()
