/**
 * CCTV Video Intelligence Service (FastAPI Backend Integrated).
 *
 * Replaces legacy localStorage/simulated tracking with real asynchronous
 * /api/v1/analyses and /api/v1/derivatives calls via analysisApiService.js.
 */

import {
  ANALYSIS_REVIEW_OUTCOMES,
  ANALYSIS_REVIEW_STATUSES,
  createAnalysisReview,
  createDerivative,
  createVideoAnalysis,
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

export const SUPPORTED_VIDEO_EXTENSIONS = ["mp4", "mov", "avi"];
export const MAX_HASH_BYTES = 150 * 1024 * 1024;

export const VIDEO_EVENT_CATEGORIES = [
  "Suspicious Movement",
  "Person Sighting",
  "Vehicle Sighting",
  "Object Interaction",
  "Timestamp Gap / Cut",
  "Low-Visibility Segment",
  "Other",
];

export const VIDEO_REVIEW_STATUSES = ANALYSIS_REVIEW_STATUSES;
export { ANALYSIS_REVIEW_OUTCOMES };

export const VIDEO_ANALYSIS_TOOLS = [
  {
    id: "object_detection",
    name: "CCTV Object & Subject Tracking",
    description:
      "Backend RT-DETR + ByteTrack preliminary subject and vehicle tracking.",
    disclaimer:
      "Tracking IDs are temporary trajectory labels only and never establish personal identity.",
  },
  {
    id: "motion_anomaly",
    name: "Video Authenticity Examination",
    description:
      "Backend deterministic frame-consistency, duplication, and metadata checks.",
    disclaimer:
      "AI-generated indicators are preliminary and require qualified human forensic review.",
  },
  {
    id: "frame_sampling",
    name: "Frame Extraction & Timeline Events",
    description:
      "Audited keyframe derivatives and investigator-logged timeline markers.",
    disclaimer:
      "Extracted derivatives remain linked to the original immutable evidence.",
  },
];

export function isSupportedVideoFile(file) {
  if (!file || !file.name) return false;
  const parts = file.name.toLowerCase().split(".");
  if (parts.length < 2) return false;
  return SUPPORTED_VIDEO_EXTENSIONS.includes(parts.pop());
}

export function formatVideoTimestamp(seconds) {
  const safe = Number.isFinite(seconds) && seconds >= 0 ? seconds : 0;
  const hrs = Math.floor(safe / 3600);
  const mins = Math.floor((safe % 3600) / 60);
  const secs = Math.floor(safe % 60);
  if (hrs > 0) {
    return `${String(hrs).padStart(2, "0")}:${String(mins).padStart(
      2,
      "0"
    )}:${String(secs).padStart(2, "0")}`;
  }
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

export async function getAllVideoAnalyses(filters = {}) {
  const res = await listAnalyses({ modality: "Video", pageSize: 100, ...filters });
  return res.items;
}

export async function getVideoAnalysesByCaseId(caseId) {
  if (!caseId) return [];
  const res = await listAnalyses({ modality: "Video", caseId, pageSize: 100 });
  return res.items;
}

export async function getVideoAnalysesByEvidenceId(evidenceId) {
  if (!evidenceId) return [];
  const res = await listAnalyses({ modality: "Video", evidenceId, pageSize: 100 });
  return res.items;
}

export async function getTotalVideoAnalysisCount() {
  const res = await listAnalyses({ modality: "Video", page: 1, pageSize: 1 });
  return res.total;
}

export {
  createAnalysisReview,
  createDerivative,
  createVideoAnalysis,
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
