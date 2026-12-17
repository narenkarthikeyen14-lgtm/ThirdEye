"""Unit and endpoint tests for DNA Records, Lab Reports, Profiles & Comparisons (Phase 4, Task 3.5)."""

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
from app.models.biometrics import DnaLabReport, DnaManualComparison, DnaProfile, DnaRecord
from app.models.case import Case, CaseAssignment
from app.models.evidence import EvidenceItem
from app.models.rbac import Permission
from app.models.user import User, UserSession

TEST_JWT_SECRET = "TestOnly-ThirdEye-JWT-Secret-Key-At-Least-32-Chars-Long-2026"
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


class FakeDnaDB:
    """In-memory transactional fake Session for DNA API tests."""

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
        self.dna_records: list[DnaRecord] = []
        self.lab_reports: list[DnaLabReport] = []
        self.profiles: list[DnaProfile] = []
        self.comparisons: list[DnaManualComparison] = []
        self.audit_logs: list[AuditLog] = []
        self.dna_seq = 0
        self.raise_on_commit = False

    def add(self, obj) -> None:
        now = datetime.now(timezone.utc)
        if isinstance(obj, DnaRecord):
            if obj.id is None:
                obj.id = uuid.uuid4()
            if obj.created_at is None:
                obj.created_at = now
            if obj.updated_at is None:
                obj.updated_at = now
            self.dna_records.append(obj)
        elif isinstance(obj, DnaLabReport):
            if obj.id is None:
                obj.id = uuid.uuid4()
            if obj.uploaded_at is None:
                obj.uploaded_at = now
            self.lab_reports.append(obj)
        elif isinstance(obj, DnaProfile):
            if obj.id is None:
                obj.id = uuid.uuid4()
            if obj.created_at is None:
                obj.created_at = now
            if obj.updated_at is None:
                obj.updated_at = now
            self.profiles.append(obj)
        elif isinstance(obj, DnaManualComparison):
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

    def rollback(self) -> None:
        return None

    def refresh(self, obj) -> None:
        if hasattr(obj, "updated_at"):
            obj.updated_at = datetime.now(timezone.utc)

    def execute(self, stmt):
        sql_text = str(stmt)
        if "seq_dna_code" in sql_text:
            self.dna_seq += 1
            return _ScalarResult(self.dna_seq)

        if "SELECT count(*)" in sql_text and "dna_records" in sql_text:
            return _ScalarResult(len(self._filter_dna(stmt, sql_text)))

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

        if "FROM dna_records" in sql_text:
            params = stmt.compile().params
            if "dna_records.id = :id_1" in sql_text or "dna_records.id =" in sql_text:
                did = params.get("id_1")
                for d in self.dna_records:
                    if d.id == did and d.deleted_at is None:
                        return _ScalarResult(d)
                return _ScalarResult(None)
            rows = self._filter_dna(stmt, sql_text)
            rows.sort(key=lambda r: r.created_at, reverse=True)
            limit = getattr(stmt, "_limit_clause", None)
            offset = getattr(stmt, "_offset_clause", None)
            off_val = offset.value if offset is not None else 0
            lim_val = limit.value if limit is not None else len(rows)
            return _ListResult(rows[off_val : off_val + lim_val])

        if "FROM dna_lab_reports" in sql_text:
            params = stmt.compile().params
            if "dna_lab_reports.id =" in sql_text:
                rid = params.get("id_1")
                for r in self.lab_reports:
                    if r.id == rid and r.deleted_at is None:
                        return _ScalarResult(r)
                return _ScalarResult(None)
            did = params.get("dna_record_id_1")
            rows = [r for r in self.lab_reports if r.dna_record_id == did and r.deleted_at is None]
            return _ListResult(rows)

        if "FROM dna_profiles" in sql_text:
            params = stmt.compile().params
            if "SELECT dna_profiles.id \nFROM" in sql_text or "SELECT dna_profiles.id FROM" in sql_text:
                did = params.get("dna_record_id_1")
                return _ListResult([p.id for p in self.profiles if p.dna_record_id == did and p.deleted_at is None])
            if "dna_profiles.id =" in sql_text:
                pid = params.get("id_1")
                for p in self.profiles:
                    if p.id == pid and p.deleted_at is None:
                        return _ScalarResult(p)
                return _ScalarResult(None)
            did = params.get("dna_record_id_1")
            return _ListResult([p for p in self.profiles if p.dna_record_id == did and p.deleted_at is None])

        if "FROM dna_manual_comparisons" in sql_text:
            pids = set(stmt.compile().params.get("profile_a_id_1") or [])
            rows = [c for c in self.comparisons if c.profile_a_id in pids or c.profile_b_id in pids]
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

    def _filter_dna(self, stmt, sql_text: str) -> list[DnaRecord]:
        params = stmt.compile().params
        active_cases = {c.id for c in self.cases if c.deleted_at is None}
        rows = [d for d in self.dna_records if d.deleted_at is None and d.case_id in active_cases]
        if "case_assignments" in sql_text:
            uid = params.get("user_id_1")
            allowed = {a.case_id for a in self.assignments if a.user_id == uid and a.revoked_at is None}
            rows = [r for r in rows if r.case_id in allowed]
        for k, v in params.items():
            if k.startswith("case_id_"):
                rows = [r for r in rows if r.case_id == v]
            elif k.startswith("sample_type_"):
                rows = [r for r in rows if r.sample_type == v]
            elif k.startswith("report_status_"):
                rows = [r for r in rows if r.report_status == v]
        return rows


