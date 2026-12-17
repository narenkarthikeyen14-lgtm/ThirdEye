"""Tests for Task 3: Secure Initial Administrator and RBAC Bootstrap."""

import contextlib
import io
import unittest
import uuid
from datetime import datetime, timezone
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.core.rbac_catalog import (
    INITIAL_ADMIN_PERMISSION_CODES,
    INITIAL_ADMIN_ROLE_NAME,
)
from app.core.security import verify_password
from app.main import app
from app.models.audit import AuditLog
from app.models.rbac import Permission, Role, RolePermission
from app.models.user import User, UserRole
from app.services.bootstrap_service import (
    BootstrapValidationError,
    DuplicateEmailError,
    bootstrap_administrator,
    sync_rbac_only_transactional,
)
from scripts import bootstrap_admin


class _ScalarResult:
    def __init__(self, value):
        self._value = value

    def scalar_one_or_none(self):
        return self._value


class _ScalarsList:
    def __init__(self, items):
        self._items = items

    def all(self):
        return list(self._items)


class _ListResult:
    def __init__(self, items):
        self._items = items

    def scalars(self):
        return _ScalarsList(self._items)


class TransactionalFakeBootstrapDB:
    """In-memory transactional Session double supporting commit/rollback snapshots."""

    def __init__(self, *, fail_on_type=None):
        self.fail_on_type = fail_on_type
        self.roles: list[Role] = []
        self.permissions: list[Permission] = []
        self.role_permissions: list[RolePermission] = []
        self.users: list[User] = []
        self.user_roles: list[UserRole] = []
        self.audit_logs: list[AuditLog] = []

        self._committed = self._snapshot()
        self.commits = 0
        self.rollbacks = 0

    def _snapshot(self):
        return (
            list(self.roles),
            list(self.permissions),
            list(self.role_permissions),
            list(self.users),
            list(self.user_roles),
            list(self.audit_logs),
        )

    def add(self, obj) -> None:
        if self.fail_on_type is not None and isinstance(obj, self.fail_on_type):
            raise RuntimeError(f"Simulated write failure on {type(obj).__name__}")
        if isinstance(obj, Role):
            self.roles.append(obj)
        elif isinstance(obj, Permission):
            self.permissions.append(obj)
        elif isinstance(obj, RolePermission):
            self.role_permissions.append(obj)
        elif isinstance(obj, User):
            self.users.append(obj)
        elif isinstance(obj, UserRole):
            self.user_roles.append(obj)
        elif isinstance(obj, AuditLog):
            if obj.occurred_at is None:
                obj.occurred_at = datetime.now(timezone.utc)
            self.audit_logs.append(obj)

    def flush(self) -> None:
        return None

    def commit(self) -> None:
        self._committed = self._snapshot()
        self.commits += 1

    def rollback(self) -> None:
        (
            self.roles,
            self.permissions,
            self.role_permissions,
            self.users,
            self.user_roles,
            self.audit_logs,
        ) = (list(x) for x in self._committed)
        self.rollbacks += 1

    def close(self) -> None:
        return None

    def dispose(self) -> None:
        return None

    def execute(self, stmt):
        froms = [getattr(f, "name", "") for f in stmt.get_final_froms()]
        params = stmt.compile().params

        if "roles" in froms and "name_1" in params:
            target = params["name_1"]
            return _ScalarResult(next((r for r in self.roles if r.name == target), None))

        if "permissions" in froms:
            codes = set(params.get("code_1", ()))
            return _ListResult([p for p in self.permissions if p.code in codes])

        if "role_permissions" in froms:
            rid = params.get("role_id_1")
            return _ListResult([rp.permission_id for rp in self.role_permissions if rp.role_id == rid])

        if "users" in froms:
            if "lower_1" in params:
                email = str(params["lower_1"]).lower()
                return _ScalarResult(
                    next((u for u in self.users if u.official_email.lower() == email), None)
                )
            if "investigator_code_1" in params:
                prefix = str(params["investigator_code_1"]).rstrip("%")
                return _ListResult(
                    [u.investigator_code for u in self.users if u.investigator_code.startswith(prefix)]
                )

        return _ScalarResult(None)


