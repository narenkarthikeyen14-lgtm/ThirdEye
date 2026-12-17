import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  Calendar as CalendarIcon,
  ChevronLeft,
  ChevronRight,
  Kanban,
  List,
  Pencil,
} from "lucide-react";
import {
  TASK_PRIORITIES,
  TASK_STATUSES,
  getInvestigatorDirectory,
  getTodayYmd,
  isTaskOverdue,
  updateTask,
} from "../../services/investigationTaskService";
import { getAllCases } from "../../services/caseService";
import { useAuth } from "../../context/AuthContext";
import {
  getTaskPriorityBadgeClass,
  getTaskStatusBadgeClass,
} from "./taskBadges";

const PRIORITY_RANK = {
  Critical: 4,
  High: 3,
  Medium: 2,
  Low: 1,
};

const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

/**
 * Synchronized Task Views:
 * A. Searchable/Filterable List View
 * B. 5-Column Kanban Board
 * C. Interactive Monthly Due-Date Calendar
 */
export default function TaskBoardAndViews({
  tasks,
  selectedCaseFilter,
  onSelectCaseFilter,
  onOpenTask,
  onEditTask,
  onTasksMutated,
}) {
  const { user } = useAuth();
  const [viewMode, setViewMode] = useState("list");
  const [search, setSearch] = useState("");
  const [assigneeFilter, setAssigneeFilter] = useState("ALL");
  const [priorityFilter, setPriorityFilter] = useState("ALL");
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [sortBy, setSortBy] = useState("due_asc");
  const [draggedTaskId, setDraggedTaskId] = useState("");

  const [calMonth, setCalMonth] = useState(() => {
    const now = new Date();
    return { year: now.getFullYear(), month: now.getMonth() };
  });

  const cases = getAllCases();
  const investigators = getInvestigatorDirectory();
  const actor = user?.official_email || "Demo Investigator";
  const todayYmd = getTodayYmd();

  const filteredTasks = useMemo(() => {
    const q = search.trim().toLowerCase();
    const list = tasks.filter((t) => {
      if (
        selectedCaseFilter &&
        selectedCaseFilter !== "ALL" &&
        t.caseId !== selectedCaseFilter
      ) {
        return false;
      }
      if (assigneeFilter !== "ALL" && t.assignedTo !== assigneeFilter) {
        return false;
      }
      if (priorityFilter !== "ALL" && t.priority !== priorityFilter) {
        return false;
      }
      if (statusFilter !== "ALL" && t.status !== statusFilter) {
        return false;
      }
      if (!q) return true;
      return (
        t.id.toLowerCase().includes(q) ||
        t.title.toLowerCase().includes(q) ||
        t.caseId.toLowerCase().includes(q) ||
        (t.evidenceId || "").toLowerCase().includes(q) ||
        t.assignedTo.toLowerCase().includes(q)
      );
    });

    const sorted = [...list];
    sorted.sort((a, b) => {
      if (sortBy === "due_asc") {
        return (a.dueDate || "9999").localeCompare(b.dueDate || "9999");
      }
      if (sortBy === "due_desc") {
        return (b.dueDate || "").localeCompare(a.dueDate || "");
      }
      if (sortBy === "priority_desc") {
        return (PRIORITY_RANK[b.priority] || 0) - (PRIORITY_RANK[a.priority] || 0);
      }
      return (PRIORITY_RANK[a.priority] || 0) - (PRIORITY_RANK[b.priority] || 0);
    });

    return sorted;
  }, [
    tasks,
    selectedCaseFilter,
    assigneeFilter,
    priorityFilter,
    statusFilter,
    search,
    sortBy,
  ]);

  const handleStatusChange = (taskId, nextStatus) => {
    const res = updateTask(taskId, { status: nextStatus }, actor);
    if (res.ok && onTasksMutated) onTasksMutated();
  };

  // Calendar grid generation for current calMonth
  const calendarCells = useMemo(() => {
    const firstDayOfMonth = new Date(calMonth.year, calMonth.month, 1);
    const startWeekday = firstDayOfMonth.getDay();
    const daysInMonth = new Date(calMonth.year, calMonth.month + 1, 0).getDate();

    const tasksByDate = new Map();
    filteredTasks.forEach((t) => {
      if (!t.dueDate) return;
      if (!tasksByDate.has(t.dueDate)) tasksByDate.set(t.dueDate, []);
      tasksByDate.get(t.dueDate).push(t);
    });

    const cells = [];
    for (let i = 0; i < startWeekday; i += 1) {
      cells.push({ empty: true, key: `blank-${i}` });
    }
    for (let day = 1; day <= daysInMonth; day += 1) {
      const ymd = `${calMonth.year}-${String(calMonth.month + 1).padStart(
        2,
        "0"
      )}-${String(day).padStart(2, "0")}`;
      cells.push({
        empty: false,
        key: ymd,
        day,
        ymd,
        isToday: ymd === todayYmd,
        dayTasks: tasksByDate.get(ymd) || [],
      });
    }
    return cells;
  }, [calMonth, filteredTasks, todayYmd]);

  const monthTitle = new Date(calMonth.year, calMonth.month, 1).toLocaleString(
    undefined,
    { month: "long", year: "numeric" }
  );

  return (
    <div className="space-y-4">
      {/* View Switcher & Synchronized Filter Bar */}
      <div className="rounded-lg border border-[#6E96B4]/20 bg-[#0D141E] p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="inline-flex rounded-md border border-[#6E96B4]/25 bg-[#0B1018] p-0.5">
            <button
              type="button"
              onClick={() => setViewMode("list")}
              className={`inline-flex items-center gap-1.5 rounded px-3 py-1.5 text-xs font-medium transition ${
                viewMode === "list"
                  ? "bg-[#00C8E8] text-[#050608]"
                  : "text-[#8293A5] hover:text-[#D8E2EA]"
              }`}
            >
              <List className="h-3.5 w-3.5" />
              List View
            </button>
            <button
              type="button"
              onClick={() => setViewMode("kanban")}
              className={`inline-flex items-center gap-1.5 rounded px-3 py-1.5 text-xs font-medium transition ${
                viewMode === "kanban"
                  ? "bg-[#00C8E8] text-[#050608]"
                  : "text-[#8293A5] hover:text-[#D8E2EA]"
              }`}
            >
              <Kanban className="h-3.5 w-3.5" />
              Kanban View
            </button>
            <button
              type="button"
              onClick={() => setViewMode("calendar")}
              className={`inline-flex items-center gap-1.5 rounded px-3 py-1.5 text-xs font-medium transition ${
                viewMode === "calendar"
                  ? "bg-[#00C8E8] text-[#050608]"
                  : "text-[#8293A5] hover:text-[#D8E2EA]"
              }`}
            >
              <CalendarIcon className="h-3.5 w-3.5" />
              Calendar View
            </button>
          </div>

          <span className="font-mono text-[11px] text-[#8293A5]">
            Showing {filteredTasks.length} synchronized task(s)
          </span>
        </div>

        {/* Filters */}
        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-6">
          <input
            type="search"
            aria-label="Search tasks"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search TE-TASK, title, Case..."
            className="rounded-md border border-[#6E96B4]/25 bg-[#0B1018] px-3 py-1.5 text-xs text-[#D8E2EA] focus:border-[#00C8E8] focus:outline-none"
          />

          <select
            aria-label="Filter tasks by case"
            value={selectedCaseFilter}
            onChange={(e) => onSelectCaseFilter(e.target.value)}
            className="rounded-md border border-[#6E96B4]/25 bg-[#0B1018] px-2.5 py-1.5 text-xs text-[#D8E2EA]"
          >
            <option value="ALL">All Cases</option>
            {cases.map((c) => (
              <option key={c.id} value={c.id}>
                {c.id}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter tasks by investigator"
            value={assigneeFilter}
            onChange={(e) => setAssigneeFilter(e.target.value)}
            className="rounded-md border border-[#6E96B4]/25 bg-[#0B1018] px-2.5 py-1.5 text-xs text-[#D8E2EA]"
          >
            <option value="ALL">All Investigators</option>
            {investigators.map((inv) => (
              <option key={inv.id} value={inv.name}>
                {inv.name}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter tasks by priority"
            value={priorityFilter}
            onChange={(e) => setPriorityFilter(e.target.value)}
            className="rounded-md border border-[#6E96B4]/25 bg-[#0B1018] px-2.5 py-1.5 text-xs text-[#D8E2EA]"
          >
            <option value="ALL">All Priorities</option>
            {TASK_PRIORITIES.map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter tasks by status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-md border border-[#6E96B4]/25 bg-[#0B1018] px-2.5 py-1.5 text-xs text-[#D8E2EA]"
          >
            <option value="ALL">All Statuses</option>
            {TASK_STATUSES.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>

          <select
            aria-label="Sort tasks"
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value)}
            className="rounded-md border border-[#6E96B4]/25 bg-[#0B1018] px-2.5 py-1.5 text-xs text-[#D8E2EA]"
          >
            <option value="due_asc">Due Date (Earliest)</option>
            <option value="due_desc">Due Date (Latest)</option>
            <option value="priority_desc">Priority (Highest)</option>
            <option value="priority_asc">Priority (Lowest)</option>
          </select>
        </div>
      </div>

      {/* VIEW A: List View */}
      {viewMode === "list" && (
        <div className="rounded-lg border border-[#6E96B4]/20 bg-[#0D141E] p-4 shadow-panel">
          {filteredTasks.length === 0 ? (
            <div className="rounded-md border border-dashed border-[#6E96B4]/20 bg-[#0B1018] p-8 text-center text-xs text-[#8293A5]">
              No investigation tasks match the current filters. Use &ldquo;Create
              Task&rdquo; to assign a new case action.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-[#6E96B4]/20 font-mono text-[10px] uppercase tracking-wider text-[#8293A5]">
                    <th className="py-2.5 pr-3">Task ID</th>
                    <th className="py-2.5 pr-3">Title</th>
                    <th className="py-2.5 pr-3">Case / Evidence</th>
                    <th className="py-2.5 pr-3">Assigned Investigator</th>
                    <th className="py-2.5 pr-3">Priority</th>
                    <th className="py-2.5 pr-3">Due Date</th>
                    <th className="py-2.5 pr-3">Status</th>
                    <th className="py-2.5 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#6E96B4]/10">
                  {filteredTasks.map((task) => {
                    const overdue = isTaskOverdue(task);
                    return (
                      <tr
                        key={task.id}
                        className="transition-colors hover:bg-[#101D2B]/40"
                      >
                        <td className="py-3 pr-3 font-mono font-semibold text-[#00C8E8] whitespace-nowrap">
                          <button
                            type="button"
                            onClick={() => onOpenTask(task.id)}
                            className="hover:underline"
                          >
                            {task.id}
                          </button>
                        </td>
                        <td className="py-3 pr-3 max-w-[230px]">
                          <button
                            type="button"
                            onClick={() => onOpenTask(task.id)}
                            className="text-left font-medium text-[#D8E2EA] hover:text-[#00C8E8]"
                          >
                            {task.title}
                          </button>
                        </td>
                        <td className="py-3 pr-3 font-mono text-[11px] whitespace-nowrap">
                          <Link
                            to={`/cases/${task.caseId}`}
                            className="text-[#7CB2FF] hover:underline"
                          >
                            {task.caseId}
                          </Link>
                          {task.evidenceId && (
                            <span className="block text-[10px] text-[#8293A5]">
                              <Link
                                to={`/evidence/${task.evidenceId}`}
                                className="hover:text-[#00C8E8]"
                              >
                                {task.evidenceId}
                              </Link>
                            </span>
                          )}
                        </td>
                        <td className="py-3 pr-3 text-[#D8E2EA]">
                          {task.assignedTo}
                        </td>
                        <td className="py-3 pr-3 whitespace-nowrap">
                          <span
                            className={`inline-flex rounded border px-2 py-0.5 text-[10px] font-medium ${getTaskPriorityBadgeClass(
                              task.priority
                            )}`}
                          >
                            {task.priority}
                          </span>
                        </td>
                        <td className="py-3 pr-3 font-mono text-[11px] whitespace-nowrap">
                          <span
                            className={
                              overdue
                                ? "font-semibold text-red-300"
                                : "text-[#8293A5]"
                            }
                          >
                            {task.dueDate}
                          </span>
                          {overdue && (
                            <span className="ml-1.5 inline-flex items-center gap-0.5 rounded border border-red-400/45 bg-red-950/35 px-1.5 py-0.5 text-[9px] text-red-300">
                              <AlertTriangle className="h-2.5 w-2.5" />
                              OVERDUE
                            </span>
                          )}
                        </td>
                        <td className="py-3 pr-3 whitespace-nowrap">
                          <select
                            aria-label={`Change status for ${task.id}`}
                            value={task.status}
                            onChange={(e) =>
                              handleStatusChange(task.id, e.target.value)
                            }
                            className={`rounded border px-2 py-1 text-[11px] font-medium ${getTaskStatusBadgeClass(
                              task.status
                            )}`}
                          >
                            {TASK_STATUSES.map((s) => (
                              <option
                                key={s}
                                value={s}
                                className="bg-[#0B1018] text-[#D8E2EA]"
                              >
                                {s}
                              </option>
                            ))}
                          </select>
                        </td>
                        <td className="py-3 text-right whitespace-nowrap space-x-1.5">
                          <button
                            type="button"
                            onClick={() => onOpenTask(task.id)}
                            className="rounded border border-[#00C8E8]/40 bg-[#00C8E8]/10 px-2.5 py-1 text-[11px] font-medium text-[#00C8E8] hover:bg-[#00C8E8]/20"
                          >
                            Details
                          </button>
                          <button
                            type="button"
                            onClick={() => onEditTask(task)}
                            aria-label={`Edit ${task.id}`}
                            className="rounded border border-[#6E96B4]/25 bg-[#0B1018] p-1.5 text-[#8293A5] hover:text-[#D8E2EA]"
                          >
                            <Pencil className="h-3 w-3" />
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* VIEW B: Kanban Board */}
      {viewMode === "kanban" && (
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-5">
          {TASK_STATUSES.map((columnStatus) => {
            const columnTasks = filteredTasks.filter(
              (t) => t.status === columnStatus
            );
            return (
              <div
                key={columnStatus}
                onDragOver={(e) => e.preventDefault()}
                onDrop={() => {
                  if (draggedTaskId) {
                    handleStatusChange(draggedTaskId, columnStatus);
                    setDraggedTaskId("");
                  }
                }}
                className="flex min-h-[320px] flex-col rounded-lg border border-[#6E96B4]/20 bg-[#0D141E] p-3"
              >
                <div className="flex items-center justify-between border-b border-[#6E96B4]/15 pb-2">
                  <span
                    className={`inline-flex rounded border px-2 py-0.5 text-[10px] font-semibold ${getTaskStatusBadgeClass(
                      columnStatus
                    )}`}
                  >
                    {columnStatus}
                  </span>
                  <span className="font-mono text-[11px] text-[#8293A5]">
                    {columnTasks.length}
                  </span>
                </div>

                <div className="mt-3 space-y-2.5 flex-1">
                  {columnTasks.length === 0 ? (
                    <div className="rounded border border-dashed border-[#6E96B4]/15 bg-[#0B1018]/60 p-4 text-center text-[11px] text-[#8293A5]">
                      No tasks in {columnStatus}
                    </div>
                  ) : (
                    columnTasks.map((task) => {
                      const overdue = isTaskOverdue(task);
                      return (
                        <div
                          key={task.id}
                          draggable
                          onDragStart={() => setDraggedTaskId(task.id)}
                          className="cursor-grab rounded-md border border-[#6E96B4]/20 bg-[#0B1018] p-3 text-xs transition hover:border-[#00C8E8]/45"
                        >
                          <div className="flex items-center justify-between gap-1.5">
                            <button
                              type="button"
                              onClick={() => onOpenTask(task.id)}
                              className="font-mono text-[11px] font-semibold text-[#00C8E8] hover:underline"
                            >
                              {task.id}
                            </button>
                            <span
                              className={`inline-flex rounded border px-1.5 py-0.5 text-[9px] font-medium ${getTaskPriorityBadgeClass(
                                task.priority
                              )}`}
                            >
                              {task.priority}
                            </span>
                          </div>

                          <button
                            type="button"
                            onClick={() => onOpenTask(task.id)}
                            className="mt-1.5 block text-left font-medium text-[#D8E2EA] hover:text-[#00C8E8]"
                          >
                            {task.title}
                          </button>

                          <div className="mt-2 flex flex-wrap items-center justify-between gap-1 font-mono text-[10px] text-[#8293A5]">
                            <span>{task.caseId}</span>
                            <span
                              className={
                                overdue ? "font-semibold text-red-300" : ""
                              }
                            >
                              Due {task.dueDate}
                            </span>
                          </div>

                          <p className="mt-1 text-[10px] text-[#8293A5] truncate">
                            {task.assignedTo}
                          </p>

                          <div className="mt-2 border-t border-[#6E96B4]/10 pt-2">
                            <select
                              aria-label={`Move ${task.id} to status`}
                              value={task.status}
                              onChange={(e) =>
                                handleStatusChange(task.id, e.target.value)
                              }
                              className="w-full rounded border border-[#6E96B4]/20 bg-[#0D141E] px-2 py-1 text-[10px] text-[#D8E2EA]"
                            >
                              {TASK_STATUSES.map((s) => (
                                <option key={s} value={s}>
                                  Move to: {s}
                                </option>
                              ))}
                            </select>
                          </div>
                        </div>
                      );
                    })
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* VIEW C: Calendar View */}
      {viewMode === "calendar" && (
        <div className="rounded-lg border border-[#6E96B4]/20 bg-[#0D141E] p-4 shadow-panel">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#6E96B4]/15 pb-3">
            <h3 className="text-sm font-semibold text-[#D8E2EA]">
              Due-Date Schedule — {monthTitle}
            </h3>
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                aria-label="Previous month"
                onClick={() =>
                  setCalMonth((prev) =>
                    prev.month === 0
                      ? { year: prev.year - 1, month: 11 }
                      : { year: prev.year, month: prev.month - 1 }
                  )
                }
                className="rounded border border-[#6E96B4]/25 bg-[#0B1018] p-1.5 text-[#8293A5] hover:text-[#D8E2EA]"
              >
                <ChevronLeft className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                onClick={() => {
                  const now = new Date();
                  setCalMonth({ year: now.getFullYear(), month: now.getMonth() });
                }}
                className="rounded border border-[#6E96B4]/25 bg-[#0B1018] px-2.5 py-1 text-[11px] text-[#D8E2EA] hover:border-[#00C8E8]/50"
              >
                Today
              </button>
              <button
                type="button"
                aria-label="Next month"
                onClick={() =>
                  setCalMonth((prev) =>
                    prev.month === 11
                      ? { year: prev.year + 1, month: 0 }
                      : { year: prev.year, month: prev.month + 1 }
                  )
                }
                className="rounded border border-[#6E96B4]/25 bg-[#0B1018] p-1.5 text-[#8293A5] hover:text-[#D8E2EA]"
              >
                <ChevronRight className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>

          <div className="mt-3 overflow-x-auto">
            <div className="min-w-[680px]">
              <div className="grid grid-cols-7 gap-1.5 text-center font-mono text-[10px] uppercase tracking-wider text-[#8293A5] mb-1.5">
                {WEEKDAYS.map((wd) => (
                  <div key={wd} className="py-1">
                    {wd}
                  </div>
                ))}
              </div>

              <div className="grid grid-cols-7 gap-1.5">
                {calendarCells.map((cell) =>
                  cell.empty ? (
                    <div
                      key={cell.key}
                      className="min-h-[96px] rounded border border-[#6E96B4]/10 bg-[#050608]/50"
                    />
                  ) : (
                    <div
                      key={cell.key}
                      className={`min-h-[96px] rounded border p-1.5 ${
                        cell.isToday
                          ? "border-[#00C8E8]/55 bg-[#0B1926]"
                          : "border-[#6E96B4]/15 bg-[#0B1018]"
                      }`}
                    >
                      <div className="flex items-center justify-between text-[10px] font-mono">
                        <span
                          className={
                            cell.isToday
                              ? "font-bold text-[#00C8E8]"
                              : "text-[#8293A5]"
                          }
                        >
                          {cell.day}
                        </span>
                        {cell.dayTasks.length > 0 && (
                          <span className="text-[9px] text-[#7CB2FF]">
                            {cell.dayTasks.length}
                          </span>
                        )}
                      </div>

                      <div className="mt-1 space-y-1">
                        {cell.dayTasks.map((task) => {
                          const overdue = isTaskOverdue(task);
                          return (
                            <button
                              key={task.id}
                              type="button"
                              onClick={() => onOpenTask(task.id)}
                              className={`block w-full truncate rounded border px-1.5 py-0.5 text-left text-[10px] font-medium transition ${
                                overdue
                                  ? "border-red-400/50 bg-red-950/40 text-red-200 hover:border-red-300"
                                  : task.status === "Completed"
                                    ? "border-[#00C8E8]/35 bg-[#00C8E8]/10 text-[#00C8E8]"
                                    : "border-[#267BFF]/35 bg-[#101D2B] text-[#D8E2EA] hover:border-[#00C8E8]/50"
                              }`}
                            >
                              {task.id}: {task.title}
                            </button>
                          );
                        })}
                      </div>
                    </div>
                  )
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
