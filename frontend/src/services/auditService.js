/**
 * Read-only Audit Log API service for ThirdEye.
 * Connects to GET /api/v1/audit-logs via the shared apiClient.
 */

import { apiRequest } from "./apiClient";

export function mapAuditLogFromApi(item) {
  if (!item) return null;
  return {
    id: item.id,
    action: item.action,
    entityType: item.entity_type,
    entityCode: item.entity_code || null,
    caseId: item.case_id || null,
    actor: item.actor
      ? {
          id: item.actor.id,
          investigatorCode: item.actor.investigator_code,
          fullName: item.actor.full_name,
          department: item.actor.department,
        }
      : null,
    details: item.details || null,
    occurredAt: item.occurred_at,
  };
}

/**
 * Retrieve paginated, RBAC-scoped audit logs via GET /api/v1/audit-logs.
 */
export async function listAuditLogs({
  page = 1,
  pageSize = 6,
  action,
  entityType,
  actorId,
  caseId,
  dateFrom,
  dateTo,
} = {}) {
  const params = new URLSearchParams();
  params.set("page", String(page));
  params.set("page_size", String(pageSize));
  if (action) params.set("action", action);
  if (entityType) params.set("entity_type", entityType);
  if (actorId) params.set("actor_id", actorId);
  if (caseId) params.set("case_id", caseId);
  if (dateFrom) params.set("date_from", dateFrom);
  if (dateTo) params.set("date_to", dateTo);

  const data = await apiRequest(`/audit-logs?${params.toString()}`, {
    method: "GET",
  });
  return {
    items: Array.isArray(data.items) ? data.items.map(mapAuditLogFromApi) : [],
    total: data.total ?? 0,
    page: data.page ?? page,
    pageSize: data.page_size ?? pageSize,
    totalPages: data.total_pages ?? 0,
  };
}