def _make_user(code: str, perms: list[str], role_name: str = "DNAAnalyst", status: str = "Active"):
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
        department="Genetics",
        account_status=status,
    )
    user.roles = [role]
    return user


class DnaAPITests(unittest.TestCase):
    """Comprehensive tests for /api/v1/dna-records, /dna-lab-reports, and /dna-comparisons."""

    def setUp(self) -> None:
        self._env_patch = patch.dict(os.environ, {"JWT_SECRET_KEY": TEST_JWT_SECRET})
        self._env_patch.start()
        self.addCleanup(self._env_patch.stop)

        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)
        self.storage = LocalVaultStorageBackend(Path(self.tmpdir.name))

        self.admin = _make_user("ADM", ["biometrics:dna"], INITIAL_ADMIN_ROLE_NAME)
        self.analyst = _make_user("DNA", ["biometrics:dna"])
        self.outsider = _make_user("OUT", ["biometrics:dna"])
        self.reviewer = _make_user("REV", ["biometrics:dna"], status="Restricted Reviewer")

        now = datetime.now(timezone.utc)
        self.sessions = [
            UserSession(id=uuid.uuid4(), user_id=u.id, refresh_token_hash="h", expires_at=now + timedelta(hours=2))
            for u in (self.admin, self.analyst, self.outsider, self.reviewer)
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
            lead_investigator_id=self.analyst.id,
            priority="High",
            status="Open",
        )
        self.case2 = Case(
            id=uuid.uuid4(),
            case_code="TE-2026-0002",
            title="Case 2",
            category="Assault",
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
            CaseAssignment(id=uuid.uuid4(), case_id=self.case1.id, user_id=self.analyst.id, assignment_role="Lead", assigned_by_id=self.admin.id),
            CaseAssignment(id=uuid.uuid4(), case_id=self.case1.id, user_id=self.reviewer.id, assignment_role="Reviewer", assigned_by_id=self.admin.id),
        ]
        self.ev1 = EvidenceItem(
            id=uuid.uuid4(),
            evidence_code="TE-EVD-0001",
            case_id=self.case1.id,
            capture_source="MANUAL_UPLOAD",
            evidence_name="Swab",
            original_filename="swab.jpg",
            file_extension="jpg",
            mime_type="image/jpeg",
            evidence_type="Image",
            description="Swab photo",
            collection_location="Floor",
            collection_datetime=now,
            file_size_bytes=50,
            sha256_hash="a" * 64,
            storage_backend="LOCAL_VAULT",
            storage_object_key=f"cases/{self.case1.id}/1.jpg",
            uploaded_by_id=self.analyst.id,
            status="Registered",
        )
        self.ev2 = EvidenceItem(
            id=uuid.uuid4(),
            evidence_code="TE-EVD-0002",
            case_id=self.case2.id,
            capture_source="MANUAL_UPLOAD",
            evidence_name="Swab2",
            original_filename="swab2.jpg",
            file_extension="jpg",
            mime_type="image/jpeg",
            evidence_type="Image",
            description="Swab2",
            collection_location="Wall",
            collection_datetime=now,
            file_size_bytes=50,
            sha256_hash="b" * 64,
            storage_backend="LOCAL_VAULT",
            storage_object_key=f"cases/{self.case2.id}/2.jpg",
            uploaded_by_id=self.admin.id,
            status="Registered",
        )

        self.db = FakeDnaDB(
            users=[self.admin, self.analyst, self.outsider, self.reviewer],
            sessions=self.sessions,
            cases=[self.case1, self.case2],
            assignments=self.assignments,
            evidence_items=[self.ev1, self.ev2],
        )

        self.addCleanup(app.dependency_overrides.clear)
        app.dependency_overrides[get_db] = lambda: self.db
        app.dependency_overrides[get_biometrics_storage_backend] = lambda: self.storage
        self.client = TestClient(app)

    def _headers(self, idx: int) -> dict[str, str]:
        user = [self.admin, self.analyst, self.outsider, self.reviewer][idx]
        tok, _ = create_access_token(user_id=user.id, session_id=self.sessions[idx].id)
        return {"Authorization": f"Bearer {tok}"}

    def _create_dna(self, idx: int, case_id: uuid.UUID, ev_id: uuid.UUID | None = None):
        return self.client.post(
            "/api/v1/dna-records",
            headers=self._headers(idx),
            json={
                "case_id": str(case_id),
                "evidence_id": str(ev_id) if ev_id else None,
                "sample_type": "Blood",
                "collection_location": "Hallway",
                "collection_datetime": datetime.now(timezone.utc).isoformat(),
                "collected_by": "Tech A",
                "laboratory_name": "State Forensic Lab",
                "description": "Blood swab collected at hallway",
            },
        )

    def test_dna_crud_lab_reports_profiles_and_comparisons(self) -> None:
        # Cross-case evidence & Restricted Reviewer rejections
        self.assertEqual(self._create_dna(1, self.case1.id, self.ev2.id).status_code, 400)
        self.assertEqual(self._create_dna(3, self.case1.id, self.ev1.id).status_code, 403)

        # Create two DNA records in Case 1 + one in Case 2
        d1 = self._create_dna(0, self.case1.id, self.ev1.id)
        d2 = self._create_dna(0, self.case1.id)
        d_other = self._create_dna(0, self.case2.id)
        self.assertEqual(d1.status_code, 201)
        self.assertEqual(d1.json()["record_code"], "TE-DNA-0001")
        did1, did2, did_other = d1.json()["id"], d2.json()["id"], d_other.json()["id"]

        # PATCH allowlist
        self.assertEqual(
            self.client.patch(
                f"/api/v1/dna-records/{did1}",
                headers=self._headers(1),
                json={"record_code": "TE-DNA-9999"},
            ).status_code,
            422,
        )
        self.assertEqual(
            self.client.patch(
                f"/api/v1/dna-records/{did1}",
                headers=self._headers(1),
                json={"report_status": "Under Investigator Review"},
            ).status_code,
            200,
        )

        # Invalid PDF signature rejected -> 400
        self.assertEqual(
            self.client.post(
                f"/api/v1/dna-records/{did1}/lab-reports",
                headers=self._headers(1),
                data={"report_title": "Bad", "laboratory_name": "Lab"},
                files={"file": ("bad.pdf", b"NOT_A_PDF", "application/pdf")},
            ).status_code,
            400,
        )

        # Valid PDF lab report upload & download
        r_rep = self.client.post(
            f"/api/v1/dna-records/{did1}/lab-reports",
            headers=self._headers(1),
            data={"report_title": "STR Assay Report", "laboratory_name": "State Lab"},
            files={"file": ("assay.pdf", VALID_PDF_BYTES, "application/pdf")},
        )
        self.assertEqual(r_rep.status_code, 201)
        rep = r_rep.json()
        self.assertEqual(rep["sha256_hash"], VALID_PDF_HASH)
        self.assertNotIn("storage_object_key", rep)
        rid = rep["id"]

        # Download authorized vs outsider
        r_dl = self.client.get(f"/api/v1/dna-lab-reports/{rid}/download", headers=self._headers(1))
        self.assertEqual(r_dl.status_code, 200)
        self.assertEqual(r_dl.content, VALID_PDF_BYTES)
        self.assertEqual(
            self.client.get(f"/api/v1/dna-lab-reports/{rid}/download", headers=self._headers(2)).status_code,
            403,
        )

        # Cross-case lab report on profile rejected (400)
        self.assertEqual(
            self.client.post(
                f"/api/v1/dna-records/{did2}/profiles",
                headers=self._headers(1),
                json={
                    "lab_report_id": rid,
                    "profile_label": "Cross",
                    "profile_type": "Autosomal STR",
                    "examiner_summary": "Cross report",
                },
            ).status_code,
            400,
        )

        # Valid profiles (with and without lab_report_id)
        p1 = self.client.post(
            f"/api/v1/dna-records/{did1}/profiles",
            headers=self._headers(1),
            json={
                "lab_report_id": rid,
                "profile_label": "Evidence Swab Profile",
                "profile_type": "Autosomal STR",
                "examiner_summary": "Single-source profile summary from lab report.",
            },
        )
        p2 = self.client.post(
            f"/api/v1/dna-records/{did2}/profiles",
            headers=self._headers(1),
            json={
                "lab_report_id": None,
                "profile_label": "Reference Profile",
                "profile_type": "Autosomal STR",
                "examiner_summary": "Reference summary.",
            },
        )
        p_other = self.client.post(
            f"/api/v1/dna-records/{did_other}/profiles",
            headers=self._headers(0),
            json={
                "profile_label": "Other Case Profile",
                "profile_type": "Y-STR",
                "examiner_summary": "Other case summary.",
            },
        )
        self.assertEqual(p1.status_code, 201)
        self.assertEqual(p2.status_code, 201)
        pid1, pid2, pid_other = p1.json()["id"], p2.json()["id"], p_other.json()["id"]

        # Self & cross-case DNA comparisons rejected
        self.assertEqual(
            self.client.post(
                "/api/v1/dna-comparisons",
                headers=self._headers(1),
                json={
                    "profile_a_id": pid1,
                    "profile_b_id": pid1,
                    "comparison_outcome": "Inconclusive",
                    "observations": "Self",
                },
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(
                "/api/v1/dna-comparisons",
                headers=self._headers(1),
                json={
                    "profile_a_id": pid1,
                    "profile_b_id": pid_other,
                    "comparison_outcome": "Inconclusive",
                    "observations": "Cross",
                },
            ).status_code,
            400,
        )

        # Valid manual DNA comparison
        r_cmp = self.client.post(
            "/api/v1/dna-comparisons",
            headers=self._headers(1),
            json={
                "profile_a_id": pid1,
                "profile_b_id": pid2,
                "comparison_outcome": "Consistent Profile Summary",
                "observations": "Lab summaries align; pending formal lab confirmation.",
            },
        )
        self.assertEqual(r_cmp.status_code, 201)
        self.assertEqual(
            self.client.get(f"/api/v1/dna-records/{did1}/comparisons", headers=self._headers(1)).json()["total"],
            1,
        )

        # Append-only: no PATCH/DELETE on /dna-comparisons
        self.assertEqual(
            self.client.patch("/api/v1/dna-comparisons", headers=self._headers(1), json={}).status_code,
            405,
        )
        self.assertEqual(
            self.client.delete("/api/v1/dna-comparisons", headers=self._headers(1)).status_code,
            405,
        )

        # DB failure cleanup on lab report upload
        self.db.raise_on_commit = True
        r_fail = self.client.post(
            f"/api/v1/dna-records/{did1}/lab-reports",
            headers=self._headers(1),
            data={"report_title": "Cleanup", "laboratory_name": "Lab"},
            files={"file": ("cleanup.pdf", VALID_PDF_BYTES, "application/pdf")},
        )
        self.assertEqual(r_fail.status_code, 500)
        pdfs = list(Path(self.tmpdir.name).rglob("*.pdf"))
        self.assertEqual(len(pdfs), 1)


if __name__ == "__main__":
    unittest.main()
