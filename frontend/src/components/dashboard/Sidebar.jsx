import { NavLink } from "react-router-dom";
import { ChevronLeft, ChevronRight, X } from "lucide-react";
import { NAV_ITEMS } from "../../data/dashboardDemoData";
import { useAuth } from "../../context/AuthContext";
import { getModulePermission } from "../../utils/permissions";

/**
 * Fixed, collapsible left navigation sidebar for the ThirdEye dashboard.
 * Renders as a persistent rail on desktop and a slide-over drawer on smaller screens.
 */
export default function Sidebar({
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onCloseMobile,
}) {
  const { hasPermission } = useAuth();
  const visibleNavItems = NAV_ITEMS.filter((item) => {
    const required = getModulePermission(item.id);
    return !required || hasPermission(required);
  });

  return (
    <>
      {/* Mobile backdrop overlay */}
      {mobileOpen && (
        <div
          aria-hidden="true"
          onClick={onCloseMobile}
          className="fixed inset-0 z-40 bg-black/70 backdrop-blur-xs lg:hidden"
        />
      )}

      <aside
        aria-label="Primary Investigation Navigation"
        className={`fixed inset-y-0 left-0 z-50 flex flex-col border-r border-[rgba(110,150,180,0.18)] bg-[#0B1018] transition-all duration-200 print:hidden ${
          collapsed ? "lg:w-[74px]" : "lg:w-64"
        } ${
          mobileOpen ? "translate-x-0 w-64" : "-translate-x-full lg:translate-x-0"
        }`}
      >
        {/* Top brand bar */}
        <div
          className={`flex h-16 shrink-0 items-center border-b border-[rgba(110,150,180,0.16)] px-3.5 ${
            collapsed ? "lg:justify-center" : "justify-between"
          }`}
        >
          <div className="flex items-center gap-2.5 min-w-0">
            {/* Compact ThirdEye optical mark */}
            <div
              className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-[rgba(0,200,232,0.35)] bg-[#050608]"
              aria-hidden="true"
            >
              <svg
                viewBox="0 0 32 32"
                fill="none"
                xmlns="http://www.w3.org/2000/svg"
                className="h-5 w-5"
              >
                <path
                  d="M3.5 16C6.4 10.7 10.9 7.8 16 7.8C21.1 7.8 25.6 10.7 28.5 16C25.6 21.3 21.1 24.2 16 24.2C10.9 24.2 6.4 21.3 3.5 16Z"
                  stroke="#00C8E8"
                  strokeWidth="1.8"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
                <circle
                  cx="16"
                  cy="16"
                  r="4.4"
                  stroke="#267BFF"
                  strokeWidth="1.35"
                />
                <circle cx="16" cy="16" r="2" fill="#00C8E8" />
              </svg>
            </div>

            {!collapsed && (
              <div className="min-w-0">
                <p className="text-base font-semibold tracking-tight text-[#D8E2EA] leading-none">
                  Third<span className="text-[#00C8E8]">Eye</span>
                </p>
                <p className="font-mono-tech mt-1 text-[9px] uppercase tracking-[0.16em] text-[#8293A5] truncate">
                  COMMAND PORTAL
                </p>
              </div>
            )}
          </div>

          {/* Mobile close button */}
          <button
            type="button"
            onClick={onCloseMobile}
            aria-label="Close navigation menu"
            className="rounded-md p-1.5 text-[#8293A5] hover:bg-[#101D2B] hover:text-[#D8E2EA] lg:hidden"
          >
            <X className="h-4 w-4" />
          </button>

          {/* Desktop collapse toggle (shown in header when expanded) */}
          {!collapsed && (
            <button
              type="button"
              onClick={onToggleCollapse}
              aria-label="Collapse sidebar"
              title="Collapse sidebar"
              className="hidden lg:inline-flex rounded-md border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-1.5 text-[#8293A5] transition-colors hover:border-[#00C8E8]/45 hover:text-[#D8E2EA]"
            >
              <ChevronLeft className="h-4 w-4" />
            </button>
          )}
        </div>

        {/* Navigation links */}
        <nav className="flex-1 overflow-y-auto px-2.5 py-4 space-y-1">
          {!collapsed && (
            <p className="font-mono-tech px-2.5 pb-2 text-[10px] uppercase tracking-wider text-[#5B6D80]">
              Forensic Modules
            </p>
          )}

          {visibleNavItems.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.id}
                to={item.path}
                onClick={onCloseMobile}
                title={collapsed ? item.label : undefined}
                className={({ isActive }) =>
                  `group relative flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors ${
                    collapsed ? "lg:justify-center lg:px-2" : ""
                  } ${
                    isActive
                      ? "bg-[#101D2B] text-[#D8E2EA] border border-[rgba(0,200,232,0.35)]"
                      : "text-[#8293A5] border border-transparent hover:bg-[#0D141E] hover:text-[#D8E2EA]"
                  }`
                }
              >
                {({ isActive }) => (
                  <>
                    {/* Active cyan left accent bar */}
                    {isActive && (
                      <span
                        aria-hidden="true"
                        className="absolute left-0 top-2 bottom-2 w-[3px] rounded-r bg-[#00C8E8]"
                      />
                    )}
                    <Icon
                      className={`h-4 w-4 shrink-0 transition-colors ${
                        isActive
                          ? "text-[#00C8E8]"
                          : "text-[#8293A5] group-hover:text-[#D8E2EA]"
                      }`}
                    />
                    {!collapsed && (
                      <span className="truncate">{item.label}</span>
                    )}
                  </>
                )}
              </NavLink>
            );
          })}
        </nav>

        {/* Bottom collapse/status strip */}
        <div className="border-t border-[rgba(110,150,180,0.16)] p-3">
          {collapsed ? (
            <button
              type="button"
              onClick={onToggleCollapse}
              aria-label="Expand sidebar"
              title="Expand sidebar"
              className="hidden lg:flex w-full items-center justify-center rounded-md border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-2 text-[#8293A5] transition-colors hover:border-[#00C8E8]/45 hover:text-[#D8E2EA]"
            >
              <ChevronRight className="h-4 w-4" />
            </button>
          ) : (
            <div className="rounded-lg border border-[rgba(110,150,180,0.16)] bg-[#0D141E] px-3 py-2.5">
              <div className="flex items-center gap-2">
                <span className="h-2 w-2 rounded-full bg-[#00C8E8]" />
                <span className="font-mono-tech text-[10px] uppercase tracking-wider text-[#D8E2EA]">
                  RBAC SESSION ACTIVE
                </span>
              </div>
              <p className="mt-1 text-[11px] text-[#8293A5] leading-snug">
                Permissions enforced via authenticated backend profile.
              </p>
            </div>
          )}
        </div>
      </aside>
    </>
  );
}
