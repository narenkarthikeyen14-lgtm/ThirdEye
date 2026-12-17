/**
 * Investigation Tasks, Comments, History & Case Timeline Service
 * (FastAPI Backend Integrated).
 *
 * Replaces prototype localStorage/mock investigators with authenticated
 * /api/v1/investigation-tasks and /api/v1/cases/{case_id}/timeline requests.
 */

import { apiRequest } from "./apiClient";

export const TASK_PRIORITIES = ["LOW", "MEDIUM", "HIGH", "CRITICAL"];

export const TASK_STATUSES = [
  "TODO",
  "IN_PROGRESS",
  "BLOCKED",
  "COMPLETED",
  "CANCELLED",
];

export const CURATED_TIMELINE_EVENT_TYPES = [
  "FIELD_OBSERVATION",
  "INTERVIEW_NOTE",
  "TIMELINE_MILESTONE",
  "INVESTIGATOR_NOTE",
];

export const TIMELINE_SOURCE_ENTITY_TYPES = [
  "CASE",
  "EVIDENCE_ITEM",
  "AI_ANALYSIS",
  "INVESTIGATION_TASK",
  "CORRELATION",
];

export function normalizeTaskComment(raw) {
  if (!raw) return null;
  return {
    id: raw.id,
    taskId: raw.task_id,
    caseId: raw.case_id,
    authorId: raw.author_id,
    content: raw.content,
    createdAt: raw.created_at,
  };
}

export function normalizeTaskHistoryEvent(raw) {
  if (!raw) return null;
  return {
    id: raw.id,
    taskId: raw.task_id,
    caseId: raw.case_id,
    actorId: raw.actor_id,
    eventType: raw.event_type,
    previousValueJson: raw.previous_value_json ?? null,
    newValueJson: raw.new_value_json ?? null,
    occurredAt: raw.occurred_at,
  };
}

export function normalizeTaskRecord(raw) {
  if (!raw) return null;
  return {
    id: raw.id,
    taskCode: raw.task_code,
    caseId: raw.case_id,
    title: raw.title,
    description: raw.description ?? "",
    assigneeId: raw.assignee_id ?? null,
    priority: raw.priority,
    status: raw.status,
    dueDate: raw.due_date ?? null,
    createdById: raw.created_by_id,
    createdAt: raw.created_at,
    updatedAt: raw.updated_at,
    comments: Array.isArray(raw.comments)
      ? raw.comments.map(normalizeTaskComment)
      : [],
    historyEvents: Array.isArray(raw.history_events)
      ? raw.history_events.map(normalizeTaskHistoryEvent)
      : [],
  };
}

export function normalizeTimelineEntry(raw) {
  if (!raw) return null;
  return {
    sourceType: raw.source_type,
    sourceId: raw.source_id,
    eventType: raw.event_type,
    eventTimestamp: raw.event_timestamp,
    displaySummary: raw.display_summary,
    actorId: raw.actor_id ?? null,
    provenance: raw.provenance || {},
  };
}

export async function listTasks({
  caseId = "",
  status = "",
  priority = "",
  assigneeId = "",
  page = 1,
  pageSize = 20,
} = {}) {
  const params = new URLSearchParams();
  params.set("page", String(page));
  params.set("page_size", String(pageSize));
  if (caseId) params.set("case_id", caseId);
  if (status) params.set("status", status);
  if (priority) params.set("priority", priority);
  if (assigneeId) params.set("assignee_id", assigneeId);

  const data = await apiRequest(`/investigation-tasks?${params.toString()}`, {
    method: "GET",
  });
  return {
    items: (data?.items || []).map(normalizeTaskRecord),
    total: data?.total ?? 0,
    page: data?.page ?? page,
    pageSize: data?.page_size ?? pageSize,
    totalPages: data?.total_pages ?? 1,
  };
}

export async function getTasksByCaseId(caseId) {
  if (!caseId) return [];
  const res = await listTasks({ caseId, page: 1, pageSize: 100 });
  return res.items;
}

export async function getTaskById(taskId) {
  const data = await apiRequest(`/investigation-tasks/${taskId}`, {
    method: "GET",
  });
  return normalizeTaskRecord(data);
}

export async function createTask({
  caseId,
  title,
  description = null,
  assigneeId = null,
  priority = "MEDIUM",
  dueDate = null,
}) {
  const data = await apiRequest("/investigation-tasks", {
    method: "POST",
    body: {
      case_id: caseId,
      title,
      description: description || null,
      assignee_id: assigneeId || null,
      priority,
      due_date: dueDate || null,
    },
  });
  return normalizeTaskRecord(data);
}

