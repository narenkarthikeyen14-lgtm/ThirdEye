import { useNavigate } from "react-router-dom";
import {
  ArrowUpRight,
  FileText,
  FolderKanban,
  FolderPlus,
  Upload,
} from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { canPerformWriteAction } from "../../utils/permissions";

const QUICK_ACTION_ITEMS = [
  {
    id: "register-case",
    label: "Register New Case",
    description: "Open case intake form",
    icon: FolderPlus,
    to: "/cases/new",
    primary: true,
    permission: "cases:create",
    requireWrite: true,
  },
  {
    id: "upload-evidence",
    label: "Upload Evidence",
    description: "Hash & store original file",
    icon: Upload,
    to: "/evidence/upload",
    primary: false,
    permission: "evidence:upload",
    requireWrite: true,
  },
  {
    id: "view-cases",
    label: "View All Cases",
    description: "Browse case registry",
    icon: FolderKanban,
    to: "/cases",
    primary: false,
    permission: "cases:view",
    requireWrite: false,
  },
  {
    id: "generate-report",
    label: "Generate Report",
    description: "Compile forensic dossier",
    icon: FileText,
    to: "/reports/new",
    primary: false,
    permission: "reports:generate",
    requireWrite: true,
  },
];

/**
 * Quick Action command buttons that route into the corresponding ThirdEye modules.
 */
export default function QuickActions() {
  const navigate = useNavigate();
  const { user, hasPermission } = useAuth();
  const visibleActions = QUICK_ACTION_ITEMS.filter((item) =>
    item.requireWrite
      ? canPerformWriteAction(user, hasPermission, item.permission)
      : hasPermission(item.permission)
  );

  return (
    <section
      aria-label="Quick Actions"
      className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-4 sm:p-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3.5">
        <div>
          <h2 className="text-base font-semibold text-[#D8E2EA]">
            Quick Actions
          </h2>
          <p className="mt-0.5 text-xs text-[#8293A5]">
            Launch investigation workflows or preview upcoming modules
          </p>
        </div>
        <span className="font-mono-tech text-[10px] uppercase tracking-wider text-[#00C8E8]">
          WORKFLOW SHORTCUTS
        </span>
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {visibleActions.map((action) => {
          const Icon = action.icon;
          return (
            <button
              key={action.id}
              type="button"
              onClick={() => navigate(action.to)}
              className={`group flex items-center justify-between gap-2.5 rounded-lg border p-3 text-left transition-colors cursor-pointer ${
                action.primary
                  ? "border-[rgba(0,200,232,0.45)] bg-[#101D2B] hover:border-[#00C8E8] hover:bg-[#132537]"
                  : "border-[rgba(110,150,180,0.18)] bg-[#0B1018] hover:border-[rgba(0,200,232,0.4)] hover:bg-[#101D2B]"
              }`}
            >
              <div className="flex items-center gap-2.5 min-w-0">
                <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md border border-[rgba(0,200,232,0.3)] bg-[#0D141E] text-[#00C8E8]">
                  <Icon className="h-4 w-4" />
                </div>
                <div className="min-w-0">
                  <p className="text-xs font-medium text-[#D8E2EA] whitespace-nowrap">
                    {action.label}
                  </p>
                  <p className="truncate text-[11px] text-[#8293A5]">
                    {action.description}
                  </p>
                </div>
              </div>
              <ArrowUpRight className="h-3.5 w-3.5 shrink-0 text-[#8293A5] transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:text-[#00C8E8]" />
            </button>
          );
        })}
      </div>
    </section>
  );
}
