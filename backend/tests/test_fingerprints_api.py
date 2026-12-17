"""Unit and endpoint tests for Fingerprint Management APIs (Phase 4, Task 3.4)."""

from __future__ import annotations

import hashlib
import os
import tempfile
import unittest
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.api.routes.fingerprints import get_biometrics_storage_backend
from app.core.database import get_db
from app.core.rbac_catalog import INITIAL_ADMIN_ROLE_NAME
from app.core.security import create_access_token
from app.core.storage import LocalVaultStorageBackend
from app.main import app
from app.models.audit import AuditLog
from app.models.biometrics import FingerprintComparison, FingerprintRecord
from app.models.case import Case, CaseAssignment
from app.models.evidence import EvidenceItem
from app.models.rbac import Permission
from app.models.user import User, UserSession

TEST_JWT_SECRET = "TestOnly-ThirdEye-JWT-Secret-Key-At-Least-32-Chars-Long-2026"
VALID_PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
VALID_PNG_HASH = hashlib.sha256(VALID_PNG_BYTES).hexdigest()
VALID_PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF\n"
VALID_PDF_HASH = hashlib.sha256(VALID_PDF_BYTES).hexdigest()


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


class FakeFingerprintDB:
    """In-memory transactional fake Session for Fingerprint API tests."""

    def __init__(
        self,
        *,
        users: list[User],
        sessions: list[UserSession],
        cases: list[Case],
        assignments: list[CaseAssignment],
        evidence_items: list[EvidenceItem],
    ):
        self.users = list(users)
        self.sessions = list(sessions)
        self.cases = list(cases)
        self.assignments = list(assignments)
        self.evidence_items = list(evidence_items)
        self.fingerprints: list[FingerprintRecord] = []
        self.comparisons: list[FingerprintComparison] = []
        self.audit_logs: list[AuditLog] = []
        self.fp_seq = 0
        self.raise_on_commit = False
        self.commit_count = 0
        self.rollback_count = 0

    def add(self, obj) -> None:
        now = datetime.now(timezone.utc)
        if isinstance(obj, FingerprintRecord):
            if obj.id is None:
                obj.id = uuid.uuid4()
            if obj.created_at is None:
                obj.created_at = now
            if obj.updated_at is None:
                obj.updated_at = now
            self.fingerprints.append(obj)
        elif isinstance(obj, FingerprintComparison):
            if obj.id is None:
                obj.id = uuid.uuid4()
            if obj.compared_at is None:
                obj.compared_at = now
            self.comparisons.append(obj)
        elif isinstance(obj, AuditLog):
            self.audit_logs.append(obj)

    def flush(self) -> None:
        return None

    def commit(self) -> None:
        if self.raise_on_commit:
            raise SQLAlchemyError("Simulated DB failure")
        self.commit_count += 1

    def rollback(self) -> None:
        self.rollback_count += 1

    def refresh(self, obj) -> None:
        if hasattr(obj, "updated_at"):
            obj.updated_at = datetime.now(timezone.utc)

    def execute(self, stmt):
        sql_text = str(stmt)
        if "seq_fingerprint_code" in sql_text:
            self.fp_seq += 1
            return _ScalarResult(self.fp_seq)

        if "SELECT count(*)" in sql_text and "fingerprint_records" in sql_text:
            return _ScalarResult(len(self._filter_fps(stmt, sql_text)))

        if "FROM user_sessions" in sql_text:
            params = stmt.compile().params
            sid, uid = params.get("id_1"), params.get("user_id_1")
            for s in self.sessions:
                if s.id == sid and s.user_id == uid:
                    return _ScalarResult(s)
            return _ScalarResult(None)

        if "FROM users" in sql_text:
            uid = stmt.compile().params.get("id_1")
            for u in self.users:
                if u.id == uid:
                    return _ScalarResult(u)
            return _ScalarResult(None)

        if "FROM fingerprint_records" in sql_text:
            params = stmt.compile().params
            if "fingerprint_records.id = :id_1" in sql_text or "fingerprint_records.id =" in sql_text:
                fid = params.get("id_1")
                for f in self.fingerprints:
                    if f.id == fid and f.deleted_at is None:
                        return _ScalarResult(f)
                return _ScalarResult(None)
            rows = self._filter_fps(stmt, sql_text)
            rows.sort(key=lambda r: r.created_at, reverse=True)
            limit = getattr(stmt, "_limit_clause", None)
            offset = getattr(stmt, "_offset_clause", None)
            off_val = offset.value if offset is not None else 0
            lim_val = limit.value if limit is not None else len(rows)
            return _ListResult(rows[off_val : off_val + lim_val])

        if "FROM fingerprint_comparisons" in sql_text:
            fid = stmt.compile().params.get("record_a_id_1")
            rows = [
                c
                for c in self.comparisons
                if c.record_a_id == fid or c.record_b_id == fid
            ]
            rows.sort(key=lambda c: c.compared_at, reverse=True)
            return _ListResult(rows)

        if "FROM evidence_items" in sql_text:
            eid = stmt.compile().params.get("id_1")
            for e in self.evidence_items:
                if e.id == eid and e.deleted_at is None:
                    return _ScalarResult(e)
            return _ScalarResult(None)

        if "FROM cases" in sql_text:
            cid = stmt.compile().params.get("id_1")
            for c in self.cases:
                if c.id == cid and c.deleted_at is None:
                    return _ScalarResult(c)
            return _ScalarResult(None)

        if "FROM case_assignments" in sql_text:
            params = stmt.compile().params
            cid, uid = params.get("case_id_1"), params.get("user_id_1")
            for a in self.assignments:
                if a.case_id == cid and a.user_id == uid and a.revoked_at is None:
                    return _ScalarResult(a)
            return _ScalarResult(None)

        return _ScalarResult(None)

    def _filter_fps(self, stmt, sql_text: str) -> list[FingerprintRecord]:
        params = stmt.compile().params
        active_cases = {c.id for c in self.cases if c.deleted_at is None}
        rows = [
            f
            for f in self.fingerprints
            if f.deleted_at is None and f.case_id in active_cases
        ]
        if "case_assignments" in sql_text:
            uid = params.get("user_id_1")
            allowed = {
                a.case_id for a in self.assignments if a.user_id == uid and a.revoked_at is None
            }
            rows = [r for r in rows if r.case_id in allowed]
        for k, v in params.items():
            if k.startswith("case_id_"):
                rows = [r for r in rows if r.case_id == v]
            elif k.startswith("category_"):
                rows = [r for r in rows if r.category == v]
            elif k.startswith("status_"):
                rows = [r for r in rows if r.status == v]
            elif k.startswith("record_code_"):
                needle = str(v).strip("%").lower()
                rows = [
                    r
                    for r in rows
                    if needle in r.record_code.lower()
                    or needle in r.description.lower()
                    or needle in r.collection_location.lower()
                ]
        return rows


