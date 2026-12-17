import { useState } from "react";
import { Download, Printer, ShieldAlert, X } from "lucide-react";
import { recordCorrelationReportExport } from "../../services/correlationService";
import { useAuth } from "../../context/AuthContext";

/**
 * Structured Print-Friendly Correlation Report & Text Export Modal.
 * Explicitly separates metadata correlation suggestions from verified forensic conclusions.
 */
export default function CorrelationReportModal({
  dataset,
  relationships,
  timelineData,
  onClose,
  onExported,
}) {
  const { user } = useAuth();
  const [generatedAt] = useState(() => new Date().toISOString());

  if (!dataset) return null;

  const { caseRecord, evidenceItems, imageAnalyses, videoAnalyses, fingerprintRecords, dnaRecords } =
    dataset;
  const accepted = relationships.filter(
    (r) => r.reviewStatus === "Accepted as Relevant"
  );
  const rejected = relationships.filter((r) => r.reviewStatus === "Rejected");
  const actor = user?.official_email || "Demo Investigator";

  const handlePrint = () => {
    recordCorrelationReportExport(caseRecord.id, actor, "Print / PDF View");
    if (onExported) onExported();
    window.print();
  };

  const handleDownloadText = () => {
    const lines = [
      "THIRDEYE EVIDENCE CORRELATION ENGINE — STRUCTURED CASE REPORT (LOCAL DEMO)",
      "==========================================================================",
      `Report Generated: ${new Date(generatedAt).toLocaleString()}`,
      `Case ID: ${caseRecord.id}`,
      `Case Title: ${caseRecord.title}`,
      `Category: ${caseRecord.category} | Priority: ${caseRecord.priority} | Status: ${caseRecord.status}`,
      `Assigned Investigator: ${caseRecord.investigator}`,
      `Incident Location: ${caseRecord.incidentLocation}, ${caseRecord.district}, ${caseRecord.state}`,
      `Incident Date/Time: ${caseRecord.incidentDate} ${caseRecord.incidentTime || "(time not recorded)"}`,
      "",
      "DISCLAIMER:",
      "Metadata correlation outputs highlight structured links (Case ID, Evidence ID, location/time metadata,",
      "laboratory references, or manual investigator links) for human review. Correlation does NOT establish",
      "evidence authenticity, source identity, or guilt. Local browser storage prototype only.",
      "",
      "1. EVIDENCE & ANALYSIS RECORDS CONSIDERED",
      `   - Evidence Repository Items: ${evidenceItems.length}`,
      `   - Crime Scene Image Analyses: ${imageAnalyses.length}`,
      `   - CCTV Video Intelligence Analyses: ${videoAnalyses.length}`,
      `   - Fingerprint Records: ${fingerprintRecords.length}`,
      `   - DNA Sample Records: ${dnaRecords.length}`,
      "",
      "2. POTENTIAL RELATIONSHIPS & METADATA BASIS",
      ...relationships.map(
        (r, i) =>
          `   [${i + 1}] ${r.id} | ${r.sourceRecordId} <-> ${r.targetRecordId} | ${r.category}\n       Status: ${r.reviewStatus}\n       Reason: ${r.reason}\n       Supporting Metadata: ${r.supportingMetadata}${
            r.reviewReason ? `\n       Reviewer Decision Note: ${r.reviewReason} (by ${r.reviewerName})` : ""
          }`
      ),
      "",
      `3. ACCEPTED RELATIONSHIPS (${accepted.length})`,
      ...(accepted.length
        ? accepted.map(
            (r) =>
              `   - ${r.id}: ${r.sourceRecordId} <-> ${r.targetRecordId} (${r.reviewerName}: ${r.reviewReason})`
          )
        : ["   None accepted yet."]),
      "",
      `4. REJECTED RELATIONSHIPS & REASONS (${rejected.length})`,
      ...(rejected.length
        ? rejected.map(
            (r) =>
              `   - ${r.id}: ${r.sourceRecordId} <-> ${r.targetRecordId} (${r.reviewerName}: ${r.reviewReason})`
          )
        : ["   None rejected."]),
      "",
      `5. MISSING INFORMATION (${timelineData.missingInfo.length})`,
      ...(timelineData.missingInfo.length
        ? timelineData.missingInfo.map((m) => `   - ${m}`)
        : ["   No missing date/metadata gaps flagged."]),
      "",
      `6. OUTSTANDING INVESTIGATION TASKS (${timelineData.outstandingTasks.length})`,
      ...(timelineData.outstandingTasks.length
        ? timelineData.outstandingTasks.map((t) => `   - ${t}`)
        : ["   No pending module reviews flagged."]),
    ];

    const blob = new Blob([lines.join("\n")], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${caseRecord.id}-correlation-report.txt`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);

    recordCorrelationReportExport(caseRecord.id, actor, "TXT Report Export");
    if (onExported) onExported();
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Case Evidence Correlation Report"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4 backdrop-blur-xs print:static print:bg-white print:p-0"
    >
      <div className="max-h-[90vh] w-full max-w-4xl overflow-y-auto rounded-xl border border-[#6E96B4]/30 bg-[#0D141E] p-6 text-[#D8E2EA] shadow-2xl print:max-h-none print:border-0 print:bg-white print:text-black print:shadow-none">
        {/* Header Bar */}
        <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[#6E96B4]/20 pb-4 print:border-black/20">
          <div>
            <p className="font-mono text-[10px] uppercase tracking-[0.16em] text-[#00C8E8] print:text-black">
              ThirdEye Forensic Intelligence · Prototype Correlation Report
            </p>
            <h2 className="mt-1 text-lg font-semibold">
              Evidence Correlation Report — {caseRecord.id}
            </h2>
            <p className="mt-0.5 font-mono text-[11px] text-[#8293A5] print:text-black/70">
              Generated: {new Date(generatedAt).toLocaleString()}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2 print:hidden">
            <button
              type="button"
              onClick={handleDownloadText}
              className="inline-flex items-center gap-1.5 rounded-md border border-[#6E96B4]/30 bg-[#0B1018] px-3 py-1.5 text-xs font-medium text-[#D8E2EA] hover:border-[#00C8E8]/50 hover:text-[#00C8E8]"
            >
              <Download className="h-3.5 w-3.5" />
              Export .TXT
            </button>
            <button
              type="button"
              onClick={handlePrint}
              className="inline-flex items-center gap-1.5 rounded-md bg-[#00C8E8] px-3 py-1.5 text-xs font-semibold text-[#050608] hover:bg-[#33D6F0]"
            >
              <Printer className="h-3.5 w-3.5" />
              Print / Save PDF
            </button>
            <button
              type="button"
              onClick={onClose}
              aria-label="Close Correlation Report"
              className="rounded-md border border-[#6E96B4]/25 bg-[#0B1018] p-1.5 text-[#8293A5] hover:text-[#D8E2EA]"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* Forensic Limitation Banner */}
        <div className="mt-4 flex items-start gap-2.5 rounded-md border border-amber-400/35 bg-amber-950/20 px-3.5 py-2.5 text-xs text-amber-200 print:border-black/30 print:bg-transparent print:text-black">
          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-300 print:text-black" />
          <span>
            This report summarizes deterministic metadata links and human review
            decisions stored locally in browser prototype storage. Accepted
            relationships indicate investigative relevance only and do NOT
            establish authenticity, common origin, or guilt.
          </span>
        </div>

        {/* 1. Case Details */}
        <section className="mt-5">
          <h3 className="font-mono text-xs font-semibold uppercase tracking-wider text-[#00C8E8] print:text-black">
            1. Case Summary
          </h3>
          <dl className="mt-2 grid grid-cols-1 gap-2 rounded-md border border-[#6E96B4]/15 bg-[#0B1018] p-3 text-xs sm:grid-cols-2 print:border-black/20 print:bg-transparent">
            <div>
              <dt className="text-[#8293A5]">Case Title:</dt>
              <dd className="font-medium">{caseRecord.title}</dd>
            </div>
            <div>
              <dt className="text-[#8293A5]">Category / Priority / Status:</dt>
              <dd>
                {caseRecord.category} · {caseRecord.priority} · {caseRecord.status}
              </dd>
            </div>
            <div>
              <dt className="text-[#8293A5]">Assigned Investigator:</dt>
              <dd>{caseRecord.investigator}</dd>
            </div>
            <div>
              <dt className="text-[#8293A5]">Incident Location:</dt>
              <dd>
                {caseRecord.incidentLocation}, {caseRecord.district},{" "}
                {caseRecord.state}
              </dd>
            </div>
          </dl>
        </section>

        {/* 2. Evidence Considered */}
        <section className="mt-5">
          <h3 className="font-mono text-xs font-semibold uppercase tracking-wider text-[#00C8E8] print:text-black">
            2. Evidence &amp; Module Records Considered
          </h3>
          <div className="mt-2 grid grid-cols-2 gap-2 text-xs sm:grid-cols-5">
            <div className="rounded border border-[#6E96B4]/15 bg-[#0B1018] p-2.5">
              <p className="text-[#8293A5]">Evidence</p>
              <p className="mt-0.5 font-mono text-sm font-semibold">
                {evidenceItems.length}
              </p>
            </div>
            <div className="rounded border border-[#6E96B4]/15 bg-[#0B1018] p-2.5">
              <p className="text-[#8293A5]">Image Analyses</p>
              <p className="mt-0.5 font-mono text-sm font-semibold">
                {imageAnalyses.length}
              </p>
            </div>
            <div className="rounded border border-[#6E96B4]/15 bg-[#0B1018] p-2.5">
              <p className="text-[#8293A5]">CCTV Analyses</p>
              <p className="mt-0.5 font-mono text-sm font-semibold">
                {videoAnalyses.length}
              </p>
            </div>
            <div className="rounded border border-[#6E96B4]/15 bg-[#0B1018] p-2.5">
              <p className="text-[#8293A5]">Fingerprints</p>
              <p className="mt-0.5 font-mono text-sm font-semibold">
                {fingerprintRecords.length}
              </p>
            </div>
            <div className="rounded border border-[#6E96B4]/15 bg-[#0B1018] p-2.5">
              <p className="text-[#8293A5]">DNA Records</p>
              <p className="mt-0.5 font-mono text-sm font-semibold">
                {dnaRecords.length}
              </p>
            </div>
          </div>
        </section>

        {/* 3. Relationships & Investigator Review Decisions */}
        <section className="mt-5">
          <h3 className="font-mono text-xs font-semibold uppercase tracking-wider text-[#00C8E8] print:text-black">
            3. Potential Relationships &amp; Review Decisions ({relationships.length})
          </h3>
          <div className="mt-2 space-y-2 text-xs">
            {relationships.length === 0 ? (
              <p className="text-[#8293A5]">
                No metadata-backed relationships detected for this case.
              </p>
            ) : (
              relationships.map((rel) => (
                <div
                  key={rel.id}
                  className="rounded-md border border-[#6E96B4]/15 bg-[#0B1018] p-3 print:border-black/20 print:bg-transparent"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 font-mono text-[11px]">
                    <span>
                      <strong>{rel.id}</strong> · {rel.sourceRecordId} ↔{" "}
                      {rel.targetRecordId} ({rel.category})
                    </span>
                    <span className="text-[#00C8E8] print:text-black">
                      {rel.reviewStatus}
                    </span>
                  </div>
                  <p className="mt-1">{rel.reason}</p>
                  <p className="mt-0.5 font-mono text-[10px] text-[#8293A5]">
                    Supporting Metadata: {rel.supportingMetadata}
                  </p>
                  {rel.reviewReason && (
                    <p className="mt-1 text-[11px] text-[#7CB2FF] print:text-black">
                      Reviewer Decision ({rel.reviewerName || "Investigator"}):{" "}
                      {rel.reviewReason}
                      {rel.comments ? ` — "${rel.comments}"` : ""}
                    </p>
                  )}
                </div>
              ))
            )}
          </div>
        </section>

        {/* 4. Rejected Relationships */}
        <section className="mt-5">
          <h3 className="font-mono text-xs font-semibold uppercase tracking-wider text-red-300 print:text-black">
            4. Rejected Relationships &amp; Reasons ({rejected.length})
          </h3>
          {rejected.length === 0 ? (
            <p className="mt-1.5 text-xs text-[#8293A5]">
              No relationships rejected in this review cycle.
            </p>
          ) : (
            <ul className="mt-2 space-y-1.5 text-xs">
              {rejected.map((r) => (
                <li
                  key={r.id}
                  className="rounded border border-red-400/30 bg-red-950/20 px-3 py-2 print:border-black/20 print:bg-transparent"
                >
                  <span className="font-mono font-semibold">{r.id}</span> (
                  {r.sourceRecordId} ↔ {r.targetRecordId}) — Rejected by{" "}
                  {r.reviewerName}: {r.reviewReason}
                </li>
              ))}
            </ul>
          )}
        </section>

        {/* 5. Missing Information & Outstanding Tasks */}
        <div className="mt-5 grid grid-cols-1 gap-4 sm:grid-cols-2 text-xs">
          <section>
            <h3 className="font-mono text-xs font-semibold uppercase tracking-wider text-amber-300 print:text-black">
              5. Missing Information ({timelineData.missingInfo.length})
            </h3>
            <ul className="mt-2 list-disc space-y-1 pl-4 text-[#D8E2EA] print:text-black">
              {timelineData.missingInfo.length ? (
                timelineData.missingInfo.map((m, idx) => <li key={idx}>{m}</li>)
              ) : (
                <li className="list-none text-[#8293A5]">None flagged.</li>
              )}
            </ul>
          </section>

          <section>
            <h3 className="font-mono text-xs font-semibold uppercase tracking-wider text-[#00C8E8] print:text-black">
              6. Outstanding Tasks ({timelineData.outstandingTasks.length})
            </h3>
            <ul className="mt-2 list-disc space-y-1 pl-4 text-[#D8E2EA] print:text-black">
              {timelineData.outstandingTasks.length ? (
                timelineData.outstandingTasks.map((t, idx) => (
                  <li key={idx}>{t}</li>
                ))
              ) : (
                <li className="list-none text-[#8293A5]">None flagged.</li>
              )}
            </ul>
          </section>
        </div>
      </div>
    </div>
  );
}
