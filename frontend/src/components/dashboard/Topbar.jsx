import { useEffect, useRef, useState } from "react";
import {
  Bell,
  ChevronDown,
  LogOut,
  Menu,
  Search,
  Shield,
  UserCheck,
} from "lucide-react";
import { DEMO_NOTIFICATIONS } from "../../data/dashboardDemoData";

/**
 * Top navigation header with dynamic breadcrumb, global search input,
 * sample notifications popover, and investigator profile dropdown with demo logout.
 */
export default function Topbar({
  pageTitle,
  breadcrumbLabel,
  searchQuery,
  onSearchChange,
  investigatorName,
  investigatorEmail,
  investigatorRole,
  investigatorCode,
  onOpenMobileMenu,
  onLogout,
  onDemoLogout,
}) {
  const [notifOpen, setNotifOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);

  const notifRef = useRef(null);
  const profileRef = useRef(null);

  useEffect(() => {
    const handleClickOutside = (event) => {
      if (notifRef.current && !notifRef.current.contains(event.target)) {
        setNotifOpen(false);
      }
      if (profileRef.current && !profileRef.current.contains(event.target)) {
        setProfileOpen(false);
      }
    };

    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  const displayEmail = investigatorEmail || "investigator@thirdeye.local";
  const displayName = investigatorName || "Investigator";
  const displayRole = investigatorRole || "Investigator";
  const handleLogoutClick = onLogout || onDemoLogout;

  return (
    <header className="sticky top-0 z-30 flex h-16 shrink-0 items-center justify-between gap-3 border-b border-[rgba(110,150,180,0.18)] bg-[#0B1018]/95 px-4 backdrop-blur-md sm:px-6 print:hidden">
      {/* Left: Mobile menu button + Breadcrumb & Page title */}
      <div className="flex items-center gap-3 min-w-0">
        <button
          type="button"
          onClick={onOpenMobileMenu}
          aria-label="Open navigation menu"
          className="inline-flex rounded-lg border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-2 text-[#8293A5] hover:border-[#00C8E8]/45 hover:text-[#D8E2EA] lg:hidden"
        >
          <Menu className="h-4 w-4" />
        </button>

        <div className="min-w-0">
          <div className="flex items-center gap-1.5 text-[11px] text-[#8293A5]">
            <span className="font-mono-tech uppercase tracking-wider text-[#00C8E8]">
              ThirdEye
            </span>
            <span aria-hidden="true">/</span>
            <span className="truncate">{breadcrumbLabel}</span>
          </div>
          <h1 className="truncate text-sm sm:text-base font-semibold tracking-tight text-[#D8E2EA]">
            {pageTitle}
          </h1>
        </div>
      </div>

      {/* Right: Global Search, Notifications, Investigator Profile */}
      <div className="flex items-center gap-2.5 sm:gap-3">
        {/* Global search */}
        <div className="relative hidden md:block w-64 lg:w-72">
          <Search
            aria-hidden="true"
            className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#8293A5]"
          />
          <input
            type="search"
            value={searchQuery}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder="Search demo cases, IDs, categories..."
            aria-label="Global investigation search"
            className="te-input w-full py-1.5 pl-9 pr-3 text-xs"
          />
        </div>

        {/* Notifications */}
        <div ref={notifRef} className="relative">
          <button
            type="button"
            onClick={() => {
              setNotifOpen((prev) => !prev);
              setProfileOpen(false);
            }}
            aria-label="View notifications"
            aria-expanded={notifOpen}
            className="relative inline-flex h-9 w-9 items-center justify-center rounded-lg border border-[rgba(110,150,180,0.18)] bg-[#0D141E] text-[#8293A5] transition-colors hover:border-[#00C8E8]/45 hover:text-[#D8E2EA]"
          >
            <Bell className="h-4 w-4" />
            <span
              aria-hidden="true"
              className="absolute right-2 top-2 h-1.5 w-1.5 rounded-full bg-[#00C8E8]"
            />
          </button>

          {notifOpen && (
            <div
              role="region"
              aria-label="Sample Notifications"
              className="absolute right-0 mt-2 w-80 rounded-xl border border-[rgba(110,150,180,0.24)] bg-[#0D141E] p-3 shadow-2xl"
            >
              <div className="flex items-center justify-between border-b border-[rgba(110,150,180,0.14)] pb-2 mb-2">
                <span className="text-xs font-semibold text-[#D8E2EA]">
                  System Alerts
                </span>
                <span className="font-mono-tech rounded border border-[rgba(0,200,232,0.3)] bg-[#101D2B] px-1.5 py-0.5 text-[10px] text-[#00C8E8]">
                  DEMO FEED
                </span>
              </div>
              <div className="space-y-2">
                {DEMO_NOTIFICATIONS.map((item) => (
                  <div
                    key={item.id}
                    className="rounded-lg border border-[rgba(110,150,180,0.12)] bg-[#0B1018] p-2.5 text-xs"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <p className="font-medium text-[#D8E2EA]">{item.title}</p>
                      <span className="font-mono-tech text-[10px] text-[#8293A5] shrink-0">
                        {item.time}
                      </span>
                    </div>
                    <p className="mt-1 text-[11px] text-[#8293A5] leading-snug">
                      {item.detail}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Investigator Profile Dropdown */}
        <div ref={profileRef} className="relative">
          <button
            type="button"
            onClick={() => {
              setProfileOpen((prev) => !prev);
              setNotifOpen(false);
            }}
            aria-expanded={profileOpen}
            aria-haspopup="menu"
            className="flex items-center gap-2.5 rounded-lg border border-[rgba(110,150,180,0.18)] bg-[#0D141E] px-2.5 py-1.5 text-left transition-colors hover:border-[#00C8E8]/45"
          >
            <div className="flex h-7 w-7 items-center justify-center rounded-md border border-[rgba(0,200,232,0.35)] bg-[#101D2B] text-[#00C8E8]">
              <Shield className="h-3.5 w-3.5" />
            </div>
            <div className="hidden sm:block min-w-0 max-w-[160px]">
              <p className="truncate text-xs font-medium text-[#D8E2EA] leading-tight">
                {displayName}
              </p>
              <p className="font-mono-tech truncate text-[10px] text-[#8293A5]">
                {displayEmail}
              </p>
            </div>
            <ChevronDown className="h-3.5 w-3.5 text-[#8293A5]" />
          </button>

          {profileOpen && (
            <div
              role="menu"
              className="absolute right-0 mt-2 w-64 rounded-xl border border-[rgba(110,150,180,0.24)] bg-[#0D141E] p-2 shadow-2xl"
            >
              <div className="border-b border-[rgba(110,150,180,0.14)] px-2.5 py-2 mb-1.5">
                <div className="flex items-center gap-1.5">
                  <UserCheck className="h-3.5 w-3.5 text-[#00C8E8]" />
                  <span className="text-xs font-semibold text-[#D8E2EA] truncate">
                    {displayName}
                  </span>
                </div>
                <p className="font-mono-tech mt-1 truncate text-[11px] text-[#8293A5]">
                  {displayEmail}
                </p>
                <p className="mt-1 text-[10px] text-[#00C8E8] font-mono-tech">
                  {displayRole}
                  {investigatorCode ? ` · ${investigatorCode}` : ""}
                </p>
              </div>

              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  setProfileOpen(false);
                  if (handleLogoutClick) handleLogoutClick();
                }}
                className="flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-xs font-medium text-[#D8E2EA] transition-colors hover:bg-[#101D2B] hover:text-[#00C8E8] cursor-pointer"
              >
                <LogOut className="h-3.5 w-3.5 text-[#00C8E8]" />
                <span>Sign Out</span>
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
