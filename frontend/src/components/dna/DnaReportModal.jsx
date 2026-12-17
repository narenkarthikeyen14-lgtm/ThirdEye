import { Download, Printer, X } from "lucide-react";
import { formatDateTime } from "../cases/caseBadges";

/**
 * Print-friendly DNA Examination Report modal supporting window.print()
 * (Print / Save as PDF) and plain-text export without external PDF libraries.
 */
export default function DnaReportModal({
  open,
  record,
  profiles = [],
  onClose,
  onExportRecord,
}) {
  if (!open || !record) return null;

  const latestReport = record.labReports?.[0] || null;
  const latestReview = record.reviewHistory?.[0] || null;
  const latestProfile = profiles[0] || null;
  const generatedAt = formatDateTime(new Date().toISOString());

  const defaultLimitations =
    latestReview?.limitations ||
    latestReport?.limitationsRemarks ||
    "Browser-local prototype record only. DNA profile data and findings must come from an accredited, validated laboratory. No automated DNA matching or government DNA database query is connected.";

  const handlePrint = () => {
    onExportRecord("Print / PDF Dialog");
    window.print();
  };

  const handleDownloadTxt = () => {
    const lines = [
      "THIRDEYE FORENSIC INTELLIGENCE — DNA EXAMINATION REPORT (PROTOTYPE)",
      "====================================================================",
      `DNA Record ID:        ${record.id}`,
      `Case ID:              ${record.caseId}`,
      `Evidence ID:          ${record.evidenceId || "Standalone"}`,
      `Sample Type:          ${record.sampleType}`,
      `Report Generation:    ${generatedAt}`,
      `Review Status:        ${record.reviewStatus}`,
      "",
      "COLLECTION DETAILS",
      "------------------",
      `Location:             ${record.collectionLocation}`,
      `Collection Date/Time: ${formatDateTime(record.collectionDateTime)}`,
      `Collected By:         ${record.collectedBy}`,
      `Storage Conditions:   ${record.storageConditions}`,
      `Description:          ${record.collectionDescription}`,
      "",
      "LABORATORY & REPORT DETAILS",
      "---------------------------",
      `Laboratory Name:      ${latestReport?.laboratoryName || record.laboratoryName}`,
      `Lab Sample Ref #:     ${record.laboratoryRefNumber}`,
      `Report Reference:     ${latestReport?.reportRefNumber || "Awaiting Report"}`,
      `Report Issue Date:    ${latestReport?.issueDate || "Pending"}`,
      `Lab Examiner:         ${latestReport?.laboratoryExaminer || "Pending"}`,
      `Report PDF SHA-256:   ${latestReport?.sha256 || "N/A"}`,
      `Profile Reference:    ${latestProfile ? `${latestProfile.profileId} (${latestProfile.profileType}, ${latestProfile.testedLociCount} loci)` : "None registered"}`,
      "",
      "LABORATORY FINDINGS SUMMARY (ENTERED BY INVESTIGATOR)",
      "-----------------------------------------------------",
      latestReport?.findingsSummary || "No laboratory findings summary uploaded yet.",
      "",
      "INVESTIGATOR REVIEW OBSERVATIONS",
      "--------------------------------",
      `Review Examiner:      ${latestReview?.examinerName || "Pending"}`,
      `Observations:         ${latestReview?.observations || "None recorded."}`,
      `Review Notes:         ${latestReview?.reviewNotes || "None recorded."}`,
      "",
      "LIMITATIONS & FORENSIC NOTICE",
      "-----------------------------",
      defaultLimitations,
    ];

    const blob = new Blob([lines.join("\n")], { type: "text/plain" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${record.id}-dna-examination-report.txt`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);

    onExportRecord("Text Report (.txt)");
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={`DNA Examination Report for ${record.id}`}
      className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-black/80 p-4 backdrop-blur-xs print:static print:bg-white print:p-0"
    >
      <div className="w-full max-w-3xl rounded-xl border border-[rgba(110,150,180,0.28)] bg-[#0D141E] text-[#D8E2EA] shadow-2xl print:max-w-none print:rounded-none print:border-0 print:bg-white print:text-black print:shadow-none">
        {/* Action Bar */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[rgba(110,150,180,0.16)] px-5 py-3.5 print:hidden">
          <span className="font-mono-tech text-xs font-semibold text-[#00C8E8]">
            DNA EXAMINATION REPORT // {record.id}
          </span>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={handleDownloadTxt}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[rgba(0,200,232,0.4)] bg-[#101D2B] px-3 py-1.5 text-xs font-medium text-[#00C8E8] hover:border-[#00C8E8] cursor-pointer"
            >
              <Download className="h-3.5 w-3.5" />
              <span>Export .TXT</span>
            </button>
            <button
              type="button"
              onClick={handlePrint}
              className="te-btn-primary inline-flex items-center gap-1.5 px-3.5 py-1.5 text-xs font-semibold cursor-pointer"
            >
              <Printer className="h-3.5 w-3.5" />
              <span>Print / Save as PDF</span>
            </button>
            <button
              type="button"
              onClick={onClose}
              aria-label="Close DNA report modal"
              className="rounded-md p-1.5 text-[#8293A5] hover:bg-[#101D2B] hover:text-[#D8E2EA]"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* Printable Report Content */}
        <div className="p-6 sm:p-8 space-y-5 text-xs leading-relaxed">
          <div className="border-b border-[rgba(110,150,180,0.22)] pb-4 print:border-slate-300">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <p className="font-mono-tech text-[10px] uppercase tracking-widest text-[#00C8E8] print:text-slate-600">
                  ThirdEye Forensic Intelligence Platform (Prototype)
                </p>
                <h2 className="mt-1 text-lg font-bold text-[#D8E2EA] print:text-black">
                  DNA Examination &amp; Laboratory Review Report
                </h2>
              </div>
              <span className="font-mono-tech rounded border border-[rgba(0,200,232,0.4)] bg-[#101D2B] px-2.5 py-1 text-[11px] text-[#00C8E8] print:border-slate-400 print:bg-slate-100 print:text-black">
                {record.reviewStatus}
              </span>
            </div>
          </div>

          <dl className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <dt className="text-[#8293A5] print:text-slate-600">
                DNA Record ID
              </dt>
              <dd className="font-mono-tech font-semibold text-[#00C8E8] print:text-black">
                {record.id}
              </dd>
            </div>
            <div>
              <dt className="text-[#8293A5] print:text-slate-600">Case ID</dt>
              <dd className="font-mono-tech font-semibold">{record.caseId}</dd>
            </div>
            <div>
              <dt className="text-[#8293A5] print:text-slate-600">
                Evidence ID
              </dt>
              <dd className="font-mono-tech">
                {record.evidenceId || "Standalone"}
              </dd>
            </div>
            <div>
              <dt className="text-[#8293A5] print:text-slate-600">
                Sample Type
              </dt>
              <dd>{record.sampleType}</dd>
            </div>
            <div>
              <dt className="text-[#8293A5] print:text-slate-600">
                Collection Details
              </dt>
              <dd>
                {record.collectionLocation} ({formatDateTime(record.collectionDateTime)}, by{" "}
                {record.collectedBy})
              </dd>
            </div>
            <div>
              <dt className="text-[#8293A5] print:text-slate-600">
                Laboratory Details
              </dt>
              <dd>
                {latestReport?.laboratoryName || record.laboratoryName} (Ref:{" "}
                {record.laboratoryRefNumber})
              </dd>
            </div>
            <div>
              <dt className="text-[#8293A5] print:text-slate-600">
                Report Reference
              </dt>
              <dd className="font-mono-tech">
                {latestReport?.reportRefNumber || "Awaiting Laboratory Report"}
              </dd>
            </div>
            <div>
              <dt className="text-[#8293A5] print:text-slate-600">
                Profile Reference
              </dt>
              <dd className="font-mono-tech">
                {latestProfile
                  ? `${latestProfile.profileId} (${latestProfile.profileType}, ${latestProfile.testedLociCount} loci)`
                  : "None registered"}
              </dd>
            </div>
            <div>
              <dt className="text-[#8293A5] print:text-slate-600">
                Examiner Details
              </dt>
              <dd>
                Lab: {latestReport?.laboratoryExaminer || "Pending"} • Review:{" "}
                {latestReview?.examinerName || "Pending"}
              </dd>
            </div>
            <div>
              <dt className="text-[#8293A5] print:text-slate-600">
                Report Generation Date
              </dt>
              <dd className="font-mono-tech">{generatedAt}</dd>
            </div>
          </dl>

          <div className="space-y-3 border-t border-[rgba(110,150,180,0.18)] pt-4 print:border-slate-300">
            <div>
              <h3 className="font-semibold text-[#D8E2EA] print:text-black">
                Laboratory Findings Summary (Entered by Investigator)
              </h3>
              <p className="mt-1 text-[#8293A5] print:text-slate-800 whitespace-pre-line">
                {latestReport?.findingsSummary ||
                  "No laboratory report summary uploaded yet."}
              </p>
            </div>

            <div>
              <h3 className="font-semibold text-[#D8E2EA] print:text-black">
                Investigator Review Observations
              </h3>
              <p className="mt-1 text-[#8293A5] print:text-slate-800 whitespace-pre-line">
                {latestReview?.observations || "No review observations recorded."}
              </p>
              {latestReview?.reviewNotes && (
                <p className="mt-1 text-[11px] text-[#8293A5] print:text-slate-700">
                  Review Notes: {latestReview.reviewNotes}
                </p>
              )}
            </div>

            <div className="rounded-lg border border-amber-500/40 bg-amber-950/20 p-3.5 text-[11px] text-amber-200 print:border-slate-400 print:bg-slate-50 print:text-black">
              <strong className="block font-semibold">
                Limitations &amp; Forensic Governance Notice
              </strong>
              <p className="mt-1">{defaultLimitations}</p>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
