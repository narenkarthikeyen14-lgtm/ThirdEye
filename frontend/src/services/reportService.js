/**
 * Investigation Reports, Immutable Versions, Reviews & Export Service
 * (FastAPI Backend Integrated).
 *
 * Replaces prototype localStorage reports with authenticated
 * /api/v1/investigation-reports requests via apiClient.js.
 */

import { apiDownloadBlob, apiRequest } from "./apiClient";

export const REPORT_TEMPLATES = [
  {
    id: "COMPREHENSIVE_FORENSIC",
    name: "Comprehensive Forensic Investigation Report",
    description: "Full 22-section forensic dossier across all case modules.",
  },
  {
    id: "CRIME_SCENE_IMAGE",
    name: "Crime Scene Image Analysis Report",
    description: "Focused crime scene photography and AI image inspection.",
  },
  {
    id: "CCTV_VIDEO_INTELLIGENCE",
    name: "CCTV Video Intelligence Report",
    description: "CCTV tracking summaries, frames, and timeline observations.",
  },
  {
    id: "EVIDENCE_AUTHENTICITY",
    name: "Digital Evidence Authenticity Report",
    description: "Deterministic ELA, noise residual, and metadata indicators.",
  },
  {
    id: "FINGERPRINT_EXAMINATION",
    name: "Fingerprint Examination Report",
    description: "Case-scoped fingerprint records and manual comparison history.",
  },
  {
    id: "DNA_LAB_SUMMARY",
    name: "DNA Laboratory Summary Report",
    description: "Biological sample records, lab reports, and profile summaries.",
  },
  {
    id: "CORRELATION_INVESTIGATION_SUMMARY",
    name: "Correlation & Investigation Summary Report",
    description: "Cross-evidence correlations, timeline, tasks, and insights.",
  },
];

export const REPORT_STATUSES = [
  "DRAFT",
  "SUBMITTED",
  "APPROVED",
  "CHANGES_REQUESTED",
];

export const REPORT_REVIEW_DECISIONS = ["APPROVED", "CHANGES_REQUESTED"];

export function normalizeReportVersion(raw) {
  if (!raw) return null;
  return {
    id: raw.id,
    reportId: raw.report_id,
    caseId: raw.case_id,
    versionNumber: raw.version_number,
    contentJson: raw.content_json || {},
    hasArtifact: Boolean(raw.has_artifact),
    artifactSha256: raw.artifact_sha256 ?? null,
    createdById: raw.created_by_id,
    createdAt: raw.created_at,
  };
}

export function normalizeReportReview(raw) {
  if (!raw) return null;
  return {
    id: raw.id,
    reportId: raw.report_id,
    caseId: raw.case_id,
    versionId: raw.version_id,
    reviewerId: raw.reviewer_id,
    reviewDecision: raw.review_decision,
    rationale: raw.rationale,
    reviewedAt: raw.reviewed_at,
  };
}

export function normalizeReport(raw) {
  if (!raw) return null;
  return {
    id: raw.id,
    reportCode: raw.report_code,
    caseId: raw.case_id,
    title: raw.title,
    status: raw.status,
    latestVersionNumber: raw.latest_version_number ?? 1,
    createdById: raw.created_by_id,
    createdAt: raw.created_at,
    updatedAt: raw.updated_at,
    versions: Array.isArray(raw.versions)
      ? raw.versions.map(normalizeReportVersion)
      : [],
    reviews: Array.isArray(raw.reviews)
      ? raw.reviews.map(normalizeReportReview)
      : [],
  };
}

export async function listReports({
  caseId = "",
  status = "",
  page = 1,
  pageSize = 20,
} = {}) {
  const params = new URLSearchParams();
  params.set("page", String(page));
  params.set("page_size", String(pageSize));
  if (caseId) params.set("case_id", caseId);
  if (status) params.set("status", status);

  const data = await apiRequest(`/investigation-reports?${params.toString()}`, {
    method: "GET",
  });
  return {
    items: (data?.items || []).map(normalizeReport),
    total: data?.total ?? 0,
    page: data?.page ?? page,
    pageSize: data?.page_size ?? pageSize,
    totalPages: data?.total_pages ?? 1,
  };
}

