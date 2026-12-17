"""Unit and endpoint tests for Image and CCTV Video Analysis APIs (Phase 4, Task 3.2)."""

from __future__ import annotations

import os
import unittest
import uuid
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.core.database import get_db
from app.core.rbac_catalog import INITIAL_ADMIN_ROLE_NAME
from app.core.security import create_access_token
from app.main import app
from app.models.analysis import AiAnalysisRecord
from app.models.audit import AuditLog
from app.models.case import Case, CaseAssignment
from app.models.evidence import EvidenceItem
from app.models.rbac import Permission, Role
from app.models.user import User, UserSession
from app.services.analysis_service import (
    AnalysisConflictError,
    transition_processing_status,
)

TEST_JWT_SECRET = "TestOnly-ThirdEye-JWT-Secret-Key-At-Least-32-Chars-Long-2026"
SAMPLE_HASH = "a" * 64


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


class FakeAnalysisDB:
    """In-memory transactional fake SQLAlchemy Session for Analysis API unit tests."""

    def __init__(
        self,
        *,
        users: list[User] | None = None,
        sessions: list[UserSession] | None = None,
        cases: list[Case] | None = None,
        assignments: list[CaseAssignment] | None = None,
        evidence_items: list[EvidenceItem] | None = None,
        analyses: list[AiAnalysisRecord] | None = None,
    ):
        self.users = list(users or [])
        self.sessions = list(sessions or [])
        self.cases = list(cases or [])
        self.assignments = list(assignments or [])
        self.evidence_items = list(evidence_items or [])
        self.analyses = list(analyses or [])
        self.audit_logs: list[AuditLog] = []
        self.img_seq = 0
        self.vid_seq = 0
        self.commit_count = 0
        self.rollback_count = 0

    def add(self, obj) -> None:
        now = datetime.now(timezone.utc)
        if isinstance(obj, AiAnalysisRecord):
            if obj.id is None:
                obj.id = uuid.uuid4()
            if obj.created_at is None:
                obj.created_at = now
            if obj.updated_at is None:
                obj.updated_at = now
            self.analyses.append(obj)
        elif isinstance(obj, AuditLog):
            self.audit_logs.append(obj)

    def flush(self) -> None:
        return None

    def commit(self) -> None:
        self.commit_count += 1

    def rollback(self) -> None:
        self.rollback_count += 1

    def refresh(self, obj) -> None:
        if isinstance(obj, AiAnalysisRecord):
            obj.updated_at = datetime.now(timezone.utc)

    def execute(self, stmt):
        sql_text = str(stmt)
        if "seq_img_analysis_code" in sql_text:
            self.img_seq += 1
            return _ScalarResult(self.img_seq)
        if "seq_vid_analysis_code" in sql_text:
            self.vid_seq += 1
            return _ScalarResult(self.vid_seq)

        # Count subquery for list_analyses
        if "SELECT count(*)" in sql_text and "ai_analysis_records" in sql_text:
            rows = self._filter_analyses_from_stmt(stmt, sql_text)
            return _ScalarResult(len(rows))

        # UserSession lookup
        if "FROM user_sessions" in sql_text:
            params = stmt.compile().params
            sid = params.get("id_1")
            uid = params.get("user_id_1")
            for s in self.sessions:
                if s.id == sid and s.user_id == uid:
                    return _ScalarResult(s)
            return _ScalarResult(None)

        # User lookup
        if "FROM users" in sql_text:
            params = stmt.compile().params
            uid = params.get("id_1")
            for u in self.users:
                if u.id == uid:
                    return _ScalarResult(u)
            return _ScalarResult(None)

        # AiAnalysisRecord single or list lookup (check before subquery table names)
        if "FROM ai_analysis_records" in sql_text:
            params = stmt.compile().params
            if "ai_analysis_records.id = :id_1" in sql_text or "ai_analysis_records.id =" in sql_text:
                aid = params.get("id_1")
                for a in self.analyses:
                    if a.id == aid and a.deleted_at is None:
                        return _ScalarResult(a)
                return _ScalarResult(None)
            rows = self._filter_analyses_from_stmt(stmt, sql_text)
            rows.sort(key=lambda r: r.created_at, reverse=True)
            limit = getattr(stmt, "_limit_clause", None)
            offset = getattr(stmt, "_offset_clause", None)
            off_val = offset.value if offset is not None else 0
            lim_val = limit.value if limit is not None else len(rows)
            return _ListResult(rows[off_val : off_val + lim_val])

        # Case lookup
        if "FROM cases" in sql_text:
            params = stmt.compile().params
            cid = params.get("id_1")
            for c in self.cases:
                if c.id == cid and c.deleted_at is None:
                    return _ScalarResult(c)
            return _ScalarResult(None)

        # CaseAssignment lookup
        if "FROM case_assignments" in sql_text:
            params = stmt.compile().params
            cid = params.get("case_id_1")
            uid = params.get("user_id_1")
            for a in self.assignments:
                if a.case_id == cid and a.user_id == uid and a.revoked_at is None:
                    return _ScalarResult(a)
            return _ScalarResult(None)

        # EvidenceItem lookup
        if "FROM evidence_items" in sql_text:
            params = stmt.compile().params
            eid = params.get("id_1")
            for e in self.evidence_items:
                if e.id == eid and e.deleted_at is None:
                    return _ScalarResult(e)
            return _ScalarResult(None)

        return _ScalarResult(None)

    def _filter_analyses_from_stmt(self, stmt, sql_text: str) -> list[AiAnalysisRecord]:
        params = stmt.compile().params
        active_case_ids = {c.id for c in self.cases if c.deleted_at is None}
        rows = [
            a
            for a in self.analyses
            if a.deleted_at is None and a.case_id in active_case_ids
        ]
        # Scope by user assignments if present in IN subquery
        if "case_assignments" in sql_text:
            uid = params.get("user_id_1")
            allowed_cases = {
                a.case_id
                for a in self.assignments
                if a.user_id == uid and a.revoked_at is None
            }
            rows = [r for r in rows if r.case_id in allowed_cases]
        for k, v in params.items():
            if k.startswith("modality_") and isinstance(v, (list, tuple)):
                rows = [r for r in rows if r.modality in v]
            elif k.startswith("modality_") and isinstance(v, str):
                rows = [r for r in rows if r.modality == v]
            elif k.startswith("case_id_"):
                rows = [r for r in rows if r.case_id == v]
            elif k.startswith("evidence_id_"):
                rows = [r for r in rows if r.evidence_id == v]
            elif k.startswith("processing_status_"):
                rows = [r for r in rows if r.processing_status == v]
            elif k.startswith("review_status_"):
                rows = [r for r in rows if r.review_status == v]
            elif k.startswith("analysis_code_") or k.startswith("source_filename_"):
                needle = str(v).strip("%").lower()
                rows = [
                    r
                    for r in rows
                    if needle in r.analysis_code.lower() or needle in r.source_filename.lower()
                ]
        return rows


