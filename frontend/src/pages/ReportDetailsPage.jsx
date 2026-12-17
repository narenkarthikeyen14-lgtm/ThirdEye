import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  ArrowLeft,
  CheckCircle2,
  Download,
  FileText,
  History,
  Pencil,
  Send,
  ShieldAlert,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { canPerformWriteAction } from "../utils/permissions";
import {
  REPORT_REVIEW_DECISIONS,
  downloadReportPdfBlob,
  exportReportVersion,
  getReportById,
  reviewReport,
  submitReport,
} from "../services/reportService";
import { getReportStatusBadgeClass } from "../components/reports/reportBadges";
import { formatDateTime } from "../components/cases/caseBadges";

function formatReportLabel(value) {
  return String(value)
    .replace(/_/g, " ")
    .replace(/([a-z])([A-Z])/g, "$1 $2")
    .replace(/\b\w/g, (char) => char.toUpperCase());
}

function ReportDataView({ value }) {
  let data = value;

  if (typeof data === "string") {
    try {
      data = JSON.parse(data);
    } catch {
      return (
        <p className="min-w-0 text-sm text-[#D0E2EA] whitespace-pre-wrap break-words [overflow-wrap:anywhere]">
          {data}
        </p>
      );
    }
  }

  if (data === null || data === undefined) {
    return <span className="text-sm text-[#8293A5]">Not available</span>;
  }

  if (typeof data !== "object") {
    return (
      <span className="min-w-0 text-sm text-[#D0E2EA] break-words [overflow-wrap:anywhere]">
        {String(data)}
      </span>
    );
  }

  if (Array.isArray(data)) {
    if (data.length === 0) {
      return <span className="text-sm text-[#8293A5]">No records</span>;
    }

    return (
      <div className="w-full min-w-0 divide-y divide-[rgba(110,150,180,0.18)]">
        {data.map((item, index) => (
          <div key={index} className="min-w-0 py-3 first:pt-0 last:pb-0">
            {typeof item === "object" && item !== null ? (
              <ReportDataView value={item} />
            ) : (
              <p className="text-sm text-[#D0E2EA] break-words [overflow-wrap:anywhere]">
                {String(item)}
              </p>
            )}
          </div>
        ))}
      </div>
    );
  }

  return (
    <div className="w-full min-w-0 overflow-hidden">
      <table className="w-full table-fixed border-collapse text-left">
        <tbody>
          {Object.entries(data).map(([key, item]) => (
            <tr
              key={key}
              className="border-b border-[rgba(110,150,180,0.14)] last:border-b-0"
            >
              <th className="w-[24%] py-2.5 pr-3 align-top text-[11px] font-semibold uppercase tracking-wide text-[#60C8E8] break-words [overflow-wrap:anywhere]">
                {formatReportLabel(key)}
              </th>
              <td className="w-[76%] min-w-0 py-2.5 text-sm text-[#D0E2EA] break-words [overflow-wrap:anywhere]">
                <ReportDataView value={item} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function ReportDetailsPage() {
  const { reportId } = useParams();
  const { user, hasPermission } = useAuth();
  const canGenerate = canPerformWriteAction(
    user,
    hasPermission,
    "reports:generate"
  );
  const canReview = canPerformWriteAction(user, hasPermission, "reports:review");

  const [report, setReport] = useState(null);
  const [selectedVersionId, setSelectedVersionId] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [exporting, setExporting] = useState("");

  // Review state
  const [reviewDecision, setReviewDecision] = useState("APPROVED");
  const [reviewRationale, setReviewRationale] = useState("");
  const [submittingReview, setSubmittingReview] = useState(false);

  const loadReport = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const rpt = await getReportById(reportId);
      setReport(rpt);
      const latest = rpt.versions?.[rpt.versions.length - 1];
      setSelectedVersionId((prev) => prev || latest?.id || "");
    } catch (err) {
      setError(err?.message || "Failed to load investigation report.");
    } finally {
      setLoading(false);
    }
  }, [reportId]);

  useEffect(() => {
    Promise.resolve().then(() => loadReport());
  }, [loadReport]);

  const activeVersion =
    report?.versions?.find((v) => v.id === selectedVersionId) ||
    report?.versions?.[report.versions.length - 1] ||
    null;

  const handleSubmitForReview = async () => {
    if (!canGenerate || !report) return;
    setError("");
    setNotice("");
    try {
      await submitReport(report.id);
      await loadReport();
      setNotice("Report submitted for supervisor review.");
    } catch (err) {
      setError(err?.message || "Failed to submit report.");
    }
  };

  const handleReviewSubmit = async (e) => {
    e.preventDefault();
    if (!canReview || !report || !activeVersion) return;
    if (reviewRationale.trim().length < 5) {
      setError("Review rationale must be at least 5 characters.");
      return;
    }
    setSubmittingReview(true);
    setError("");
    setNotice("");
    try {
      await reviewReport(report.id, {
        versionId: activeVersion.id,
        reviewDecision,
        rationale: reviewRationale.trim(),
      });
      setReviewRationale("");
      await loadReport();
      setNotice(`Recorded review decision: ${reviewDecision}.`);
    } catch (err) {
      setError(err?.message || "Failed to submit report review.");
    } finally {
      setSubmittingReview(false);
    }
  };

  const handleExport = async (format) => {
    if (!canGenerate || !report || !activeVersion) return;
    setExporting(format);
    setError("");
    setNotice("");
    try {
      if (format === "pdf") {
        const { blob, filename } = await downloadReportPdfBlob(
          report.id,
          activeVersion.id
        );
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download =
          filename || `${report.reportCode}-v${activeVersion.versionNumber}.pdf`;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        URL.revokeObjectURL(url);
        setNotice(`Downloaded ${a.download} (SHA-256 verified/sanitized by server).`);
      } else {
        const res = await exportReportVersion(
          report.id,
          activeVersion.id,
          format
        );
        const text =
          format === "json"
            ? JSON.stringify(res.contentJson, null, 2)
            : res.markdownContent || "";
        const blob = new Blob([text], {
          type: format === "json" ? "application/json" : "text/markdown",
        });
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `${report.reportCode}-v${activeVersion.versionNumber}.${
          format === "json" ? "json" : "md"
        }`;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        URL.revokeObjectURL(url);
        setNotice(`Exported ${format.toUpperCase()} report.`);
      }
    } catch (err) {
      setError(err?.message || `Failed to export ${format.toUpperCase()} report.`);
    } finally {
      setExporting("");
    }
  };

  if (loading) {
    return (
      <div className="p-8 text-center text-xs text-[#00C8E8]">
        Loading investigation report...
      </div>
    );
  }

  if (!report) {
    return (
      <div className="p-8 text-center space-y-3">
        <p className="text-sm text-red-400">{error || "Report not found."}</p>
        <Link to="/reports" className="text-xs text-[#00C8E8] hover:underline">
          ← Back to Reports
        </Link>
      </div>
    );
  }

  const sections = Array.isArray(activeVersion?.contentJson?.sections)
    ? activeVersion.contentJson.sections
    : [];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          to="/reports"
          className="inline-flex items-center gap-1.5 text-xs text-[#00C8E8] hover:underline"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          <span>Back to Investigation Reports</span>
        </Link>
        <div className="flex flex-wrap items-center gap-2">
          {canGenerate &&
            (report.status === "DRAFT" ||
              report.status === "CHANGES_REQUESTED") && (
              <>
                <Link
                  to={`/reports/${report.id}/edit`}
                  className="inline-flex items-center gap-1 rounded-lg border border-[rgba(0,200,232,0.4)] bg-[#101D2B] px-3 py-1.5 text-xs text-[#00C8E8]"
                >
                  <Pencil className="h-3.5 w-3.5" />
                  <span>New Version / Edit</span>
                </Link>
                <button
                  type="button"
                  onClick={handleSubmitForReview}
                  className="te-btn-primary inline-flex items-center gap-1 px-3 py-1.5 text-xs font-semibold cursor-pointer"
                >
                  <Send className="h-3.5 w-3.5" />
                  <span>Submit for Review</span>
                </button>
              </>
            )}
        </div>
      </div>

      <div className="rounded-xl border border-[rgba(0,200,232,0.3)] bg-[#0B1018] px-4 py-3 flex items-start gap-2.5 text-xs text-[#D8E2EA]">
        <ShieldAlert className="h-4 w-4 text-[#00C8E8] shrink-0 mt-0.5" />
        <p>
          Sections and exports are dynamically filtered on the server according
          to your biometric permissions (<code>biometrics:fingerprint</code> /{" "}
          <code>biometrics:dna</code>). Preliminary AI outputs never represent
          conclusive proof.
        </p>
      </div>

      {error && <p className="text-xs text-red-400">{error}</p>}
      {notice && <p className="text-xs text-[#00C8E8]">{notice}</p>}

      {/* Report Header + Export Controls */}
      <section className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[rgba(110,150,180,0.14)] pb-3">
          <div className="space-y-1">
            <div className="flex items-center gap-2">
              <FileText className="h-5 w-5 text-[#00C8E8]" />
              <span className="font-mono-tech text-sm font-semibold text-[#00C8E8]">
                {report.reportCode}
              </span>
              <span
                className={`rounded border px-2 py-0.5 text-[10px] ${getReportStatusBadgeClass(
                  report.status
                )}`}
              >
                {report.status}
              </span>
            </div>
            <h1 className="text-lg font-semibold text-[#D8E2EA]">
              {report.title}
            </h1>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <select
              value={activeVersion?.id || ""}
              onChange={(e) => setSelectedVersionId(e.target.value)}
              className="te-input px-3 py-1.5 text-xs"
            >
              {(report.versions || []).map((v) => (
                <option key={v.id} value={v.id} className="bg-[#0B1018]">
                  v{v.versionNumber} ({formatDateTime(v.createdAt)})
                </option>
              ))}
            </select>

            {canGenerate && activeVersion && (
              <>
                <button
                  type="button"
                  disabled={Boolean(exporting)}
                  onClick={() => handleExport("pdf")}
                  className="te-btn-primary inline-flex items-center gap-1 px-3 py-1.5 text-xs font-semibold cursor-pointer disabled:opacity-50"
                >
                  <Download className="h-3.5 w-3.5" />
                  <span>{exporting === "pdf" ? "Exporting..." : "Export PDF"}</span>
                </button>
                <button
                  type="button"
                  disabled={Boolean(exporting)}
                  onClick={() => handleExport("markdown")}
                  className="rounded-lg border border-[rgba(110,150,180,0.25)] px-3 py-1.5 text-xs text-[#D8E2EA] cursor-pointer"
                >
                  Markdown
                </button>
                <button
                  type="button"
                  disabled={Boolean(exporting)}
                  onClick={() => handleExport("json")}
                  className="rounded-lg border border-[rgba(110,150,180,0.25)] px-3 py-1.5 text-xs text-[#D8E2EA] cursor-pointer"
                >
                  JSON
                </button>
              </>
            )}
          </div>
        </div>

        {activeVersion?.hasArtifact && (
          <p className="font-mono-tech text-[10px] text-[#8293A5]">
            Canonical PDF Artifact SHA-256: {activeVersion.artifactSha256}
          </p>
        )}
      </section>

            {/* Full-width report content */}
      <div className="w-full min-w-0 space-y-5">
        {/* Report Sections */}
        <div className="w-full min-w-0 space-y-4">
          {sections.length === 0 ? (
            <section className="w-full min-w-0 overflow-hidden rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-4">
              <h2 className="mb-3 text-xs font-semibold uppercase tracking-wider text-[#00C8E8]">
                Structured Report Content — v{activeVersion?.versionNumber}
              </h2>
              <ReportDataView value={activeVersion?.contentJson ?? {}} />
            </section>
          ) : (
            sections.map((sec) => (
              <section
                key={sec.key}
                className="w-full min-w-0 overflow-hidden rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-4"
              >
                <h2 className="mb-3 border-b border-[rgba(110,150,180,0.14)] pb-2 text-xs font-semibold uppercase tracking-wider text-[#00C8E8]">
                  {sec.section_number}. {sec.title}
                </h2>

                <ReportDataView value={sec.data ?? {}} />
              </section>
            ))
          )}
        </div>

        {/* Review Workflow */}
        {report.status === "SUBMITTED" && canReview && (
          <form
            onSubmit={handleReviewSubmit}
            className="w-full min-w-0 rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-5 space-y-3"
          >
            <h2 className="text-sm font-semibold uppercase tracking-wider text-[#D8E2EA]">
              Supervisor Review Decision
            </h2>

            <select
              value={reviewDecision}
              onChange={(e) => setReviewDecision(e.target.value)}
              className="te-input w-full px-3 py-2 text-xs"
            >
              {REPORT_REVIEW_DECISIONS.map((d) => (
                <option key={d} value={d} className="bg-[#0B1018]">
                  {d}
                </option>
              ))}
            </select>

            <textarea
              rows={3}
              value={reviewRationale}
              onChange={(e) => setReviewRationale(e.target.value)}
              placeholder="Review rationale *"
              className="te-input w-full px-3 py-2 text-xs"
            />

            <button
              type="submit"
              disabled={submittingReview}
              className="te-btn-primary w-full py-2 text-xs font-semibold cursor-pointer disabled:opacity-50"
            >
              <CheckCircle2 className="inline h-3.5 w-3.5 mr-1.5" />
              {submittingReview ? "Submitting..." : "Submit Review"}
            </button>
          </form>
        )}

        {/* Full-width Review History */}
        <section className="w-full min-w-0 rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-5 space-y-3">
          <h2 className="flex items-center gap-2 text-sm font-semibold uppercase tracking-wider text-[#D8E2EA]">
            <History className="h-4 w-4 text-[#00C8E8]" />
            <span>Review History ({report.reviews?.length || 0})</span>
          </h2>

          {!report.reviews?.length ? (
            <p className="text-xs text-[#8293A5]">
              No review decisions recorded yet.
            </p>
          ) : (
            <div className="w-full min-w-0 divide-y divide-[rgba(110,150,180,0.16)]">
              {report.reviews.map((rev) => (
                <div
                  key={rev.id}
                  className="flex flex-wrap items-start justify-between gap-3 py-3 first:pt-0 last:pb-0"
                >
                  <div className="min-w-0 flex-1 space-y-1">
                    <span
                      className={`inline-block rounded border px-2 py-1 text-[10px] ${getReportStatusBadgeClass(
                        rev.reviewDecision
                      )}`}
                    >
                      {rev.reviewDecision}
                    </span>

                    <p className="text-sm text-[#D8E2EA] break-words [overflow-wrap:anywhere]">
                      {rev.rationale}
                    </p>
                  </div>

                  <span className="shrink-0 font-mono-tech text-[10px] text-[#8293A5]">
                    {formatDateTime(rev.reviewedAt)}
                  </span>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