export async function getReportsByCaseId(caseId) {
  if (!caseId) return [];
  const res = await listReports({ caseId, page: 1, pageSize: 100 });
  return res.items;
}

export async function getReportById(reportId) {
  const data = await apiRequest(`/investigation-reports/${reportId}`, {
    method: "GET",
  });
  return normalizeReport(data);
}

export async function createReport({
  caseId,
  title,
  templateId = "COMPREHENSIVE_FORENSIC",
  investigatorSections = null,
  initialContentJson = {},
  persistArtifact = true,
}) {
  const data = await apiRequest("/investigation-reports", {
    method: "POST",
    body: {
      case_id: caseId,
      title,
      template_id: templateId,
      investigator_sections: investigatorSections,
      initial_content_json: initialContentJson,
      persist_artifact: Boolean(persistArtifact),
    },
  });
  return normalizeReport(data);
}

export async function updateReportDraft(reportId, { title }) {
  const data = await apiRequest(`/investigation-reports/${reportId}`, {
    method: "PATCH",
    body: { title },
  });
  return normalizeReport(data);
}

export async function deleteReport(reportId) {
  return await apiRequest(`/investigation-reports/${reportId}`, {
    method: "DELETE",
  });
}

export async function createReportVersion(
  reportId,
  {
    templateId = "COMPREHENSIVE_FORENSIC",
    investigatorSections = null,
    contentJson = {},
    includeCaseSummary = true,
    persistArtifact = true,
  }
) {
  const data = await apiRequest(`/investigation-reports/${reportId}/versions`, {
    method: "POST",
    body: {
      template_id: templateId,
      investigator_sections: investigatorSections,
      content_json: contentJson,
      include_case_summary: Boolean(includeCaseSummary),
      persist_artifact: Boolean(persistArtifact),
    },
  });
  return normalizeReportVersion(data);
}

export async function listReportVersions(reportId) {
  const data = await apiRequest(`/investigation-reports/${reportId}/versions`, {
    method: "GET",
  });
  return {
    reportId: data?.report_id || reportId,
    items: (data?.items || []).map(normalizeReportVersion),
    total: data?.total ?? 0,
  };
}

export async function submitReport(reportId) {
  const data = await apiRequest(`/investigation-reports/${reportId}/submit`, {
    method: "POST",
  });
  return normalizeReport(data);
}

export async function reviewReport(
  reportId,
  { versionId, reviewDecision, rationale }
) {
  const data = await apiRequest(`/investigation-reports/${reportId}/reviews`, {
    method: "POST",
    body: {
      version_id: versionId,
      review_decision: reviewDecision,
      rationale,
    },
  });
  return normalizeReportReview(data);
}

export async function exportReportVersion(reportId, versionId, format = "json") {
  const data = await apiRequest(
    `/investigation-reports/${reportId}/versions/${versionId}/export?format=${encodeURIComponent(
      format
    )}`,
    { method: "GET" }
  );
  return {
    reportId: data.report_id,
    reportCode: data.report_code,
    caseId: data.case_id,
    title: data.title,
    status: data.status,
    versionId: data.version_id,
    versionNumber: data.version_number,
    exportFormat: data.export_format,
    contentJson: data.content_json ?? null,
    markdownContent: data.markdown_content ?? null,
    createdById: data.created_by_id,
    createdAt: data.created_at,
  };
}

export async function downloadReportPdfBlob(reportId, versionId) {
  return await apiDownloadBlob(
    `/investigation-reports/${reportId}/versions/${versionId}/export?format=pdf`
  );
}

export async function getReportDashboardMetrics() {
  const res = await listReports({ page: 1, pageSize: 100 });
  const items = res.items || [];
  return {
    totalReports: res.total,
    draftReports: items.filter((r) => r.status === "DRAFT").length,
    submittedReports: items.filter((r) => r.status === "SUBMITTED").length,
    approvedReports: items.filter((r) => r.status === "APPROVED").length,
  };
}
