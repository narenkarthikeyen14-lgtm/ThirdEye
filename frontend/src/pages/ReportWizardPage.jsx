import { useEffect, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ArrowLeft, FileText, ShieldAlert } from "lucide-react";
import { listCases } from "../services/caseService";
import {
  REPORT_TEMPLATES,
  createReport,
  createReportVersion,
  getReportById,
  updateReportDraft,
} from "../services/reportService";

export default function ReportWizardPage({ mode = "create" }) {
  const { reportId } = useParams();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const initialCaseId = searchParams.get("caseId") || "";

  const [cases, setCases] = useState([]);
  const [caseId, setCaseId] = useState(initialCaseId);
  const [title, setTitle] = useState("");
  const [templateId, setTemplateId] = useState("COMPREHENSIVE_FORENSIC");
  const [executiveSummary, setExecutiveSummary] = useState("");
  const [objectivesAndScope, setObjectivesAndScope] = useState("");
  const [incidentBackground, setIncidentBackground] = useState("");
  const [investigativeMethodology, setInvestigativeMethodology] = useState("");
  const [investigatorObservations, setInvestigatorObservations] = useState("");
  const [conclusionAndRecommendations, setConclusionAndRecommendations] =
    useState("");
  const [persistArtifact, setPersistArtifact] = useState(true);
  const [existingReport, setExistingReport] = useState(null);
  const [loading, setLoading] = useState(mode === "edit");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    listCases({ page: 1, pageSize: 100 })
      .then((res) => setCases(res?.items || []))
      .catch(() => setCases([]));
  }, []);

  useEffect(() => {
    if (mode !== "edit" || !reportId) return;
    let active = true;
    getReportById(reportId)
      .then((rpt) => {
        if (!active) return;
        setExistingReport(rpt);
        setCaseId(rpt.caseId);
        setTitle(rpt.title);
        const latest = rpt.versions?.[rpt.versions.length - 1];
        if (latest?.contentJson?.template_id) {
          setTemplateId(latest.contentJson.template_id);
        }
      })
      .catch((err) => {
        if (active) setError(err?.message || "Failed to load report.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [mode, reportId]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    if (title.trim().length < 3) {
      setError("Report title must be at least 3 characters.");
      return;
    }

    const investigatorSections = {
      ...(executiveSummary.trim() ? { executive_summary: executiveSummary.trim() } : {}),
      ...(objectivesAndScope.trim()
        ? { objectives_and_scope: objectivesAndScope.trim() }
        : {}),
      ...(incidentBackground.trim()
        ? { incident_background: incidentBackground.trim() }
        : {}),
      ...(investigativeMethodology.trim()
        ? { investigative_methodology: investigativeMethodology.trim() }
        : {}),
      ...(investigatorObservations.trim()
        ? { investigator_observations: investigatorObservations.trim() }
        : {}),
      ...(conclusionAndRecommendations.trim()
        ? { conclusion_and_recommendations: conclusionAndRecommendations.trim() }
        : {}),
    };

    setSubmitting(true);
    try {
      if (mode === "edit" && reportId) {
        if (existingReport?.status === "DRAFT" && title.trim() !== existingReport.title) {
          await updateReportDraft(reportId, { title: title.trim() });
        }
        await createReportVersion(reportId, {
          templateId,
          investigatorSections:
            Object.keys(investigatorSections).length > 0
              ? investigatorSections
              : null,
          includeCaseSummary: true,
          persistArtifact,
        });
        navigate(`/reports/${reportId}`);
      } else {
        if (!caseId) {
          setError("Please select an authorized case.");
          setSubmitting(false);
          return;
        }
        const created = await createReport({
          caseId,
          title: title.trim(),
          templateId,
          investigatorSections:
            Object.keys(investigatorSections).length > 0
              ? investigatorSections
              : null,
          persistArtifact,
        });
        navigate(`/reports/${created.id}`);
      }
    } catch (err) {
      setError(err?.message || "Failed to save forensic report.");
    } finally {
      setSubmitting(false);
    }
  };

  if (loading) {
    return (
      <div className="p-8 text-center text-xs text-[#00C8E8]">
        Loading report workspace...
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-4xl space-y-5">
      <Link
        to={mode === "edit" && reportId ? `/reports/${reportId}` : "/reports"}
        className="inline-flex items-center gap-1.5 text-xs text-[#00C8E8] hover:underline"
      >
        <ArrowLeft className="h-3.5 w-3.5" />
        <span>Back</span>
      </Link>

      <div className="rounded-xl border border-[rgba(0,200,232,0.3)] bg-[#0B1018] px-4 py-3 flex items-start gap-2.5 text-xs text-[#D8E2EA]">
        <ShieldAlert className="h-4 w-4 text-[#00C8E8] shrink-0 mt-0.5" />
        <p>
          Reports assemble authorized backend case data using one of the 7
          forensic templates. Investigator narratives must not assert guilt or
          conclusive proof.
        </p>
      </div>

      <form
        onSubmit={handleSubmit}
        className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-6 space-y-4"
      >
        <div className="flex items-center gap-2 border-b border-[rgba(110,150,180,0.14)] pb-3">
          <FileText className="h-5 w-5 text-[#00C8E8]" />
          <h1 className="text-base font-semibold text-[#D8E2EA]">
            {mode === "edit"
              ? `Create New Immutable Version (${existingReport?.reportCode || ""})`
              : "Generate Forensic Investigation Report"}
          </h1>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          {mode !== "edit" && (
            <div className="space-y-1">
              <label className="block text-xs font-medium text-[#D8E2EA]">
                Case *
              </label>
              <select
                value={caseId}
                onChange={(e) => setCaseId(e.target.value)}
                className="te-input w-full px-3 py-2 text-xs"
              >
                <option value="" className="bg-[#0B1018]">
                  Select case...
                </option>
                {cases.map((c) => (
                  <option key={c.id} value={c.id} className="bg-[#0B1018]">
                    {c.caseCode} — {c.title}
                  </option>
                ))}
              </select>
            </div>
          )}

          <div className="space-y-1">
            <label className="block text-xs font-medium text-[#D8E2EA]">
              Report Template *
            </label>
            <select
              value={templateId}
              onChange={(e) => setTemplateId(e.target.value)}
              className="te-input w-full px-3 py-2 text-xs"
            >
              {REPORT_TEMPLATES.map((t) => (
                <option key={t.id} value={t.id} className="bg-[#0B1018]">
                  {t.name} ({t.id})
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="space-y-1">
          <label className="block text-xs font-medium text-[#D8E2EA]">
            Report Title *
          </label>
          <input
            type="text"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="e.g., Preliminary Forensic Investigation Report"
            className="te-input w-full px-3 py-2 text-xs"
          />
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <textarea
            rows={3}
            value={executiveSummary}
            onChange={(e) => setExecutiveSummary(e.target.value)}
            placeholder="Executive Summary (optional)"
            className="te-input px-3 py-2 text-xs"
          />
          <textarea
            rows={3}
            value={objectivesAndScope}
            onChange={(e) => setObjectivesAndScope(e.target.value)}
            placeholder="Objectives & Scope (optional)"
            className="te-input px-3 py-2 text-xs"
          />
          <textarea
            rows={3}
            value={incidentBackground}
            onChange={(e) => setIncidentBackground(e.target.value)}
            placeholder="Incident Background (optional)"
            className="te-input px-3 py-2 text-xs"
          />
          <textarea
            rows={3}
            value={investigativeMethodology}
            onChange={(e) => setInvestigativeMethodology(e.target.value)}
            placeholder="Investigative Methodology (optional)"
            className="te-input px-3 py-2 text-xs"
          />
          <textarea
            rows={3}
            value={investigatorObservations}
            onChange={(e) => setInvestigatorObservations(e.target.value)}
            placeholder="Investigator Observations (optional)"
            className="te-input px-3 py-2 text-xs"
          />
          <textarea
            rows={3}
            value={conclusionAndRecommendations}
            onChange={(e) => setConclusionAndRecommendations(e.target.value)}
            placeholder="Conclusions & Recommendations (optional)"
            className="te-input px-3 py-2 text-xs"
          />
        </div>

        <label className="flex items-center gap-2 text-xs text-[#D8E2EA]">
          <input
            type="checkbox"
            checked={persistArtifact}
            onChange={(e) => setPersistArtifact(e.target.checked)}
          />
          <span>
            Persist canonical SHA-256 PDF artifact in Evidence Vault
          </span>
        </label>

        {error && <p className="text-xs text-red-400">{error}</p>}

        <button
          type="submit"
          disabled={submitting}
          className="te-btn-primary w-full py-2.5 text-xs font-semibold cursor-pointer disabled:opacity-50"
        >
          {submitting
            ? "Assembling & Saving..."
            : mode === "edit"
            ? "Create Immutable Report Version"
            : "Create Forensic Report"}
        </button>
      </form>
    </div>
  );
}
