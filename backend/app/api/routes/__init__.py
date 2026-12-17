"""Route modules registry for ThirdEye API."""

from app.api.routes.analyses import derivatives_router, router as analyses_router
from app.api.routes.audit import router as audit_router
from app.api.routes.auth import router as auth_router
from app.api.routes.cases import router as cases_router
from app.api.routes.correlations import router as correlations_router
from app.api.routes.dna_records import (
    dna_comparisons_router,
    dna_lab_reports_router,
    router as dna_records_router,
)
from app.api.routes.evidence import router as evidence_router
from app.api.routes.fingerprints import router as fingerprints_router
from app.api.routes.health import router as health_router
from app.api.routes.insights import router as insights_router
from app.api.routes.reports import router as reports_router
from app.api.routes.tasks import router as tasks_router
from app.api.routes.timeline import router as timeline_router

__all__ = [
    "analyses_router",
    "audit_router",
    "auth_router",
    "cases_router",
    "correlations_router",
    "derivatives_router",
    "dna_comparisons_router",
    "dna_lab_reports_router",
    "dna_records_router",
    "evidence_router",
    "fingerprints_router",
    "health_router",
    "insights_router",
    "reports_router",
    "tasks_router",
    "timeline_router",
]