export async function updateTask(taskId, updates) {
  const body = {};
  if (updates.title !== undefined) body.title = updates.title;
  if (updates.description !== undefined) body.description = updates.description;
  if (updates.priority !== undefined) body.priority = updates.priority;
  if (updates.dueDate !== undefined) body.due_date = updates.dueDate || null;
  if (updates.status !== undefined) body.status = updates.status;
  if (updates.assigneeId !== undefined) {
    body.assignee_id = updates.assigneeId || null;
  }

  const data = await apiRequest(`/investigation-tasks/${taskId}`, {
    method: "PATCH",
    body,
  });
  return normalizeTaskRecord(data);
}

export async function changeTaskStatus(taskId, status) {
  const data = await apiRequest(`/investigation-tasks/${taskId}/status`, {
    method: "PATCH",
    body: { status },
  });
  return normalizeTaskRecord(data);
}

export async function assignTask(taskId, assigneeId = null) {
  const data = await apiRequest(`/investigation-tasks/${taskId}/assign`, {
    method: "PATCH",
    body: { assignee_id: assigneeId || null },
  });
  return normalizeTaskRecord(data);
}

export async function deleteTask(taskId) {
  return await apiRequest(`/investigation-tasks/${taskId}`, {
    method: "DELETE",
  });
}

export async function listTaskHistory(taskId) {
  const data = await apiRequest(`/investigation-tasks/${taskId}/history`, {
    method: "GET",
  });
  return {
    taskId: data?.task_id || taskId,
    items: (data?.items || []).map(normalizeTaskHistoryEvent),
    total: data?.total ?? 0,
  };
}

export async function createTaskComment(taskId, content) {
  const data = await apiRequest(`/investigation-tasks/${taskId}/comments`, {
    method: "POST",
    body: { content },
  });
  return normalizeTaskComment(data);
}

export async function listTaskComments(taskId) {
  const data = await apiRequest(`/investigation-tasks/${taskId}/comments`, {
    method: "GET",
  });
  return {
    taskId: data?.task_id || taskId,
    items: (data?.items || []).map(normalizeTaskComment),
    total: data?.total ?? 0,
  };
}

export async function getCaseTimeline(
  caseId,
  { page = 1, pageSize = 50, sortOrder = "asc" } = {}
) {
  if (!caseId) {
    return { caseId: "", items: [], total: 0, page: 1, pageSize, totalPages: 1 };
  }
  const params = new URLSearchParams();
  params.set("page", String(page));
  params.set("page_size", String(pageSize));
  params.set("sort_order", sortOrder);

  const data = await apiRequest(
    `/cases/${caseId}/timeline?${params.toString()}`,
    { method: "GET" }
  );
  return {
    caseId: data?.case_id || caseId,
    items: (data?.items || []).map(normalizeTimelineEntry),
    total: data?.total ?? 0,
    page: data?.page ?? page,
    pageSize: data?.page_size ?? pageSize,
    totalPages: data?.total_pages ?? 1,
  };
}

export async function createCuratedTimelineEvent(
  caseId,
  {
    eventType,
    eventTimestamp,
    displaySummary,
    sourceEntityType = "CASE",
    sourceEntityId = null,
  }
) {
  return await apiRequest(`/cases/${caseId}/timeline`, {
    method: "POST",
    body: {
      event_type: eventType,
      event_timestamp: eventTimestamp,
      display_summary: displaySummary,
      source_entity_type: sourceEntityType,
      source_entity_id: sourceEntityId || null,
    },
  });
}

export function isTaskOverdue(task) {
  if (!task?.dueDate) return false;
  if (task.status === "COMPLETED" || task.status === "CANCELLED") {
    return false;
  }
  const today = new Date().toISOString().slice(0, 10);
  return String(task.dueDate).slice(0, 10) < today;
}

export async function getTaskDashboardMetrics(caseId = "") {
  const res = await listTasks({ caseId: caseId || "", page: 1, pageSize: 100 });
  const items = res.items || [];
  return {
    totalTasks: res.total,
    openTasks: items.filter((t) => t.status === "TODO").length,
    inProgressTasks: items.filter((t) => t.status === "IN_PROGRESS").length,
    blockedTasks: items.filter((t) => t.status === "BLOCKED").length,
    completedTasks: items.filter((t) => t.status === "COMPLETED").length,
  };
}