def _make_user(
    *,
    code: str,
    email: str,
    perms: list[str],
    role_name: str = "Analyst",
    status: str = "Active",
):
    role = SimpleNamespace(
        name=role_name,
        permissions=[Permission(code=p, description=p) for p in perms],
    )
    user = User(
        id=uuid.uuid4(),
        investigator_code=code,
        full_name=f"User {code}",
        official_email=email,
        password_hash="x",
        department="Forensics",
        account_status=status,
    )
    user.roles = [role]
    return user


class AnalysisAPITests(unittest.TestCase):
    """Comprehensive unit/endpoint tests for /api/v1/analyses."""

    def setUp(self) -> None:
        self._env_patch = patch.dict(os.environ, {"JWT_SECRET_KEY": TEST_JWT_SECRET})
        self._env_patch.start()
        self.addCleanup(self._env_patch.stop)

        self.admin = _make_user(
            code="ADM-01",
            email="adm@thirdeye-forensics.com",
            perms=["analysis:image", "analysis:video"],
            role_name=INITIAL_ADMIN_ROLE_NAME,
        )
        self.img_analyst = _make_user(
            code="IMG-01",
            email="img@thirdeye-forensics.com",
            perms=["analysis:image"],
        )
        self.outsider = _make_user(
            code="OUT-01",
            email="out@thirdeye-forensics.com",
            perms=["analysis:image", "analysis:video"],
        )
        self.reviewer = _make_user(
            code="REV-01",
            email="rev@thirdeye-forensics.com",
            perms=["analysis:image", "analysis:video"],
            status="Restricted Reviewer",
        )

        now = datetime.now(timezone.utc)
        self.sessions = [
            UserSession(
                id=uuid.uuid4(),
                user_id=u.id,
                refresh_token_hash="h",
                expires_at=now + timedelta(hours=2),
            )
            for u in (self.admin, self.img_analyst, self.outsider, self.reviewer)
        ]

        self.case1 = Case(
            id=uuid.uuid4(),
            case_code="TE-2026-0001",
            title="Case 1",
            category="Cybercrime",
            incident_date=date(2026, 12, 16),
            incident_location="Lab 1",
            district="D",
            state="Karnataka",
            description="Case 1",
            lead_investigator_id=self.img_analyst.id,
            priority="High",
            status="Open",
        )
        self.case2 = Case(
            id=uuid.uuid4(),
            case_code="TE-2026-0002",
            title="Case 2",
            category="Fraud",
            incident_date=date(2026, 12, 16),
            incident_location="Lab 2",
            district="D",
            state="Karnataka",
            description="Case 2",
            lead_investigator_id=self.admin.id,
            priority="Medium",
            status="Open",
        )
        self.deleted_case = Case(
            id=uuid.uuid4(),
            case_code="TE-2026-0003",
            title="Deleted Case",
            category="Other",
            incident_date=date(2026, 12, 16),
            incident_location="Lab 3",
            district="D",
            state="Karnataka",
            description="Deleted",
            lead_investigator_id=self.admin.id,
            priority="Low",
            status="Open",
            deleted_at=now,
            deleted_by_id=self.admin.id,
        )

        self.assignments = [
            CaseAssignment(
                id=uuid.uuid4(),
                case_id=self.case1.id,
                user_id=self.img_analyst.id,
                assignment_role="Lead",
                assigned_by_id=self.admin.id,
            ),
            CaseAssignment(
                id=uuid.uuid4(),
                case_id=self.case1.id,
                user_id=self.reviewer.id,
                assignment_role="Reviewer",
                assigned_by_id=self.admin.id,
            ),
        ]

        self.img_ev1 = EvidenceItem(
            id=uuid.uuid4(),
            evidence_code="TE-EVD-0001",
            case_id=self.case1.id,
            capture_source="MANUAL_UPLOAD",
            evidence_name="Scene Photo",
            original_filename="scene.png",
            file_extension="png",
            mime_type="image/png",
            evidence_type="Image",
            description="Photo",
            collection_location="Gate",
            collection_datetime=now,
            file_size_bytes=2048,
            sha256_hash=SAMPLE_HASH,
            storage_backend="LOCAL_VAULT",
            storage_object_key=f"cases/{self.case1.id}/1.png",
            uploaded_by_id=self.img_analyst.id,
            status="Registered",
        )
        self.vid_ev1 = EvidenceItem(
            id=uuid.uuid4(),
            evidence_code="TE-EVD-0002",
            case_id=self.case1.id,
            capture_source="MANUAL_UPLOAD",
            evidence_name="CCTV Clip",
            original_filename="cctv.mp4",
            file_extension="mp4",
            mime_type="video/mp4",
            evidence_type="Video",
            description="Clip",
            collection_location="Gate",
            collection_datetime=now,
            file_size_bytes=8192,
            sha256_hash="b" * 64,
            storage_backend="LOCAL_VAULT",
            storage_object_key=f"cases/{self.case1.id}/2.mp4",
            uploaded_by_id=self.admin.id,
            status="Registered",
        )
        self.img_ev2 = EvidenceItem(
            id=uuid.uuid4(),
            evidence_code="TE-EVD-0003",
            case_id=self.case2.id,
            capture_source="MANUAL_UPLOAD",
            evidence_name="Case2 Photo",
            original_filename="c2.jpg",
            file_extension="jpg",
            mime_type="image/jpeg",
            evidence_type="Image",
            description="C2",
            collection_location="Room",
            collection_datetime=now,
            file_size_bytes=1024,
            sha256_hash="c" * 64,
            storage_backend="LOCAL_VAULT",
            storage_object_key=f"cases/{self.case2.id}/3.jpg",
            uploaded_by_id=self.admin.id,
            status="Registered",
        )
        self.deleted_ev = EvidenceItem(
            id=uuid.uuid4(),
            evidence_code="TE-EVD-0004",
            case_id=self.case1.id,
            capture_source="MANUAL_UPLOAD",
            evidence_name="Deleted Photo",
            original_filename="del.png",
            file_extension="png",
            mime_type="image/png",
            evidence_type="Image",
            description="Del",
            collection_location="Room",
            collection_datetime=now,
            file_size_bytes=512,
            sha256_hash="d" * 64,
            storage_backend="LOCAL_VAULT",
            storage_object_key=f"cases/{self.case1.id}/4.png",
            uploaded_by_id=self.admin.id,
            status="Archived",
            deleted_at=now,
            deleted_by_id=self.admin.id,
        )

        self.db = FakeAnalysisDB(
            users=[self.admin, self.img_analyst, self.outsider, self.reviewer],
            sessions=self.sessions,
            cases=[self.case1, self.case2, self.deleted_case],
            assignments=self.assignments,
            evidence_items=[self.img_ev1, self.vid_ev1, self.img_ev2, self.deleted_ev],
        )

        self.addCleanup(app.dependency_overrides.clear)
        app.dependency_overrides[get_db] = lambda: self.db
        self.client = TestClient(app)

    def _auth_headers(self, idx: int) -> dict[str, str]:
        user = [self.admin, self.img_analyst, self.outsider, self.reviewer][idx]
        sess = self.sessions[idx]
        token, _ = create_access_token(user_id=user.id, session_id=sess.id)
        return {"Authorization": f"Bearer {token}"}

    def test_create_image_and_video_analysis_sequences_and_audit(self) -> None:
        r_img = self.client.post(
            "/api/v1/analyses/image",
            headers=self._auth_headers(1),
            json={"case_id": str(self.case1.id), "evidence_id": str(self.img_ev1.id)},
        )
        self.assertEqual(r_img.status_code, 201)
        body_img = r_img.json()
        self.assertEqual(body_img["analysis_code"], "TE-IMG-0001")
        self.assertEqual(body_img["processing_status"], "Queued")
        self.assertEqual(body_img["source_sha256"], SAMPLE_HASH)
        self.assertEqual(body_img["file_size_bytes"], 2048)

        r_vid = self.client.post(
            "/api/v1/analyses/video",
            headers=self._auth_headers(0),
            json={
                "case_id": str(self.case1.id),
                "evidence_id": str(self.vid_ev1.id),
                "duration_seconds": 45.2,
            },
        )
        self.assertEqual(r_vid.status_code, 201)
        body_vid = r_vid.json()
        self.assertEqual(body_vid["analysis_code"], "TE-VID-0001")
        self.assertEqual(body_vid["duration_seconds"], 45.2)
        self.assertEqual(
            [a.action for a in self.db.audit_logs],
            ["ANALYSIS_IMAGE_QUEUED", "ANALYSIS_VIDEO_QUEUED"],
        )

    def test_rejections_deleted_cross_case_modality_unauthorized_reviewer(self) -> None:
        # Unauthenticated
        r_unauth = self.client.get("/api/v1/analyses")
        self.assertEqual(r_unauth.status_code, 401)

        # Deleted case -> 404
        r_del_case = self.client.post(
            "/api/v1/analyses/image",
            headers=self._auth_headers(0),
            json={"case_id": str(self.deleted_case.id), "evidence_id": str(self.img_ev1.id)},
        )
        self.assertEqual(r_del_case.status_code, 404)

        # Deleted evidence -> 404
        r_del_ev = self.client.post(
            "/api/v1/analyses/image",
            headers=self._auth_headers(0),
            json={"case_id": str(self.case1.id), "evidence_id": str(self.deleted_ev.id)},
        )
        self.assertEqual(r_del_ev.status_code, 404)

        # Cross-case evidence -> 400
        r_cross = self.client.post(
            "/api/v1/analyses/image",
            headers=self._auth_headers(0),
            json={"case_id": str(self.case1.id), "evidence_id": str(self.img_ev2.id)},
        )
        self.assertEqual(r_cross.status_code, 400)

        # Modality mismatch (Video evidence on /image) -> 400
        r_mod = self.client.post(
            "/api/v1/analyses/image",
            headers=self._auth_headers(0),
            json={"case_id": str(self.case1.id), "evidence_id": str(self.vid_ev1.id)},
        )
        self.assertEqual(r_mod.status_code, 400)

        # Missing permission (img_analyst lacks analysis:video) -> 403
        r_perm = self.client.post(
            "/api/v1/analyses/video",
            headers=self._auth_headers(1),
            json={"case_id": str(self.case1.id), "evidence_id": str(self.vid_ev1.id)},
        )
        self.assertEqual(r_perm.status_code, 403)

        # Outsider lacks case access -> 403
        r_out = self.client.post(
            "/api/v1/analyses/image",
            headers=self._auth_headers(2),
            json={"case_id": str(self.case1.id), "evidence_id": str(self.img_ev1.id)},
        )
        self.assertEqual(r_out.status_code, 403)

        # Restricted Reviewer cannot create -> 403
        r_rev = self.client.post(
            "/api/v1/analyses/image",
            headers=self._auth_headers(3),
            json={"case_id": str(self.case1.id), "evidence_id": str(self.img_ev1.id)},
        )
        self.assertEqual(r_rev.status_code, 403)

    def test_patch_allowlist_status_soft_delete_and_pagination(self) -> None:
        r_img = self.client.post(
            "/api/v1/analyses/image",
            headers=self._auth_headers(1),
            json={"case_id": str(self.case1.id), "evidence_id": str(self.img_ev1.id)},
        )
        aid = r_img.json()["id"]

        # Attempt to inject protected fields via PATCH -> 422
        for bad_field in (
            {"processing_status": "Completed"},
            {"review_status": "Reviewed"},
            {"source_sha256": "f" * 64},
            {"case_id": str(self.case2.id)},
        ):
            r_bad = self.client.patch(
                f"/api/v1/analyses/{aid}",
                headers=self._auth_headers(1),
                json=bad_field,
            )
            self.assertEqual(r_bad.status_code, 422)

        # Valid metadata PATCH
        r_ok = self.client.patch(
            f"/api/v1/analyses/{aid}",
            headers=self._auth_headers(1),
            json={"roi_json": {"x": 10, "y": 20, "w": 100, "h": 100}},
        )
        self.assertEqual(r_ok.status_code, 200)
        self.assertEqual(r_ok.json()["roi_json"]["x"], 10)

        # Restricted Reviewer can GET status/details, cannot PATCH or DELETE
        self.assertEqual(
            self.client.get(f"/api/v1/analyses/{aid}/status", headers=self._auth_headers(3)).status_code,
            200,
        )
        self.assertEqual(
            self.client.patch(
                f"/api/v1/analyses/{aid}",
                headers=self._auth_headers(3),
                json={"model_version": "v2"},
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.delete(f"/api/v1/analyses/{aid}", headers=self._auth_headers(3)).status_code,
            403,
        )

        # Pagination & filtering
        r_list = self.client.get(
            "/api/v1/analyses?page=1&page_size=5&modality=Image",
            headers=self._auth_headers(1),
        )
        self.assertEqual(r_list.status_code, 200)
        self.assertEqual(r_list.json()["total"], 1)

        # Transition state helper
        rec = transition_processing_status(
            self.db,
            analysis_id=uuid.UUID(aid),
            target_status="Processing",
        )
        self.assertEqual(rec.processing_status, "Processing")
        with self.assertRaises(AnalysisConflictError):
            transition_processing_status(
                self.db,
                analysis_id=uuid.UUID(aid),
                target_status="Queued",
            )

        # Soft-delete
        r_del = self.client.delete(f"/api/v1/analyses/{aid}", headers=self._auth_headers(1))
        self.assertEqual(r_del.status_code, 200)
        self.assertEqual(
            self.client.get(f"/api/v1/analyses/{aid}", headers=self._auth_headers(1)).status_code,
            404,
        )


if __name__ == "__main__":
    unittest.main()
