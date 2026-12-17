import { ShieldAlert, UserCheck, UserPlus } from "lucide-react";
import {
  getInvestigatorDirectory,
  isTaskOverdue,
} from "../../services/investigationTaskService";

/**
 * Lightweight Investigator Directory & Workload Panel (Demo Accounts Only).
 * Prepared for future backend RBAC & FastAPI authentication integration.
 */
export default function InvestigatorDirectoryPanel({
  tasks,
  onAssignNewTask,
}) {
  const investigators = getInvestigatorDirectory();

  return (
    <div className="space-y-4">
      <div className="flex items-start gap-2.5 rounded-lg border border-amber-400/35 bg-amber-950/20 px-4 py-3 text-xs text-amber-200">
        <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-300" />
        <div>
          <p className="font-semibold text-amber-100">
            Local Demonstration Investigator Directory — RBAC Prepared
          </p>
          <p className="mt-0.5 text-amber-200/85">
            These records represent pre-authorized prototype investigator
            profiles for task assignment. Public self-registration is disabled;
            official investigator credentials and permissions will be managed via
            FastAPI + enterprise authentication in a future phase.
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
        {investigators.map((inv) => {
          const assignedTasks = tasks.filter((t) => t.assignedTo === inv.name);
          const activeCount = assignedTasks.filter(
            (t) => t.status !== "Completed"
          ).length;
          const completedCount = assignedTasks.filter(
            (t) => t.status === "Completed"
          ).length;
          const overdueCount = assignedTasks.filter((t) =>
            isTaskOverdue(t)
          ).length;

          return (
            <article
              key={inv.id}
              className="rounded-lg border border-[#6E96B4]/20 bg-[#0D141E] p-4 text-xs shadow-panel"
            >
              <div className="flex items-start justify-between gap-2 border-b border-[#6E96B4]/15 pb-3">
                <div className="flex items-center gap-2.5 min-w-0">
                  <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-[#00C8E8]/35 bg-[#101D2B] text-[#00C8E8]">
                    <UserCheck className="h-4 w-4" />
                  </div>
                  <div className="min-w-0">
                    <span className="font-mono text-[10px] text-[#00C8E8]">
                      {inv.id}
                    </span>
                    <h3 className="truncate font-semibold text-[#D8E2EA]">
                      {inv.name}
                    </h3>
                  </div>
                </div>

                <span
                  className={`inline-flex shrink-0 rounded border px-2 py-0.5 text-[10px] font-medium ${
                    inv.accountStatus === "Active"
                      ? "border-[#00C8E8]/40 bg-[#00C8E8]/10 text-[#00C8E8]"
                      : "border-amber-400/35 bg-amber-950/25 text-amber-200"
                  }`}
                >
                  {inv.accountStatus}
                </span>
              </div>

              <dl className="mt-3 space-y-1.5 text-[11px]">
                <div className="flex justify-between gap-2">
                  <dt className="text-[#8293A5]">Official Email:</dt>
                  <dd className="truncate font-mono text-[#D8E2EA]">
                    {inv.email}
                  </dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="text-[#8293A5]">Department / Role:</dt>
                  <dd className="text-right text-[#D8E2EA]">
                    {inv.department}
                  </dd>
                </div>
              </dl>

              <div className="mt-3 grid grid-cols-3 gap-2 rounded border border-[#6E96B4]/15 bg-[#0B1018] p-2 text-center font-mono">
                <div>
                  <p className="text-[9px] uppercase text-[#8293A5]">Active</p>
                  <p className="text-sm font-semibold text-[#7CB2FF]">
                    {activeCount}
                  </p>
                </div>
                <div>
                  <p className="text-[9px] uppercase text-[#8293A5]">Done</p>
                  <p className="text-sm font-semibold text-[#00C8E8]">
                    {completedCount}
                  </p>
                </div>
                <div>
                  <p className="text-[9px] uppercase text-[#8293A5]">Overdue</p>
                  <p
                    className={`text-sm font-semibold ${
                      overdueCount > 0 ? "text-red-300" : "text-[#8293A5]"
                    }`}
                  >
                    {overdueCount}
                  </p>
                </div>
              </div>

              <div className="mt-3 flex justify-end">
                <button
                  type="button"
                  onClick={() => onAssignNewTask(inv.name)}
                  className="inline-flex items-center gap-1.5 rounded border border-[#00C8E8]/40 bg-[#00C8E8]/10 px-3 py-1.5 text-[11px] font-medium text-[#00C8E8] transition hover:bg-[#00C8E8]/20"
                >
                  <UserPlus className="h-3.5 w-3.5" />
                  Assign Task
                </button>
              </div>
            </article>
          );
        })}
      </div>
    </div>
  );
}
