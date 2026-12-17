/**
 * Shared FastAPI client for Image Analysis, CCTV Video Intelligence,
 * Derivatives, and Human Analysis Reviews.
 *
 * Uses backend UUIDs and exact /api/v1/analyses & /api/v1/derivatives contracts.
 */

import { apiDownloadBlob, apiRequest } from "./apiClient";

export const ANALYSIS_REVIEW_OUTCOMES = [
  "Accepted",
  "Rejected",
  "Requires Further Analysis",
  "Reviewed",
];

export const ANALYSIS_REVIEW_STATUSES = [
  "Pending Review",
  "Under Review",
  "Reviewed",
];

export function normalizeAnalysisRecord(raw) {
  if (!raw) return null;
  return {
    id: raw.id,
    analysisCode: raw.analysis_code,
    modality: raw.modality,
    caseId: raw.case_id,
    evidenceId: raw.evidence_id,
    sourceFilename: raw.source_filename,
    sourceSha256: raw.source_sha256,
    fileSizeBytes: raw.file_size_bytes,
    durationSeconds: raw.duration_seconds ?? null,
    dimensionsJson: raw.dimensions_json ?? null,
    roiJson: raw.roi_json ?? null,
    enhancementsJson: raw.enhancements_json ?? null,
    aiInferenceMode: raw.ai_inference_mode,
    modelVersion: raw.model_version ?? null,
    processingStatus: raw.processing_status,
    reviewStatus: raw.review_status,
    preliminaryResultsJson: raw.preliminary_results_json ?? null,
    createdById: raw.created_by_id,
    createdAt: raw.created_at,
    updatedAt: raw.updated_at,
  };
}

export function normalizeDerivativeRecord(raw) {
  if (!raw) return null;
  return {
    id: raw.id,
    analysisId: raw.analysis_id,
    derivativeType: raw.derivative_type,
    frameCode: raw.frame_code ?? null,
    timestampSeconds: raw.timestamp_seconds ?? null,
    timestampFormatted: raw.timestamp_formatted ?? null,
    eventCategory: raw.event_category ?? null,
    storageBackend: raw.storage_backend ?? null,
    sha256Hash: raw.sha256_hash ?? null,
    fileSizeBytes: raw.file_size_bytes ?? null,
    mimeType: raw.mime_type ?? null,
    note: raw.note ?? null,
    sourceOrigin: raw.source_origin,
    reviewStatus: raw.review_status,
    createdAt: raw.created_at,
    updatedAt: raw.updated_at,
  };
}

export function normalizeAnalysisReview(raw) {
  if (!raw) return null;
  return {
    id: raw.id,
    analysisId: raw.analysis_id,
    reviewerId: raw.reviewer_id,
    reviewStatus: raw.review_status,
    observations: raw.observations ?? "",
    comments: raw.comments ?? "",
    reviewedAt: raw.reviewed_at,
  };
}

export async function createImageAnalysis({
  caseId,
  evidenceId,
  dimensions = null,
  roi = null,
  enhancements = null,
  aiInferenceMode = "AI_ENGINE_PRELIMINARY",
  modelVersion = null,
}) {
  const data = await apiRequest("/analyses/image", {
    method: "POST",
    body: {
      case_id: caseId,
      evidence_id: evidenceId,
      dimensions_json: dimensions,
      roi_json: roi,
      enhancements_json: enhancements,
      ai_inference_mode: aiInferenceMode,
      model_version: modelVersion || null,
    },
  });
  return normalizeAnalysisRecord(data);
}

export async function createVideoAnalysis({
  caseId,
  evidenceId,
  durationSeconds = null,
  dimensions = null,
  roi = null,
  enhancements = null,
  aiInferenceMode = "AI_ENGINE_PRELIMINARY",
  modelVersion = null,
}) {
  const data = await apiRequest("/analyses/video", {
    method: "POST",
    body: {
      case_id: caseId,
      evidence_id: evidenceId,
      duration_seconds: durationSeconds,
      dimensions_json: dimensions,
      roi_json: roi,
      enhancements_json: enhancements,
      ai_inference_mode: aiInferenceMode,
      model_version: modelVersion || null,
    },
  });
  return normalizeAnalysisRecord(data);
}

export async function listAnalyses({
  page = 1,
  pageSize = 20,
  caseId = "",
  evidenceId = "",
  modality = "",
  processingStatus = "",
  reviewStatus = "",
  search = "",
} = {}) {
  const params = new URLSearchParams();
  params.set("page", String(page));
  params.set("page_size", String(pageSize));
  if (caseId) params.set("case_id", caseId);
  if (evidenceId) params.set("evidence_id", evidenceId);
  if (modality) params.set("modality", modality);
  if (processingStatus) params.set("processing_status", processingStatus);
  if (reviewStatus) params.set("review_status", reviewStatus);
  if (search && search.trim()) params.set("search", search.trim());

  const data = await apiRequest(`/analyses?${params.toString()}`, { method: "GET" });
  return {
    items: (data?.items || []).map(normalizeAnalysisRecord),
    total: data?.total ?? 0,
    page: data?.page ?? page,
    pageSize: data?.page_size ?? pageSize,
    totalPages: data?.total_pages ?? 1,
  };
}

