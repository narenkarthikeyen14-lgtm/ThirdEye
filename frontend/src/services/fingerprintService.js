/**
 * Fingerprint Records & Manual Examination Service (FastAPI Backend Integrated).
 *
 * Replaces prototype localStorage/IndexedDB storage with authenticated
 * /api/v1/fingerprints requests via apiClient.js.
 */

import { apiDownloadBlob, apiRequest } from "./apiClient";

export const FINGERPRINT_CATEGORIES = ["Latent", "Patent", "Plastic", "Rolled"];

export const FINGERPRINT_STATUSES = [
  "Pending Examination",
  "Under Examination",
  "Awaiting Review",
  "Reviewed",
];

export const FINGERPRINT_COMPARISON_OUTCOMES = [
  "Consistent Characteristics",
  "Inconclusive",
  "Excluded",
  "Requires Further Examination",
];

export const BIOMETRIC_REVIEW_STATUSES = [
  "Pending Review",
  "Under Review",
  "Reviewed",
];

export const SUPPORTED_FINGERPRINT_IMAGE_EXTENSIONS = ["jpg", "jpeg", "png", "webp", "bmp", "tiff"];
export const SUPPORTED_FINGERPRINT_DOC_EXTENSIONS = ["pdf", "jpg", "jpeg", "png", "txt"];

export function isSupportedFingerprintImage(file) {
  if (!file?.name) return false;
  const ext = file.name.toLowerCase().split(".").pop();
  return SUPPORTED_FINGERPRINT_IMAGE_EXTENSIONS.includes(ext);
}

export function isSupportedFingerprintDoc(file) {
  if (!file?.name) return false;
  const ext = file.name.toLowerCase().split(".").pop();
  return SUPPORTED_FINGERPRINT_DOC_EXTENSIONS.includes(ext);
}

export function normalizeFingerprintRecord(raw) {
  if (!raw) return null;
  return {
    id: raw.id,
    recordCode: raw.record_code,
    caseId: raw.case_id,
    evidenceId: raw.evidence_id ?? null,
    category: raw.category,
    collectionLocation: raw.collection_location,
    collectionDatetime: raw.collection_datetime,
    collectedBy: raw.collected_by,
    description: raw.description,
    storageBackend: raw.storage_backend ?? null,
    hasImage: Boolean(raw.has_image),
    imageSha256: raw.image_sha256 ?? null,
    hasSupportingDoc: Boolean(raw.has_supporting_doc),
    supportingDocSha256: raw.supporting_doc_sha256 ?? null,
    enhancementsJson: raw.enhancements_json ?? null,
    annotationsJson: raw.annotations_json ?? null,
    examinationNotesJson: raw.examination_notes_json ?? null,
    status: raw.status,
    createdById: raw.created_by_id,
    createdAt: raw.created_at,
    updatedAt: raw.updated_at,
    comparisons: Array.isArray(raw.comparisons)
      ? raw.comparisons.map(normalizeFingerprintComparison)
      : [],
  };
}

export function normalizeFingerprintComparison(raw) {
  if (!raw) return null;
  return {
    id: raw.id,
    caseId: raw.case_id,
    recordAId: raw.record_a_id,
    recordBId: raw.record_b_id,
    comparedById: raw.compared_by_id,
    comparisonOutcome: raw.comparison_outcome,
    observations: raw.observations,
    reviewStatus: raw.review_status,
    comparedAt: raw.compared_at,
  };
}

export async function listFingerprints({
  page = 1,
  pageSize = 20,
  caseId = "",
  category = "",
  status = "",
  search = "",
} = {}) {
  const params = new URLSearchParams();
  params.set("page", String(page));
  params.set("page_size", String(pageSize));
  if (caseId) params.set("case_id", caseId);
  if (category) params.set("category", category);
  if (status) params.set("status", status);
  if (search && search.trim()) params.set("search", search.trim());

  const data = await apiRequest(`/fingerprints?${params.toString()}`, {
    method: "GET",
  });
  return {
    items: (data?.items || []).map(normalizeFingerprintRecord),
    total: data?.total ?? 0,
    page: data?.page ?? page,
    pageSize: data?.page_size ?? pageSize,
    totalPages: data?.total_pages ?? 1,
  };
}

export async function getAllFingerprintRecords(filters = {}) {
  const res = await listFingerprints({ pageSize: 100, ...filters });
  return res.items;
}

