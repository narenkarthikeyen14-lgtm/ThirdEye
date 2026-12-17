"""Application and read-only database health endpoints."""

import logging

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.core.config import APP_TITLE, APP_VERSION
from app.core.database import engine

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Health"])


@router.get("/health", status_code=status.HTTP_200_OK)
def get_application_health() -> dict[str, str]:
    """Return basic FastAPI application health status."""
    return {
        "status": "ok",
        "service": APP_TITLE,
        "version": APP_VERSION,
    }


def _db_unavailable_response(detail: str) -> JSONResponse:
    """Return a sanitized 503 response without leaking connection details."""
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={
            "status": "unavailable",
            "database": "disconnected",
            "detail": detail,
        },
    )


@router.get("/health/database", status_code=status.HTTP_200_OK)
def get_database_health() -> JSONResponse:
    """Verify PostgreSQL connectivity with a read-only SELECT 1 check."""
    try:
        with engine.connect() as connection:
            ping_result = connection.execute(text("SELECT 1")).scalar_one()

        if ping_result != 1:
            return _db_unavailable_response(
                "Database health probe returned an unexpected result."
            )

        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={
                "status": "ok",
                "database": "connected",
                "check": "SELECT 1",
            },
        )
    except Exception as exc:
        logger.warning("Database health check failed (%s).", exc.__class__.__name__)
        return _db_unavailable_response("Database connectivity check failed.")
