/**
 * Evidence Repository API & Domain Service for ThirdEye.
 *
 * Connects to FastAPI Evidence endpoints via the shared apiClient:
 * - POST   /api/v1/evidence
 * - GET    /api/v1/evidence
 * - GET    /api/v1/evidence/{evidence_id}
 * - GET    /api/v1/evidence/{evidence_id}/download
 * - PATCH  /api/v1/evidence/{evidence_id}
 * - DELETE /api/v1/evidence/{evidence_id}
 * - POST   /api/v1/evidence/{evidence_id}/verify
 * - GET    /api/v1/evidence/{evidence_id}/custody
 */

import { apiDownloadBlob, apiRequest } from "./apiClient.js";

export const MAX_EVIDENCE_UPLOAD_BYTES = 104_857_600; // 100 MiB

export const EVIDENCE_TYPES = ["Image", "Video", "Document", "Audio"];

export const EVIDENCE_STATUSES = [
  "Registered",
  "Under Review",
  "Verified",
  "Archived",
];

export const EXTENSION_TO_TYPE = {
  jpg: "Image",
  jpeg: "Image",
  png: "Image",
  webp: "Image",
  mp4: "Video",
  mov: "Video",
  avi: "Video",
  pdf: "Document",
  docx: "Document",
  txt: "Document",
  mp3: "Audio",
  wav: "Audio",
};

export const SUPPORTED_EXTENSIONS = Object.keys(EXTENSION_TO_TYPE);

const UUID_REGEX =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

export function getFileExtension(filename) {
  if (typeof filename !== "string") return "";
  const parts = filename.trim().toLowerCase().split(".");
  return parts.length > 1 ? parts.pop() : "";
}

export function isSupportedEvidenceFile(file) {
  if (!file || !file.name) return false;
  const ext = getFileExtension(file.name);
  return Object.prototype.hasOwnProperty.call(EXTENSION_TO_TYPE, ext);
}

export function inferEvidenceType(filename) {
  const ext = getFileExtension(filename);
  return EXTENSION_TO_TYPE[ext] || "Document";
}

export function previewNextEvidenceId() {
  return "Assigned on Upload";
}

function buildQueryString(params) {
  const sp = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "") {
      sp.set(key, String(value));
    }
  }
  const qs = sp.toString();
  return qs ? `?${qs}` : "";
}

function parseFilenameFromContentDisposition(header, fallbackFilename) {
  if (!header) return fallbackFilename || "evidence.bin";
  const utf8Match = header.match(/filename\*=UTF-8''([^;\s]+)/i);
  if (utf8Match && utf8Match[1]) {
    try {
      return decodeURIComponent(utf8Match[1]);
    } catch {
      // fall through to ascii match
    }
  }
  const asciiMatch = header.match(/filename="([^"]+)"/i);
  if (asciiMatch && asciiMatch[1]) {
    return asciiMatch[1];
  }
  return fallbackFilename || "evidence.bin";
}

export function mapActorFromApi(actor) {
  if (!actor) return null;
  return {
    id: actor.id,
    investigatorCode: actor.investigator_code,
    fullName: actor.full_name,
    department: actor.department,
  };
}

export function mapCustodyEventFromApi(event) {
  if (!event) return null;
  return {
    id: event.id,
    evidenceId: event.evidence_id,
    eventType: event.event_type,
    actorId: event.actor_id,
    actor: mapActorFromApi(event.actor),
    description: event.description,
    occurredAt: event.occurred_at,
  };
}

export function mapEvidenceFromApi(item) {
  if (!item) return null;
  const uploader = mapActorFromApi(item.uploaded_by);
  return {
    id: item.id,
    evidenceCode: item.evidence_code,
    caseId: item.case_id,
    liveSessionId: item.live_session_id ?? null,
    evidenceName: item.evidence_name,
    originalFilename: item.original_filename,
    fileExtension: item.file_extension,
    mimeType: item.mime_type,
    evidenceType: item.evidence_type,
    captureSource: item.capture_source,
    description: item.description,
    collectionLocation: item.collection_location,
    collectionDateTime: item.collection_datetime ?? "",
    uploadedById: item.uploaded_by_id,
    uploadedBy: uploader?.fullName || "",
    uploadedByActor: uploader,
    fileSize: item.file_size_bytes,
    fileSizeBytes: item.file_size_bytes,
    sha256: item.sha256_hash,
    sha256Hash: item.sha256_hash,
    storageBackend: item.storage_backend,
    status: item.status,
    uploadedAt: item.uploaded_at,
    createdAt: item.created_at,
    updatedAt: item.updated_at,
    duplicateWarning: item.duplicate_warning ?? null,
    custodyEvents: Array.isArray(item.custody_events)
      ? item.custody_events.map(mapCustodyEventFromApi)
      : [],
  };
}

