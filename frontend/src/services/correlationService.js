/**
 * Evidence Correlation Engine & Review Service (FastAPI Backend Integrated).
 *
 * Replaces prototype localStorage correlation storage with authenticated
 * /api/v1/correlations requests via apiClient.js.
 */

import { apiRequest } from "./apiClient";

export const CORRELATION_ENTITY_TYPES = [
  "EVIDENCE_ITEM",
  "AI_ANALYSIS",
  "ANALYSIS_DERIVATIVE",
  "FINGERPRINT_RECORD",
  "DNA_RECORD",
];

export const CORRELATION_ORIGINS = [
  "SYSTEM_SUGGESTED",
  "INVESTIGATOR_CREATED",
];

export const CORRELATION_REVIEW_DECISIONS = [
  "ACCEPTED",
  "REJECTED",
  "NEEDS_MORE_INFORMATION",
];

export function normalizeCorrelationReview(raw) {
  if (!raw) return null;
  return {
    id: raw.id,
    correlationId: raw.correlation_id,
    caseId: raw.case_id,
    reviewerId: raw.reviewer_id,
    reviewDecision: raw.review_decision,
    rationale: raw.rationale,
    reviewedAt: raw.reviewed_at,
  };
}

export function normalizeCorrelationRecord(raw) {
  if (!raw) return null;
  return {
    id: raw.id,
    correlationCode: raw.correlation_code,
    caseId: raw.case_id,
    sourceEntityType: raw.source_entity_type,
    sourceEntityId: raw.source_entity_id,
    targetEntityType: raw.target_entity_type,
    targetEntityId: raw.target_entity_id,
    correlationType: raw.correlation_type,
    sourceOrigin: raw.source_origin,
    rationale: raw.rationale,
    confidenceScore: raw.confidence_score ?? null,
    confidenceNote:
      raw.confidence_note ||
      "Uncalibrated indicator score only; never a probability or proof of guilt.",
    latestReviewDecision: raw.latest_review_decision ?? null,
    createdById: raw.created_by_id,
    createdAt: raw.created_at,
    updatedAt: raw.updated_at,
    reviews: Array.isArray(raw.reviews)
      ? raw.reviews.map(normalizeCorrelationReview)
      : [],
  };
}

export async function listCorrelations({
  caseId = "",
  correlationType = "",
  sourceOrigin = "",
  reviewDecision = "",
  page = 1,
  pageSize = 20,
} = {}) {
  const params = new URLSearchParams();
  params.set("page", String(page));
  params.set("page_size", String(pageSize));
  if (caseId) params.set("case_id", caseId);
  if (correlationType) params.set("correlation_type", correlationType);
  if (sourceOrigin) params.set("source_origin", sourceOrigin);
  if (reviewDecision) params.set("review_decision", reviewDecision);

  const data = await apiRequest(`/correlations?${params.toString()}`, {
    method: "GET",
  });
  return {
    items: (data?.items || []).map(normalizeCorrelationRecord),
    total: data?.total ?? 0,
    page: data?.page ?? page,
    pageSize: data?.page_size ?? pageSize,
    totalPages: data?.total_pages ?? 1,
  };
}

export async function getCorrelationById(correlationId) {
  const data = await apiRequest(`/correlations/${correlationId}`, {
    method: "GET",
  });
  return normalizeCorrelationRecord(data);
}

export async function createCorrelation({
  caseId,
  sourceEntityType,
  sourceEntityId,
  targetEntityType,
  targetEntityId,
  correlationType,
  rationale,
  confidenceScore = null,
}) {
  const data = await apiRequest("/correlations", {
    method: "POST",
    body: {
      case_id: caseId,
      source_entity_type: sourceEntityType,
      source_entity_id: sourceEntityId,
      target_entity_type: targetEntityType,
      target_entity_id: targetEntityId,
      correlation_type: correlationType,
      rationale,
      confidence_score:
        confidenceScore !== "" &&
        confidenceScore !== null &&
        confidenceScore !== undefined
          ? Number(confidenceScore)
          : null,
    },
  });
  return normalizeCorrelationRecord(data);
}

export async function updateCorrelation(correlationId, updates) {
  const body = {};
  if (updates.correlationType !== undefined) {
    body.correlation_type = updates.correlationType;
  }
  if (updates.rationale !== undefined) body.rationale = updates.rationale;
  if (updates.confidenceScore !== undefined) {
    body.confidence_score = updates.confidenceScore;
  }
  const data = await apiRequest(`/correlations/${correlationId}`, {
    method: "PATCH",
    body,
  });
  return normalizeCorrelationRecord(data);
}

export async function deleteCorrelation(correlationId) {
  return await apiRequest(`/correlations/${correlationId}`, {
    method: "DELETE",
  });
}

export async function createCorrelationReview(
  correlationId,
  { reviewDecision, rationale }
) {
  const data = await apiRequest(`/correlations/${correlationId}/reviews`, {
    method: "POST",
    body: {
      review_decision: reviewDecision,
      rationale,
    },
  });
  return normalizeCorrelationReview(data);
}

export async function listCorrelationReviews(correlationId) {
  const data = await apiRequest(`/correlations/${correlationId}/reviews`, {
    method: "GET",
  });
  return {
    correlationId: data?.correlation_id || correlationId,
    items: (data?.items || []).map(normalizeCorrelationReview),
    total: data?.total ?? 0,
  };
}

export async function getGlobalCorrelationMetrics() {
  const [allRes, pendingRes, acceptedRes] = await Promise.all([
    listCorrelations({ page: 1, pageSize: 1 }),
    listCorrelations({ reviewDecision: "UNREVIEWED", page: 1, pageSize: 1 }),
    listCorrelations({ reviewDecision: "ACCEPTED", page: 1, pageSize: 1 }),
  ]);
  return {
    totalRelationships: allRes.total,
    pendingReviews: pendingRes.total,
    verifiedRelationships: acceptedRes.total,
  };
}

export async function getCaseCorrelationSummary(caseId) {
  if (!caseId) {
    return {
      totalRelationships: 0,
      pendingReviews: 0,
      verifiedRelationships: 0,
      items: [],
    };
  }
  const res = await listCorrelations({ caseId, page: 1, pageSize: 100 });
  const items = res.items || [];
  return {
    totalRelationships: res.total,
    pendingReviews: items.filter((i) => !i.latestReviewDecision).length,
    verifiedRelationships: items.filter(
      (i) => i.latestReviewDecision === "ACCEPTED"
    ).length,
    items,
  };
}
