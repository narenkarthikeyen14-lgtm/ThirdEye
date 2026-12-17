"""Manual CLI to initialize ThirdEye RBAC permissions and an Administrator account.

Usage (from D:\\Projects\\ThirdEye\\backend):
    .\\.venv\\Scripts\\python.exe -m scripts.bootstrap_admin
"""

import argparse
import getpass
import sys
from pathlib import Path
from typing import Callable

from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import (  # noqa: E402
    get_database_url,
    get_migration_database_url,
    has_placeholder_password,
    mask_database_url,
)
from app.services.bootstrap_service import (  # noqa: E402
    BootstrapError,
    bootstrap_administrator,
    sync_rbac_only_transactional,
)


def _open_cli_session(db_role: str) -> tuple[Session, object]:
    """Resolve DB URL for runtime or migrator role and return (Session, Engine)."""
    if db_role == "migrator":
        url = get_migration_database_url()
    else:
        url = get_database_url()

    if has_placeholder_password(url):
        raise RuntimeError(
            f"Selected database URL ({mask_database_url(url)}) still contains a placeholder password."
        )

    cli_engine = create_engine(url, pool_pre_ping=True, echo=False)
    session_factory = sessionmaker(
        bind=cli_engine,
        autocommit=False,
        autoflush=False,
        class_=Session,
    )
    return session_factory(), cli_engine


def run_cli(
    argv: list[str] | None = None,
    *,
    input_fn: Callable[[str], str] = input,
    getpass_fn: Callable[[str], str] = getpass.getpass,
) -> int:
    """Execute interactive administrator/RBAC bootstrap safely without printing secrets."""
    parser = argparse.ArgumentParser(
        description="Manually initialize ThirdEye Administrator role, RBAC permissions, and initial admin user."
    )
    parser.add_argument(
        "--db-role",
        choices=("runtime", "migrator"),
        default="runtime",
        help="Use DATABASE_URL (runtime) or MIGRATION_DATABASE_URL (migrator) from backend/.env.",
    )
    parser.add_argument(
        "--sync-rbac-only",
        action="store_true",
        help="Idempotently sync Administrator role and permissions without creating a user.",
    )
    args = parser.parse_args(argv)

    print("ThirdEye Secure RBAC & Administrator Bootstrap")
    print("----------------------------------------------")

    if not args.sync_rbac_only:
        full_name = input_fn("Administrator Full Name: ")
        official_email = input_fn("Official Email: ")
        department = input_fn("Department: ")
        password = getpass_fn("Password (min 12 chars, mixed case, digit, symbol): ")
        confirm_password = getpass_fn("Confirm Password: ")

        if password != confirm_password:
            print("[ERROR] Passwords do not match. No changes were made.")
            return 1
    else:
        full_name = ""
        official_email = ""
        department = ""
        password = ""

    session: Session | None = None
    cli_engine = None
    try:
        session, cli_engine = _open_cli_session(args.db_role)

        if args.sync_rbac_only:
            sync_res = sync_rbac_only_transactional(session)
            print(
                f"[OK] RBAC synchronized: role='{sync_res.role_name}' "
                f"(role_created={sync_res.role_created}, "
                f"permissions_created={sync_res.permissions_created}, "
                f"mappings_created={sync_res.mappings_created}, "
                f"total_permissions={sync_res.total_permissions})"
            )
            return 0

        result = bootstrap_administrator(
            session,
            full_name=full_name,
            official_email=official_email,
            department=department,
            password=password,
        )
        print(
            f"[OK] Initial Administrator created: code={result.investigator_code}, "
            f"email={result.official_email}, role={result.role_name}, "
            f"permissions_assigned={result.permissions_assigned}"
        )
        return 0
    except BootstrapError as exc:
        print(f"[VALIDATION ERROR] {exc}")
        return 1
    except RuntimeError as exc:
        print(f"[CONFIGURATION ERROR] {exc}")
        return 1
    except SQLAlchemyError as exc:
        print(f"[DATABASE ERROR] Operation failed and was rolled back ({exc.__class__.__name__}).")
        return 1
    finally:
        if session is not None:
            session.close()
        if cli_engine is not None:
            cli_engine.dispose()


if __name__ == "__main__":
    raise SystemExit(run_cli())
