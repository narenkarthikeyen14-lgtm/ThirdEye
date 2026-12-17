/**
 * DNA Records, Laboratory Reports, Profiles & Manual Comparisons Service
 * (FastAPI Backend Integrated).
 *
 * Replaces prototype localStorage/IndexedDB storage with authenticated
 * /api/v1/dna-records, /api/v1/dna-lab-reports, and /api/v1/dna-comparisons calls.
 */

import { apiDownloadBlob, apiRequest } from "./apiClient";

export const DNA_SAMPLE_TYPES = [
  "Blood",
  "Saliva",
  "Hair",
  "Tissue",
  "Bone",
  "Other",
];

export const DNA_REPORT_STATUSES = [
  "Awaiting Laboratory Results",
  "Report Received",
  "Under Investigator Review",
  "Reviewed",
];

export const DNA_PROFILE_TYPES = [
  "Autosomal STR",
  "Y-STR",
  "Mitochondrial DNA (mtDNA)",
  "X-STR",
  "Other Validated Assay",
];

export const DNA_COMPARISON_OUTCOMES = [
  "Consistent Profile Summary",
  "Inconclusive",
  "Excluded",
  "Requires Lab Confirmation",
];

export const BIOMETRIC_REVIEW_STATUSES = [
  "Pending Review",
  "Under Review",
  "Reviewed",
];

export function normalizeDnaLabReport(raw) {
  if (!raw) return null;
  return {
    id: raw.id,
    dnaRecordId: raw.dna_record_id,
    caseId: raw.case_id,
    reportTitle: raw.report_title,
    laboratoryName: raw.laboratory_name,
    laboratoryRefNumber: raw.laboratory_ref_number ?? null,
    originalFilename: raw.original_filename,
    mimeType: raw.mime_type,
    fileSizeBytes: raw.file_size_bytes,
    sha256Hash: raw.sha256_hash,
    storageBackend: raw.storage_backend,
    uploadedById: raw.uploaded_by_id,
    uploadedAt: raw.uploaded_at,
  };
}

export function normalizeDnaProfile(raw) {
  if (!raw) return null;
  return {
    id: raw.id,
    dnaRecordId: raw.dna_record_id,
    labReportId: raw.lab_report_id ?? null,
    caseId: raw.case_id,
    profileLabel: raw.profile_label,
    profileType: raw.profile_type,
    laboratoryRefNumber: raw.laboratory_ref_number ?? null,
    examinerSummary: raw.examiner_summary,
    reviewStatus: raw.review_status,
    createdById: raw.created_by_id,
    createdAt: raw.created_at,
    updatedAt: raw.updated_at,
  };
}

export function normalizeDnaComparison(raw) {
  if (!raw) return null;
  return {
    id: raw.id,
    caseId: raw.case_id,
    profileAId: raw.profile_a_id,
    profileBId: raw.profile_b_id,
    comparedById: raw.compared_by_id,
    comparisonOutcome: raw.comparison_outcome,
    observations: raw.observations,
    reviewStatus: raw.review_status,
    comparedAt: raw.compared_at,
  };
}

export function normalizeDnaRecord(raw) {
  if (!raw) return null;
  return {
    id: raw.id,
    recordCode: raw.record_code,
    caseId: raw.case_id,
    evidenceId: raw.evidence_id ?? null,
    sampleType: raw.sample_type,
    collectionLocation: raw.collection_location,
    collectionDatetime: raw.collection_datetime,
    collectedBy: raw.collected_by,
    laboratoryName: raw.laboratory_name,
    laboratoryRefNumber: raw.laboratory_ref_number ?? null,
    description: raw.description,
    reportStatus: raw.report_status,
    createdById: raw.created_by_id,
    createdAt: raw.created_at,
    updatedAt: raw.updated_at,
    labReports: Array.isArray(raw.lab_reports)
      ? raw.lab_reports.map(normalizeDnaLabReport)
      : [],
    profiles: Array.isArray(raw.profiles)
      ? raw.profiles.map(normalizeDnaProfile)
      : [],
  };
}

export async function listDnaRecords({
  page = 1,
  pageSize = 20,
  caseId = "",
  sampleType = "",
  reportStatus = "",
  search = "",
} = {}) {
  const params = new URLSearchParams();
  params.set("page", String(page));
  params.set("page_size", String(pageSize));
  if (caseId) params.set("case_id", caseId);
  if (sampleType) params.set("sample_type", sampleType);
  if (reportStatus) params.set("report_status", reportStatus);
  if (search && search.trim()) params.set("search", search.trim());

  const data = await apiRequest(`/dna-records?${params.toString()}`, {
    method: "GET",
  });
  return {
    items: (data?.items || []).map(normalizeDnaRecord),
    total: data?.total ?? 0,
    page: data?.page ?? page,
    pageSize: data?.page_size ?? pageSize,
    totalPages: data?.total_pages ?? 1,
  };
}

export async function getAllDnaRecords(filters = {}) {
  const res = await listDnaRecords({ pageSize: 100, ...filters });
  return res.items;
}

export async function getDnaRecordsByCaseId(caseId) {
  if (!caseId) return [];
  const res = await listDnaRecords({ caseId, pageSize: 100 });
  return res.items;
}