def _make_user(code: str, perms: list[str], role_name: str = "Examiner", status: str = "Active"):
    role = SimpleNamespace(
        name=role_name,
        permissions=[Permission(code=p, description=p) for p in perms],
    )
    user = User(
        id=uuid.uuid4(),
        investigator_code=code,
        full_name=f"User {code}",
        official_email=f"{code.lower()}@thirdeye-forensics.com",
        password_hash="x",
        department="Biometrics",
        account_status=status,
    )
    user.roles = [role]
    return user


class FingerprintAPITests(unittest.TestCase):
    """Comprehensive tests for /api/v1/fingerprints."""

    def setUp(self) -> None:
        self._env_patch = patch.dict(os.environ, {"JWT_SECRET_KEY": TEST_JWT_SECRET})
        self._env_patch.start()
        self.addCleanup(self._env_patch.stop)

        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)
        self.storage = LocalVaultStorageBackend(Path(self.tmpdir.name))

        self.admin = _make_user("ADM", ["biometrics:fingerprint"], INITIAL_ADMIN_ROLE_NAME)
        self.examiner = _make_user("EXM", ["biometrics:fingerprint"])
        self.no_perm = _make_user("NOP", ["cases:view"])
        self.outsider = _make_user("OUT", ["biometrics:fingerprint"])
        self.reviewer = _make_user("REV", ["biometrics:fingerprint"], status="Restricted Reviewer")

        now = datetime.now(timezone.utc)
        self.sessions = [
            UserSession(id=uuid.uuid4(), user_id=u.id, refresh_token_hash="h", expires_at=now + timedelta(hours=2))
            for u in (self.admin, self.examiner, self.no_perm, self.outsider, self.reviewer)
        ]

        self.case1 = Case(
            id=uuid.uuid4(),
            case_code="TE-2026-0001",
            title="Case 1",
            category="Murder",
            incident_date=date(2026, 12, 16),
            incident_location="Lab 1",
            district="D",
            state="Karnataka",
            description="C1",
            lead_investigator_id=self.examiner.id,
            priority="High",
            status="Open",
        )
        self.case2 = Case(
            id=uuid.uuid4(),
            case_code="TE-2026-0002",
            title="Case 2",
            category="Theft",
            incident_date=date(2026, 12, 16),
            incident_location="Lab 2",
            district="D",
            state="Karnataka",
            description="C2",
            lead_investigator_id=self.admin.id,
            priority="Medium",
            status="Open",
        )
        self.assignments = [
            CaseAssignment(id=uuid.uuid4(), case_id=self.case1.id, user_id=self.examiner.id, assignment_role="Lead", assigned_by_id=self.admin.id),
            CaseAssignment(id=uuid.uuid4(), case_id=self.case1.id, user_id=self.reviewer.id, assignment_role="Reviewer", assigned_by_id=self.admin.id),
        ]
        self.ev1 = EvidenceItem(
            id=uuid.uuid4(),
            evidence_code="TE-EVD-0001",
            case_id=self.case1.id,
            capture_source="MANUAL_UPLOAD",
            evidence_name="Ev1",
            original_filename="ev1.png",
            file_extension="png",
            mime_type="image/png",
            evidence_type="Image",
            description="Ev1",
            collection_location="Door",
            collection_datetime=now,
            file_size_bytes=40,
            sha256_hash=VALID_PNG_HASH,
            storage_backend="LOCAL_VAULT",
            storage_object_key=f"cases/{self.case1.id}/1.png",
            uploaded_by_id=self.examiner.id,
            status="Registered",
        )
        self.ev2 = EvidenceItem(
            id=uuid.uuid4(),
            evidence_code="TE-EVD-0002",
            case_id=self.case2.id,
            capture_source="MANUAL_UPLOAD",
            evidence_name="Ev2",
            original_filename="ev2.png",
            file_extension="png",
            mime_type="image/png",
            evidence_type="Image",
            description="Ev2",
            collection_location="Window",
            collection_datetime=now,
            file_size_bytes=40,
            sha256_hash=VALID_PNG_HASH,
            storage_backend="LOCAL_VAULT",
            storage_object_key=f"cases/{self.case2.id}/2.png",
            uploaded_by_id=self.admin.id,
            status="Registered",
        )
        self.deleted_ev = EvidenceItem(
            id=uuid.uuid4(),
            evidence_code="TE-EVD-0003",
            case_id=self.case1.id,
            capture_source="MANUAL_UPLOAD",
            evidence_name="Del",
            original_filename="del.png",
            file_extension="png",
            mime_type="image/png",
            evidence_type="Image",
            description="Del",
            collection_location="Floor",
            collection_datetime=now,
            file_size_bytes=40,
            sha256_hash=VALID_PNG_HASH,
            storage_backend="LOCAL_VAULT",
            storage_object_key=f"cases/{self.case1.id}/3.png",
            uploaded_by_id=self.admin.id,
            status="Archived",
            deleted_at=now,
            deleted_by_id=self.admin.id,
        )

        self.db = FakeFingerprintDB(
            users=[self.admin, self.examiner, self.no_perm, self.outsider, self.reviewer],
            sessions=self.sessions,
            cases=[self.case1, self.case2],
            assignments=self.assignments,
            evidence_items=[self.ev1, self.ev2, self.deleted_ev],
        )

        self.addCleanup(app.dependency_overrides.clear)
        app.dependency_overrides[get_db] = lambda: self.db
        app.dependency_overrides[get_biometrics_storage_backend] = lambda: self.storage
        self.client = TestClient(app)

    def _headers(self, idx: int) -> dict[str, str]:
        user = [self.admin, self.examiner, self.no_perm, self.outsider, self.reviewer][idx]
        tok, _ = create_access_token(user_id=user.id, session_id=self.sessions[idx].id)
        return {"Authorization": f"Bearer {tok}"}

    def _create_fp(self, idx: int, case_id: uuid.UUID, ev_id: uuid.UUID | None = None):
        return self.client.post(
            "/api/v1/fingerprints",
            headers=self._headers(idx),
            json={
                "case_id": str(case_id),
                "evidence_id": str(ev_id) if ev_id else None,
                "category": "Latent",
                "collection_location": "Door Handle",
                "collection_datetime": datetime.now(timezone.utc).isoformat(),
                "collected_by": "Examiner A",
                "description": "Latent print lifted with powder",
            },
        )

    def test_create_list_patch_allowlist_and_auth_rejections(self) -> None:
        # Unauthenticated & missing permission
        self.assertEqual(self.client.get("/api/v1/fingerprints").status_code, 401)
        self.assertEqual(self.client.get("/api/v1/fingerprints", headers=self._headers(2)).status_code, 403)

        # Cross-case & deleted evidence rejections
        self.assertEqual(self._create_fp(1, self.case1.id, self.ev2.id).status_code, 400)
        self.assertEqual(self._create_fp(1, self.case1.id, self.deleted_ev.id).status_code, 404)

        # Restricted Reviewer cannot create
        self.assertEqual(self._create_fp(4, self.case1.id, self.ev1.id).status_code, 403)

        # Valid create
        r_ok = self._create_fp(1, self.case1.id, self.ev1.id)
        self.assertEqual(r_ok.status_code, 201)
        fp = r_ok.json()
        fid = fp["id"]
        self.assertEqual(fp["record_code"], "TE-FP-0001")
        self.assertNotIn("image_storage_key", fp)

        # Pagination & filter
        r_list = self.client.get(
            "/api/v1/fingerprints?page=1&page_size=10&category=Latent",
            headers=self._headers(1),
        )
        self.assertEqual(r_list.status_code, 200)
        self.assertEqual(r_list.json()["total"], 1)

        # PATCH allowlist rejects protected fields (422)
        self.assertEqual(
            self.client.patch(
                f"/api/v1/fingerprints/{fid}",
                headers=self._headers(1),
                json={"record_code": "TE-FP-9999"},
            ).status_code,
            422,
        )

        # Valid PATCH annotations + status
        r_patch = self.client.patch(
            f"/api/v1/fingerprints/{fid}",
            headers=self._headers(1),
            json={
                "annotations_json": {"markers": [{"x": 12, "y": 34, "type": "bifurcation"}]},
                "status": "Under Examination",
            },
        )
        self.assertEqual(r_patch.status_code, 200)
        self.assertEqual(r_patch.json()["status"], "Under Examination")

        # Restricted Reviewer can GET, cannot PATCH or DELETE
        self.assertEqual(
            self.client.get(f"/api/v1/fingerprints/{fid}", headers=self._headers(4)).status_code,
            200,
        )
        self.assertEqual(
            self.client.patch(
                f"/api/v1/fingerprints/{fid}",
                headers=self._headers(4),
                json={"status": "Reviewed"},
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.delete(f"/api/v1/fingerprints/{fid}", headers=self._headers(4)).status_code,
            403,
        )

    def test_image_and_pdf_uploads_downloads_and_cleanup(self) -> None:
        fid = self._create_fp(1, self.case1.id).json()["id"]

        # Invalid image signature -> 400
        r_bad_sig = self.client.post(
            f"/api/v1/fingerprints/{fid}/image",
            headers=self._headers(1),
            files={"file": ("bad.png", b"NOT_PNG", "image/png")},
        )
        self.assertEqual(r_bad_sig.status_code, 400)

        # Oversized upload -> 413
        with patch("app.services.biometrics_service.get_max_evidence_upload_bytes", return_value=10):
            r_big = self.client.post(
                f"/api/v1/fingerprints/{fid}/image",
                headers=self._headers(1),
                files={"file": ("big.png", VALID_PNG_BYTES, "image/png")},
            )
            self.assertEqual(r_big.status_code, 413)

        # Valid image upload
        r_img = self.client.post(
            f"/api/v1/fingerprints/{fid}/image",
            headers=self._headers(1),
            files={"file": ("print.png", VALID_PNG_BYTES, "image/png")},
        )
        self.assertEqual(r_img.status_code, 200)
        self.assertEqual(r_img.json()["image_sha256"], VALID_PNG_HASH)
        self.assertTrue(r_img.json()["has_image"])

        # Overwrite attempt -> 409
        r_dup_img = self.client.post(
            f"/api/v1/fingerprints/{fid}/image",
            headers=self._headers(1),
            files={"file": ("print2.png", VALID_PNG_BYTES, "image/png")},
        )
        self.assertEqual(r_dup_img.status_code, 409)

        # Valid PDF upload
        r_pdf = self.client.post(
            f"/api/v1/fingerprints/{fid}/document",
            headers=self._headers(1),
            files={"file": ("report.pdf", VALID_PDF_BYTES, "application/pdf")},
        )
        self.assertEqual(r_pdf.status_code, 200)
        self.assertEqual(r_pdf.json()["supporting_doc_sha256"], VALID_PDF_HASH)

        # Download authorized vs outsider
        r_dl_img = self.client.get(f"/api/v1/fingerprints/{fid}/image", headers=self._headers(1))
        self.assertEqual(r_dl_img.status_code, 200)
        self.assertEqual(r_dl_img.content, VALID_PNG_BYTES)
        self.assertEqual(
            self.client.get(f"/api/v1/fingerprints/{fid}/document", headers=self._headers(3)).status_code,
            403,
        )

        # DB failure cleans up newly finalized file
        fid2 = self._create_fp(1, self.case1.id).json()["id"]
        self.db.raise_on_commit = True
        r_fail = self.client.post(
            f"/api/v1/fingerprints/{fid2}/image",
            headers=self._headers(1),
            files={"file": ("cleanup.png", VALID_PNG_BYTES, "image/png")},
        )
        self.assertEqual(r_fail.status_code, 500)
        # Only the first record's image should exist
        pngs = list(Path(self.tmpdir.name).rglob("*.png"))
        self.assertEqual(len(pngs), 1)

    def test_manual_comparisons_and_append_only_routes(self) -> None:
        fp1 = self._create_fp(0, self.case1.id).json()["id"]
        fp2 = self._create_fp(0, self.case1.id).json()["id"]
        fp_other = self._create_fp(0, self.case2.id).json()["id"]

        # Self-comparison rejected
        self.assertEqual(
            self.client.post(
                f"/api/v1/fingerprints/{fp1}/comparisons",
                headers=self._headers(0),
                json={
                    "record_b_id": fp1,
                    "comparison_outcome": "Inconclusive",
                    "observations": "Self",
                },
            ).status_code,
            400,
        )

        # Cross-case comparison rejected
        self.assertEqual(
            self.client.post(
                f"/api/v1/fingerprints/{fp1}/comparisons",
                headers=self._headers(0),
                json={
                    "record_b_id": fp_other,
                    "comparison_outcome": "Inconclusive",
                    "observations": "Cross",
                },
            ).status_code,
            400,
        )

        # Valid comparison
        r_cmp = self.client.post(
            f"/api/v1/fingerprints/{fp1}/comparisons",
            headers=self._headers(0),
            json={
                "record_b_id": fp2,
                "comparison_outcome": "Consistent Characteristics",
                "observations": "12 matching ridge characteristics noted.",
            },
        )
        self.assertEqual(r_cmp.status_code, 201)

        # History & no UPDATE/DELETE on comparisons
        r_hist = self.client.get(f"/api/v1/fingerprints/{fp1}/comparisons", headers=self._headers(0))
        self.assertEqual(r_hist.status_code, 200)
        self.assertEqual(r_hist.json()["total"], 1)
        self.assertEqual(
            self.client.patch(
                f"/api/v1/fingerprints/{fp1}/comparisons",
                headers=self._headers(0),
                json={},
            ).status_code,
            405,
        )
        self.assertEqual(
            self.client.delete(
                f"/api/v1/fingerprints/{fp1}/comparisons",
                headers=self._headers(0),
            ).status_code,
            405,
        )


if __name__ == "__main__":
    unittest.main()