class BootstrapServiceTests(unittest.TestCase):
    def test_rbac_sync_is_idempotent_and_complete(self):
        db = TransactionalFakeBootstrapDB()

        first = sync_rbac_only_transactional(db)
        self.assertEqual(first.role_name, INITIAL_ADMIN_ROLE_NAME)
        self.assertTrue(first.role_created)
        self.assertEqual(first.permissions_created, len(INITIAL_ADMIN_PERMISSION_CODES))
        self.assertEqual(first.mappings_created, len(INITIAL_ADMIN_PERMISSION_CODES))
        self.assertEqual(len(db.roles), 1)
        self.assertEqual(len(db.permissions), 25)
        self.assertEqual(len(db.role_permissions), 25)

        # Second run creates zero duplicates
        second = sync_rbac_only_transactional(db)
        self.assertFalse(second.role_created)
        self.assertEqual(second.permissions_created, 0)
        self.assertEqual(second.mappings_created, 0)
        self.assertEqual(len(db.roles), 1)
        self.assertEqual(len(db.permissions), 25)
        self.assertEqual(len(db.role_permissions), 25)

        # Verify every expected permission domain code exists and is mapped
        mapped_perm_ids = {rp.permission_id for rp in db.role_permissions}
        mapped_codes = {p.code for p in db.permissions if p.id in mapped_perm_ids}
        self.assertEqual(mapped_codes, set(INITIAL_ADMIN_PERMISSION_CODES))

    def test_bootstrap_creates_admin_with_argon2id_and_blocks_duplicate_email(self):
        db = TransactionalFakeBootstrapDB()
        res = bootstrap_administrator(
            db,
            full_name="  Priya   Nair ",
            official_email="  Admin.Lead@ThirdEye.gov.in ",
            department="State Cyber Forensics",
            password="Forensic!Admin2026#",
        )
        self.assertEqual(res.investigator_code, "TE-ADM-001")
        self.assertEqual(res.full_name, "Priya Nair")
        self.assertEqual(res.official_email, "admin.lead@thirdeye.gov.in")
        self.assertEqual(res.role_name, "Administrator")
        self.assertEqual(res.permissions_assigned, 25)

        created_user = db.users[0]
        self.assertTrue(created_user.password_hash.startswith("$argon2id$"))
        self.assertTrue(verify_password("Forensic!Admin2026#", created_user.password_hash))
        self.assertEqual(len(db.user_roles), 1)
        self.assertEqual(db.user_roles[0].role_id, db.roles[0].id)
        self.assertEqual(db.audit_logs[-1].action, "ADMIN_BOOTSTRAPPED")

        original_hash = created_user.password_hash

        # Duplicate email with different casing fails safely and rolls back
        with self.assertRaises(DuplicateEmailError):
            bootstrap_administrator(
                db,
                full_name="Impostor Admin",
                official_email="ADMIN.LEAD@thirdeye.gov.in",
                department="Other Dept",
                password="Another!Strong2026#",
            )
        self.assertEqual(len(db.users), 1)
        self.assertEqual(db.users[0].password_hash, original_hash)
        self.assertEqual(db.users[0].full_name, "Priya Nair")
        self.assertGreaterEqual(db.rollbacks, 1)

    def test_password_strength_validation_and_rollback(self):
        weak_passwords = [
            "            ",
            "Short!1a",
            "nouppercase123!",
            "NOLOWERCASE123!",
            "NoDigitsHere!@#",
            "NoSpecialChars123",
            "Forensic.lead1!@#",  # contains email local-part "forensic.lead"
        ]
        for pw in weak_passwords:
            db = TransactionalFakeBootstrapDB()
            with self.assertRaises(BootstrapValidationError, msg=f"Accepted weak password {pw!r}"):
                bootstrap_administrator(
                    db,
                    full_name="Test Admin",
                    official_email="forensic.lead@thirdeye.gov.in",
                    department="Cyber Cell",
                    password=pw,
                )
            self.assertEqual(len(db.users), 0)
            self.assertEqual(db.rollbacks, 1)

    def test_transaction_rollback_on_mid_flight_error(self):
        # Force failure right when assigning UserRole after Role/Permissions/User were added
        db = TransactionalFakeBootstrapDB(fail_on_type=UserRole)
        with self.assertRaises(RuntimeError):
            bootstrap_administrator(
                db,
                full_name="Rollback Check",
                official_email="rollback@thirdeye.gov.in",
                department="Forensic Lab",
                password="Strong!Password2026#",
            )
        self.assertEqual(db.rollbacks, 1)
        self.assertEqual(db.commits, 0)
        self.assertEqual(len(db.roles), 0)
        self.assertEqual(len(db.permissions), 0)
        self.assertEqual(len(db.role_permissions), 0)
        self.assertEqual(len(db.users), 0)
        self.assertEqual(len(db.user_roles), 0)
        self.assertEqual(len(db.audit_logs), 0)

    def test_no_public_bootstrap_or_registration_routes(self):
        client = TestClient(app)
        spec = client.get("/openapi.json").json()
        paths = [p.lower() for p in spec["paths"].keys()]
        for path in paths:
            self.assertNotIn("bootstrap", path)
            self.assertNotIn("register", path)
            self.assertNotIn("signup", path)
            self.assertNotIn("setup", path)

    def test_interactive_cli_mismatch_and_secret_redaction(self):
        db = TransactionalFakeBootstrapDB()
        prompts = iter(["Vikram Shetty", "Vikram.Admin@ThirdEye.gov.in", "Command Centre"])
        pw_mismatch = iter(["Strong!Pass2026#", "Different!Pass2026#"])

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = bootstrap_admin.run_cli(
                [],
                input_fn=lambda _: next(prompts),
                getpass_fn=lambda _: next(pw_mismatch),
            )
        self.assertEqual(code, 1)
        self.assertIn("Passwords do not match", buf.getvalue())
        self.assertNotIn("Strong!Pass2026#", buf.getvalue())

        prompts_ok = iter(["Vikram Shetty", "Vikram.Admin@ThirdEye.gov.in", "Command Centre"])
        pw_ok = iter(["Strong!Pass2026#", "Strong!Pass2026#"])
        buf_ok = io.StringIO()
        with (
            patch.object(bootstrap_admin, "_open_cli_session", return_value=(db, db)),
            contextlib.redirect_stdout(buf_ok),
        ):
            code_ok = bootstrap_admin.run_cli(
                [],
                input_fn=lambda _: next(prompts_ok),
                getpass_fn=lambda _: next(pw_ok),
            )
        self.assertEqual(code_ok, 0)
        out = buf_ok.getvalue()
        self.assertIn("TE-ADM-001", out)
        self.assertIn("vikram.admin@thirdeye.gov.in", out)
        self.assertNotIn("Strong!Pass2026#", out)
        self.assertNotIn("$argon2id$", out)


if __name__ == "__main__":
    unittest.main()