export async function getDnaRecordsByEvidenceId(evidenceId) {
  if (!evidenceId) return [];
  const res = await listDnaRecords({ pageSize: 100 });
  return res.items.filter((r) => r.evidenceId === evidenceId);
}

export async function getTotalDnaCount() {
  const res = await listDnaRecords({ page: 1, pageSize: 1 });
  return res.total;
}

export async function getDnaRecordById(dnaId) {
  const data = await apiRequest(`/dna-records/${dnaId}`, { method: "GET" });
  return normalizeDnaRecord(data);
}

export async function createDnaRecord({
  caseId,
  evidenceId = null,
  sampleType,
  collectionLocation,
  collectionDatetime,
  collectedBy,
  laboratoryName,
  laboratoryRefNumber = null,
  description,
}) {
  const data = await apiRequest("/dna-records", {
    method: "POST",
    body: {
      case_id: caseId,
      evidence_id: evidenceId || null,
      sample_type: sampleType,
      collection_location: collectionLocation,
      collection_datetime: collectionDatetime,
      collected_by: collectedBy,
      laboratory_name: laboratoryName,
      laboratory_ref_number: laboratoryRefNumber || null,
      description,
    },
  });
  return normalizeDnaRecord(data);
}

export async function updateDnaRecord(dnaId, updates) {
  const body = {};
  if (updates.sampleType !== undefined) body.sample_type = updates.sampleType;
  if (updates.collectionLocation !== undefined) {
    body.collection_location = updates.collectionLocation;
  }
  if (updates.collectedBy !== undefined) body.collected_by = updates.collectedBy;
  if (updates.laboratoryName !== undefined) {
    body.laboratory_name = updates.laboratoryName;
  }
  if (updates.laboratoryRefNumber !== undefined) {
    body.laboratory_ref_number = updates.laboratoryRefNumber;
  }
  if (updates.description !== undefined) body.description = updates.description;
  if (updates.reportStatus !== undefined) {
    body.report_status = updates.reportStatus;
  }
  const data = await apiRequest(`/dna-records/${dnaId}`, {
    method: "PATCH",
    body,
  });
  return normalizeDnaRecord(data);
}

export async function deleteDnaRecord(dnaId) {
  return await apiRequest(`/dna-records/${dnaId}`, { method: "DELETE" });
}

export async function uploadDnaLabReport(
  dnaId,
  { reportTitle, laboratoryName, laboratoryRefNumber = null, file }
) {
  const form = new FormData();
  form.append("report_title", reportTitle);
  form.append("laboratory_name", laboratoryName);
  if (laboratoryRefNumber) {
    form.append("laboratory_ref_number", laboratoryRefNumber);
  }
  form.append("file", file);

  const data = await apiRequest(`/dna-records/${dnaId}/lab-reports`, {
    method: "POST",
    body: form,
  });
  return normalizeDnaLabReport(data);
}

export async function listDnaLabReports(dnaId) {
  const data = await apiRequest(`/dna-records/${dnaId}/lab-reports`, {
    method: "GET",
  });
  return {
    dnaRecordId: data?.dna_record_id || dnaId,
    items: (data?.items || []).map(normalizeDnaLabReport),
    total: data?.total ?? 0,
  };
}

export async function downloadDnaLabReportBlob(reportId) {
  return await apiDownloadBlob(`/dna-lab-reports/${reportId}/download`);
}

export async function createDnaProfile(
  dnaId,
  {
    labReportId = null,
    profileLabel,
    profileType,
    laboratoryRefNumber = null,
    examinerSummary,
  }
) {
  const data = await apiRequest(`/dna-records/${dnaId}/profiles`, {
    method: "POST",
    body: {
      lab_report_id: labReportId || null,
      profile_label: profileLabel,
      profile_type: profileType,
      laboratory_ref_number: laboratoryRefNumber || null,
      examiner_summary: examinerSummary,
    },
  });
  return normalizeDnaProfile(data);
}

export async function listDnaProfiles(dnaId) {
  const data = await apiRequest(`/dna-records/${dnaId}/profiles`, {
    method: "GET",
  });
  return {
    dnaRecordId: data?.dna_record_id || dnaId,
    items: (data?.items || []).map(normalizeDnaProfile),
    total: data?.total ?? 0,
  };
}

export async function createDnaManualComparison({
  profileAId,
  profileBId,
  comparisonOutcome,
  observations,
  reviewStatus = "Pending Review",
}) {
  const data = await apiRequest("/dna-comparisons", {
    method: "POST",
    body: {
      profile_a_id: profileAId,
      profile_b_id: profileBId,
      comparison_outcome: comparisonOutcome,
      observations,
      review_status: reviewStatus,
    },
  });
  return normalizeDnaComparison(data);
}

export async function listDnaComparisons(dnaId) {
  const data = await apiRequest(`/dna-records/${dnaId}/comparisons`, {
    method: "GET",
  });
  return {
    dnaRecordId: data?.dna_record_id || dnaId,
    items: (data?.items || []).map(normalizeDnaComparison),
    total: data?.total ?? 0,
  };
}
