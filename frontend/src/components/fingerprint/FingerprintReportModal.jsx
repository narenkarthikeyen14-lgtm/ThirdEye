import { Download, Printer, X } from "lucide-react";
import { formatDateTime } from "../cases/caseBadges";

/**
 * Clean print-friendly Examination Report modal for Fingerprint Records.
 * Supports browser Print / Save as PDF via window.print() and plain-text export
 * without adding external PDF dependencies.
 */
export default function FingerprintReportModal({
  open,
  record,
  examinerName,
  qualityObservations,
  manualObservations,
  limitations,
  onClose,
  onExportRecord,
}) {
  if (!open || !record) return null;

  const examDate = formatDateTime(new Date().toISOString());

  const handlePrint = () => {
    onExportRecord("Print / PDF Dialog");
    window.print();
  };

  const handleDownloadTxt = () => {
    const lines = [
      "THIRDEYE FORENSIC INTELLIGENCE — FINGERPRINT EXAMINATION REPORT (PROTOTYPE)",
      "=========================================================================",
      `Record ID:           ${record.id}`,
      `Associated Case ID:  ${record.caseId}`,
      `Associated Evidence: ${record.evidenceId || "Standalone"}`,
      `Fingerprint Type:    ${record.category}`,
      `Examination Date:    ${examDate}`,
      `Examiner Name:       ${examinerName || record.collectedBy}`,
      `Review Status:       ${record.status}`,
      `Original Filename:   ${record.originalFilename}`,
      `Original SHA-256:    ${record.sha256}`,
      "",
      "IMAGE QUALITY OBSERVATIONS",
      "--------------------------",
      qualityObservations || "None recorded.",
      "",
      "MANUAL VISUAL OBSERVATIONS",
      "--------------------------",
      manualObservations || "None recorded.",
      "",
      `Manual Ridge Markers Logged: ${(record.annotations || []).length}`,
      ...(record.annotations || []).map(
        (m, i) =>
          `  ${i + 1}. [${Math.round(m.x)}%, ${Math.round(m.y)}%] ${m.label}${m.note ? ` — ${m.note}` : ""}`
      ),
      "",
    ];

    if (record.comparisonSummary) {
      lines.push(
        "MANUAL COMPARISON SUMMARY (NO AUTOMATED MATCHING)",
        "-------------------------------------------------",
        `Compared With:        ${record.comparisonSummary.comparedWithId}`,
        `Observed Similarities: ${record.comparisonSummary.similarities || "None noted"}`,
        `Observed Differences:  ${record.comparisonSummary.differences || "None noted"}`,
        `Comparison Notes:      ${record.comparisonSummary.notes || "None noted"}`,
        ""
      );
    }

    lines.push(
      "LIMITATIONS & FORENSIC NOTICE",
      "-----------------------------",
      limitations,
      "",
      "Note: A matching SHA-256 hash verifies identical byte content only and does not establish authenticity or lawful collection. Automated biometric matching and NAFIS access are not connected in this prototype."
    );

    const blob = new Blob([lines.join("\n")], { type: "text/plain" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${record.id}-examination-report.txt`;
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
      aria-label={`Examination Report for ${record.id}`}
      className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-black/80 p-4 backdrop-blur-xs print:static print:bg-white print:p-0"
    >
      <div className="w-full max-w-3xl rounded-xl border border-[rgba(110,150,180,0.28)] bg-[#0D141E] text-[#D8E2EA] shadow-2xl print:max-w-none print:rounded-none print:border-0 print:bg-white print:text-black print:shadow-none">
        {/* Modal Action Bar (hidden when printing) */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[rgba(110,150,180,0.16)] px-5 py-3.5 print:hidden">
          <span className="font-mono-tech text-xs font-semibold text-[#00C8E8]">
            EXAMINATION REPORT PREVIEW // {record.id}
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
              aria-label="Close report modal"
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
                  Fingerprint Examination Report
                </h2>
              </div>
              <span className="font-mono-tech rounded border border-[rgba(0,200,232,0.4)] bg-[#101D2B] px-2.5 py-1 text-[11px] text-[#00C8E8] print:border-slate-400 print:bg-slate-100 print:text-black">
                {record.status}
              </span>
            </div>
          </div>

          <dl className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <dt className="text-[#8293A5] print:text-slate-600">Record ID</dt>
              <dd className="font-mono-tech font-semibold text-[#00C8E8] print:text-black">
                {record.id}
              </dd>
            </div>
            <div>
              <dt className="text-[#8293A5] print:text-slate-600">
                Associated Case ID
              </dt>
              <dd className="font-mono-tech font-semibold">{record.caseId}</dd>
            </div>
            <div>
              <dt className="text-[#8293A5] print:text-slate-600">
                Associated Evidence ID
              </dt>
              <dd className="font-mono-tech">
                {record.evidenceId || "Standalone Record"}
              </dd>
            </div>
            <div>
              <dt className="text-[#8293A5] print:text-slate-600">
                Examination Date
              </dt>
              <dd className="font-mono-tech">{examDate}</dd>
            </div>
            <div>
              <dt className="text-[#8293A5] print:text-slate-600">
                Examiner Name
              </dt>
              <dd className="font-medium">
                {examinerName || record.collectedBy}
              </dd>
            </div>
            <div>
              <dt className="text-[#8293A5] print:text-slate-600">
                Fingerprint Category
              </dt>
              <dd>{record.category}</dd>
            </div>
            <div className="sm:col-span-2">
              <dt className="text-[#8293A5] print:text-slate-600">
                Original File SHA-256
              </dt>
              <dd className="font-mono-tech break-all text-[11px]">
                {record.originalFilename} — {record.sha256}
              </dd>
            </div>
          </dl>

          <div className="space-y-3 border-t border-[rgba(110,150,180,0.18)] pt-4 print:border-slate-300">
            <div>
              <h3 className="font-semibold text-[#D8E2EA] print:text-black">
                Image Quality Observations
              </h3>
              <p className="mt-1 text-[#8293A5] print:text-slate-800 whitespace-pre-line">
                {qualityObservations || "No image quality observations recorded."}
              </p>
            </div>

            <div>
              <h3 className="font-semibold text-[#D8E2EA] print:text-black">
                Manual Examiner Observations
              </h3>
              <p className="mt-1 text-[#8293A5] print:text-slate-800 whitespace-pre-line">
                {manualObservations || "No manual observations recorded."}
              </p>
            </div>

            {(record.annotations || []).length > 0 && (
              <div>
                <h3 className="font-semibold text-[#D8E2EA] print:text-black">
                  Manual Visual Ridge Markers ({record.annotations.length})
                </h3>
                <ul className="mt-1 list-disc pl-4 text-[#8293A5] print:text-slate-800 space-y-0.5">
                  {record.annotations.map((m, i) => (
                    <li key={m.id}>
                      Marker {i + 1} ({Math.round(m.x)}%, {Math.round(m.y)}%):{" "}
                      {m.label}
                      {m.note ? ` — ${m.note}` : ""}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {record.comparisonSummary && (
              <div className="rounded-lg border border-[rgba(0,200,232,0.3)] bg-[#0B1018] p-3.5 print:border-slate-300 print:bg-slate-50">
                <h3 className="font-semibold text-[#D8E2EA] print:text-black">
                  Manual Comparison Findings (Compared with{" "}
                  {record.comparisonSummary.comparedWithId})
                </h3>
                <p className="mt-1 text-[#8293A5] print:text-slate-800">
                  <strong className="text-[#D8E2EA] print:text-black">
                    Observed Similarities:
                  </strong>{" "}
                  {record.comparisonSummary.similarities || "None noted."}
                </p>
                <p className="mt-1 text-[#8293A5] print:text-slate-800">
                  <strong className="text-[#D8E2EA] print:text-black">
                    Observed Differences:
                  </strong>{" "}
                  {record.comparisonSummary.differences || "None noted."}
                </p>
              </div>
            )}

            <div className="rounded-lg border border-amber-500/40 bg-amber-950/20 p-3.5 text-[11px] text-amber-200 print:border-slate-400 print:bg-slate-50 print:text-black">
              <strong className="block font-semibold">
                Limitations &amp; Forensic Disclaimer
              </strong>
              <p className="mt-1">{limitations}</p>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
