import { useState } from "react";
import { AlertCircle, ClipboardPlus, X } from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { getAllCases } from "../../services/caseService";
import { getEvidenceByCaseId } from "../../services/evidenceService";
import {
  TASK_PRIORITIES,
  TASK_STATUSES,
  createTask,
  getInvestigatorDirectory,
  getTodayYmd,
  previewNextTaskId,
  updateTask,
} from "../../services/investigationTaskService";

/**
 * Create / Edit Task Modal with automatic immutable Task ID preview,
 * Case & Evidence linking, and investigator assignment.
 */
export default function TaskFormModal({
  mode = "create",
  initialTask = null,
  defaultCaseId = "",
  defaultAssignee = "",
  onClose,
  onSaved,
}) {
  const { user } = useAuth();
  const cases = getAllCases();
  const investigators = getInvestigatorDirectory();
  const sessionEmail = user?.official_email || "Demo Investigator";

  const [title, setTitle] = useState(initialTask?.title || "");
  const [description, setDescription] = useState(
    initialTask?.description || ""
  );
  const [caseId, setCaseId] = useState(
    initialTask?.caseId ||
      (defaultCaseId && defaultCaseId !== "ALL" ? defaultCaseId : "") ||
      cases[0]?.id ||
      ""
  );
  const [evidenceId, setEvidenceId] = useState(initialTask?.evidenceId || "");
  const [assignedTo, setAssignedTo] = useState(
    initialTask?.assignedTo ||
      defaultAssignee ||
      investigators[0]?.name ||
      sessionEmail
  );
  const [createdBy, setCreatedBy] = useState(
    initialTask?.createdBy || sessionEmail
  );
  const [dueDate, setDueDate] = useState(
    initialTask?.dueDate || getTodayYmd()
  );
  const [priority, setPriority] = useState(initialTask?.priority || "Medium");
  const [status, setStatus] = useState(initialTask?.status || "Not Started");
  const [errors, setErrors] = useState({});

  const caseEvidenceOptions = caseId ? getEvidenceByCaseId(caseId) : [];
  const taskIdLabel =
    mode === "edit" && initialTask ? initialTask.id : previewNextTaskId();

  const handleSubmit = (e) => {
    e.preventDefault();
    const res =
      mode === "edit" && initialTask
        ? updateTask(
            initialTask.id,
            {
              title,
              description,
              caseId,
              evidenceId,
              assignedTo,
              dueDate,
              priority,
              status,
            },
            sessionEmail
          )
        : createTask({
            title,
            description,
            caseId,
            evidenceId,
            assignedTo,
            createdBy,
            dueDate,
            priority,
            status,
          });

    if (!res.ok) {
      setErrors(res.errors);
      return;
    }

    onSaved(res.task);
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={mode === "edit" ? `Edit Task ${taskIdLabel}` : "Create Task"}
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4 backdrop-blur-xs"
    >
      <div className="max-h-[92vh] w-full max-w-2xl overflow-y-auto rounded-xl border border-[#6E96B4]/30 bg-[#0D141E] p-5 text-[#D8E2EA] shadow-2xl">
        <div className="flex items-center justify-between border-b border-[#6E96B4]/20 pb-3">
          <div className="flex items-center gap-2">
            <ClipboardPlus className="h-4 w-4 text-[#00C8E8]" />
            <h2 className="text-sm font-semibold">
              {mode === "edit"
                ? `Edit Task — ${taskIdLabel}`
                : "Create Investigation Task"}
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close task form"
            className="rounded border border-[#6E96B4]/25 bg-[#0B1018] p-1.5 text-[#8293A5] hover:text-[#D8E2EA]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="mt-4 space-y-4 text-xs">
          {errors.form && (
            <div className="flex items-center gap-2 rounded border border-red-400/40 bg-red-950/30 px-3 py-2 text-red-300">
              <AlertCircle className="h-4 w-4 shrink-0" />
              <span>{errors.form}</span>
            </div>
          )}

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div>
              <label className="mb-1 block font-medium text-[#8293A5]">
                Task ID (Auto-Generated)
              </label>
              <input
                type="text"
                readOnly
                value={taskIdLabel}
                className="w-full cursor-not-allowed rounded-md border border-[#6E96B4]/20 bg-[#050608] px-3 py-2 font-mono text-[#00C8E8]"
              />
            </div>

            <div className="sm:col-span-2">
              <label
                htmlFor="task-title"
                className="mb-1 block font-medium text-[#D8E2EA]"
              >
                Task Title <span className="text-[#00C8E8]">*</span>
              </label>
              <input
                id="task-title"
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g., Verify CCTV timestamp drift on Entry Cam 02"
                className="w-full rounded-md border border-[#6E96B4]/25 bg-[#0B1018] px-3 py-2 text-[#D8E2EA] focus:border-[#00C8E8] focus:outline-none"
              />
              {errors.title && (
                <p className="mt-1 text-[11px] text-red-400">{errors.title}</p>
              )}
            </div>
          </div>

          <div>
            <label
              htmlFor="task-desc"
              className="mb-1 block font-medium text-[#D8E2EA]"
            >
              Task Description <span className="text-[#00C8E8]">*</span>
            </label>
            <textarea
              id="task-desc"
              rows={3}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Specify objective, forensic steps required, and human verification criteria..."
              className="w-full rounded-md border border-[#6E96B4]/25 bg-[#0B1018] px-3 py-2 text-[#D8E2EA] focus:border-[#00C8E8] focus:outline-none"
            />
            {errors.description && (
              <p className="mt-1 text-[11px] text-red-400">
                {errors.description}
              </p>
            )}
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label
                htmlFor="task-case"
                className="mb-1 block font-medium text-[#D8E2EA]"
              >
                Associated Case ID <span className="text-[#00C8E8]">*</span>
              </label>
              <select
                id="task-case"
                value={caseId}
                onChange={(e) => {
                  setCaseId(e.target.value);
                  setEvidenceId("");
                }}
                className="w-full rounded-md border border-[#6E96B4]/25 bg-[#0B1018] px-3 py-2 text-[#D8E2EA] focus:border-[#00C8E8] focus:outline-none"
              >
                <option value="">-- Select Case ID --</option>
                {cases.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.id} — {c.title.slice(0, 36)}
                  </option>
                ))}
              </select>
              {errors.caseId && (
                <p className="mt-1 text-[11px] text-red-400">{errors.caseId}</p>
              )}
            </div>

            <div>
              <label
                htmlFor="task-evd"
                className="mb-1 block font-medium text-[#D8E2EA]"
              >
                Related Evidence ID (Optional)
              </label>
              <select
                id="task-evd"
                value={evidenceId}
                onChange={(e) => setEvidenceId(e.target.value)}
                className="w-full rounded-md border border-[#6E96B4]/25 bg-[#0B1018] px-3 py-2 text-[#D8E2EA] focus:border-[#00C8E8] focus:outline-none"
              >
                <option value="">-- None / Case-Wide --</option>
                {caseEvidenceOptions.map((ev) => (
                  <option key={ev.id} value={ev.id}>
                    {ev.id} — {ev.evidenceName}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label
                htmlFor="task-assignee"
                className="mb-1 block font-medium text-[#D8E2EA]"
              >
                Assigned Investigator <span className="text-[#00C8E8]">*</span>
              </label>
              <select
                id="task-assignee"
                value={assignedTo}
                onChange={(e) => setAssignedTo(e.target.value)}
                className="w-full rounded-md border border-[#6E96B4]/25 bg-[#0B1018] px-3 py-2 text-[#D8E2EA] focus:border-[#00C8E8] focus:outline-none"
              >
                {investigators.map((inv) => (
                  <option key={inv.id} value={inv.name}>
                    {inv.name} ({inv.department})
                  </option>
                ))}
              </select>
              {errors.assignedTo && (
                <p className="mt-1 text-[11px] text-red-400">
                  {errors.assignedTo}
                </p>
              )}
            </div>

            <div>
              <label
                htmlFor="task-creator"
                className="mb-1 block font-medium text-[#D8E2EA]"
              >
                Created By <span className="text-[#00C8E8]">*</span>
              </label>
              <input
                id="task-creator"
                type="text"
                readOnly={mode === "edit"}
                value={createdBy}
                onChange={(e) => setCreatedBy(e.target.value)}
                className={`w-full rounded-md border border-[#6E96B4]/25 px-3 py-2 text-[#D8E2EA] focus:border-[#00C8E8] focus:outline-none ${
                  mode === "edit"
                    ? "cursor-not-allowed bg-[#050608] text-[#8293A5]"
                    : "bg-[#0B1018]"
                }`}
              />
            </div>

            <div>
              <label
                htmlFor="task-due"
                className="mb-1 block font-medium text-[#D8E2EA]"
              >
                Due Date <span className="text-[#00C8E8]">*</span>
              </label>
              <input
                id="task-due"
                type="date"
                value={dueDate}
                onChange={(e) => setDueDate(e.target.value)}
                className="w-full rounded-md border border-[#6E96B4]/25 bg-[#0B1018] px-3 py-2 font-mono text-[#D8E2EA] focus:border-[#00C8E8] focus:outline-none"
              />
              {errors.dueDate && (
                <p className="mt-1 text-[11px] text-red-400">
                  {errors.dueDate}
                </p>
              )}
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label
                  htmlFor="task-priority"
                  className="mb-1 block font-medium text-[#D8E2EA]"
                >
                  Priority
                </label>
                <select
                  id="task-priority"
                  value={priority}
                  onChange={(e) => setPriority(e.target.value)}
                  className="w-full rounded-md border border-[#6E96B4]/25 bg-[#0B1018] px-2.5 py-2 text-[#D8E2EA]"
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
                  htmlFor="task-status"
                  className="mb-1 block font-medium text-[#D8E2EA]"
                >
                  Status
                </label>
                <select
                  id="task-status"
                  value={status}
                  onChange={(e) => setStatus(e.target.value)}
                  className="w-full rounded-md border border-[#6E96B4]/25 bg-[#0B1018] px-2.5 py-2 text-[#D8E2EA]"
                >
                  {TASK_STATUSES.map((s) => (
                    <option key={s} value={s}>
                      {s}
                    </option>
                  ))}
                </select>
              </div>
            </div>
          </div>

          <div className="flex justify-end gap-2.5 border-t border-[#6E96B4]/20 pt-3">
            <button
              type="button"
              onClick={onClose}
              className="rounded-md border border-[#6E96B4]/25 bg-[#0B1018] px-4 py-2 text-[#D8E2EA] hover:border-[#6E96B4]/50"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="rounded-md bg-[#00C8E8] px-4 py-2 font-semibold text-[#050608] hover:bg-[#33D6F0]"
            >
              {mode === "edit" ? "Save Task Updates" : "Create Task"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