/**
 * Build a strict EvidenceUpdateRequest payload containing only editable fields.
 */
export function mapEvidenceUpdatePayload(updates) {
  const payload = {};
  if (updates.evidenceName !== undefined) {
    payload.evidence_name = String(updates.evidenceName).trim();
  }
  if (updates.description !== undefined) {
    payload.description = String(updates.description).trim();
  }
  if (updates.collectionLocation !== undefined) {
    payload.collection_location = String(updates.collectionLocation).trim();
  }
  if (updates.collectionDateTime !== undefined) {
    payload.collection_datetime = updates.collectionDateTime || null;
  }
  if (updates.status !== undefined) {
    payload.status = updates.status;
  }
  return payload;
}

/**
 * Validate evidence upload inputs before FormData submission.
 */
export function validateEvidenceInput({
  file,
  evidenceName,
  caseId,
  description,
  collectionLocation,
}) {
  const errors = {};

  if (!file) {
    errors.file = "Please select an evidence file to upload.";
  } else if (!isSupportedEvidenceFile(file)) {
    errors.file =
      "Unsupported file type. Allowed: JPG, JPEG, PNG, WEBP, MP4, MOV, AVI, PDF, DOCX, TXT, MP3, WAV.";
  } else if (file.size <= 0) {
    errors.file = "Selected evidence file is empty.";
  } else if (file.size > MAX_EVIDENCE_UPLOAD_BYTES) {
    errors.file = "File exceeds the maximum 100 MiB upload limit.";
  }

  if (!evidenceName || !evidenceName.trim()) {
    errors.evidenceName = "Evidence name is required.";
  }

  if (!caseId || !UUID_REGEX.test(String(caseId))) {
    errors.caseId = "Please select a valid associated Case.";
  }

  if (!description || !description.trim()) {
    errors.description = "Evidence description is required.";
  } else if (description.trim().length < 6) {
    errors.description = "Description must be at least 6 characters.";
  }

  if (!collectionLocation || !collectionLocation.trim()) {
    errors.collectionLocation = "Collection location is required.";
  }

  return errors;
}

/**
 * List paginated/filtered evidence items via GET /api/v1/evidence.
 */
export async function listEvidence({
  page = 1,
  pageSize = 20,
  caseId,
  evidenceType,
  status,
  search,
} = {}) {
  const qs = buildQueryString({
    page,
    page_size: pageSize,
    case_id: caseId && caseId !== "All" ? caseId : undefined,
    evidence_type:
      evidenceType && evidenceType !== "All" ? evidenceType : undefined,
    status: status && status !== "All" ? status : undefined,
    search: search?.trim() || undefined,
  });

  const data = await apiRequest(`/evidence${qs}`, { method: "GET" });
  return {
    items: Array.isArray(data.items) ? data.items.map(mapEvidenceFromApi) : [],
    total: data.total ?? 0,
    page: data.page ?? page,
    pageSize: data.page_size ?? pageSize,
    totalPages: data.total_pages ?? 0,
  };
}

/**
 * Retrieve evidence metadata and custody events via GET /api/v1/evidence/{id}.
 */
export async function getEvidenceById(evidenceId) {
  const data = await apiRequest(`/evidence/${encodeURIComponent(evidenceId)}`, {
    method: "GET",
  });
  return mapEvidenceFromApi(data);
}

/**
 * Upload an unmodified File via multipart FormData to POST /api/v1/evidence.
 */
export async function uploadEvidence({
  file,
  caseId,
  evidenceName,
  description,
  collectionLocation,
  collectionDateTime,
}) {
  const formData = new FormData();
  formData.append("file", file, file.name);
  formData.append("case_id", String(caseId));
  formData.append("evidence_name", String(evidenceName).trim());
  formData.append("description", String(description).trim());
  formData.append("collection_location", String(collectionLocation).trim());
  if (collectionDateTime) {
    const isoDate = new Date(collectionDateTime).toISOString();
    formData.append("collection_datetime", isoDate);
  }

  const data = await apiRequest("/evidence", {
    method: "POST",
    body: formData,
  });
  return mapEvidenceFromApi(data);
}

