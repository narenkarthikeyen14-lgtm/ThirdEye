/**
 * Case Management API & Domain Service for ThirdEye.
 *
 * Connects to FastAPI Case Management endpoints via the shared apiClient:
 * - GET    /api/v1/cases
 * - POST   /api/v1/cases
 * - GET    /api/v1/cases/{case_id}
 * - PATCH  /api/v1/cases/{case_id}
 * - DELETE /api/v1/cases/{case_id}
 * - GET    /api/v1/cases/investigators
 * - GET    /api/v1/cases/{case_id}/assignments
 * - POST   /api/v1/cases/{case_id}/assignments
 * - DELETE /api/v1/cases/{case_id}/assignments/{assignment_id}
 */

import { apiRequest } from "./apiClient";

export const CASE_CATEGORIES = [
  "Murder",
  "Theft",
  "Cybercrime",
  "Missing Person",
  "Assault",
  "Fraud",
  "Other",
];

export const CASE_PRIORITIES = ["Low", "Medium", "High", "Critical"];

export const INITIAL_CASE_STATUSES = ["Open", "Under Investigation"];

export const ALL_CASE_STATUSES = [
  "Open",
  "Under Investigation",
  "Pending Review",
  "Closed",
];

export const ASSIGNMENT_ROLES = [
  "Lead",
  "Co-Investigator",
  "Forensic Analyst",
  "Reviewer",
];

const UUID_REGEX =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

function normalizeOptionalTime(value) {
  if (value === undefined) return undefined;
  if (value === null) return null;
  const trimmed = String(value).trim();
  return trimmed ? trimmed : null;
}

function buildQueryString(params) {
  const searchParams = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "") {
      searchParams.set(key, String(value));
    }
  }
  const qs = searchParams.toString();
  return qs ? `?${qs}` : "";
}

/**
 * Map backend InvestigatorLookupOut (snake_case) to frontend camelCase.
 */
export function mapInvestigatorFromApi(user) {
  if (!user) return null;
  return {
    id: user.id,
    investigatorCode: user.investigator_code,
    fullName: user.full_name,
    department: user.department,
    accountStatus: user.account_status,
  };
}

/**
 * Map backend CaseAssignmentOut (snake_case) to frontend camelCase.
 */
export function mapAssignmentFromApi(assignment) {
  if (!assignment) return null;
  return {
    id: assignment.id,
    caseId: assignment.case_id,
    userId: assignment.user_id,
    assignmentRole: assignment.assignment_role,
    assignedById: assignment.assigned_by_id,
    assignedAt: assignment.assigned_at,
    revokedAt: assignment.revoked_at ?? null,
    user: mapInvestigatorFromApi(assignment.user),
    assignedBy: mapInvestigatorFromApi(assignment.assigned_by),
  };
}

/**
 * Map backend CaseOut / CaseDetailOut (snake_case) to frontend camelCase.
 * Preserves both UUID (`id`) and human-readable `caseCode` (`case_code`).
 */
export function mapCaseFromApi(apiCase) {
  if (!apiCase) return null;
  const lead = mapInvestigatorFromApi(apiCase.lead_investigator);
  return {
    id: apiCase.id,
    caseCode: apiCase.case_code,
    title: apiCase.title,
    category: apiCase.category,
    incidentDate: apiCase.incident_date,
    incidentTime: apiCase.incident_time ?? "",
    incidentLocation: apiCase.incident_location,
    district: apiCase.district,
    state: apiCase.state,
    description: apiCase.description,
    leadInvestigatorId: apiCase.lead_investigator_id,
    leadInvestigator: lead,
    investigator: lead?.fullName || "",
    priority: apiCase.priority,
    status: apiCase.status,
    createdAt: apiCase.created_at,
    updatedAt: apiCase.updated_at,
    assignments: Array.isArray(apiCase.assignments)
      ? apiCase.assignments.map(mapAssignmentFromApi)
      : [],
  };
}

/**
 * Build a strict CaseCreateRequest payload (snake_case, no case_code or extra fields).
 */
export function mapCaseCreatePayload(input) {
  const leadId = input.leadInvestigatorId ?? input.lead_investigator_id;
  return {
    title: String(input.title || "").trim(),
    category: input.category,
    incident_date: input.incidentDate ?? input.incident_date,
    incident_time: normalizeOptionalTime(
      input.incidentTime ?? input.incident_time ?? null
    ),
    incident_location: String(
      input.incidentLocation ?? input.incident_location ?? ""
    ).trim(),
    district: String(input.district || "").trim(),
    state: String(input.state || "Karnataka").trim(),
    description: String(input.description || "").trim(),
    lead_investigator_id: leadId,
    priority: input.priority || "Medium",
    status: input.status || "Open",
  };
}

