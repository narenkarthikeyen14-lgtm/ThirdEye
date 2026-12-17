import { useCallback, useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  Calendar,
  CheckCircle2,
  ClipboardCheck,
  Clock,
  History,
  MessageSquare,
  Plus,
  ShieldAlert,
  Trash2,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { canPerformWriteAction } from "../utils/permissions";
import { getEligibleInvestigators, listCases } from "../services/caseService";
import {
  CURATED_TIMELINE_EVENT_TYPES,
  TASK_PRIORITIES,
  TASK_STATUSES,
  assignTask,
  changeTaskStatus,
  createCuratedTimelineEvent,
  createTask,
  createTaskComment,
  deleteTask,
  getCaseTimeline,
  getTaskById,
  listTasks,
} from "../services/investigationTaskService";
import { formatDateTime } from "../components/cases/caseBadges";

function getTaskStatusClass(st) {
  switch (st) {
    case "COMPLETED":
      return "border-[#00C8E8]/55 bg-[#00C8E8]/12 text-[#00C8E8]";
    case "IN_PROGRESS":
      return "border-[#267BFF]/50 bg-[#267BFF]/15 text-[#7CB2FF]";
    case "BLOCKED":
      return "border-red-500/40 bg-red-950/30 text-red-300";
    case "CANCELLED":
      return "border-[rgba(110,150,180,0.35)] bg-[#101D2B] text-[#5B6D80]";
    default:
      return "border-amber-500/40 bg-amber-950/30 text-amber-300";
  }
}

export default function InvestigationManagementPage() {
  const { user, hasPermission } = useAuth();
  const canManageTasks = canPerformWriteAction(
    user,
    hasPermission,
    "tasks:manage"
  );
  const [searchParams] = useSearchParams();
  const initialCaseId = searchParams.get("caseId") || "";

  const [activeTab, setActiveTab] = useState("tasks");
  const [cases, setCases] = useState([]);
  const [investigators, setInvestigators] = useState([]);
  const [caseId, setCaseId] = useState(initialCaseId);
  const [statusFilter, setStatusFilter] = useState("");
  const [priorityFilter, setPriorityFilter] = useState("");
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [totalTasks, setTotalTasks] = useState(0);

  const [tasks, setTasks] = useState([]);
  const [selectedTask, setSelectedTask] = useState(null);
  const [loadingTasks, setLoadingTasks] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  // Create task form
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [priority, setPriority] = useState("MEDIUM");
  const [assigneeId, setAssigneeId] = useState("");
  const [dueDate, setDueDate] = useState("");
  const [creatingTask, setCreatingTask] = useState(false);

  // Task comment
  const [commentText, setCommentText] = useState("");
  const [postingComment, setPostingComment] = useState(false);

  // Timeline state
  const [timelineItems, setTimelineItems] = useState([]);
  const [timelinePage, setTimelinePage] = useState(1);
  const [timelineTotalPages, setTimelineTotalPages] = useState(1);
  const [timelineTotal, setTimelineTotal] = useState(0);
  const [sortOrder, setSortOrder] = useState("asc");
  const [loadingTimeline, setLoadingTimeline] = useState(false);

  // Curated timeline event form
  const [curatedType, setCuratedType] = useState("FIELD_OBSERVATION");
  const [curatedTs, setCuratedTs] = useState(() =>
    new Date().toISOString().slice(0, 16)
  );
  const [curatedSummary, setCuratedSummary] = useState("");
  const [addingTimeline, setAddingTimeline] = useState(false);

  useEffect(() => {
    Promise.allSettled([
      listCases({ page: 1, pageSize: 100 }),
      getEligibleInvestigators({}),
    ]).then(([cRes, invRes]) => {
      if (cRes.status === "fulfilled") setCases(cRes.value?.items || []);
      if (invRes.status === "fulfilled") setInvestigators(invRes.value || []);
    });
  }, []);

  const loadTasks = useCallback(async () => {
    setLoadingTasks(true);
    setError("");
    try {
      const res = await listTasks({
        caseId,
        status: statusFilter,
        priority: priorityFilter,
        page,
        pageSize: 20,
      });
      setTasks(res.items || []);
      setTotalTasks(res.total || 0);
      setTotalPages(res.totalPages || 1);
    } catch (err) {
      setError(err?.message || "Failed to load investigation tasks.");
      setTasks([]);
    } finally {
      setLoadingTasks(false);
    }
  }, [caseId, statusFilter, priorityFilter, page]);

  useEffect(() => {
    Promise.resolve().then(() => loadTasks());
  }, [loadTasks]);

  const loadTimeline = useCallback(async () => {
    if (!caseId) {
      setTimelineItems([]);
      setTimelineTotal(0);
      setTimelineTotalPages(1);
      return;
    }
    setLoadingTimeline(true);
    try {
      const res = await getCaseTimeline(caseId, {
        page: timelinePage,
        pageSize: 25,
        sortOrder,
      });
      setTimelineItems(res.items || []);
      setTimelineTotal(res.total || 0);
      setTimelineTotalPages(res.totalPages || 1);
    } catch (err) {
      setError(err?.message || "Failed to load case timeline.");
    } finally {
      setLoadingTimeline(false);
    }
  }, [caseId, timelinePage, sortOrder]);

  useEffect(() => {
    Promise.resolve().then(() => loadTimeline());
  }, [loadTimeline]);

  const handleSelectTask = async (taskId) => {
    setError("");
    try {
      const detail = await getTaskById(taskId);
      setSelectedTask(detail);
    } catch (err) {
      setError(err?.message || "Failed to load task details.");
    }
  };

  const handleCreateTask = async (e) => {
    e.preventDefault();
    if (!canManageTasks) return;
    setError("");
    setNotice("");
    if (!caseId || title.trim().length < 2) {
      setError("Select a case and enter a task title (min 2 characters).");
      return;
    }
    setCreatingTask(true);
    try {
      const created = await createTask({
        caseId,
        title: title.trim(),
        description: description.trim() || null,
        assigneeId: assigneeId || null,
        priority,
        dueDate: dueDate || null,
      });
      setTitle("");
      setDescription("");
      setDueDate("");
      setNotice(`Created task ${created.taskCode}.`);
      await Promise.all([loadTasks(), loadTimeline(), handleSelectTask(created.id)]);
    } catch (err) {
      setError(err?.message || "Failed to create task.");
    } finally {
      setCreatingTask(false);
    }
  };

  const handleStatusChange = async (taskId, nextStatus) => {
    if (!canManageTasks) return;
    setError("");
    try {
      await changeTaskStatus(taskId, nextStatus);
      await Promise.all([loadTasks(), handleSelectTask(taskId), loadTimeline()]);
      setNotice(`Task status updated to ${nextStatus}.`);
    } catch (err) {
      setError(err?.message || "Failed to update task status.");
    }
  };

  const handleAssign = async (taskId, nextAssigneeId) => {
    if (!canManageTasks) return;
    setError("");
    try {
      await assignTask(taskId, nextAssigneeId || null);
      await Promise.all([loadTasks(), handleSelectTask(taskId)]);
      setNotice("Task assignment updated.");
    } catch (err) {
      setError(err?.message || "Failed to assign task.");
    }
  };

  const handleDeleteTask = async (taskId) => {
    if (!canManageTasks) return;
    setError("");
    try {
      await deleteTask(taskId);
      if (selectedTask?.id === taskId) setSelectedTask(null);
      setNotice("Task soft-deleted.");
      await loadTasks();
    } catch (err) {
      setError(err?.message || "Failed to delete task.");
    }
  };

  const handleAddComment = async (e) => {
    e.preventDefault();
    if (!canManageTasks || !selectedTask || !commentText.trim()) return;
    setPostingComment(true);
    setError("");
    try {
      await createTaskComment(selectedTask.id, commentText.trim());
      setCommentText("");
      await handleSelectTask(selectedTask.id);
    } catch (err) {
      setError(err?.message || "Failed to post task comment.");
    } finally {
      setPostingComment(false);
    }
  };

  const handleAddCuratedTimeline = async (e) => {
    e.preventDefault();
    if (!canManageTasks || !caseId) return;
    if (curatedSummary.trim().length < 3) {
      setError("Timeline summary must be at least 3 characters.");
      return;
    }
    setAddingTimeline(true);
    setError("");
    try {
      await createCuratedTimelineEvent(caseId, {
        eventType: curatedType,
        eventTimestamp: new Date(curatedTs).toISOString(),
        displaySummary: curatedSummary.trim(),
      });
      setCuratedSummary("");
      setNotice("Curated investigator timeline entry added.");
      await loadTimeline();
    } catch (err) {
      setError(err?.message || "Failed to add timeline event.");
    } finally {
      setAddingTimeline(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="rounded-xl border border-[rgba(0,200,232,0.3)] bg-[#0B1018] px-4 py-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-start gap-2.5 text-xs text-[#D8E2EA]">
          <ShieldAlert className="h-4 w-4 text-[#00C8E8] shrink-0 mt-0.5" />
          <p>
            Task history and curated timeline entries are append-only and
            scoped to authorized cases. Curated entries are explicitly tagged
            separately from system events.
          </p>
        </div>
        <span className="font-mono-tech rounded border border-[rgba(0,200,232,0.35)] bg-[#101D2B] px-2 py-0.5 text-[10px] text-[#00C8E8]">
          {totalTasks} TASKS • {timelineTotal} TIMELINE EVENTS
        </span>
      </div>

      {/* Case Selector + Tabs */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setActiveTab("tasks")}
            className={`rounded-lg px-4 py-2 text-xs font-semibold cursor-pointer border ${
              activeTab === "tasks"
                ? "border-[#00C8E8] bg-[#101D2B] text-[#00C8E8]"
                : "border-[rgba(110,150,180,0.2)] bg-[#0D141E] text-[#8293A5]"
            }`}
          >
            <ClipboardCheck className="inline h-3.5 w-3.5 mr-1.5" />
            Investigation Tasks ({totalTasks})
          </button>
          <button
            type="button"
            onClick={() => setActiveTab("timeline")}
            className={`rounded-lg px-4 py-2 text-xs font-semibold cursor-pointer border ${
              activeTab === "timeline"
                ? "border-[#00C8E8] bg-[#101D2B] text-[#00C8E8]"
                : "border-[rgba(110,150,180,0.2)] bg-[#0D141E] text-[#8293A5]"
            }`}
          >
            <Clock className="inline h-3.5 w-3.5 mr-1.5" />
            Case Timeline ({timelineTotal})
          </button>
        </div>

        <select
          value={caseId}
          onChange={(e) => {
            setPage(1);
            setTimelinePage(1);
            setCaseId(e.target.value);
          }}
          className="te-input px-3 py-2 text-xs cursor-pointer min-w-[240px]"
        >
          <option value="" className="bg-[#0B1018]">
            All Accessible Cases (Tasks)
          </option>
          {cases.map((c) => (
            <option key={c.id} value={c.id} className="bg-[#0B1018]">
              {c.caseCode} — {c.title}
            </option>
          ))}
        </select>
      </div>

      {error && <p className="text-xs text-red-400">{error}</p>}
      {notice && <p className="text-xs text-[#00C8E8]">{notice}</p>}

      {activeTab === "tasks" ? (
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
          <div className="xl:col-span-7 space-y-4">
            {/* Task Filters */}
            <div className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-4 grid grid-cols-1 sm:grid-cols-2 gap-3">
              <select
                value={statusFilter}
                onChange={(e) => {
                  setPage(1);
                  setStatusFilter(e.target.value);
                }}
                className="te-input px-3 py-2 text-xs"
              >
                <option value="" className="bg-[#0B1018]">
                  All Statuses
                </option>
                {TASK_STATUSES.map((s) => (
                  <option key={s} value={s} className="bg-[#0B1018]">
                    {s}
                  </option>
                ))}
              </select>
              <select
                value={priorityFilter}
                onChange={(e) => {
                  setPage(1);
                  setPriorityFilter(e.target.value);
                }}
                className="te-input px-3 py-2 text-xs"
              >
                <option value="" className="bg-[#0B1018]">
                  All Priorities
                </option>
                {TASK_PRIORITIES.map((p) => (
                  <option key={p} value={p} className="bg-[#0B1018]">
                    {p}
                  </option>
                ))}
              </select>
            </div>

            {/* Task List */}
            <div className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-4 space-y-2.5">
              {loadingTasks ? (
                <p className="text-xs text-[#8293A5]">Loading tasks...</p>
              ) : tasks.length === 0 ? (
                <p className="text-xs text-[#8293A5]">No tasks found.</p>
              ) : (
                tasks.map((t) => (
                  <div
                    key={t.id}
                    onClick={() => handleSelectTask(t.id)}
                    className={`rounded-lg border p-3.5 text-xs space-y-1.5 cursor-pointer ${
                      selectedTask?.id === t.id
                        ? "border-[#00C8E8] bg-[#101D2B]"
                        : "border-[rgba(110,150,180,0.16)] bg-[#0B1018] hover:border-[#00C8E8]/50"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-mono-tech font-semibold text-[#00C8E8]">
                        {t.taskCode} • {t.title}
                      </span>
                      <span
                        className={`rounded border px-2 py-0.5 text-[10px] ${getTaskStatusClass(
                          t.status
                        )}`}
                      >
                        {t.status}
                      </span>
                    </div>
                    <div className="flex flex-wrap items-center justify-between text-[11px] text-[#8293A5]">
                      <span>Priority: {t.priority}</span>
                      {t.dueDate && (
                        <span className="flex items-center gap-1">
                          <Calendar className="h-3 w-3" />
                          {t.dueDate}
                        </span>
                      )}
                    </div>
                  </div>
                ))
              )}

              {totalPages > 1 && (
                <div className="flex items-center justify-between pt-2 text-xs text-[#8293A5]">
                  <span>
                    Page {page} of {totalPages}
                  </span>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      disabled={page <= 1}
                      onClick={() => setPage((p) => p - 1)}
                      className="rounded border border-[rgba(110,150,180,0.2)] px-3 py-1 disabled:opacity-40 cursor-pointer"
                    >
                      Prev
                    </button>
                    <button
                      type="button"
                      disabled={page >= totalPages}
                      onClick={() => setPage((p) => p + 1)}
                      className="rounded border border-[rgba(110,150,180,0.2)] px-3 py-1 disabled:opacity-40 cursor-pointer"
                    >
                      Next
                    </button>
                  </div>
                </div>
              )}
            </div>

            {/* Selected Task Details, Comments & History */}
            {selectedTask && (
              <div className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[rgba(110,150,180,0.14)] pb-3">
                  <div>
                    <h3 className="font-mono-tech text-sm font-semibold text-[#00C8E8]">
                      {selectedTask.taskCode} — {selectedTask.title}
                    </h3>
                    {selectedTask.description && (
                      <p className="mt-1 text-xs text-[#8293A5]">
                        {selectedTask.description}
                      </p>
                    )}
                  </div>
                  {canManageTasks && (
                    <button
                      type="button"
                      onClick={() => handleDeleteTask(selectedTask.id)}
                      className="inline-flex items-center gap-1 rounded border border-red-500/40 bg-red-950/30 px-2.5 py-1 text-xs text-red-300 cursor-pointer"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      <span>Delete</span>
                    </button>
                  )}
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                  <div className="space-y-1">
                    <label className="block text-[#8293A5]">Status</label>
                    <select
                      value={selectedTask.status}
                      disabled={!canManageTasks}
                      onChange={(e) =>
                        handleStatusChange(selectedTask.id, e.target.value)
                      }
                      className="te-input w-full px-3 py-2 text-xs"
                    >
                      {TASK_STATUSES.map((s) => (
                        <option key={s} value={s} className="bg-[#0B1018]">
                          {s}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="space-y-1">
                    <label className="block text-[#8293A5]">Assignee</label>
                    <select
                      value={selectedTask.assigneeId || ""}
                      disabled={!canManageTasks}
                      onChange={(e) =>
                        handleAssign(selectedTask.id, e.target.value)
                      }
                      className="te-input w-full px-3 py-2 text-xs"
                    >
                      <option value="" className="bg-[#0B1018]">
                        Unassigned
                      </option>
                      {investigators.map((inv) => (
                        <option
                          key={inv.id}
                          value={inv.id}
                          className="bg-[#0B1018]"
                        >
                          {inv.investigatorCode} — {inv.fullName}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                {/* Comments */}
                <div className="space-y-2 border-t border-[rgba(110,150,180,0.14)] pt-3">
                  <h4 className="flex items-center gap-1.5 text-xs font-semibold text-[#D8E2EA]">
                    <MessageSquare className="h-3.5 w-3.5 text-[#00C8E8]" />
                    <span>Comments ({selectedTask.comments.length})</span>
                  </h4>
                  {selectedTask.comments.map((cm) => (
                    <div
                      key={cm.id}
                      className="rounded border border-[rgba(110,150,180,0.14)] bg-[#0B1018] p-2.5 text-xs space-y-1"
                    >
                      <p className="text-[#D8E2EA]">{cm.content}</p>
                      <p className="font-mono-tech text-[10px] text-[#5B6D80]">
                        {formatDateTime(cm.createdAt)}
                      </p>
                    </div>
                  ))}
                  {canManageTasks && (
                    <form onSubmit={handleAddComment} className="flex gap-2">
                      <input
                        type="text"
                        value={commentText}
                        onChange={(e) => setCommentText(e.target.value)}
                        placeholder="Add task comment..."
                        className="te-input flex-1 px-3 py-1.5 text-xs"
                      />
                      <button
                        type="submit"
                        disabled={postingComment}
                        className="te-btn-primary px-3 py-1.5 text-xs cursor-pointer disabled:opacity-50"
                      >
                        Post
                      </button>
                    </form>
                  )}
                </div>

                {/* History */}
                <div className="space-y-2 border-t border-[rgba(110,150,180,0.14)] pt-3">
                  <h4 className="flex items-center gap-1.5 text-xs font-semibold text-[#D8E2EA]">
                    <History className="h-3.5 w-3.5 text-[#00C8E8]" />
                    <span>
                      Append-Only History ({selectedTask.historyEvents.length})
                    </span>
                  </h4>
                  {selectedTask.historyEvents.map((h) => (
                    <div
                      key={h.id}
                      className="rounded border border-[rgba(110,150,180,0.12)] bg-[#0B1018] px-3 py-2 text-[11px] flex items-center justify-between"
                    >
                      <span className="font-mono-tech text-[#00C8E8]">
                        {h.eventType}
                      </span>
                      <span className="text-[#5B6D80]">
                        {formatDateTime(h.occurredAt)}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>

          {/* Create Task Form */}
          <div className="xl:col-span-5">
            <form
              onSubmit={handleCreateTask}
              className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-5 space-y-3.5"
            >
              <div className="flex items-center gap-2 border-b border-[rgba(110,150,180,0.14)] pb-3">
                <Plus className="h-4 w-4 text-[#00C8E8]" />
                <h2 className="text-sm font-semibold uppercase tracking-wider text-[#D8E2EA]">
                  Create Investigation Task
                </h2>
              </div>

              <input
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="Task title *"
                className="te-input w-full px-3 py-2 text-xs"
              />
              <textarea
                rows={3}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Task instructions (optional)"
                className="te-input w-full px-3 py-2 text-xs"
              />
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <select
                  value={priority}
                  onChange={(e) => setPriority(e.target.value)}
                  className="te-input px-3 py-2 text-xs"
                >
                  {TASK_PRIORITIES.map((p) => (
                    <option key={p} value={p} className="bg-[#0B1018]">
                      {p}
                    </option>
                  ))}
                </select>
                <input
                  type="date"
                  value={dueDate}
                  onChange={(e) => setDueDate(e.target.value)}
                  className="te-input px-3 py-2 text-xs"
                />
              </div>
              <select
                value={assigneeId}
                onChange={(e) => setAssigneeId(e.target.value)}
                className="te-input w-full px-3 py-2 text-xs"
              >
                <option value="" className="bg-[#0B1018]">
                  Unassigned (Optional)
                </option>
                {investigators.map((inv) => (
                  <option key={inv.id} value={inv.id} className="bg-[#0B1018]">
                    {inv.investigatorCode} — {inv.fullName}
                  </option>
                ))}
              </select>

              {canManageTasks ? (
                <button
                  type="submit"
                  disabled={creatingTask || !caseId}
                  className="te-btn-primary w-full py-2 text-xs font-semibold cursor-pointer disabled:opacity-50"
                >
                  <CheckCircle2 className="inline h-3.5 w-3.5 mr-1.5" />
                  {creatingTask ? "Creating..." : "Create Task"}
                </button>
              ) : (
                <p className="text-xs text-amber-300">
                  Read-only access: task creation requires{" "}
                  <code>tasks:manage</code>.
                </p>
              )}
            </form>
          </div>
        </div>
      ) : (
        /* Case Timeline Tab */
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
          <div className="xl:col-span-8 rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[rgba(110,150,180,0.14)] pb-3">
              <h2 className="text-sm font-semibold uppercase tracking-wider text-[#D8E2EA]">
                Deterministic Case Timeline
              </h2>
              <select
                value={sortOrder}
                onChange={(e) => {
                  setTimelinePage(1);
                  setSortOrder(e.target.value);
                }}
                className="te-input px-3 py-1.5 text-xs"
              >
                <option value="asc" className="bg-[#0B1018]">
                  Chronological (Oldest First)
                </option>
                <option value="desc" className="bg-[#0B1018]">
                  Reverse (Newest First)
                </option>
              </select>
            </div>

            {!caseId ? (
              <p className="text-xs text-[#8293A5]">
                Select a Case above to view its deterministic timeline.
              </p>
            ) : loadingTimeline ? (
              <p className="text-xs text-[#8293A5]">Loading case timeline...</p>
            ) : timelineItems.length === 0 ? (
              <p className="text-xs text-[#8293A5]">
                No timeline events recorded for this case yet.
              </p>
            ) : (
              <div className="space-y-2.5">
                {timelineItems.map((ev, idx) => (
                  <div
                    key={`${ev.sourceId}-${idx}`}
                    className="rounded-lg border border-[rgba(110,150,180,0.16)] bg-[#0B1018] p-3 text-xs space-y-1"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="font-mono-tech text-[10px] rounded border border-[rgba(0,200,232,0.35)] bg-[#101D2B] px-2 py-0.5 text-[#00C8E8]">
                          {ev.sourceType}
                        </span>
                        <span className="font-medium text-[#D8E2EA]">
                          {ev.eventType}
                        </span>
                      </div>
                      <span className="font-mono-tech text-[10px] text-[#8293A5]">
                        {formatDateTime(ev.eventTimestamp)}
                      </span>
                    </div>
                    <p className="text-[#D8E2EA]">{ev.displaySummary}</p>
                  </div>
                ))}
              </div>
            )}

            {timelineTotalPages > 1 && (
              <div className="flex items-center justify-between pt-2 text-xs text-[#8293A5]">
                <span>
                  Page {timelinePage} of {timelineTotalPages}
                </span>
                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={timelinePage <= 1}
                    onClick={() => setTimelinePage((p) => p - 1)}
                    className="rounded border border-[rgba(110,150,180,0.2)] px-3 py-1 disabled:opacity-40 cursor-pointer"
                  >
                    Prev
                  </button>
                  <button
                    type="button"
                    disabled={timelinePage >= timelineTotalPages}
                    onClick={() => setTimelinePage((p) => p + 1)}
                    className="rounded border border-[rgba(110,150,180,0.2)] px-3 py-1 disabled:opacity-40 cursor-pointer"
                  >
                    Next
                  </button>
                </div>
              </div>
            )}
          </div>

          {/* Add Curated Timeline Entry */}
          <div className="xl:col-span-4">
            <form
              onSubmit={handleAddCuratedTimeline}
              className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-5 space-y-3.5"
            >
              <h2 className="text-sm font-semibold uppercase tracking-wider text-[#D8E2EA]">
                Add Curated Investigator Entry
              </h2>
              <select
                value={curatedType}
                onChange={(e) => setCuratedType(e.target.value)}
                className="te-input w-full px-3 py-2 text-xs"
              >
                {CURATED_TIMELINE_EVENT_TYPES.map((t) => (
                  <option key={t} value={t} className="bg-[#0B1018]">
                    {t}
                  </option>
                ))}
              </select>
              <input
                type="datetime-local"
                value={curatedTs}
                onChange={(e) => setCuratedTs(e.target.value)}
                className="te-input w-full px-3 py-2 text-xs"
              />
              <textarea
                rows={3}
                value={curatedSummary}
                onChange={(e) => setCuratedSummary(e.target.value)}
                placeholder="Investigator observation or milestone summary *"
                className="te-input w-full px-3 py-2 text-xs"
              />
              {canManageTasks ? (
                <button
                  type="submit"
                  disabled={addingTimeline || !caseId}
                  className="te-btn-primary w-full py-2 text-xs font-semibold cursor-pointer disabled:opacity-50"
                >
                  {addingTimeline ? "Adding..." : "Add Curated Timeline Entry"}
                </button>
              ) : (
                <p className="text-xs text-amber-300">
                  Read-only access: curated timeline entries require{" "}
                  <code>tasks:manage</code>.
                </p>
              )}
            </form>

            {caseId && (
              <div className="mt-3 text-right">
                <Link
                  to={`/cases/${caseId}`}
                  className="text-xs text-[#00C8E8] hover:underline"
                >
                  Back to Case Dossier →
                </Link>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
