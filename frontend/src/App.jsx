import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { AuthProvider, useAuth } from "./context/AuthContext";
import LoginPage from "./pages/LoginPage";
import DashboardLayout from "./components/dashboard/DashboardLayout";
import DashboardPage from "./pages/DashboardPage";
import CasesPage from "./pages/CasesPage";
import CaseFormPage from "./pages/CaseFormPage";
import CaseDetailsPage from "./pages/CaseDetailsPage";
import EvidenceRepositoryPage from "./pages/EvidenceRepositoryPage";
import UploadEvidencePage from "./pages/UploadEvidencePage";
import EvidenceDetailsPage from "./pages/EvidenceDetailsPage";
import ImageAnalysisPage from "./pages/ImageAnalysisPage";
import VideoIntelligencePage from "./pages/VideoIntelligencePage";
import FingerprintRecordsPage from "./pages/FingerprintRecordsPage";
import RegisterFingerprintPage from "./pages/RegisterFingerprintPage";
import FingerprintExaminationPage from "./pages/FingerprintExaminationPage";
import FingerprintComparisonPage from "./pages/FingerprintComparisonPage";
import DnaRecordsPage from "./pages/DnaRecordsPage";
import RegisterDnaPage from "./pages/RegisterDnaPage";
import DnaDetailsPage from "./pages/DnaDetailsPage";
import DnaComparisonPage from "./pages/DnaComparisonPage";
import EvidenceCorrelationPage from "./pages/EvidenceCorrelationPage";
import InvestigationManagementPage from "./pages/InvestigationManagementPage";
import CaseInsightsPage from "./pages/CaseInsightsPage";
import InvestigationReportsPage from "./pages/InvestigationReportsPage";
import ReportWizardPage from "./pages/ReportWizardPage";
import ReportDetailsPage from "./pages/ReportDetailsPage";
import ModuleComingSoonPage from "./pages/ModuleComingSoonPage";
import UnauthorizedView from "./components/auth/UnauthorizedView";
import { NAV_ITEMS } from "./data/dashboardDemoData";
import {
  getModulePermission,
  isRestrictedReviewerAccount,
} from "./utils/permissions";

/**
 * Route guard enforcing real FastAPI JWT authentication.
 */
function RequireAuth({ children }) {
  const { isAuthenticated, isInitializing } = useAuth();
  const location = useLocation();

  if (isInitializing) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#050608] text-xs font-mono-tech uppercase tracking-wider text-[#00C8E8]">
        Verifying ThirdEye Session...
      </div>
    );
  }

  if (!isAuthenticated) {
    return <Navigate to="/" state={{ from: location }} replace />;
  }

  return children;
}

/**
 * Route guard enforcing RBAC view/write permissions without leaking page data.
 */
function RequirePermission({ permission = null, requireWrite = false, children }) {
  const { user, hasPermission, isInitializing } = useAuth();

  if (isInitializing) {
    return null;
  }

  if (permission && !hasPermission(permission)) {
    return <UnauthorizedView requiredPermission={permission} />;
  }

  if (requireWrite && isRestrictedReviewerAccount(user)) {
    return <UnauthorizedView requiredPermission={permission} readOnlyBlocked />;
  }

  return children;
}

