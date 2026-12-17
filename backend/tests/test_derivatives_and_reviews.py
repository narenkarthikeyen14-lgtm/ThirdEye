"""Unit and API tests for Derivative Management and Analysis Review APIs (Phase 4, Task 3.3)."""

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

from app.api.routes.analyses import get_analysis_storage_backend
from app.core.database import get_db
from app.core.rbac_catalog import INITIAL_ADMIN_ROLE_NAME
from app.core.security import create_access_token
from app.core.storage import LocalVaultStorageBackend, StoragePathError
from app.main import app
from app.models.analysis import AiAnalysisRecord, AnalysisDerivative, AnalysisReview
from app.models.audit import AuditLog
from app.models.case import Case, CaseAssignment
from app.models.evidence import EvidenceItem
from app.models.rbac import Permission
from app.models.user import User, UserSession

TEST_JWT_SECRET = "TestOnly-ThirdEye-JWT-Secret-Key-At-Least-32-Chars-Long-2026"
VALID_PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
SAMPLE_HASH = hashlib.sha256(VALID_PNG_BYTES).hexdigest()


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


class FakeDerivReviewDB:
    """In-memory transactional fake Session for Derivative & Review API unit tests."""

    def __init__(
        self,
        *,
        users: list[User],
        sessions: list[UserSession],
        cases: list[Case],
        assignments: list[CaseAssignment],
        analyses: list[AiAnalysisRecord],
    ):
        self.users = list(users)
        self.sessions = list(sessions)
        self.cases = list(cases)
        self.assignments = list(assignments)
        self.analyses = list(analyses)
        self.derivatives: list[AnalysisDerivative] = []
        self.reviews: list[AnalysisReview] = []
        self.audit_logs: list[AuditLog] = []
        self.raise_on_commit = False
        self.commit_count = 0
        self.rollback_count = 0

    def add(self, obj) -> None:
        now = datetime.now(timezone.utc)
        if isinstance(obj, AnalysisDerivative):
            if obj.id is None:
                obj.id = uuid.uuid4()
            if obj.created_at is None:
                obj.created_at = now
            if obj.updated_at is None:
                obj.updated_at = now
            self.derivatives.append(obj)
        elif isinstance(obj, AnalysisReview):
            if obj.id is None:
                obj.id = uuid.uuid4()
            if obj.reviewed_at is None:
                obj.reviewed_at = now
            self.reviews.append(obj)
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

        if "SELECT count(*)" in sql_text and "ai_analysis_records" in sql_text:
            rows = self._filter_pending(stmt, sql_text)
            return _ScalarResult(len(rows))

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

        if "FROM ai_analysis_records" in sql_text:
            params = stmt.compile().params
            if "ai_analysis_records.id = :id_1" in sql_text or "ai_analysis_records.id =" in sql_text:
                aid = params.get("id_1")
                for a in self.analyses:
                    if a.id == aid and a.deleted_at is None:
                        return _ScalarResult(a)
                return _ScalarResult(None)
            rows = self._filter_pending(stmt, sql_text)
            return _ListResult(rows)

        if "FROM analysis_derivatives" in sql_text:
            params = stmt.compile().params
            if "analysis_derivatives.id =" in sql_text:
                did = params.get("id_1")
                for d in self.derivatives:
                    if d.id == did:
                        return _ScalarResult(d)
                return _ScalarResult(None)
            aid = params.get("analysis_id_1")
            return _ListResult([d for d in self.derivatives if d.analysis_id == aid])

        if "FROM analysis_reviews" in sql_text:
            aid = stmt.compile().params.get("analysis_id_1")
            rows = sorted(
                [r for r in self.reviews if r.analysis_id == aid],
                key=lambda x: x.reviewed_at,
            )
            return _ListResult(rows)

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

    def _filter_pending(self, stmt, sql_text: str) -> list[AiAnalysisRecord]:
        params = stmt.compile().params
        active_cases = {c.id for c in self.cases if c.deleted_at is None}
        rows = [
            a
            for a in self.analyses
            if a.deleted_at is None
            and a.case_id in active_cases
            and a.review_status in ("Pending Review", "Under Review")
        ]
        if "case_assignments" in sql_text:
            uid = params.get("user_id_1")
            allowed = {
                a.case_id for a in self.assignments if a.user_id == uid and a.revoked_at is None
            }
            rows = [r for r in rows if r.case_id in allowed]
        for k, v in params.items():
            if k.startswith("modality_") and isinstance(v, str):
                rows = [r for r in rows if r.modality == v]
        return rows


