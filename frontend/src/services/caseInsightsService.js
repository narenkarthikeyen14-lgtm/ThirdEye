/**
 * Case Insights Snapshot Service (FastAPI Backend Integrated).
 *
 * Replaces prototype localStorage insights with authenticated
 * /api/v1/cases/{case_id}/insights requests via apiClient.js.
 */

import { apiRequest } from "./apiClient";

export const INSIGHT_CATEGORIES = [
  "CASE_COMPLETENESS",
  "EVIDENCE_PATTERN",
  "INVESTIGATION_GAP",
  "SYSTEM_SUGGESTION",
  "INVESTIGATOR_NOTE",
];

export const INSIGHT_ORIGINS = ["SYSTEM_GENERATED", "INVESTIGATOR_AUTHORED"];

export function normalizeInsightRecord(raw) {
  if (!raw) return null;
  return {
    id: raw.id,
    caseId: raw.case_id,
    insightCategory: raw.insight_category,
    sourceOrigin: raw.source_origin,
    insightDataJson: raw.insight_data_json || {},
    provenanceJson: raw.provenance_json || {},
    uncertaintyStatement: raw.uncertainty_statement,
    createdById: raw.created_by_id,
    createdAt: raw.created_at,
  };
}

export async function listCaseInsights(
  caseId,
  { insightCategory = "", sourceOrigin = "", page = 1, pageSize = 20 } = {}
) {
  if (!caseId) {
    return { caseId: "", items: [], total: 0, page: 1, pageSize, totalPages: 1 };
  }
  const params = new URLSearchParams();
  params.set("page", String(page));
  params.set("page_size", String(pageSize));
  if (insightCategory) params.set("insight_category", insightCategory);
  if (sourceOrigin) params.set("source_origin", sourceOrigin);

  const data = await apiRequest(
    `/cases/${caseId}/insights?${params.toString()}`,
    { method: "GET" }
  );
  return {
    caseId: data?.case_id || caseId,
    items: (data?.items || []).map(normalizeInsightRecord),
    total: data?.total ?? 0,
    page: data?.page ?? page,
    pageSize: data?.page_size ?? pageSize,
    totalPages: data?.total_pages ?? 1,
  };
}

export async function getCaseInsight(caseId, insightId) {
  const data = await apiRequest(`/cases/${caseId}/insights/${insightId}`, {
    method: "GET",
  });
  return normalizeInsightRecord(data);
}

export async function createInvestigatorInsight(
  caseId,
  {
    insightCategory,
    insightDataJson,
    uncertaintyStatement,
    provenanceJson = {},
  }
) {
  const data = await apiRequest(`/cases/${caseId}/insights`, {
    method: "POST",
    body: {
      insight_category: insightCategory,
      insight_data_json: insightDataJson,
      uncertainty_statement: uncertaintyStatement,
      provenance_json: provenanceJson,
    },
  });
  return normalizeInsightRecord(data);
}

export async function generateSystemInsight(caseId) {
  const data = await apiRequest(`/cases/${caseId}/insights/generate`, {
    method: "POST",
  });
  return normalizeInsightRecord(data);
}

export async function getLatestCaseInsightSummary(caseId) {
  if (!caseId) return null;
  const res = await listCaseInsights(caseId, { page: 1, pageSize: 1 });
  return res.items[0] || null;
}

export async function getGlobalInsightsSummary() {
  return {
    casesCount: 0,
    reviewedCases: 0,
    totalFindings: 0,
  };
}
