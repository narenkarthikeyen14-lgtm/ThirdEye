import { useState } from "react";
import { Download, Printer, ShieldAlert, X } from "lucide-react";

/**
 * Print-friendly & TXT export modal for AI-Assisted Case Insights Report.
 * Clearly separates Rule-Based Observations from Verified Investigator Review.
 */
export default function InsightsReportModal({ insights, onClose }) {
  const [exportedAt] = useState(() => new Date().toISOString());

  if (!insights) return null;

  const {
    caseRecord,
    generatedAt,
    metrics,
    caseSummary,
    completenessFindings,
    timelineObservations,
    correlationSummary,
    suggestedActions,
    reviewState,
  } = insights;

  const handleDownloadTxt = () => {
    const lines = [
      "THIRDEYE AI-ASSISTED CASE INSIGHTS REPORT (RULE-BASED PROTOTYPE)",
      "=================================================================",
      `Report Export Date: ${new Date(exportedAt).toLocaleString()}`,
      `Insights Generated: ${new Date(generatedAt).toLocaleString()}`,
      `Case ID: ${caseRecord.id} — ${caseRecord.title}`,
      `Category: ${caseRecord.category} | Priority: ${caseRecord.priority} | Status: ${caseRecord.status}`,
      "",
      "FORENSIC & AI LIMITATION NOTICE:",
      "Rule-based prototype observations summarize local browser storage only.",
      "Do NOT treat rule-based suggestions as automated suspect ID, biometric match,",
      "authenticity verification, or guilt/innocence conclusions. Human expert review required.",
      "",
      "1. CASE & EVIDENCE OVERVIEW",
      `   - Evidence Items: ${metrics.totalEvidence}`,
      `   - Image Analyses: ${metrics.imageAnalysesCount} | CCTV Analyses: ${metrics.videoAnalysesCount}`,
      `   - Fingerprints: ${metrics.fingerprintCount} | DNA Records: ${metrics.dnaCount}`,
      `   - Pending Tasks: ${metrics.pendingTasksCount} (Overdue: ${metrics.overdueTasksCount})`,
      `   - Correlations: ${correlationSummary.potentialRelationships} total (${correlationSummary.verifiedRelationships} accepted, ${correlationSummary.pendingReviews} pending)`,
      "",
      "2. RULE-BASED INTELLIGENT SUMMARY",
      ...caseSummary.map(
        (s) =>
          `   ${s.title} [${s.origin}]\n     ${s.content}${s.missing ? `\n     Missing: ${s.missing}` : ""}`
      ),
      "",
      `3. EVIDENCE COMPLETENESS REVIEW (${completenessFindings.length})`,
      ...(completenessFindings.length
        ? completenessFindings.map(
            (f) =>
              `   - [${f.category}] ${f.relatedRecordId} (${f.reviewStatus}): ${f.explanation} -> Action: ${f.recommendedAction}`
          )
        : ["   No completeness gaps flagged."]),
      "",
      `4. TIMELINE OBSERVATIONS (${timelineObservations.length})`,
      ...(timelineObservations.length
        ? timelineObservations.map(
            (o) =>
              `   - [${o.issueType}] ${o.explanation} (${o.supportingRecords
                .map((sr) => `${sr.recordId}: ${sr.timestamp}`)
                .join(", ")})`
          )
        : ["   No timeline anomalies flagged."]),
      "",
      `5. SUGGESTED INVESTIGATION ACTIONS (${suggestedActions.length})`,
      ...(suggestedActions.length
        ? suggestedActions.map(
            (a) =>
              `   - [${a.priority}] ${a.title} (${a.relatedRecordId}): ${a.reason}`
          )
        : ["   No pending action items."]),
      "",
      "6. VERIFIED INVESTIGATOR REVIEW & COMMENTS (SEPARATE FROM AI SUGGESTIONS)",
      `   Review Status: ${reviewState.reviewStatus}`,
      `   Reviewer Name: ${reviewState.reviewerName || "Not reviewed yet"}`,
      `   Reviewed At: ${reviewState.reviewedAt ? new Date(reviewState.reviewedAt).toLocaleString() : "N/A"}`,
      `   Comments: ${reviewState.comments || "None recorded."}`,
    ];

    const blob = new Blob([lines.join("\n")], {
      type: "text/plain;charset=utf-8",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${caseRecord.id}-case-insights-report.txt`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Case Insights Report"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4 backdrop-blur-xs print:static print:bg-white print:p-0"
    >
      <div className="max-h-[90vh] w-full max-w-4xl overflow-y-auto rounded-xl border border-[#6E96B4]/30 bg-[#0D141E] p-6 text-[#D8E2EA] shadow-2xl print:max-h-none print:border-0 print:bg-white print:text-black print:shadow-none">
        {/* Header */}
        <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[#6E96B4]/20 pb-4 print:border-black/20">
          <div>
            <p className="font-mono text-[10px] uppercase tracking-[0.16em] text-[#00C8E8] print:text-black">
              ThirdEye · Rule-Based Prototype Insights Report
            </p>
            <h2 className="mt-1 text-lg font-semibold">
              AI-Assisted Case Insights Report — {caseRecord.id}
            </h2>
            <p className="mt-0.5 font-mono text-[11px] text-[#8293A5] print:text-black/70">
              Report Date: {new Date(exportedAt).toLocaleString()} · Insights
              Generated: {new Date(generatedAt).toLocaleString()}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2 print:hidden">
            <button
              type="button"
              onClick={handleDownloadTxt}
              className="inline-flex items-center gap-1.5 rounded-md border border-[#6E96B4]/30 bg-[#0B1018] px-3 py-1.5 text-xs font-medium text-[#D8E2EA] hover:border-[#00C8E8]/50 hover:text-[#00C8E8]"
            >
              <Download className="h-3.5 w-3.5" />
              Export .TXT
            </button>
            <button
              type="button"
              onClick={() => window.print()}
              className="inline-flex items-center gap-1.5 rounded-md bg-[#00C8E8] px-3 py-1.5 text-xs font-semibold text-[#050608] hover:bg-[#33D6F0]"
            >
              <Printer className="h-3.5 w-3.5" />
              Print / Save PDF
            </button>
            <button
              type="button"
              onClick={onClose}
              aria-label="Close Insights Report"
              className="rounded-md border border-[#6E96B4]/25 bg-[#0B1018] p-1.5 text-[#8293A5] hover:text-[#D8E2EA]"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* Disclaimer */}
        <div className="mt-4 flex items-start gap-2.5 rounded-md border border-amber-400/35 bg-amber-950/20 px-3.5 py-2.5 text-xs text-amber-200 print:border-black/30 print:bg-transparent print:text-black">
          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-300 print:text-black" />
          <span>
            <strong>Rule-Based Prototype Disclaimer:</strong> Automated sections
            below derive strictly from deterministic rules reading local case
            metadata. No real AI model or database match is connected; expert
            human review is mandatory.
          </span>
        </div>

        {/* 1. Case Overview & Counts */}
        <section className="mt-5 text-xs">
          <h3 className="font-mono text-xs font-semibold uppercase tracking-wider text-[#00C8E8] print:text-black">
            1. Case Overview &amp; Evidence Totals
          </h3>
          <p className="mt-1.5">
            <strong>{caseRecord.id}</strong> — {caseRecord.title} (
            {caseRecord.category}, Priority: {caseRecord.priority}, Status:{" "}
            {caseRecord.status}, Investigator: {caseRecord.investigator})
          </p>
          <p className="mt-1 text-[#8293A5] print:text-black/80">
            Evidence: {metrics.totalEvidence} · Image Analyses:{" "}
            {metrics.imageAnalysesCount} · CCTV Analyses:{" "}
            {metrics.videoAnalysesCount} · Fingerprints:{" "}
            {metrics.fingerprintCount} · DNA: {metrics.dnaCount} · Pending
            Tasks: {metrics.pendingTasksCount} (Overdue:{" "}
            {metrics.overdueTasksCount})
          </p>
        </section>

        {/* 2. Summary & Examination Breakdown */}
        <section className="mt-5 space-y-2 text-xs">
          <h3 className="font-mono text-xs font-semibold uppercase tracking-wider text-[#00C8E8] print:text-black">
            2. Rule-Based Examination &amp; Evidence Summaries
          </h3>
          {caseSummary.map((s) => (
            <div
              key={s.key}
              className="rounded border border-[#6E96B4]/15 bg-[#0B1018] p-2.5 print:border-black/20 print:bg-transparent"
            >
              <div className="flex justify-between font-semibold">
                <span>{s.title}</span>
                <span className="font-mono text-[10px] text-[#8293A5]">
                  {s.origin}
                </span>
              </div>
              <p className="mt-1">{s.content}</p>
              {s.missing && (
                <p className="mt-0.5 text-amber-200 print:text-black">
                  Missing Info: {s.missing}
                </p>
              )}
            </div>
          ))}
        </section>

        {/* 3. Completeness, Timeline & Correlation Summary */}
        <div className="mt-5 grid grid-cols-1 gap-4 sm:grid-cols-2 text-xs">
          <section>
            <h3 className="font-mono text-xs font-semibold uppercase tracking-wider text-amber-300 print:text-black">
              3. Completeness Review ({completenessFindings.length})
            </h3>
            <ul className="mt-2 list-disc space-y-1 pl-4">
              {completenessFindings.length ? (
                completenessFindings.map((f) => (
                  <li key={f.id}>
                    <strong>{f.relatedRecordId}</strong> ({f.category}):{" "}
                    {f.explanation} [{f.reviewStatus}]
                  </li>
                ))
              ) : (
                <li className="list-none text-[#8293A5]">
                  No gaps detected.
                </li>
              )}
            </ul>
          </section>

          <section>
            <h3 className="font-mono text-xs font-semibold uppercase tracking-wider text-[#7CB2FF] print:text-black">
              4. Timeline &amp; Correlation Observations
            </h3>
            <p className="mt-2">
              Correlation Status: {correlationSummary.potentialRelationships}{" "}
              potential ({correlationSummary.verifiedRelationships} accepted,{" "}
              {correlationSummary.pendingReviews} pending review).
            </p>
            <ul className="mt-1.5 list-disc space-y-1 pl-4">
              {timelineObservations.length ? (
                timelineObservations.map((o) => (
                  <li key={o.id}>
                    [{o.issueType}] {o.explanation}
                  </li>
                ))
              ) : (
                <li className="list-none text-[#8293A5]">
                  No timeline inconsistencies flagged.
                </li>
              )}
            </ul>
          </section>
        </div>

        {/* 4. Suggested Actions */}
        <section className="mt-5 text-xs">
          <h3 className="font-mono text-xs font-semibold uppercase tracking-wider text-[#00C8E8] print:text-black">
            5. Suggested Investigation Actions ({suggestedActions.length})
          </h3>
          <ul className="mt-2 list-disc space-y-1 pl-4">
            {suggestedActions.length ? (
              suggestedActions.map((a) => (
                <li key={a.id}>
                  [{a.priority}] <strong>{a.title}</strong> ({a.relatedRecordId}
                  ) — {a.reason}
                </li>
              ))
            ) : (
              <li className="list-none text-[#8293A5]">No pending actions.</li>
            )}
          </ul>
        </section>

        {/* 5. Separate Verified Investigator Review & Comments */}
        <section className="mt-5 rounded-md border border-[#00C8E8]/35 bg-[#0B1018] p-3.5 text-xs print:border-black/30 print:bg-transparent">
          <h3 className="font-mono text-xs font-semibold uppercase tracking-wider text-[#00C8E8] print:text-black">
            6. Investigator Review &amp; Comments (Verified Human Review)
          </h3>
          <p className="mt-1.5">
            <strong>Status:</strong> {reviewState.reviewStatus} ·{" "}
            <strong>Reviewer:</strong>{" "}
            {reviewState.reviewerName || "Pending review"} ·{" "}
            <strong>Reviewed At:</strong>{" "}
            {reviewState.reviewedAt
              ? new Date(reviewState.reviewedAt).toLocaleString()
              : "Not reviewed"}
          </p>
          <p className="mt-1">
            <strong>Comments:</strong>{" "}
            {reviewState.comments || "No investigator comments recorded yet."}
          </p>
        </section>
      </div>
    </div>
  );
}
