import { useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  History,
  MessageSquarePlus,
  Pencil,
  Trash2,
  X,
} from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import {
  TASK_PRIORITIES,
  TASK_STATUSES,
  addTaskComment,
  deleteTask,
  getInvestigatorDirectory,
  isTaskOverdue,
  updateTask,
} from "../../services/investigationTaskService";
import {
  getTaskPriorityBadgeClass,
  getTaskStatusBadgeClass,
} from "./taskBadges";

/**
 * Slide-over / Modal Task Details Inspector.
 * Preserves immutable activity history and enforces confirmation before delete.
 */
export default function TaskDetailsDrawer({
  task,
  onClose,
  onEdit,
  onChanged,
  onDeleted,
}) {
  const { user } = useAuth();
  const [commentText, setCommentText] = useState("");
  const [commentError, setCommentError] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);

  if (!task) return null;

  const actor = user?.official_email || "Demo Investigator";
  const investigators = getInvestigatorDirectory();
  const overdue = isTaskOverdue(task);

  const handleQuickPatch = (patch) => {
    const res = updateTask(task.id, patch, actor);
    if (res.ok && onChanged) {
      onChanged(res.task);
    }
  };

  const handleAddComment = (e) => {
    e.preventDefault();
    const res = addTaskComment(task.id, { author: actor, text: commentText });
    if (!res.ok) {
      setCommentError(res.errors.text || "Please enter a comment.");
      return;
    }
    setCommentError("");
    setCommentText("");
    if (onChanged) onChanged(res.task);
  };

  const handleConfirmDelete = () => {
    const deleted = deleteTask(task.id, actor);
    if (deleted && onDeleted) {
      onDeleted(task.id);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={`Task Details ${task.id}`}
      className="fixed inset-0 z-50 flex justify-end bg-black/75 backdrop-blur-xs"
    >
      <div className="flex h-full w-full max-w-xl flex-col overflow-y-auto border-l border-[#6E96B4]/30 bg-[#0D141E] p-5 text-[#D8E2EA] shadow-2xl">
        {/* Header */}
        <div className="flex items-start justify-between gap-3 border-b border-[#6E96B4]/20 pb-3">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-xs font-semibold text-[#00C8E8]">
                {task.id}
              </span>
              <span
                className={`inline-flex rounded border px-2 py-0.5 text-[10px] font-medium ${getTaskPriorityBadgeClass(
                  task.priority
                )}`}
              >
                {task.priority}
              </span>
              <span
                className={`inline-flex rounded border px-2 py-0.5 text-[10px] font-medium ${getTaskStatusBadgeClass(
                  task.status
                )}`}
              >
                {task.status}
              </span>
              {overdue && (
                <span className="inline-flex items-center gap-1 rounded border border-red-400/50 bg-red-950/35 px-2 py-0.5 font-mono text-[10px] text-red-300">
                  <AlertTriangle className="h-3 w-3" />
                  OVERDUE
                </span>
              )}
            </div>
            <h2 className="mt-1.5 text-base font-semibold">{task.title}</h2>
          </div>

          <button
            type="button"
            onClick={onClose}
            aria-label="Close task details"
            className="rounded border border-[#6E96B4]/25 bg-[#0B1018] p-1.5 text-[#8293A5] hover:text-[#D8E2EA]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Metadata & Description */}
        <div className="mt-4 space-y-4 text-xs">
          <p className="rounded-md border border-[#6E96B4]/15 bg-[#0B1018] p-3 leading-relaxed text-[#D8E2EA]">
            {task.description}
          </p>

          <dl className="grid grid-cols-1 gap-3 rounded-md border border-[#6E96B4]/15 bg-[#0B1018] p-3 sm:grid-cols-2">
            <div>
              <dt className="text-[10px] uppercase tracking-wider text-[#8293A5]">
                Associated Case
              </dt>
              <dd className="mt-0.5 font-mono">
                <Link
                  to={`/cases/${task.caseId}`}
                  className="text-[#00C8E8] hover:underline"
                >
                  {task.caseId}
                </Link>
              </dd>
            </div>
            <div>
              <dt className="text-[10px] uppercase tracking-wider text-[#8293A5]">
                Related Evidence
              </dt>
              <dd className="mt-0.5 font-mono">
                {task.evidenceId ? (
                  <Link
                    to={`/evidence/${task.evidenceId}`}
                    className="text-[#7CB2FF] hover:underline"
                  >
                    {task.evidenceId}
                  </Link>
                ) : (
                  <span className="text-[#8293A5]">Case-wide</span>
                )}
              </dd>
            </div>
            <div>
              <dt className="text-[10px] uppercase tracking-wider text-[#8293A5]">
                Due Date
              </dt>
              <dd
                className={`mt-0.5 font-mono ${
                  overdue ? "font-semibold text-red-300" : "text-[#D8E2EA]"
                }`}
              >
                {task.dueDate}
              </dd>
            </div>
            <div>
              <dt className="text-[10px] uppercase tracking-wider text-[#8293A5]">
                Created By / Date
              </dt>
              <dd className="mt-0.5 text-[#D8E2EA]">
                {task.createdBy} · {new Date(task.createdAt).toLocaleString()}
              </dd>
            </div>
          </dl>

          {/* Inline Controls: Status, Priority, Reassignment */}
          <div className="grid grid-cols-1 gap-3 rounded-md border border-[#6E96B4]/20 bg-[#0B1018] p-3 sm:grid-cols-3">
            <div>
              <label
                htmlFor="drawer-status"
                className="mb-1 block text-[10px] uppercase tracking-wider text-[#8293A5]"
              >
                Update Status
              </label>
              <select
                id="drawer-status"
                value={task.status}
                onChange={(e) => handleQuickPatch({ status: e.target.value })}
                className="w-full rounded border border-[#6E96B4]/25 bg-[#0D141E] px-2 py-1.5 text-xs text-[#D8E2EA]"
              >
                {TASK_STATUSES.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label
                htmlFor="drawer-priority"
                className="mb-1 block text-[10px] uppercase tracking-wider text-[#8293A5]"
              >
                Update Priority
              </label>
              <select
                id="drawer-priority"
                value={task.priority}
                onChange={(e) => handleQuickPatch({ priority: e.target.value })}
                className="w-full rounded border border-[#6E96B4]/25 bg-[#0D141E] px-2 py-1.5 text-xs text-[#D8E2EA]"
              >
                {TASK_PRIORITIES.map((p) => (
                  <option key={p} value={p}>
                    {p}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label
                htmlFor="drawer-assignee"
                className="mb-1 block text-[10px] uppercase tracking-wider text-[#8293A5]"
              >
                Reassign
              </label>
              <select
                id="drawer-assignee"
                value={task.assignedTo}
                onChange={(e) =>
                  handleQuickPatch({ assignedTo: e.target.value })
                }
                className="w-full rounded border border-[#6E96B4]/25 bg-[#0D141E] px-2 py-1.5 text-xs text-[#D8E2EA]"
              >
                {investigators.map((inv) => (
                  <option key={inv.id} value={inv.name}>
                    {inv.name}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {/* Action Buttons */}
          <div className="flex flex-wrap items-center justify-between gap-2">
            <button
              type="button"
              onClick={() => onEdit(task)}
              className="inline-flex items-center gap-1.5 rounded-md border border-[#00C8E8]/40 bg-[#00C8E8]/10 px-3 py-1.5 font-medium text-[#00C8E8] hover:bg-[#00C8E8]/20"
            >
              <Pencil className="h-3.5 w-3.5" />
              Edit Task Details
            </button>

            {!confirmDelete ? (
              <button
                type="button"
                onClick={() => setConfirmDelete(true)}
                className="inline-flex items-center gap-1.5 rounded-md border border-red-400/35 bg-red-950/20 px-3 py-1.5 font-medium text-red-300 hover:bg-red-950/40"
              >
                <Trash2 className="h-3.5 w-3.5" />
                Delete Task
              </button>
            ) : (
              <div className="flex items-center gap-2 rounded-md border border-red-400/45 bg-red-950/30 px-2.5 py-1">
                <span className="text-[11px] text-red-200">
                  Delete {task.id}?
                </span>
                <button
                  type="button"
                  onClick={handleConfirmDelete}
                  className="rounded bg-red-500 px-2 py-0.5 text-[11px] font-semibold text-white"
                >
                  Confirm Delete
                </button>
                <button
                  type="button"
                  onClick={() => setConfirmDelete(false)}
                  className="text-[11px] text-[#8293A5] hover:text-[#D8E2EA]"
                >
                  Cancel
                </button>
              </div>
            )}
          </div>

          {/* Comments */}
          <div className="border-t border-[#6E96B4]/20 pt-4">
            <div className="flex items-center gap-1.5 font-semibold text-[#D8E2EA]">
              <MessageSquarePlus className="h-4 w-4 text-[#00C8E8]" />
              <span>Investigator Comments ({task.comments?.length || 0})</span>
            </div>

            <form onSubmit={handleAddComment} className="mt-2.5 flex gap-2">
              <input
                type="text"
                aria-label="Add task comment"
                value={commentText}
                onChange={(e) => setCommentText(e.target.value)}
                placeholder="Add task update or handoff note..."
                className="flex-1 rounded-md border border-[#6E96B4]/25 bg-[#0B1018] px-3 py-1.5 text-xs text-[#D8E2EA] focus:border-[#00C8E8] focus:outline-none"
              />
              <button
                type="submit"
                className="rounded-md bg-[#00C8E8] px-3 py-1.5 text-xs font-semibold text-[#050608] hover:bg-[#33D6F0]"
              >
                Post
              </button>
            </form>
            {commentError && (
              <p className="mt-1 text-[11px] text-red-400">{commentError}</p>
            )}

            {task.comments?.length > 0 && (
              <div className="mt-3 space-y-2">
                {task.comments.map((c) => (
                  <div
                    key={c.id}
                    className="rounded border border-[#6E96B4]/15 bg-[#0B1018] px-3 py-2 text-[11px]"
                  >
                    <div className="flex items-center justify-between font-mono text-[10px] text-[#8293A5]">
                      <span className="text-[#00C8E8]">{c.author}</span>
                      <span>{new Date(c.timestamp).toLocaleString()}</span>
                    </div>
                    <p className="mt-1 text-[#D8E2EA]">{c.text}</p>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Immutable Task Activity History */}
          <div className="border-t border-[#6E96B4]/20 pt-4">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-1.5 font-semibold text-[#D8E2EA]">
                <History className="h-4 w-4 text-[#00C8E8]" />
                <span>
                  Task Audit History ({task.activityHistory?.length || 0})
                </span>
              </div>
              <span className="font-mono text-[10px] text-[#8293A5]">
                Append-only · Immutable
              </span>
            </div>

            <div className="mt-2.5 max-h-60 space-y-2 overflow-y-auto pr-1">
              {(task.activityHistory || []).map((entry) => (
                <div
                  key={entry.id}
                  className="rounded border border-[#6E96B4]/15 bg-[#0B1018] px-3 py-2 text-[11px]"
                >
                  <div className="flex items-center justify-between font-mono text-[10px]">
                    <span className="text-[#7CB2FF]">{entry.eventType}</span>
                    <span className="text-[#8293A5]">
                      {new Date(entry.timestamp).toLocaleString()}
                    </span>
                  </div>
                  <p className="mt-1 text-[#D8E2EA]">{entry.description}</p>
                  <p className="mt-0.5 font-mono text-[10px] text-[#8293A5]">
                    {entry.actor}
                  </p>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
