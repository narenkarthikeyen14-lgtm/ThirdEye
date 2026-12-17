import { useOutletContext } from "react-router-dom";
import { ShieldAlert } from "lucide-react";
import QuickActions from "../components/dashboard/QuickActions";
import StatCards from "../components/dashboard/StatCards";
import RecentCasesTable from "../components/dashboard/RecentCasesTable";
import ActivityTimeline from "../components/dashboard/ActivityTimeline";

/**
 * Primary ThirdEye Investigation Dashboard overview page.
 */
export default function DashboardPage() {
  const outletContext = useOutletContext() || {};
  const { globalSearch = "", setGlobalSearch, investigatorEmail = "" } =
    outletContext;

  return (
    <div className="space-y-5">
      {/* Demo Access & forensic advisory notice */}
      <div
        role="status"
        className="flex flex-col gap-2 rounded-xl border border-[rgba(0,200,232,0.3)] bg-[#0D141E] px-4 py-3 text-xs sm:flex-row sm:items-center sm:justify-between"
      >
        <div className="flex items-start sm:items-center gap-2.5">
          <ShieldAlert className="h-4 w-4 shrink-0 text-[#00C8E8] mt-0.5 sm:mt-0" />
          <p className="text-[#8293A5]">
            <span className="font-semibold text-[#D8E2EA]">
              Authenticated Session:
            </span>{" "}
            {investigatorEmail ? (
              <>
                Signed in as{" "}
                <span className="font-mono-tech text-[#00C8E8]">
                  {investigatorEmail}
                </span>
                .{" "}
              </>
            ) : null}
            Case registry statistics are live from PostgreSQL; unmigrated
            analysis modules remain local prototypes and require human expert
            review.
          </p>
        </div>
        <span className="font-mono-tech self-start sm:self-auto shrink-0 rounded border border-[rgba(0,200,232,0.35)] bg-[#101D2B] px-2 py-0.5 text-[10px] uppercase tracking-wider text-[#00C8E8]">
          LIVE BACKEND
        </span>
      </div>

      {/* Four Overview Statistics Cards */}
      <StatCards />

      {/* Quick Action Shortcuts */}
      <QuickActions />

      {/* Main Investigation Workspace Grid: Cases Table + Activity Feed */}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12 items-start">
        <div className="xl:col-span-8 min-w-0">
          <RecentCasesTable
            globalSearch={globalSearch}
            onResetGlobalSearch={() =>
              setGlobalSearch && setGlobalSearch("")
            }
          />
        </div>
        <div className="xl:col-span-4 min-w-0">
          <ActivityTimeline />
        </div>
      </div>
    </div>
  );
}
