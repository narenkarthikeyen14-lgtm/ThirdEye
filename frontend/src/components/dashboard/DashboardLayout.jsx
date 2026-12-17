import { useState } from "react";
import { Outlet, useLocation, useNavigate } from "react-router-dom";
import Sidebar from "./Sidebar";
import Topbar from "./Topbar";
import { NAV_ITEMS } from "../../data/dashboardDemoData";
import { useAuth } from "../../context/AuthContext";

/**
 * Shared dashboard layout shell combining the fixed collapsible Sidebar,
 * sticky Topbar, and responsive main workspace container.
 */
export default function DashboardLayout() {
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [globalSearch, setGlobalSearch] = useState("");

  const { user, logout } = useAuth();
  const investigatorEmail = user?.official_email || "";
  const investigatorName = user?.full_name || "Investigator";
  const investigatorRole = user?.roles?.[0] || "Investigator";
  const investigatorCode = user?.investigator_code || "";

  const location = useLocation();
  const navigate = useNavigate();

  const resolvePageHeader = () => {
    const { pathname } = location;
    if (pathname === "/cases/new") {
      return {
        pageTitle: "Register New Case",
        breadcrumbLabel: "Case Management / Register New Case",
      };
    }
    if (pathname.startsWith("/cases/") && pathname.endsWith("/edit")) {
      const id = pathname.split("/")[2];
      return {
        pageTitle: `Edit Case ${id}`,
        breadcrumbLabel: `Case Management / ${id} / Edit`,
      };
    }
    if (pathname.startsWith("/cases/")) {
      const id = pathname.split("/")[2];
      return {
        pageTitle: `Case Dossier — ${id}`,
        breadcrumbLabel: `Case Management / ${id}`,
      };
    }
    if (pathname === "/evidence/upload") {
      return {
        pageTitle: "Upload Evidence",
        breadcrumbLabel: "Evidence Repository / Upload",
      };
    }
    if (pathname.startsWith("/evidence/")) {
      const id = pathname.split("/")[2];
      return {
        pageTitle: `Evidence Record — ${id}`,
        breadcrumbLabel: `Evidence Repository / ${id}`,
      };
    }
    if (pathname === "/image-analysis") {
      return {
        pageTitle: "Crime Scene Image Analysis",
        breadcrumbLabel: "Image Analysis",
      };
    }
    if (pathname === "/video-intelligence") {
      return {
        pageTitle: "CCTV Video Intelligence",
        breadcrumbLabel: "Video Intelligence",
      };
    }
    if (pathname === "/fingerprints/register") {
      return {
        pageTitle: "Register Fingerprint Evidence",
        breadcrumbLabel: "Fingerprint Records / Register",
      };
    }
    if (pathname === "/fingerprints/compare") {
      return {
        pageTitle: "Fingerprint Comparison Workspace",
        breadcrumbLabel: "Fingerprint Records / Compare",
      };
    }
    if (pathname.startsWith("/fingerprints/")) {
      const id = pathname.split("/")[2];
      return {
        pageTitle: `Fingerprint Examination — ${id}`,
        breadcrumbLabel: `Fingerprint Records / ${id}`,
      };
    }

    if (pathname === "/dna-records/register") {
      return {
        pageTitle: "Register DNA Evidence",
        breadcrumbLabel: "DNA Records / Register",
      };
    }

    if (pathname === "/dna-records/compare") {
      return {
        pageTitle: "DNA Profile Comparison Workspace",
        breadcrumbLabel: "DNA Records / Manual Comparison",
      };
    }

    if (pathname.startsWith("/dna-records/")) {
      const id = pathname.split("/")[2];
      return {
        pageTitle: `DNA Record Details — ${id}`,
        breadcrumbLabel: `DNA Records / ${id}`,
      };
    }

    if (pathname === "/correlation") {
      return {
        pageTitle: "Evidence Correlation Engine",
        breadcrumbLabel: "Evidence Correlation",
      };
    }

    if (pathname === "/investigation-management") {
      return {
        pageTitle: "Investigation Management",
        breadcrumbLabel: "Investigation Management",
      };
    }

    if (pathname === "/case-insights") {
      return {
        pageTitle: "AI-Assisted Case Insights",
        breadcrumbLabel: "AI Case Insights",
      };
    }

    if (pathname === "/reports") {
      return {
        pageTitle: "Investigation Reports",
        breadcrumbLabel: "Reports",
      };
    }

    if (pathname === "/reports/new") {
      return {
        pageTitle: "Create Investigation Report",
        breadcrumbLabel: "Reports / New Dossier",
      };
    }

    if (pathname.startsWith("/reports/") && pathname.endsWith("/edit")) {
      const id = pathname.split("/")[2];
      return {
        pageTitle: `Revise Report — ${id}`,
        breadcrumbLabel: `Reports / ${id} / Revise`,
      };
    }

    if (pathname.startsWith("/reports/")) {
      const id = pathname.split("/")[2];
      return {
        pageTitle: `Investigation Report — ${id}`,
        breadcrumbLabel: `Reports / ${id}`,
      };
    }

    const activeNav =
      NAV_ITEMS.find((item) => item.path === pathname) || NAV_ITEMS[0];
    return {
      pageTitle: activeNav.label,
      breadcrumbLabel: activeNav.label,
    };
  };

  const { pageTitle, breadcrumbLabel } = resolvePageHeader();

  const handleLogout = async () => {
    await logout();
    navigate("/", { replace: true });
  };

  return (
    <div className="min-h-screen bg-[#050608] text-[#D8E2EA] overflow-x-hidden">
      <Sidebar
        collapsed={collapsed}
        onToggleCollapse={() => setCollapsed((prev) => !prev)}
        mobileOpen={mobileOpen}
        onCloseMobile={() => setMobileOpen(false)}
      />

      {/* Main content region offset by sidebar width on desktop */}
      <div
        className={`flex min-h-screen flex-col transition-all duration-200 print:pl-0 ${
          collapsed ? "lg:pl-[74px]" : "lg:pl-64"
        }`}
      >
        <Topbar
          pageTitle={pageTitle}
          breadcrumbLabel={breadcrumbLabel}
          searchQuery={globalSearch}
          onSearchChange={setGlobalSearch}
          investigatorName={investigatorName}
          investigatorEmail={investigatorEmail}
          investigatorRole={investigatorRole}
          investigatorCode={investigatorCode}
          onOpenMobileMenu={() => setMobileOpen(true)}
          onLogout={handleLogout}
        />

        <main className="flex-1 px-4 py-5 sm:px-6 sm:py-6">
          <div className="mx-auto max-w-[1440px]">
            <Outlet
              context={{ globalSearch, setGlobalSearch, investigatorEmail }}
            />
          </div>
        </main>

        <footer className="border-t border-[rgba(110,150,180,0.14)] bg-[#050608] px-4 py-3 text-[11px] text-[#8293A5] sm:px-6 print:hidden">
          <div className="mx-auto flex max-w-[1440px] flex-col items-center justify-between gap-1.5 sm:flex-row">
            <span>
              ThirdEye Forensic Intelligence Platform — Authenticated Workspace
              (Connected to FastAPI &amp; PostgreSQL)
            </span>
            <span className="font-mono-tech text-[10px] text-[#00C8E8]">
              ADVISORY AI // HUMAN EXPERT REVIEW REQUIRED
            </span>
          </div>
        </footer>
      </div>
    </div>
  );
}
