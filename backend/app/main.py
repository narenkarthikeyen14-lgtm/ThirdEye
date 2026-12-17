"""FastAPI application entry point for the ThirdEye backend."""

from contextlib import asynccontextmanager
import logging
import os
import sys
import threading

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import api_router
from app.core.config import (
    APP_DESCRIPTION,
    APP_TITLE,
    APP_VERSION,
    get_cors_origins,
)
from app.core.database import SessionLocal
from app.services.ai_worker_service import run_worker_loop

logger = logging.getLogger(__name__)


def _should_start_embedded_worker() -> bool:
    """Enable the in-process AI worker in local server runs unless explicitly disabled or under pytest."""
    if "pytest" in sys.modules:
        return False
    flag = os.getenv("THIRDEYE_EMBEDDED_AI_WORKER", "true").strip().lower()
    return flag in {"1", "true", "yes", "on"}


@asynccontextmanager
async def _app_lifespan(_app: FastAPI):
    """Manage background AI worker lifecycle alongside the FastAPI server."""
    stop_event = threading.Event()
    worker_thread: threading.Thread | None = None
    if _should_start_embedded_worker():
        worker_thread = threading.Thread(
            target=run_worker_loop,
            args=(SessionLocal,),
            kwargs={"stop_event": stop_event, "poll_interval_seconds": 2.0},
            name="thirdeye-ai-worker",
            daemon=True,
        )
        worker_thread.start()
        logger.info("Embedded ThirdEye AI worker thread started.")
    try:
        yield
    finally:
        if worker_thread is not None:
            stop_event.set()
            worker_thread.join(timeout=5.0)
            logger.info("Embedded ThirdEye AI worker thread stopped.")


def create_application() -> FastAPI:
    """Create and configure the ThirdEye FastAPI application instance."""
    application = FastAPI(
        title=APP_TITLE,
        version=APP_VERSION,
        description=APP_DESCRIPTION,
        lifespan=_app_lifespan,
    )

    allowed_origins = get_cors_origins()
    allow_credentials = "*" not in allowed_origins

    application.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=allow_credentials,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(
        request: Request,
        exc: Exception,
    ) -> JSONResponse:
        """Return safe JSON errors without exposing stack traces or internal secrets."""
        logger.exception("Unhandled error while serving %s", request.url.path)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "An internal server error occurred."},
        )

    @application.get("/", tags=["System"], status_code=status.HTTP_200_OK)
    def read_root() -> dict[str, str]:
        """Return application name, version, and operational status."""
        return {
            "application": APP_TITLE,
            "version": APP_VERSION,
            "status": "running",
        }

    application.include_router(api_router)
    return application


app = create_application()
