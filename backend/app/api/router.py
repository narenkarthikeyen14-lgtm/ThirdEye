"""Central versioned API router for ThirdEye backend."""

from fastapi import APIRouter

from app.api.routes import (
    analyses_router,
    audit_router,
    auth_router,
    cases_router,
    correlations_router,
    derivatives_router,
    dna_comparisons_router,
    dna_lab_reports_router,
    dna_records_router,
    evidence_router,
    fingerprints_router,
    health_router,
    insights_router,
    reports_router,
    tasks_router,
    timeline_router,
)
from app.core.config import API_V1_PREFIX

api_router = APIRouter(prefix=API_V1_PREFIX)
api_router.include_router(health_router)
api_router.include_router(auth_router)
api_router.include_router(cases_router)
api_router.include_router(correlations_router)
api_router.include_router(audit_router)
api_router.include_router(evidence_router)
api_router.include_router(analyses_router)
api_router.include_router(derivatives_router)
api_router.include_router(fingerprints_router)
api_router.include_router(dna_records_router)
api_router.include_router(dna_lab_reports_router)
api_router.include_router(dna_comparisons_router)
api_router.include_router(tasks_router)
api_router.include_router(timeline_router)
api_router.include_router(insights_router)
api_router.include_router(reports_router)