export async function getFingerprintRecordsByCaseId(caseId) {
  if (!caseId) return [];
  const res = await listFingerprints({ caseId, pageSize: 100 });
  return res.items;
}

export async function getFingerprintRecordsByEvidenceId(evidenceId) {
  if (!evidenceId) return [];
  const res = await listFingerprints({ pageSize: 100 });
  return res.items.filter((r) => r.evidenceId === evidenceId);
}

export async function getTotalFingerprintCount() {
  const res = await listFingerprints({ page: 1, pageSize: 1 });
  return res.total;
}

export async function getFingerprintById(fingerprintId) {
  const data = await apiRequest(`/fingerprints/${fingerprintId}`, {
    method: "GET",
  });
  return normalizeFingerprintRecord(data);
}

export async function createFingerprint({
  caseId,
  evidenceId = null,
  category,
  collectionLocation,
  collectionDatetime,
  collectedBy,
  description,
  enhancementsJson = null,
  annotationsJson = null,
  examinationNotesJson = null,
}) {
  const data = await apiRequest("/fingerprints", {
    method: "POST",
    body: {
      case_id: caseId,
      evidence_id: evidenceId || null,
      category,
      collection_location: collectionLocation,
      collection_datetime: collectionDatetime,
      collected_by: collectedBy,
      description,
      enhancements_json: enhancementsJson,
      annotations_json: annotationsJson,
      examination_notes_json: examinationNotesJson,
    },
  });
  return normalizeFingerprintRecord(data);
}

export async function updateFingerprint(fingerprintId, updates) {
  const body = {};
  if (updates.category !== undefined) body.category = updates.category;
  if (updates.collectionLocation !== undefined) {
    body.collection_location = updates.collectionLocation;
  }
  if (updates.collectedBy !== undefined) body.collected_by = updates.collectedBy;
  if (updates.description !== undefined) body.description = updates.description;
  if (updates.enhancementsJson !== undefined) {
    body.enhancements_json = updates.enhancementsJson;
  }
  if (updates.annotationsJson !== undefined) {
    body.annotations_json = updates.annotationsJson;
  }
  if (updates.examinationNotesJson !== undefined) {
    body.examination_notes_json = updates.examinationNotesJson;
  }
  if (updates.status !== undefined) body.status = updates.status;

  const data = await apiRequest(`/fingerprints/${fingerprintId}`, {
    method: "PATCH",
    body,
  });
  return normalizeFingerprintRecord(data);
}

export async function deleteFingerprint(fingerprintId) {
  return await apiRequest(`/fingerprints/${fingerprintId}`, {
    method: "DELETE",
  });
}

export async function uploadFingerprintImage(fingerprintId, file) {
  const form = new FormData();
  form.append("file", file);
  const data = await apiRequest(`/fingerprints/${fingerprintId}/image`, {
    method: "POST",
    body: form,
  });
  return normalizeFingerprintRecord(data);
}

export async function uploadFingerprintDocument(fingerprintId, file) {
  const form = new FormData();
  form.append("file", file);
  const data = await apiRequest(`/fingerprints/${fingerprintId}/document`, {
    method: "POST",
    body: form,
  });
  return normalizeFingerprintRecord(data);
}

export async function downloadFingerprintImageBlob(fingerprintId) {
  return await apiDownloadBlob(`/fingerprints/${fingerprintId}/image`);
}

export async function downloadFingerprintDocumentBlob(fingerprintId) {
  return await apiDownloadBlob(`/fingerprints/${fingerprintId}/document`);
}

export async function createFingerprintComparison(
  fingerprintId,
  { recordBId, comparisonOutcome, observations, reviewStatus = "Pending Review" }
) {
  const data = await apiRequest(`/fingerprints/${fingerprintId}/comparisons`, {
    method: "POST",
    body: {
      record_b_id: recordBId,
      comparison_outcome: comparisonOutcome,
      observations,
      review_status: reviewStatus,
    },
  });
  return normalizeFingerprintComparison(data);
}

export async function listFingerprintComparisons(fingerprintId) {
  const data = await apiRequest(`/fingerprints/${fingerprintId}/comparisons`, {
    method: "GET",
  });
  return {
    fingerprintId: data?.fingerprint_id || fingerprintId,
    items: (data?.items || []).map(normalizeFingerprintComparison),
    total: data?.total ?? 0,
  };
}
