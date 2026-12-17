/**
 * Crime Scene Image Analysis Service (FastAPI Backend Integrated).
 *
 * Replaces legacy localStorage/simulated inference with real asynchronous
 * /api/v1/analyses and /api/v1/derivatives calls via analysisApiService.js.
 */

import {
  ANALYSIS_REVIEW_OUTCOMES,
  ANALYSIS_REVIEW_STATUSES,
  createAnalysisReview,
  createDerivative,
  createImageAnalysis,
  deleteAnalysis,
  downloadDerivativeBlob,
  getAnalysis,
  getAnalysisStatus,
  listAnalyses,
  listAnalysisReviews,
  listDerivatives,
  listPendingAnalysisReviews,
  updateAnalysisMetadata,
  verifyDerivative,
} from "./analysisApiService";

export const SUPPORTED_ANALYSIS_IMAGE_EXTENSIONS = [
  "jpg",
  "jpeg",
  "png",
  "webp",
  "bmp",
  "tiff",
];

export { ANALYSIS_REVIEW_OUTCOMES, ANALYSIS_REVIEW_STATUSES };

export const ANALYSIS_TOOLS = [
  {
    id: "image_enhancement",
    name: "Image Enhancement",
    description:
      "Non-destructive brightness, contrast, sharpness, and grayscale working-copy adjustment.",
    disclaimer:
      "Visual enhancement alters display contrast only and never modifies original evidence.",
  },
  {
    id: "object_detection",
    name: "Object & Scene Detection",
    description:
      "Backend RT-DETR preliminary object detection for human forensic inspection.",
    disclaimer:
      "AI-generated observations are preliminary and require qualified human forensic review.",
  },
  {
    id: "forgery_ela",
    name: "Authenticity & ELA Examination",
    description:
      "Backend deterministic ELA, noise residual, and frequency indicators.",
    disclaimer:
      "Anomaly indicators do not establish confirmed tampering or authenticity.",
  },
  {
    id: "metadata_inspection",
    name: "Evidence Provenance & Integrity",
    description:
      "Inspects backend SHA-256 digest, filename, and analysis processing metadata.",
    disclaimer:
      "Integrity hashes verify byte identity only.",
  },
];

export const DEFAULT_ENHANCEMENTS = {
  brightness: 100,
  contrast: 100,
  sharpness: 0,
  grayscale: 0,
  zoom: 100,
};

export function isSupportedAnalysisImage(file) {
  if (!file || !file.name) return false;
  const parts = file.name.toLowerCase().split(".");
  if (parts.length < 2) return false;
  return SUPPORTED_ANALYSIS_IMAGE_EXTENSIONS.includes(parts.pop());
}

export async function getAllImageAnalyses(filters = {}) {
  const res = await listAnalyses({ modality: "Image", pageSize: 100, ...filters });
  return res.items;
}

export async function getImageAnalysesByCaseId(caseId) {
  if (!caseId) return [];
  const res = await listAnalyses({ modality: "Image", caseId, pageSize: 100 });
  return res.items;
}

export async function getImageAnalysesByEvidenceId(evidenceId) {
  if (!evidenceId) return [];
  const res = await listAnalyses({ modality: "Image", evidenceId, pageSize: 100 });
  return res.items;
}

export async function getTotalImageAnalysisCount() {
  const res = await listAnalyses({ modality: "Image", page: 1, pageSize: 1 });
  return res.total;
}

export {
  createAnalysisReview,
  createDerivative,
  createImageAnalysis,
  deleteAnalysis,
  downloadDerivativeBlob,
  getAnalysis,
  getAnalysisStatus,
  listAnalysisReviews,
  listDerivatives,
  listPendingAnalysisReviews,
  updateAnalysisMetadata,
  verifyDerivative,
};
