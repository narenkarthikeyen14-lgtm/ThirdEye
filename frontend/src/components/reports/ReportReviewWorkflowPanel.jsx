import { useState } from "react";
import {
  Archive,
  CheckCircle2,
  ClipboardCheck,
  History,
  Send,
  ShieldAlert,
} from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import {
  getReportAuditLog,
  transitionReportWorkflow,
} from "../../services/reportService";
import { getReportStatusBadgeClass } from "./reportBadges";

/**
 * Simulated Review, Approval & Version History Panel for Investigation Reports.
 * Never overwrites previously approved versions and clearly discloses that
 * approval is a simulated workflow rather than a legally valid digital signature.
 */
export default function ReportReviewWorkflowPanel({ report, onUpdated }) {
  const { user } = useAuth();
  const [reviewerName, setReviewerName] = useState(
    () => user?.official_email || "Demo Supervisor"
  );
  const [comments, setComments] = useState("");
  const [errors, setErrors] = useState({});
  const [notice, setNotice] = useState("");
  const [expandedVersion, setExpandedVersion] = useState(null);

  if (!report) return null;

  const auditLog = getReportAuditLog(report.id);

  const handleTransition = (nextStatus) => {
    setNotice("");
    const res = transitionReportWorkflow(report.id, {
      nextStatus,
      reviewerName,
      comments,
    });
    if (!res.ok) {
      setErrors(res.errors);
      return;
    }
    setErrors({});
    setComments("");
    setNotice(
      `Report ${report.id} transitioned to "${nextStatus}" (Version v${res.report.version}).`
    );
    if (onUpdated) onUpdated(res.report);
  };

  return (
    <div className="space-y-5">
      {/* Review & Approval Controls */}
      <section className="rounded-lg border border-[#6E96B4]/20 bg-[#0D141E] p-5 shadow-panel text-xs">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#6E96B4]/15 pb-3">
          <div className="flex items-center gap-2">
            <ClipboardCheck className="h-4 w-4 text-[#00C8E8]" />
            <h2 className="text-sm font-semibold text-[#D8E2EA]">
              Report Review &amp; Approval Workflow
            </h2>
          </div>
          <span
            className={`inline-flex rounded border px-2.5 py-0.5 font-mono text-[10px] font-medium ${getReportStatusBadgeClass(
              report.status
            )}`}
          >
            {report.status} · v{report.version}
          </span>
        </div>

        <div className="mt-3 flex items-start gap-2 rounded border border-amber-400/35 bg-amber-950/20 px-3 py-2 text-[11px] text-amber-200">
          <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-300" />
          <span>
            <strong>Simulated Approval Workflow:</strong> Approving a report in
            this prototype logs a review version entry in local browser storage
            and is NOT a legally valid digital signature. Revising an approved
            report preserves the approved snapshot in Version History.
          </span>
        </div>

        {notice && (
          <div className="mt-3 flex items-center gap-2 rounded border border-[#00C8E8]/40 bg-[#00C8E8]/10 px-3 py-2 text-[#D8E2EA]">
            <CheckCircle2 className="h-4 w-4 shrink-0 text-[#00C8E8]" />
            <span>{notice}</span>
          </div>
        )}

        <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label
              htmlFor="rpt-rev-name"
              className="mb-1 block font-medium text-[#D8E2EA]"
            >
              Reviewer / Approver Name <span className="text-[#00C8E8]">*</span>
            </label>
            <input
              id="rpt-rev-name"
              type="text"
              value={reviewerName}
              onChange={(e) => setReviewerName(e.target.value)}
              className="w-full rounded-md border border-[#6E96B4]/25 bg-[#0B1018] px-3 py-2 text-[#D8E2EA]"
            />
            {errors.reviewerName && (
              <p className="mt-1 text-[11px] text-red-400">
                {errors.reviewerName}
              </p>
            )}
          </div>

          <div>
            <label
              htmlFor="rpt-rev-comments"
              className="mb-1 block font-medium text-[#D8E2EA]"
            >
              Review Comments (Required for Changes Requested / Approval)
            </label>
            <input
              id="rpt-rev-comments"
              type="text"
              value={comments}
              onChange={(e) => setComments(e.target.value)}
              placeholder="Document review verification notes or requested revisions..."
              className="w-full rounded-md border border-[#6E96B4]/25 bg-[#0B1018] px-3 py-2 text-[#D8E2EA]"
            />
            {errors.comments && (
              <p className="mt-1 text-[11px] text-red-400">{errors.comments}</p>
            )}
          </div>
        </div>

        <div className="mt-4 flex flex-wrap gap-2">
          {(report.status === "Draft" ||
            report.status === "Changes Requested") && (
            <button
              type="button"
              onClick={() => handleTransition("Under Review")}
              className="inline-flex items-center gap-1.5 rounded-md border border-[#267BFF]/50 bg-[#101D2B] px-3 py-1.5 font-medium text-[#7CB2FF] hover:border-[#00C8E8]"
            >
              <Send className="h-3.5 w-3.5" />
              Submit for Review
            </button>
          )}

          {report.status !== "Changes Requested" &&
            report.status !== "Archived" && (
              <button
                type="button"
                onClick={() => handleTransition("Changes Requested")}
                className="rounded-md border border-amber-400/40 bg-amber-950/25 px-3 py-1.5 font-medium text-amber-200 hover:border-amber-300"
              >
                Request Changes
              </button>
            )}

          {report.status !== "Approved" && report.status !== "Archived" && (
            <button
              type="button"
              onClick={() => handleTransition("Approved")}
              className="inline-flex items-center gap-1.5 rounded-md bg-[#00C8E8] px-3.5 py-1.5 font-semibold text-[#050608] hover:bg-[#33D6F0]"
            >
              <CheckCircle2 className="h-3.5 w-3.5" />
              Approve Report (Demo)
            </button>
          )}

          {report.status !== "Archived" ? (
            <button
              type="button"
              onClick={() => handleTransition("Archived")}
              className="inline-flex items-center gap-1.5 rounded-md border border-[#6E96B4]/30 bg-[#0B1018] px-3 py-1.5 text-[#8293A5] hover:text-[#D8E2EA]"
            >
              <Archive className="h-3.5 w-3.5" />
              Archive Report
            </button>
          ) : (
            <button
              type="button"
              onClick={() => handleTransition("Draft")}
              className="rounded-md border border-[#00C8E8]/40 bg-[#00C8E8]/10 px-3 py-1.5 text-[#00C8E8]"
            >
              Reopen as Draft
            </button>
          )}
        </div>
      </section>

      {/* Version History & Immutable Audit Log */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <section className="rounded-lg border border-[#6E96B4]/20 bg-[#0D141E] p-5 shadow-panel text-xs">
          <div className="flex items-center justify-between border-b border-[#6E96B4]/15 pb-3">
            <div className="flex items-center gap-2">
              <History className="h-4 w-4 text-[#00C8E8]" />
              <h3 className="text-sm font-semibold text-[#D8E2EA]">
                Report Version History ({report.versionHistory?.length || 0})
              </h3>
            </div>
            <span className="font-mono text-[10px] text-[#8293A5]">
              Snapshots preserved
            </span>
          </div>

          <div className="mt-3 max-h-72 space-y-2.5 overflow-y-auto pr-1">
            {(report.versionHistory || []).map((ver) => (
              <div
                key={`v-${ver.version}`}
                className="rounded-md border border-[#6E96B4]/15 bg-[#0B1018] p-3"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="font-mono font-semibold text-[#00C8E8]">
                      v{ver.version}
                    </span>
                    <span
                      className={`inline-flex rounded border px-1.5 py-0.5 text-[10px] ${getReportStatusBadgeClass(
                        ver.status
                      )}`}
                    >
                      {ver.status}
                    </span>
                  </div>
                  <span className="font-mono text-[10px] text-[#8293A5]">
                    {new Date(ver.modifiedAt).toLocaleString()}
                  </span>
                </div>
                <p className="mt-1.5 text-[#D8E2EA]">{ver.changesMade}</p>
                {ver.reviewComments && (
                  <p className="mt-1 text-[11px] text-[#7CB2FF]">
                    Review Note: {ver.reviewComments}
                  </p>
                )}
                <div className="mt-1.5 flex items-center justify-between text-[10px] text-[#8293A5]">
                  <span className="font-mono">Editor: {ver.editor}</span>
                  {ver.snapshot && (
                    <button
                      type="button"
                      onClick={() =>
                        setExpandedVersion(
                          expandedVersion === ver.version ? null : ver.version
                        )
                      }
                      className="font-mono text-[#00C8E8] hover:underline"
                    >
                      {expandedVersion === ver.version
                        ? "Hide Snapshot"
                        : "Inspect Snapshot"}
                    </button>
                  )}
                </div>
                {expandedVersion === ver.version && ver.snapshot && (
                  <div className="mt-2 rounded border border-[#6E96B4]/15 bg-[#0D141E] p-2.5 text-[11px] text-[#8293A5]">
                    <p className="font-semibold text-[#D8E2EA]">
                      Title: {ver.snapshot.title}
                    </p>
                    <p className="mt-1">
                      Observations:{" "}
                      {ver.snapshot.investigatorObservations || "None"}
                    </p>
                  </div>
                )}
              </div>
            ))}
          </div>
        </section>

        <section className="rounded-lg border border-[#6E96B4]/20 bg-[#0D141E] p-5 shadow-panel text-xs">
          <div className="flex items-center justify-between border-b border-[#6E96B4]/15 pb-3">
            <h3 className="text-sm font-semibold text-[#D8E2EA]">
              Report Audit Trail ({auditLog.length})
            </h3>
            <span className="font-mono text-[10px] text-[#8293A5]">
              Browser-local log
            </span>
          </div>

          <div className="mt-3 max-h-72 space-y-2 overflow-y-auto pr-1">
            {auditLog.length === 0 ? (
              <p className="text-[#8293A5]">No audit events recorded.</p>
            ) : (
              auditLog.map((aud) => (
                <div
                  key={aud.id}
                  className="rounded border border-[#6E96B4]/15 bg-[#0B1018] p-2.5 text-[11px]"
                >
                  <div className="flex items-center justify-between font-mono text-[10px]">
                    <span className="text-[#00C8E8]">{aud.eventType}</span>
                    <span className="text-[#8293A5]">
                      {new Date(aud.timestamp).toLocaleString()}
                    </span>
                  </div>
                  <p className="mt-1 text-[#D8E2EA]">{aud.description}</p>
                  <p className="mt-0.5 font-mono text-[10px] text-[#8293A5]">
                    {aud.actor}
                  </p>
                </div>
              ))
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