export async function listPendingAnalysisReviews({
  page = 1,
  pageSize = 20,
  modality = "",
} = {}) {
  const params = new URLSearchParams();
  params.set("page", String(page));
  params.set("page_size", String(pageSize));
  if (modality) params.set("modality", modality);

  const data = await apiRequest(`/analyses/pending-reviews?${params.toString()}`, {
    method: "GET",
  });
  return {
    items: (data?.items || []).map(normalizeAnalysisRecord),
    total: data?.total ?? 0,
    page: data?.page ?? page,
    pageSize: data?.page_size ?? pageSize,
    totalPages: data?.total_pages ?? 1,
  };
}

export async function getAnalysis(analysisId) {
  const data = await apiRequest(`/analyses/${analysisId}`, { method: "GET" });
  return normalizeAnalysisRecord(data);
}

export async function getAnalysisStatus(analysisId) {
  const data = await apiRequest(`/analyses/${analysisId}/status`, { method: "GET" });
  return {
    id: data.id,
    analysisCode: data.analysis_code,
    modality: data.modality,
    processingStatus: data.processing_status,
    reviewStatus: data.review_status,
    hasError: Boolean(data.has_error),
    errorSummary: data.error_summary ?? null,
    updatedAt: data.updated_at,
  };
}

export async function updateAnalysisMetadata(
  analysisId,
  { dimensions = null, roi = null, enhancements = null, modelVersion = null }
) {
  const data = await apiRequest(`/analyses/${analysisId}`, {
    method: "PATCH",
    body: {
      dimensions_json: dimensions,
      roi_json: roi,
      enhancements_json: enhancements,
      model_version: modelVersion,
    },
  });
  return normalizeAnalysisRecord(data);
}

export async function deleteAnalysis(analysisId) {
  return await apiRequest(`/analyses/${analysisId}`, { method: "DELETE" });
}

export async function createDerivative(
  analysisId,
  {
    derivativeType,
    sourceOrigin,
    frameCode = null,
    timestampSeconds = null,
    timestampFormatted = null,
    eventCategory = null,
    note = null,
    file = null,
  }
) {
  const form = new FormData();
  form.append("derivative_type", derivativeType);
  form.append("source_origin", sourceOrigin);
  if (frameCode) form.append("frame_code", frameCode);
  if (timestampSeconds !== null && timestampSeconds !== undefined) {
    form.append("timestamp_seconds", String(timestampSeconds));
  }
  if (timestampFormatted) form.append("timestamp_formatted", timestampFormatted);
  if (eventCategory) form.append("event_category", eventCategory);
  if (note) form.append("note", note);
  if (file) form.append("file", file);

  const data = await apiRequest(`/analyses/${analysisId}/derivatives`, {
    method: "POST",
    body: form,
  });
  return normalizeDerivativeRecord(data);
}

export async function listDerivatives(analysisId) {
  const data = await apiRequest(`/analyses/${analysisId}/derivatives`, {
    method: "GET",
  });
  return {
    analysisId: data?.analysis_id || analysisId,
    items: (data?.items || []).map(normalizeDerivativeRecord),
    total: data?.total ?? 0,
  };
}

export async function getDerivative(derivativeId) {
  const data = await apiRequest(`/derivatives/${derivativeId}`, { method: "GET" });
  return normalizeDerivativeRecord(data);
}

export async function downloadDerivativeBlob(derivativeId) {
  return await apiDownloadBlob(`/derivatives/${derivativeId}/download`);
}

export async function verifyDerivative(derivativeId) {
  const data = await apiRequest(`/derivatives/${derivativeId}/verify`, {
    method: "POST",
  });
  return {
    derivativeId: data.derivative_id,
    analysisId: data.analysis_id,
    integrityStatus: data.integrity_status,
    expectedSha256: data.expected_sha256,
    computedSha256: data.computed_sha256 ?? null,
    expectedSizeBytes: data.expected_size_bytes,
    computedSizeBytes: data.computed_size_bytes ?? null,
    verifiedAt: data.verified_at,
  };
}

export async function createAnalysisReview(
  analysisId,
  { reviewStatus, observations = null, comments = null }
) {
  const data = await apiRequest(`/analyses/${analysisId}/reviews`, {
    method: "POST",
    body: {
      review_status: reviewStatus,
      observations: observations || null,
      comments: comments || null,
    },
  });
  return normalizeAnalysisReview(data);
}

export async function listAnalysisReviews(analysisId) {
  const data = await apiRequest(`/analyses/${analysisId}/reviews`, {
    method: "GET",
  });
  return {
    analysisId: data?.analysis_id || analysisId,
    items: (data?.items || []).map(normalizeAnalysisReview),
    total: data?.total ?? 0,
  };
}