function App() {
  const placeholderModules = NAV_ITEMS.filter((item) => !item.implemented);

  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<LoginPage />} />
          <Route path="/login" element={<Navigate to="/" replace />} />

          <Route
            element={
              <RequireAuth>
                <DashboardLayout />
              </RequireAuth>
            }
          >
          <Route path="/dashboard" element={<DashboardPage />} />

          {/* Case Management Module */}
          <Route
            path="/cases"
            element={
              <RequirePermission permission={getModulePermission("cases")}>
                <CasesPage />
              </RequirePermission>
            }
          />
          <Route
            path="/cases/new"
            element={
              <RequirePermission permission="cases:create" requireWrite>
                <CaseFormPage mode="create" />
              </RequirePermission>
            }
          />
          <Route
            path="/cases/:caseId"
            element={
              <RequirePermission permission={getModulePermission("cases")}>
                <CaseDetailsPage />
              </RequirePermission>
            }
          />
          <Route
            path="/cases/:caseId/edit"
            element={
              <RequirePermission permission="cases:update" requireWrite>
                <CaseFormPage mode="edit" />
              </RequirePermission>
            }
          />

          {/* Evidence Management & Repository Module */}
          <Route
            path="/evidence"
            element={
              <RequirePermission permission={getModulePermission("evidence")}>
                <EvidenceRepositoryPage />
              </RequirePermission>
            }
          />
          <Route
            path="/evidence/upload"
            element={
              <RequirePermission permission="evidence:upload" requireWrite>
                <UploadEvidencePage />
              </RequirePermission>
            }
          />
          <Route
            path="/evidence/:evidenceId"
            element={
              <RequirePermission permission={getModulePermission("evidence")}>
                <EvidenceDetailsPage />
              </RequirePermission>
            }
          />

          {/* Crime Scene Image Analysis Module */}
          <Route
            path="/image-analysis"
            element={
              <RequirePermission permission={getModulePermission("image-analysis")}>
                <ImageAnalysisPage />
              </RequirePermission>
            }
          />

          {/* CCTV Video Intelligence Module */}
          <Route
            path="/video-intelligence"
            element={
              <RequirePermission permission={getModulePermission("video-intelligence")}>
                <VideoIntelligencePage />
              </RequirePermission>
            }
          />

          {/* Fingerprint Records & Analysis Module */}
          <Route
            path="/fingerprints"
            element={
              <RequirePermission permission={getModulePermission("fingerprints")}>
                <FingerprintRecordsPage />
              </RequirePermission>
            }
          />
          <Route
            path="/fingerprints/register"
            element={
              <RequirePermission permission={getModulePermission("fingerprints")} requireWrite>
                <RegisterFingerprintPage />
              </RequirePermission>
            }
          />
          <Route
            path="/fingerprints/compare"
            element={
              <RequirePermission permission={getModulePermission("fingerprints")}>
                <FingerprintComparisonPage />
              </RequirePermission>
            }
          />
          <Route
            path="/fingerprints/:recordId"
            element={
              <RequirePermission permission={getModulePermission("fingerprints")}>
                <FingerprintExaminationPage />
              </RequirePermission>
            }
          />

          {/* DNA Records & Laboratory Report Management Module */}
          <Route
            path="/dna-records"
            element={
              <RequirePermission permission={getModulePermission("dna-records")}>
                <DnaRecordsPage />
              </RequirePermission>
            }
          />
          <Route
            path="/dna-records/register"
            element={
              <RequirePermission permission={getModulePermission("dna-records")} requireWrite>
                <RegisterDnaPage />
              </RequirePermission>
            }
          />
          <Route
            path="/dna-records/compare"
            element={
              <RequirePermission permission={getModulePermission("dna-records")}>
                <DnaComparisonPage />
              </RequirePermission>
            }
          />
          <Route
            path="/dna-records/:recordId"
            element={
              <RequirePermission permission={getModulePermission("dna-records")}>
                <DnaDetailsPage />
              </RequirePermission>
            }
          />

          {/* Evidence Correlation Engine Module */}
          <Route
            path="/correlation"
            element={
              <RequirePermission permission={getModulePermission("correlation")}>
                <EvidenceCorrelationPage />
              </RequirePermission>
            }
          />

          {/* Investigation Timeline & Task Management Module */}
          <Route
            path="/investigation-management"
            element={
              <RequirePermission permission={getModulePermission("investigation-management")}>
                <InvestigationManagementPage />
              </RequirePermission>
            }
          />

          {/* AI-Assisted Case Insights Module */}
          <Route
            path="/case-insights"
            element={
              <RequirePermission permission={getModulePermission("case-insights")}>
                <CaseInsightsPage />
              </RequirePermission>
            }
          />

          {/* Investigation Report Generation Module */}
          <Route
            path="/reports"
            element={
              <RequirePermission permission={getModulePermission("reports")}>
                <InvestigationReportsPage />
              </RequirePermission>
            }
          />
          <Route
            path="/reports/new"
            element={
              <RequirePermission permission="reports:generate" requireWrite>
                <ReportWizardPage mode="create" />
              </RequirePermission>
            }
          />
          <Route
            path="/reports/:reportId"
            element={
              <RequirePermission permission={getModulePermission("reports")}>
                <ReportDetailsPage />
              </RequirePermission>
            }
          />
          <Route
            path="/reports/:reportId/edit"
            element={
              <RequirePermission permission="reports:generate" requireWrite>
                <ReportWizardPage mode="edit" />
              </RequirePermission>
            }
          />

          {/* Upcoming Modules */}
          {placeholderModules.map((mod) => (
            <Route
              key={mod.id}
              path={mod.path}
              element={<ModuleComingSoonPage moduleItem={mod} />}
            />
          ))}
        </Route>

        <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}

export default App;