/**
 * Build a strict partial CaseUpdateRequest payload (snake_case, no case_code).
 */
export function mapCaseUpdatePayload(updates) {
  const payload = {};

  if (updates.title !== undefined) {
    payload.title = String(updates.title).trim();
  }
  if (updates.category !== undefined) {
    payload.category = updates.category;
  }
  if (updates.incidentDate !== undefined || updates.incident_date !== undefined) {
    payload.incident_date = updates.incidentDate ?? updates.incident_date;
  }
  if (updates.incidentTime !== undefined || updates.incident_time !== undefined) {
    payload.incident_time = normalizeOptionalTime(
      updates.incidentTime ?? updates.incident_time
    );
  }
  if (
    updates.incidentLocation !== undefined ||
    updates.incident_location !== undefined
  ) {
    payload.incident_location = String(
      updates.incidentLocation ?? updates.incident_location
    ).trim();
  }
  if (updates.district !== undefined) {
    payload.district = String(updates.district).trim();
  }
  if (updates.state !== undefined) {
    payload.state = String(updates.state).trim();
  }
  if (updates.description !== undefined) {
    payload.description = String(updates.description).trim();
  }
  if (
    updates.leadInvestigatorId !== undefined ||
    updates.lead_investigator_id !== undefined
  ) {
    payload.lead_investigator_id =
      updates.leadInvestigatorId ?? updates.lead_investigator_id;
  }
  if (updates.priority !== undefined) {
    payload.priority = updates.priority;
  }
  if (updates.status !== undefined) {
    payload.status = updates.status;
  }

  return payload;
}

/**
 * Client-side form validation aligned with backend CaseCreateRequest / CaseUpdateRequest.
 */
export function validateCaseInput(input) {
  const errors = {};

  if (!input.title || !input.title.trim()) {
    errors.title = "Case title is required.";
  } else if (input.title.trim().length < 4) {
    errors.title = "Case title must be at least 4 characters.";
  }

  if (!CASE_CATEGORIES.includes(input.category)) {
    errors.category = "Please select a valid case category.";
  }

  const incidentDate = input.incidentDate ?? input.incident_date;
  if (!incidentDate) {
    errors.incidentDate = "Incident date is required.";
  }

  const incidentLocation = input.incidentLocation ?? input.incident_location;
  if (!incidentLocation || !incidentLocation.trim()) {
    errors.incidentLocation = "Incident location is required.";
  }

  if (!input.district || !input.district.trim()) {
    errors.district = "District is required.";
  }

  if (!input.state || !input.state.trim()) {
    errors.state = "State is required.";
  }

  if (!input.description || !input.description.trim()) {
    errors.description = "Detailed case description is required.";
  } else if (input.description.trim().length < 10) {
    errors.description =
      "Please provide at least 10 characters describing the case.";
  }

  const leadId = input.leadInvestigatorId ?? input.lead_investigator_id;
  if (!leadId || !UUID_REGEX.test(String(leadId))) {
    errors.leadInvestigatorId = "Please select a valid lead investigator.";
  }

  if (!CASE_PRIORITIES.includes(input.priority)) {
    errors.priority = "Please select a valid priority.";
  }

  if (!ALL_CASE_STATUSES.includes(input.status)) {
    errors.status = "Please select a valid status.";
  }

  return errors;
}

/**
 * Case codes are allocated server-side via PostgreSQL seq_case_code.
 */
export function previewNextCaseId() {
  return "Assigned on Save";
}

/**
 * List paginated/filtered cases from GET /api/v1/cases.
 */
export async function listCases({
  page = 1,
  pageSize = 20,
  search,
  category,
  priority,
  status,
  leadInvestigatorId,
  sortBy = "created_at",
  sortOrder = "desc",
} = {}) {
  const qs = buildQueryString({
    page,
    page_size: pageSize,
    search: search?.trim() || undefined,
    category: category && category !== "All" ? category : undefined,
    priority: priority && priority !== "All" ? priority : undefined,
    status: status && status !== "All" ? status : undefined,
    lead_investigator_id: leadInvestigatorId || undefined,
    sort_by: sortBy,
    sort_order: sortOrder,
  });

  const data = await apiRequest(`/cases${qs}`, { method: "GET" });
  return {
    items: Array.isArray(data.items) ? data.items.map(mapCaseFromApi) : [],
    total: data.total ?? 0,
    page: data.page ?? page,
    pageSize: data.page_size ?? pageSize,
    totalPages: data.total_pages ?? 0,
  };
}

/**
 * Retrieve cases list items (up to 100 per page) from GET /api/v1/cases.
 */