def _make_user(code: str, perms: list[str], role_name: str = "Analyst", status: str = "Active"):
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
        department="Forensics",
        account_status=status,
    )
    user.roles = [role]
    return user


class DerivativesAndReviewsAPITests(unittest.TestCase):
    """Comprehensive tests for Task 3.3 derivatives and append-only reviews."""

    def setUp(self) -> None:
        self._env_patch = patch.dict(os.environ, {"JWT_SECRET_KEY": TEST_JWT_SECRET})
        self._env_patch.start()
        self.addCleanup(self._env_patch.stop)

        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)
        self.storage = LocalVaultStorageBackend(Path(self.tmpdir.name))

        self.admin = _make_user("ADM", ["analysis:image", "analysis:video"], INITIAL_ADMIN_ROLE_NAME)
        self.analyst = _make_user("ANA", ["analysis:image", "analysis:video"])
        self.outsider = _make_user("OUT", ["analysis:image", "analysis:video"])
        self.reviewer = _make_user("REV", ["analysis:image", "analysis:video"], status="Restricted Reviewer")

        now = datetime.now(timezone.utc)
        self.sessions = [
            UserSession(id=uuid.uuid4(), user_id=u.id, refresh_token_hash="h", expires_at=now + timedelta(hours=2))
            for u in (self.admin, self.analyst, self.outsider, self.reviewer)
        ]

        self.case1 = Case(
            id=uuid.uuid4(),
            case_code="TE-2026-0001",
            title="Case 1",
            category="Cybercrime",
            incident_date=date(2026, 12, 16),
            incident_location="Lab",
            district="D",
            state="Karnataka",
            description="C1",
            lead_investigator_id=self.analyst.id,
            priority="High",
            status="Open",
        )
        self.assignments = [
            CaseAssignment(id=uuid.uuid4(), case_id=self.case1.id, user_id=self.analyst.id, assignment_role="Lead", assigned_by_id=self.admin.id),
            CaseAssignment(id=uuid.uuid4(), case_id=self.case1.id, user_id=self.reviewer.id, assignment_role="Reviewer", assigned_by_id=self.admin.id),
        ]

        self.img_ana = AiAnalysisRecord(
            id=uuid.uuid4(),
            analysis_code="TE-IMG-0001",
            modality="Image",
            case_id=self.case1.id,
            evidence_id=uuid.uuid4(),
            source_filename="orig.png",
            source_sha256=SAMPLE_HASH,
            file_size_bytes=len(VALID_PNG_BYTES),
            ai_inference_mode="SIMULATED_DEMO",
            processing_status="Completed",
            review_status="Pending Review",
            created_by_id=self.analyst.id,
            created_at=now,
            updated_at=now,
        )
        self.deleted_ana = AiAnalysisRecord(
            id=uuid.uuid4(),
            analysis_code="TE-IMG-0002",
            modality="Image",
            case_id=self.case1.id,
            evidence_id=uuid.uuid4(),
            source_filename="del.png",
            source_sha256=SAMPLE_HASH,
            file_size_bytes=len(VALID_PNG_BYTES),
            ai_inference_mode="SIMULATED_DEMO",
            processing_status="Queued",
            review_status="Pending Review",
            created_by_id=self.analyst.id,
            deleted_at=now,
            deleted_by_id=self.admin.id,
            created_at=now,
            updated_at=now,
        )

        self.db = FakeDerivReviewDB(
            users=[self.admin, self.analyst, self.outsider, self.reviewer],
            sessions=self.sessions,
            cases=[self.case1],
            assignments=self.assignments,
            analyses=[self.img_ana, self.deleted_ana],
        )

        self.addCleanup(app.dependency_overrides.clear)
        app.dependency_overrides[get_db] = lambda: self.db
        app.dependency_overrides[get_analysis_storage_backend] = lambda: self.storage
        self.client = TestClient(app)

    def _headers(self, idx: int) -> dict[str, str]:
        user = [self.admin, self.analyst, self.outsider, self.reviewer][idx]
        tok, _ = create_access_token(user_id=user.id, session_id=self.sessions[idx].id)
        return {"Authorization": f"Bearer {tok}"}

    def test_binary_derivative_download_verify_mismatch_and_missing(self) -> None:
        r_up = self.client.post(
            f"/api/v1/analyses/{self.img_ana.id}/derivatives",
            headers=self._headers(1),
            data={"derivative_type": "ENHANCED_IMAGE", "source_origin": "SYSTEM_GENERATED", "note": "Enhanced"},
            files={"file": ("enhanced.png", VALID_PNG_BYTES, "image/png")},
        )
        self.assertEqual(r_up.status_code, 201)
        deriv = r_up.json()
        did = deriv["id"]
        self.assertEqual(deriv["sha256_hash"], SAMPLE_HASH)
        self.assertEqual(deriv["file_size_bytes"], len(VALID_PNG_BYTES))
        self.assertNotIn("storage_object_key", deriv)

        # Download authorized
        r_dl = self.client.get(f"/api/v1/derivatives/{did}/download", headers=self._headers(1))
        self.assertEqual(r_dl.status_code, 200)
        self.assertEqual(r_dl.content, VALID_PNG_BYTES)

        # Outsider blocked
        self.assertEqual(
            self.client.get(f"/api/v1/derivatives/{did}/download", headers=self._headers(2)).status_code,
            403,
        )

        # Verify VERIFIED
        r_ver = self.client.post(f"/api/v1/derivatives/{did}/verify", headers=self._headers(1))
        self.assertEqual(r_ver.status_code, 200)
        self.assertEqual(r_ver.json()["integrity_status"], "VERIFIED")

        # Tamper stored derivative -> MISMATCH (stored hash preserved)
        stored_obj = self.db.derivatives[0]
        vault_path = self.storage.resolve_safe_path(stored_obj.storage_object_key)
        vault_path.write_bytes(VALID_PNG_BYTES + b"X")
        r_mis = self.client.post(f"/api/v1/derivatives/{did}/verify", headers=self._headers(1))
        self.assertEqual(r_mis.json()["integrity_status"], "MISMATCH")
        self.assertEqual(stored_obj.sha256_hash, SAMPLE_HASH)

        # Missing stored derivative -> MISSING
        vault_path.unlink()
        r_msg = self.client.post(f"/api/v1/derivatives/{did}/verify", headers=self._headers(1))
        self.assertEqual(r_msg.json()["integrity_status"], "MISSING")

    def test_timeline_event_invalid_signature_oversized_traversal_and_cleanup(self) -> None:
        # Metadata-only timeline event
        r_tl = self.client.post(
            f"/api/v1/analyses/{self.img_ana.id}/derivatives",
            headers=self._headers(1),
            data={
                "derivative_type": "TIMELINE_EVENT",
                "source_origin": "MANUAL_EVENT",
                "timestamp_seconds": "10.5",
                "timestamp_formatted": "00:10.50",
                "event_category": "Movement",
                "note": "Observed person",
            },
        )
        self.assertEqual(r_tl.status_code, 201)
        self.assertIsNone(r_tl.json()["sha256_hash"])

        # Timeline event with file rejected
        r_tl_bad = self.client.post(
            f"/api/v1/analyses/{self.img_ana.id}/derivatives",
            headers=self._headers(1),
            data={"derivative_type": "TIMELINE_EVENT", "source_origin": "MANUAL_EVENT"},
            files={"file": ("x.png", VALID_PNG_BYTES, "image/png")},
        )
        self.assertEqual(r_tl_bad.status_code, 400)

        # Invalid signature rejected
        r_sig = self.client.post(
            f"/api/v1/analyses/{self.img_ana.id}/derivatives",
            headers=self._headers(1),
            data={"derivative_type": "CROPPED_ROI", "source_origin": "INVESTIGATOR_CAPTURED"},
            files={"file": ("fake.png", b"NOT_A_PNG_FILE", "image/png")},
        )
        self.assertEqual(r_sig.status_code, 400)

        # Oversized upload rejected (413)
        with patch("app.services.analysis_service.get_max_evidence_upload_bytes", return_value=10):
            r_big = self.client.post(
                f"/api/v1/analyses/{self.img_ana.id}/derivatives",
                headers=self._headers(1),
                data={"derivative_type": "CROPPED_ROI", "source_origin": "INVESTIGATOR_CAPTURED"},
                files={"file": ("big.png", VALID_PNG_BYTES, "image/png")},
            )
            self.assertEqual(r_big.status_code, 413)

        # Path traversal prevention
        with self.assertRaises(StoragePathError):
            self.storage.resolve_safe_path("../../etc/passwd")

        # Deleted analysis rejected (404)
        r_del_ana = self.client.post(
            f"/api/v1/analyses/{self.deleted_ana.id}/derivatives",
            headers=self._headers(1),
            data={"derivative_type": "TIMELINE_EVENT", "source_origin": "MANUAL_EVENT"},
        )
        self.assertEqual(r_del_ana.status_code, 404)

        # DB failure cleans up newly finalized vault file
        self.db.raise_on_commit = True
        r_fail = self.client.post(
            f"/api/v1/analyses/{self.img_ana.id}/derivatives",
            headers=self._headers(1),
            data={"derivative_type": "ENHANCED_IMAGE", "source_origin": "SYSTEM_GENERATED"},
            files={"file": ("cleanup.png", VALID_PNG_BYTES, "image/png")},
        )
        self.assertEqual(r_fail.status_code, 500)
        leftover_files = [p for p in Path(self.tmpdir.name).rglob("*.png")]
        self.assertEqual(leftover_files, [])

    def test_pending_reviews_submit_history_and_append_only_routes(self) -> None:
        # Pending reviews
        r_pend = self.client.get("/api/v1/analyses/pending-reviews", headers=self._headers(3))
        self.assertEqual(r_pend.status_code, 200)
        self.assertEqual(r_pend.json()["total"], 1)

        # Invalid review outcome -> 422
        r_bad = self.client.post(
            f"/api/v1/analyses/{self.img_ana.id}/reviews",
            headers=self._headers(3),
            json={"review_status": "Approved"},
        )
        self.assertEqual(r_bad.status_code, 422)

        # Requires Further Analysis -> analysis review_status becomes Under Review
        r_rev1 = self.client.post(
            f"/api/v1/analyses/{self.img_ana.id}/reviews",
            headers=self._headers(3),
            json={"review_status": "Requires Further Analysis", "observations": "Zoom ROI"},
        )
        self.assertEqual(r_rev1.status_code, 201)
        self.assertEqual(self.img_ana.review_status, "Under Review")

        # Accepted -> analysis review_status becomes Reviewed
        r_rev2 = self.client.post(
            f"/api/v1/analyses/{self.img_ana.id}/reviews",
            headers=self._headers(3),
            json={"review_status": "Accepted", "comments": "Confirmed"},
        )
        self.assertEqual(r_rev2.status_code, 201)
        self.assertEqual(self.img_ana.review_status, "Reviewed")

        # Chronological history
        r_hist = self.client.get(
            f"/api/v1/analyses/{self.img_ana.id}/reviews",
            headers=self._headers(1),
        )
        self.assertEqual(r_hist.status_code, 200)
        self.assertEqual(r_hist.json()["total"], 2)
        self.assertEqual(
            [item["review_status"] for item in r_hist.json()["items"]],
            ["Requires Further Analysis", "Accepted"],
        )

        # No UPDATE or DELETE endpoints exist on /reviews
        self.assertEqual(
            self.client.patch(
                f"/api/v1/analyses/{self.img_ana.id}/reviews",
                headers=self._headers(3),
                json={"review_status": "Rejected"},
            ).status_code,
            405,
        )
        self.assertEqual(
            self.client.delete(
                f"/api/v1/analyses/{self.img_ana.id}/reviews",
                headers=self._headers(3),
            ).status_code,
            405,
        )


if __name__ == "__main__":
    unittest.main()
