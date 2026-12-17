r"""Read-only PostgreSQL connectivity verification script for ThirdEye.

Run inside backend virtual environment after filling in backend/.env:
    D:\Projects\ThirdEye\backend\.venv\Scripts\python.exe verify_db.py
"""

import sys
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import (  # noqa: E402
    get_database_url,
    has_placeholder_password,
    mask_database_url,
)
from app.core.database import SessionLocal, engine  # noqa: E402


def verify_connection() -> int:
    """Verify PostgreSQL connectivity using SELECT 1 without creating tables."""
    try:
        raw_url = get_database_url()
    except RuntimeError as exc:
        print(f"[CONFIG ERROR] {exc}")
        return 1

    safe_target = mask_database_url(raw_url)
    print(f"Target database: {safe_target}")

    if has_placeholder_password(raw_url):
        print(
            "[PENDING PASSWORD] backend/.env still contains 'YOUR_PASSWORD'. "
            "Replace YOUR_PASSWORD with your thirdeye_app password before running this check."
        )
        return 1

    try:
        with engine.connect() as conn:
            ping = conn.execute(text("SELECT 1")).scalar_one()
            version = conn.execute(text("SELECT version()")).scalar_one()

        # Also verify SessionLocal opens and closes cleanly
        with SessionLocal() as session:
            current_db = session.execute(text("SELECT current_database()")).scalar_one()

        print(f"[OK] SELECT 1 returned: {ping}")
        print(f"[OK] Connected database: {current_db}")
        print(f"[OK] PostgreSQL version: {version}")
        return 0
    except SQLAlchemyError as exc:
        # Log error class without leaking connection URL credentials
        print(f"[CONNECTION FAILED] {exc.__class__.__name__}: {exc._message() if hasattr(exc, '_message') else 'Database connection error.'}")
        return 1
    except Exception as exc:
        print(f"[CONNECTION FAILED] {exc.__class__.__name__}")
        return 1


if __name__ == "__main__":
    raise SystemExit(verify_connection())