export async function getAllCases(filters = {}) {
  const result = await listCases({ page: 1, pageSize: 100, ...filters });
  return result.items;
}

/**
 * Retrieve a single case dossier and active assignments via GET /api/v1/cases/{case_id}.
 */
export async function getCaseById(caseId) {
  const data = await apiRequest(`/cases/${encodeURIComponent(caseId)}`, {
    method: "GET",
  });
  return mapCaseFromApi(data);
}

/**
 * Register a new case via POST /api/v1/cases.
 */
export async function createCase(caseData) {
  const payload = mapCaseCreatePayload(caseData);
  const data = await apiRequest("/cases", {
    method: "POST",
    body: payload,
  });
  return mapCaseFromApi(data);
}

/**
 * Update an existing case via PATCH /api/v1/cases/{case_id}.
 */
export async function updateCase(caseId, updates) {
  const payload = mapCaseUpdatePayload(updates);
  const data = await apiRequest(`/cases/${encodeURIComponent(caseId)}`, {
    method: "PATCH",
    body: payload,
  });
  return mapCaseFromApi(data);
}

/**
 * Audited soft-delete of a case via DELETE /api/v1/cases/{case_id}.
 */
export async function deleteCase(caseId) {
  const data = await apiRequest(`/cases/${encodeURIComponent(caseId)}`, {
    method: "DELETE",
  });
  return {
    id: data.id,
    caseCode: data.case_code,
    deletedAt: data.deleted_at,
    deletedById: data.deleted_by_id,
  };
}

/**
 * Look up eligible investigators via GET /api/v1/cases/investigators.
 */
export async function getEligibleInvestigators({
  search,
  eligibleForLead = false,
} = {}) {
  const qs = buildQueryString({
    search: search?.trim() || undefined,
    eligible_for_lead: eligibleForLead ? "true" : "false",
  });
  const data = await apiRequest(`/cases/investigators${qs}`, {
    method: "GET",
  });
  return Array.isArray(data) ? data.map(mapInvestigatorFromApi) : [];
}

/**
 * Retrieve team assignments for a case via GET /api/v1/cases/{case_id}/assignments.
 */
export async function getCaseAssignments(caseId, { includeRevoked = false } = {}) {
  const qs = buildQueryString({
    include_revoked: includeRevoked ? "true" : "false",
  });
  const data = await apiRequest(
    `/cases/${encodeURIComponent(caseId)}/assignments${qs}`,
    { method: "GET" }
  );
  return {
    caseId: data.case_id,
    items: Array.isArray(data.items)
      ? data.items.map(mapAssignmentFromApi)
      : [],
  };
}

/**
 * Assign an investigator or reviewer via POST /api/v1/cases/{case_id}/assignments.
 */
export async function assignCaseInvestigator(caseId, { userId, assignmentRole }) {
  const data = await apiRequest(
    `/cases/${encodeURIComponent(caseId)}/assignments`,
    {
      method: "POST",
      body: {
        user_id: userId,
        assignment_role: assignmentRole,
      },
    }
  );
  return mapAssignmentFromApi(data);
}

/**
 * Revoke a non-Lead assignment via DELETE /api/v1/cases/{case_id}/assignments/{assignment_id}.
 */
export async function revokeCaseAssignment(caseId, assignmentId) {
  const data = await apiRequest(
    `/cases/${encodeURIComponent(caseId)}/assignments/${encodeURIComponent(assignmentId)}`,
    { method: "DELETE" }
  );
  return mapAssignmentFromApi(data);
}

/**
 * Compute exact dashboard case metrics from GET /api/v1/cases metadata totals
 * using filtered pageSize=1 queries (no 100-record truncation).
 */
export async function getCaseDashboardMetrics() {
  const [allRes, openRes, underInvRes, pendingRes, closedRes, criticalRes] =
    await Promise.all([
      listCases({ page: 1, pageSize: 1 }),
      listCases({ page: 1, pageSize: 1, status: "Open" }),
      listCases({ page: 1, pageSize: 1, status: "Under Investigation" }),
      listCases({ page: 1, pageSize: 1, status: "Pending Review" }),
      listCases({ page: 1, pageSize: 1, status: "Closed" }),
      listCases({ page: 1, pageSize: 1, priority: "Critical" }),
    ]);

  return {
    totalCases: allRes.total,
    openCases: openRes.total,
    underInvestigationCases: underInvRes.total,
    activeInvestigations: openRes.total + underInvRes.total,
    pendingReviews: pendingRes.total,
    closedCases: closedRes.total,
    criticalCount: criticalRes.total,
  };
}

/**
 * Activity feed placeholder until backend Audit/Timeline endpoint is connected.
 */
export async function getRecentCaseActivities() {
  return [];
}