/**
 * Update audited descriptive metadata via PATCH /api/v1/evidence/{id}.
 */
export async function updateEvidence(evidenceId, updates) {
  const payload = mapEvidenceUpdatePayload(updates);
  const data = await apiRequest(`/evidence/${encodeURIComponent(evidenceId)}`, {
    method: "PATCH",
    body: payload,
  });
  return mapEvidenceFromApi(data);
}

/**
 * Audited soft-delete / archival via DELETE /api/v1/evidence/{id}.
 */
export async function archiveEvidence(evidenceId) {
  const data = await apiRequest(`/evidence/${encodeURIComponent(evidenceId)}`, {
    method: "DELETE",
  });
  return {
    id: data.id,
    evidenceCode: data.evidence_code,
    status: data.status,
    deletedAt: data.deleted_at,
    deletedById: data.deleted_by_id,
  };
}

/**
 * Authenticated original file download via GET /api/v1/evidence/{id}/download.
 */
export async function downloadEvidenceBlob(evidenceId) {
  return await apiDownloadBlob(`/evidence/${evidenceId}/download`);
}

/**
 * Authenticated single-frame PNG extraction via GET /api/v1/evidence/{id}/extract-frame.
 */
export async function extractVideoFrameBlob(evidenceId, timestampSeconds = 0) {
  const safeTs = Number.isFinite(Number(timestampSeconds))
    ? Math.max(0, Number(timestampSeconds))
    : 0;
  return await apiDownloadBlob(
    `/evidence/${encodeURIComponent(evidenceId)}/extract-frame?timestamp=${encodeURIComponent(safeTs.toFixed(3))}`
  );
}

export async function downloadEvidence(evidenceId, fallbackFilename) {
  const { blob, contentDisposition, contentType } = await apiDownloadBlob(
    `/evidence/${encodeURIComponent(evidenceId)}/download`
  );
  const filename = parseFilenameFromContentDisposition(
    contentDisposition,
    fallbackFilename
  );
  return { blob, filename, contentType };
}

/**
 * Server-side SHA-256 & size integrity verification via POST /api/v1/evidence/{id}/verify.
 */
export async function verifyEvidenceIntegrity(evidenceId) {
  const data = await apiRequest(
    `/evidence/${encodeURIComponent(evidenceId)}/verify`,
    { method: "POST" }
  );
  return {
    evidenceId: data.evidence_id,
    evidenceCode: data.evidence_code,
    integrityStatus: data.integrity_status,
    expectedSha256: data.expected_sha256,
    computedSha256: data.computed_sha256 ?? null,
    expectedSizeBytes: data.expected_size_bytes,
    computedSizeBytes: data.computed_size_bytes ?? null,
    verifiedAt: data.verified_at,
    custodyEventId: data.custody_event_id,
  };
}

/**
 * Paginated append-only custody ledger via GET /api/v1/evidence/{id}/custody.
 */
export async function getEvidenceCustodyHistory(
  evidenceId,
  { page = 1, pageSize = 50 } = {}
) {
  const qs = buildQueryString({ page, page_size: pageSize });
  const data = await apiRequest(
    `/evidence/${encodeURIComponent(evidenceId)}/custody${qs}`,
    { method: "GET" }
  );
  return {
    evidenceId: data.evidence_id,
    items: Array.isArray(data.items)
      ? data.items.map(mapCustodyEventFromApi)
      : [],
    total: data.total ?? 0,
    page: data.page ?? page,
    pageSize: data.page_size ?? pageSize,
    totalPages: data.total_pages ?? 0,
  };
}

// ---------------------------------------------------------------------------
// Legacy synchronous compatibility helpers for unmigrated prototype modules
// (StatCards, Fingerprint, DNA, Correlation, Tasks, Insights, Reports).
// Active Evidence Repository workflows do NOT use localStorage or IndexedDB.
// ---------------------------------------------------------------------------

export function getAllEvidence() {
  return [];
}

export function getEvidenceByCaseId() {
  return [];
}

export function getTotalEvidenceCount() {
  return 0;
}

export function getEvidenceAuditLog() {
  return [];
}

export function recordEvidenceViewed() {
  return null;
}

export function recordEvidenceExported() {
  return null;
}

export function recordEvidenceAnalysis() {
  return null;
}

export function recordEvidenceVideoAction() {
  return null;
}

export function recordEvidenceFingerprintAction() {
  return null;
}

export function recordEvidenceDnaAction() {
  return null;
}
