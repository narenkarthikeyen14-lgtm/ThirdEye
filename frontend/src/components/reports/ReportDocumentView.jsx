import { Link } from "react-router-dom";
import { ShieldAlert } from "lucide-react";
import { getReportStatusBadgeClass } from "./reportBadges";

/**
 * Publication-ready Cover Page + 14-Section Forensic Investigation Report.
 * Supports on-screen inspection (with clickable links back to source records)
 * and clean multi-page browser PDF printing (@media print).
 */
export default function ReportDocumentView({ report, packet }) {
  if (!report || !packet) return null;

  const {
    caseRecord,
    evidenceReferences,
    imageAnalyses,
    videoAnalyses,
    fingerprintRecords,
    dnaRecords,
    relationships,
    unifiedTimeline,
    caseTasks,
    insightsSnapshot,
  } = packet;

  const sel = report.selectedSections || {};
  const openTasks = caseTasks.filter((t) => t.status !== "Completed");

  const sectionWrapper =
    "rounded-lg border border-[#6E96B4]/20 bg-[#0B1018] p-4 sm:p-5 te-print-avoid-break print:border-slate-300 print:bg-white";
  const headingClass =
    "border-b border-[#6E96B4]/15 pb-2 font-mono text-xs font-semibold uppercase tracking-wider text-[#00C8E8] print:border-slate-300 print:text-slate-900";

  return (
    <div className="space-y-6 text-xs text-[#D8E2EA] print:text-slate-900">
      {/* COVER PAGE */}
      <section className="te-print-cover-break rounded-xl border border-[#6E96B4]/30 bg-[#0D141E] p-6 sm:p-10 shadow-panel print:border-2 print:border-slate-800 print:bg-white print:shadow-none">
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-[#6E96B4]/20 pb-6 print:border-slate-300">
          <div className="flex items-center gap-3">
            <div
              className="flex h-11 w-11 items-center justify-center rounded-lg border border-[#00C8E8]/50 bg-[#050608] print:border-slate-800 print:bg-slate-100"
              aria-hidden="true"
            >
              <svg viewBox="0 0 32 32" fill="none" className="h-6 w-6">
                <path
                  d="M3.5 16C6.4 10.7 10.9 7.8 16 7.8C21.1 7.8 25.6 10.7 28.5 16C25.6 21.3 21.1 24.2 16 24.2C10.9 24.2 6.4 21.3 3.5 16Z"
                  stroke="#00C8E8"
                  strokeWidth="1.8"
                />
                <circle
                  cx="16"
                  cy="16"
                  r="4.4"
                  stroke="#267BFF"
                  strokeWidth="1.4"
                />
                <circle cx="16" cy="16" r="2" fill="#00C8E8" />
              </svg>
            </div>
            <div>
              <p className="text-lg font-semibold tracking-tight text-[#D8E2EA] print:text-slate-900">
                Third<span className="text-[#00C8E8] print:text-sky-700">Eye</span>
              </p>
              <p className="font-mono text-[10px] uppercase tracking-[0.18em] text-[#8293A5] print:text-slate-600">
                Evidence Intelligence Platform · Dossier Output
              </p>
            </div>
          </div>

          <div className="text-right font-mono text-[11px]">
            <span
              className={`inline-flex rounded border px-2.5 py-0.5 text-[11px] font-medium print:border-slate-400 print:text-slate-800 ${getReportStatusBadgeClass(
                report.status
              )}`}
            >
              {report.status} · v{report.version || 1}
            </span>
            <p className="mt-1 text-[#8293A5] print:text-slate-600">
              Page 1 · Cover Summary
            </p>
          </div>
        </div>

        <div className="my-8 space-y-3">
          <p className="font-mono text-[11px] uppercase tracking-[0.16em] text-[#00C8E8] print:text-sky-800">
            {report.classification}
          </p>
          <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-[#D8E2EA] print:text-slate-900">
            {report.title}
          </h1>
          <p className="text-sm text-[#8293A5] print:text-slate-600">
            {report.category}
          </p>
        </div>

        <dl className="grid grid-cols-1 gap-4 rounded-lg border border-[#6E96B4]/20 bg-[#0B1018] p-5 sm:grid-cols-2 lg:grid-cols-3 print:border-slate-300 print:bg-slate-50">
          <div>
            <dt className="font-mono text-[10px] uppercase text-[#8293A5] print:text-slate-500">
              Report ID
            </dt>
            <dd className="mt-1 font-mono text-sm font-semibold text-[#00C8E8] print:text-slate-900">
              {report.id || "Pending Assignment"}
            </dd>
          </div>
          <div>
            <dt className="font-mono text-[10px] uppercase text-[#8293A5] print:text-slate-500">
              Associated Case ID
            </dt>
            <dd className="mt-1 font-mono text-sm font-semibold text-[#7CB2FF] print:text-slate-900">
              <Link
                to={`/cases/${caseRecord.id}`}
                className="hover:underline print:no-underline"
              >
                {caseRecord.id}
              </Link>
            </dd>
          </div>
          <div>
            <dt className="font-mono text-[10px] uppercase text-[#8293A5] print:text-slate-500">
              Report Category
            </dt>
            <dd className="mt-1 font-medium">{report.category}</dd>
          </div>
          <div>
            <dt className="font-mono text-[10px] uppercase text-[#8293A5] print:text-slate-500">
              Prepared By
            </dt>
            <dd className="mt-1 font-medium">{report.preparedBy}</dd>
          </div>
          <div>
            <dt className="font-mono text-[10px] uppercase text-[#8293A5] print:text-slate-500">
              Report Creation Date
            </dt>
            <dd className="mt-1 font-mono">
              {report.createdAt
                ? new Date(report.createdAt).toLocaleString()
                : "Draft Preview"}
            </dd>
          </div>
          <div>
            <dt className="font-mono text-[10px] uppercase text-[#8293A5] print:text-slate-500">
              Confidentiality Classification
            </dt>
            <dd className="mt-1 font-medium">{report.classification}</dd>
          </div>
        </dl>

        <div className="mt-8 flex items-start gap-2.5 rounded-md border border-amber-400/35 bg-amber-950/20 px-4 py-3 text-xs text-amber-200 print:border-slate-400 print:bg-slate-50 print:text-slate-800">
          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-300 print:text-slate-700" />
          <span>
            <strong>Prototype Dossier Notice:</strong> Compiled from local
            browser demonstration records. AI-assisted draft sections and
            simulated image/video analyses are preliminary indicators only. Any
            workflow approval status in this prototype is a simulated review
            step and NOT a legally valid digital signature.
          </span>
        </div>
      </section>

      {/* RUNNING REPORT BODY CONTAINER */}
      <div className="rounded-xl border border-[#6E96B4]/25 bg-[#0D141E] p-5 sm:p-8 space-y-5 shadow-panel print:border-0 print:bg-white print:p-0 print:shadow-none">
        {/* Running Header */}
        <header className="flex flex-wrap items-center justify-between gap-2 border-b border-[#6E96B4]/20 pb-3 font-mono text-[10px] text-[#8293A5] print:border-slate-300 print:text-slate-600">
          <span>
            THIRDEYE DOSSIER · {report.id || "DRAFT PREVIEW"} · CASE{" "}
            {caseRecord.id}
          </span>
          <span>
            GENERATED: {new Date().toLocaleString()} · VERSION v
            {report.version || 1}
          </span>
        </header>

        {/* 1. Executive Summary */}
        <section className={sectionWrapper}>
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#6E96B4]/15 pb-2 print:border-slate-300">
            <h2 className="font-mono text-xs font-semibold uppercase tracking-wider text-[#00C8E8] print:text-slate-900">
              1. Executive Summary
            </h2>
            {report.aiDraftAssisted && (
              <span className="rounded border border-[#267BFF]/40 bg-[#101D2B] px-2 py-0.5 font-mono text-[9px] text-[#7CB2FF] print:border-slate-400 print:text-slate-700">
                Rule-Based Assisted Draft (Editable)
              </span>
            )}
          </div>
          <p className="mt-3 whitespace-pre-line leading-relaxed">
            {report.executiveSummary || "No executive summary authored."}
          </p>
        </section>

        {/* 2. Case Information */}
        {sel.caseOverview && (
          <section className={sectionWrapper}>
            <h2 className={headingClass}>2. Case Information</h2>
            <dl className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
              <div>
                <dt className="text-[10px] uppercase text-[#8293A5]">Case ID</dt>
                <dd className="font-mono font-semibold text-[#00C8E8] print:text-slate-900">
                  {caseRecord.id}
                </dd>
              </div>
              <div>
                <dt className="text-[10px] uppercase text-[#8293A5]">
                  Case Title
                </dt>
                <dd className="font-medium">{caseRecord.title}</dd>
              </div>
              <div>
                <dt className="text-[10px] uppercase text-[#8293A5]">
                  Category / Priority
                </dt>
                <dd>
                  {caseRecord.category} · {caseRecord.priority}
                </dd>
              </div>
              <div>
                <dt className="text-[10px] uppercase text-[#8293A5]">
                  Current Case Status
                </dt>
                <dd>{caseRecord.status}</dd>
              </div>
              <div>
                <dt className="text-[10px] uppercase text-[#8293A5]">
                  Assigned Investigator
                </dt>
                <dd>{caseRecord.investigator || "Unassigned"}</dd>
              </div>
              <div>
                <dt className="text-[10px] uppercase text-[#8293A5]">
                  Registered Timestamp
                </dt>
                <dd className="font-mono">
                  {caseRecord.createdAt
                    ? new Date(caseRecord.createdAt).toLocaleString()
                    : "Not recorded"}
                </dd>
              </div>
            </dl>
          </section>
        )}

        {/* 3. Incident Details */}
        {sel.incidentDetails && (
          <section className={sectionWrapper}>
            <h2 className={headingClass}>3. Incident Details</h2>
            <dl className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <dt className="text-[10px] uppercase text-[#8293A5]">
                  Incident Date &amp; Time
                </dt>
                <dd className="font-mono">
                  {caseRecord.incidentDate || "Missing"}{" "}
                  {caseRecord.incidentTime || "(time not recorded)"}
                </dd>
              </div>
              <div>
                <dt className="text-[10px] uppercase text-[#8293A5]">
                  Incident Location
                </dt>
                <dd>
                  {caseRecord.incidentLocation || "Missing"},{" "}
                  {caseRecord.district || "Missing"},{" "}
                  {caseRecord.state || "Missing"}
                </dd>
              </div>
              <div className="sm:col-span-2">
                <dt className="text-[10px] uppercase text-[#8293A5]">
                  Recorded Case Description
                </dt>
                <dd className="mt-1 leading-relaxed">
                  {caseRecord.description || "No case description recorded."}
                </dd>
              </div>
            </dl>
          </section>
        )}

        {/* 4. Evidence Register */}
        {sel.evidenceRegister && (
          <section className={sectionWrapper}>
            <h2 className={headingClass}>
              4. Evidence Register ({evidenceReferences.length})
            </h2>
            {evidenceReferences.length === 0 ? (
              <p className="mt-3 text-[#8293A5]">
                No evidence items registered under Case {caseRecord.id}.
              </p>
            ) : (
              <div className="mt-3 overflow-x-auto">
                <table className="w-full text-left text-[11px]">
                  <thead>
                    <tr className="border-b border-[#6E96B4]/20 font-mono text-[10px] uppercase text-[#8293A5] print:border-slate-300 print:text-slate-700">
                      <th className="py-2 pr-2">Evidence ID</th>
                      <th className="py-2 pr-2">Name</th>
                      <th className="py-2 pr-2">Category</th>
                      <th className="py-2 pr-2">SHA-256 Hash</th>
                      <th className="py-2 pr-2">Collection Date</th>
                      <th className="py-2 pr-2">Status</th>
                      <th className="py-2">Source</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#6E96B4]/10 print:divide-slate-200">
                    {evidenceReferences.map((ev) => (
                      <tr key={ev.evidenceId}>
                        <td className="py-2 pr-2 font-mono font-semibold">
                          <Link
                            to={ev.route}
                            className="text-[#00C8E8] hover:underline print:text-slate-900 print:no-underline"
                          >
                            {ev.evidenceId}
                          </Link>
                        </td>
                        <td className="py-2 pr-2">{ev.evidenceName}</td>
                        <td className="py-2 pr-2">{ev.category}</td>
                        <td className="py-2 pr-2 font-mono text-[10px]">
                          {ev.sha256 ? `${ev.sha256.slice(0, 16)}...` : "N/A"}
                        </td>
                        <td className="py-2 pr-2 font-mono text-[10px]">
                          {ev.collectionDate}
                        </td>
                        <td className="py-2 pr-2">{ev.examinationStatus}</td>
                        <td className="py-2">{ev.sourceModule}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        )}

        {/* 5. Image Analysis Findings */}
        {sel.imageAnalysis && (
          <section className={sectionWrapper}>
            <h2 className={headingClass}>
              5. Image Analysis Findings ({imageAnalyses.length})
            </h2>
            {imageAnalyses.length === 0 ? (
              <p className="mt-3 text-[#8293A5]">
                No crime scene image analyses recorded for {caseRecord.id}.
              </p>
            ) : (
              <div className="mt-3 space-y-2">
                {imageAnalyses.map((img) => (
                  <div
                    key={img.id}
                    className="rounded border border-[#6E96B4]/15 bg-[#0D141E] p-3 print:border-slate-200 print:bg-slate-50"
                  >
                    <div className="flex flex-wrap justify-between gap-2 font-mono text-[11px]">
                      <Link
                        to="/image-analysis"
                        className="font-semibold text-[#00C8E8] hover:underline print:text-slate-900"
                      >
                        {img.id} — {img.filename}
                      </Link>
                      <span>{img.reviewStatus}</span>
                    </div>
                    <p className="mt-1 text-[11px] text-[#8293A5] print:text-slate-700">
                      Evidence Ref: {img.evidenceId || "Standalone"} · Scene
                      Cue (Simulated):{" "}
                      {img.simulatedResults?.sceneClassification?.label || "N/A"}{" "}
                      · Latest Note:{" "}
                      {img.reviewHistory?.[0]?.observations || "Pending review"}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </section>
        )}

        {/* 6. CCTV Video Analysis Findings */}
        {sel.cctvIntelligence && (
          <section className={sectionWrapper}>
            <h2 className={headingClass}>
              6. CCTV Video Analysis Findings ({videoAnalyses.length})
            </h2>
            {videoAnalyses.length === 0 ? (
              <p className="mt-3 text-[#8293A5]">
                No CCTV video intelligence records saved for {caseRecord.id}.
              </p>
            ) : (
              <div className="mt-3 space-y-2">
                {videoAnalyses.map((vid) => (
                  <div
                    key={vid.id}
                    className="rounded border border-[#6E96B4]/15 bg-[#0D141E] p-3 print:border-slate-200 print:bg-slate-50"
                  >
                    <div className="flex flex-wrap justify-between gap-2 font-mono text-[11px]">
                      <Link
                        to="/video-intelligence"
                        className="font-semibold text-[#7CB2FF] hover:underline print:text-slate-900"
                      >
                        {vid.id} — {vid.filename}
                      </Link>
                      <span>{vid.reviewStatus}</span>
                    </div>
                    <p className="mt-1 text-[11px] text-[#8293A5] print:text-slate-700">
                      Evidence Ref: {vid.evidenceId || "Standalone"} · Extracted
                      Frames: {vid.capturedFrames?.length || 0} · Timeline
                      Events: {vid.events?.length || 0} · Notes:{" "}
                      {vid.reviewHistory?.[0]?.observations || "Pending review"}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </section>
        )}

        {/* 7. Fingerprint Examination Records */}
        {sel.fingerprintExam && (
          <section className={sectionWrapper}>
            <h2 className={headingClass}>
              7. Fingerprint Examination Records ({fingerprintRecords.length})
            </h2>
            {fingerprintRecords.length === 0 ? (
              <p className="mt-3 text-[#8293A5]">
                No fingerprint records registered for {caseRecord.id}.
              </p>
            ) : (
              <div className="mt-3 space-y-2">
                {fingerprintRecords.map((fp) => (
                  <div
                    key={fp.id}
                    className="rounded border border-[#6E96B4]/15 bg-[#0D141E] p-3 print:border-slate-200 print:bg-slate-50"
                  >
                    <div className="flex flex-wrap justify-between gap-2 font-mono text-[11px]">
                      <Link
                        to={`/fingerprints/${fp.id}`}
                        className="font-semibold text-[#7CB2FF] hover:underline print:text-slate-900"
                      >
                        {fp.id} ({fp.category})
                      </Link>
                      <span>{fp.status}</span>
                    </div>
                    <p className="mt-1 text-[11px] text-[#8293A5] print:text-slate-700">
                      Evidence: {fp.evidenceId || "Standalone"} · Location:{" "}
                      {fp.collectionLocation} · Notes (Manual Only):{" "}
                      {fp.examinationNotes?.manualObservations ||
                        "No manual observations recorded yet"}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </section>
        )}

        {/* 8. DNA Laboratory Report Summary */}
        {sel.dnaReports && (
          <section className={sectionWrapper}>
            <h2 className={headingClass}>
              8. DNA Laboratory Report Summary ({dnaRecords.length})
            </h2>
            {dnaRecords.length === 0 ? (
              <p className="mt-3 text-[#8293A5]">
                No DNA biological samples or laboratory reports registered for{" "}
                {caseRecord.id}.
              </p>
            ) : (
              <div className="mt-3 space-y-2">
                {dnaRecords.map((dna) => (
                  <div
                    key={dna.id}
                    className="rounded border border-[#6E96B4]/15 bg-[#0D141E] p-3 print:border-slate-200 print:bg-slate-50"
                  >
                    <div className="flex flex-wrap justify-between gap-2 font-mono text-[11px]">
                      <Link
                        to={`/dna-records/${dna.id}`}
                        className="font-semibold text-[#00C8E8] hover:underline print:text-slate-900"
                      >
                        {dna.id} ({dna.sampleType})
                      </Link>
                      <span>{dna.reportStatus}</span>
                    </div>
                    <p className="mt-1 text-[11px] text-[#8293A5] print:text-slate-700">
                      Lab: {dna.laboratoryName} · Ref:{" "}
                      {dna.laboratoryRefNumber} · Reports Uploaded:{" "}
                      {dna.labReports?.length || 0} ·{" "}
                      {dna.labReports?.[0]?.findingsSummary ||
                        "Awaiting accredited laboratory report"}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </section>
        )}

        {/* 9. Evidence Correlation Observations */}
        {sel.evidenceCorrelation && (
          <section className={sectionWrapper}>
            <h2 className={headingClass}>
              9. Evidence Correlation Observations ({relationships.length})
            </h2>
            {relationships.length === 0 ? (
              <p className="mt-3 text-[#8293A5]">
                No metadata correlation links detected for {caseRecord.id}.
              </p>
            ) : (
              <div className="mt-3 overflow-x-auto">
                <table className="w-full text-left text-[11px]">
                  <thead>
                    <tr className="border-b border-[#6E96B4]/20 font-mono text-[10px] uppercase text-[#8293A5] print:border-slate-300 print:text-slate-700">
                      <th className="py-1.5 pr-2">Rel ID</th>
                      <th className="py-1.5 pr-2">Linked Records</th>
                      <th className="py-1.5 pr-2">Rule Category</th>
                      <th className="py-1.5">Review Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#6E96B4]/10 print:divide-slate-200">
                    {relationships.slice(0, 12).map((rel) => (
                      <tr key={rel.id}>
                        <td className="py-1.5 pr-2 font-mono text-[#00C8E8] print:text-slate-900">
                          {rel.id}
                        </td>
                        <td className="py-1.5 pr-2 font-mono">
                          {rel.sourceRecordId} ↔ {rel.targetRecordId}
                        </td>
                        <td className="py-1.5 pr-2">{rel.category}</td>
                        <td className="py-1.5">{rel.reviewStatus}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        )}

        {/* 10. Investigation Timeline */}
        {sel.investigationTimeline && (
          <section className={sectionWrapper}>
            <h2 className={headingClass}>
              10. Investigation Timeline ({unifiedTimeline.length} Recorded
              Events)
            </h2>
            {unifiedTimeline.length === 0 ? (
              <p className="mt-3 text-[#8293A5]">No timeline events logged.</p>
            ) : (
              <ol className="mt-3 space-y-1.5 text-[11px]">
                {unifiedTimeline.slice(0, 14).map((evt) => (
                  <li
                    key={evt.id}
                    className="flex flex-wrap justify-between gap-2 border-b border-[#6E96B4]/10 pb-1.5 print:border-slate-200"
                  >
                    <span>
                      <strong className="font-mono text-[#00C8E8] print:text-slate-900">
                        [{evt.originType}]
                      </strong>{" "}
                      {evt.category}: {evt.title} — {evt.description}
                    </span>
                    <span className="font-mono text-[10px] text-[#8293A5] print:text-slate-600">
                      {new Date(evt.timestamp).toLocaleString()}
                    </span>
                  </li>
                ))}
              </ol>
            )}
          </section>
        )}

        {/* 11. Outstanding Tasks */}
        {sel.investigationTasks && (
          <section className={sectionWrapper}>
            <h2 className={headingClass}>
              11. Outstanding Tasks ({openTasks.length} Open / {caseTasks.length}{" "}
              Total)
            </h2>
            {caseTasks.length === 0 ? (
              <p className="mt-3 text-[#8293A5]">
                No investigation tasks assigned to {caseRecord.id}.
              </p>
            ) : (
              <div className="mt-3 space-y-1.5 text-[11px]">
                {caseTasks.map((t) => (
                  <div
                    key={t.id}
                    className="flex flex-wrap justify-between gap-2 rounded border border-[#6E96B4]/15 bg-[#0D141E] px-3 py-2 print:border-slate-200 print:bg-slate-50"
                  >
                    <span>
                      <strong className="font-mono text-[#00C8E8] print:text-slate-900">
                        {t.id}
                      </strong>{" "}
                      — {t.title} (Assigned: {t.assignedTo})
                    </span>
                    <span className="font-mono">
                      Due {t.dueDate} · {t.priority} · {t.status}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </section>
        )}

        {/* AI Insights Reference Summary if toggled */}
        {sel.aiCaseInsights && insightsSnapshot && (
          <section className={sectionWrapper}>
            <h2 className={headingClass}>
              AI-Assisted Case Insights (Rule-Based Completeness Audit)
            </h2>
            <p className="mt-2.5 text-[11px]">
              Completeness Findings Flagged:{" "}
              <strong>{insightsSnapshot.completenessFindings.length}</strong> ·
              Timeline Consistency Observations:{" "}
              <strong>{insightsSnapshot.timelineObservations.length}</strong> ·
              Insight Review Status:{" "}
              <strong>{insightsSnapshot.reviewState.reviewStatus}</strong>
            </p>
          </section>
        )}

        {/* 12. Investigator Observations (Separated from Automated Drafts) */}
        {sel.investigatorObservations && (
          <section className="rounded-lg border border-[#00C8E8]/35 bg-[#0B1018] p-4 sm:p-5 te-print-avoid-break print:border-slate-800 print:bg-slate-50">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#6E96B4]/15 pb-2 print:border-slate-300">
              <h2 className="font-mono text-xs font-semibold uppercase tracking-wider text-[#00C8E8] print:text-slate-900">
                12. Investigator Observations (Human Authored)
              </h2>
              <span className="font-mono text-[10px] text-[#8293A5] print:text-slate-600">
                Separate from Automated Findings
              </span>
            </div>
            <p className="mt-3 whitespace-pre-line leading-relaxed">
              {report.investigatorObservations ||
                "No investigator observations recorded."}
            </p>
          </section>
        )}

        {/* 13. Limitations */}
        {sel.limitationsOutstanding && (
          <section className={sectionWrapper}>
            <h2 className={headingClass}>13. Limitations</h2>
            <p className="mt-3 whitespace-pre-line leading-relaxed text-[#D8E2EA] print:text-slate-900">
              {report.limitationsText ||
                "Browser-local prototype storage; automated forensic verification not connected."}
            </p>
          </section>
        )}

        {/* 14. Conclusion / Current Investigation Status */}
        <section className={sectionWrapper}>
          <h2 className={headingClass}>
            14. Conclusion / Current Investigation Status
          </h2>
          <p className="mt-3 whitespace-pre-line leading-relaxed">
            {report.conclusionText ||
              `Case ${caseRecord.id} remains ${caseRecord.status}.`}
          </p>
          {report.lastReviewedBy && (
            <p className="mt-3 border-t border-[#6E96B4]/15 pt-2 font-mono text-[10px] text-[#8293A5] print:border-slate-300 print:text-slate-700">
              Workflow Decision ({report.status}): {report.lastReviewedBy} on{" "}
              {new Date(report.lastReviewedAt).toLocaleString()} — Notes:{" "}
              {report.lastReviewComments || "None"} (Simulated workflow only; not
              a legally binding digital signature).
            </p>
          )}
        </section>

        {/* Running Footer */}
        <footer className="flex flex-wrap items-center justify-between gap-2 border-t border-[#6E96B4]/20 pt-3 font-mono text-[10px] text-[#8293A5] print:border-slate-300 print:text-slate-600">
          <span>ThirdEye Evidence Intelligence Prototype · {report.id || "PREVIEW"}</span>
          <span>Case {caseRecord.id} · Preserves Unmodified Source Evidence</span>
        </footer>
      </div>
    </div>
  );
}
