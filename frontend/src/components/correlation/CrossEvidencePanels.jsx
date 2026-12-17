import { Link } from "react-router-dom";
import {
  AlertTriangle,
  Clock,
  Dna,
  Fingerprint,
  ScanSearch,
  Video,
} from "lucide-react";

/**
 * Cross-Evidence Analysis Views:
 * A. Image & CCTV metadata comparison
 * B. Fingerprint & DNA laboratory/examination references
 * C. Evidence & Case Timeline date completeness matrix
 */
export default function CrossEvidencePanels({ dataset, activeSubTab, onChangeSubTab }) {
  if (!dataset) return null;

  const {
    caseRecord,
    evidenceItems,
    imageAnalyses,
    videoAnalyses,
    fingerprintRecords,
    dnaRecords,
    dnaProfiles,
  } = dataset;

  const imageEvidence = evidenceItems.filter((e) => e.evidenceType === "Image");
  const videoEvidence = evidenceItems.filter((e) => e.evidenceType === "Video");

  const tabs = [
    { id: "image-cctv", label: "A. Image & CCTV" },
    { id: "fp-dna", label: "B. Fingerprint & DNA" },
    { id: "timeline-matrix", label: "C. Evidence & Case Dates" },
  ];

  const timelineRows = [
    {
      recordId: caseRecord.id,
      module: "Case Dossier",
      route: `/cases/${caseRecord.id}`,
      collectionDate: caseRecord.incidentDate
        ? `${caseRecord.incidentDate}${
            caseRecord.incidentTime ? ` ${caseRecord.incidentTime}` : " (time missing)"
          }`
        : "Missing",
      uploadDate: caseRecord.createdAt,
      analysisDate: "N/A",
      reviewDate: caseRecord.updatedAt,
      missingNote: caseRecord.incidentTime ? "" : "Incident time not recorded",
    },
    ...evidenceItems.map((ev) => ({
      recordId: ev.id,
      module: `Evidence (${ev.evidenceType})`,
      route: `/evidence/${ev.id}`,
      collectionDate: ev.collectionDateTime || "Missing",
      uploadDate: ev.uploadedAt || "Missing",
      analysisDate: "See linked modules",
      reviewDate: ev.updatedAt || "Pending",
      missingNote: ev.collectionDateTime ? "" : "Collection date missing",
    })),
    ...imageAnalyses.map((img) => ({
      recordId: img.id,
      module: "Image Analysis",
      route: "/image-analysis",
      collectionDate: "Via Evidence / Upload",
      uploadDate: img.uploadDate || "Not recorded",
      analysisDate: img.createdAt || "Missing",
      reviewDate: img.reviewHistory?.[0]?.timestamp || "Pending",
      missingNote: img.evidenceId ? "" : "No parent Evidence ID linked",
    })),
    ...videoAnalyses.map((vid) => ({
      recordId: vid.id,
      module: "CCTV Intelligence",
      route: "/video-intelligence",
      collectionDate: "Via Evidence / Upload",
      uploadDate: vid.uploadDate || "Not recorded",
      analysisDate: vid.createdAt || "Missing",
      reviewDate: vid.reviewHistory?.[0]?.timestamp || "Pending",
      missingNote:
        vid.capturedFrames?.length > 0
          ? ""
          : "No extracted frames saved yet",
    })),
    ...fingerprintRecords.map((fp) => ({
      recordId: fp.id,
      module: `Fingerprint (${fp.category})`,
      route: `/fingerprints/${fp.id}`,
      collectionDate: fp.collectionDateTime || "Missing",
      uploadDate: fp.activityHistory?.slice(-1)[0]?.timestamp || "Recorded",
      analysisDate: fp.activityHistory?.[0]?.timestamp || "Pending",
      reviewDate: fp.status === "Reviewed" ? fp.activityHistory?.[0]?.timestamp : "Pending",
      missingNote: fp.supportingDoc ? "" : "No optional PDF exam doc attached",
    })),
    ...dnaRecords.map((dna) => ({
      recordId: dna.id,
      module: `DNA (${dna.sampleType})`,
      route: `/dna-records/${dna.id}`,
      collectionDate: dna.collectionDateTime || "Missing",
      uploadDate: dna.activityHistory?.slice(-1)[0]?.timestamp || "Recorded",
      analysisDate: dna.labReports?.[0]?.issueDate || "Awaiting Lab Report",
      reviewDate: dna.reviewHistory?.[0]?.timestamp || "Pending Review",
      missingNote:
        dna.labReports?.length > 0 ? "" : "Lab report PDF not uploaded yet",
    })),
  ];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[#6E96B4]/20 bg-[#0D141E] p-3">
        <div className="flex flex-wrap gap-2">
          {tabs.map((tab) => (
            <button
              key={tab.id}
              type="button"
              onClick={() => onChangeSubTab(tab.id)}
              className={`rounded-md border px-3 py-1.5 text-xs font-medium transition ${
                activeSubTab === tab.id
                  ? "border-[#00C8E8]/55 bg-[#00C8E8]/15 text-[#00C8E8]"
                  : "border-[#6E96B4]/20 bg-[#0B1018] text-[#8293A5] hover:text-[#D8E2EA]"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>
        <span className="font-mono text-[10px] text-[#8293A5]">
          Metadata side-by-side comparison — no automated source inference
        </span>
      </div>

      {/* View A: Image & CCTV */}
      {activeSubTab === "image-cctv" && (
        <div className="space-y-4">
          <div className="flex items-start gap-2.5 rounded-lg border border-amber-400/30 bg-amber-950/20 px-4 py-2.5 text-xs text-amber-200">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-300" />
            <span>
              Image and CCTV records below share Case{" "}
              <strong className="font-mono">{caseRecord.id}</strong>. Matching
              location or time metadata does NOT automatically confirm that an
              image and CCTV clip depict the same object, person, or event.
            </span>
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            {/* Image Column */}
            <div className="rounded-lg border border-[#6E96B4]/20 bg-[#0D141E] p-4">
              <div className="flex items-center justify-between border-b border-[#6E96B4]/15 pb-2.5">
                <div className="flex items-center gap-2">
                  <ScanSearch className="h-4 w-4 text-[#00C8E8]" />
                  <h3 className="text-sm font-semibold text-[#D8E2EA]">
                    Image Evidence &amp; Analyses (
                    {imageEvidence.length + imageAnalyses.length})
                  </h3>
                </div>
                <Link
                  to="/image-analysis"
                  className="font-mono text-[11px] text-[#00C8E8] hover:underline"
                >
                  Open Image Workspace →
                </Link>
              </div>

              {imageEvidence.length === 0 && imageAnalyses.length === 0 ? (
                <p className="mt-4 text-xs text-[#8293A5]">
                  No image evidence or image analysis records found for{" "}
                  {caseRecord.id}.
                </p>
              ) : (
                <div className="mt-3 space-y-2.5">
                  {imageEvidence.map((ev) => (
                    <div
                      key={ev.id}
                      className="rounded-md border border-[#6E96B4]/15 bg-[#0B1018] p-3 text-xs"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <Link
                          to={`/evidence/${ev.id}`}
                          className="font-mono font-semibold text-[#00C8E8] hover:underline"
                        >
                          {ev.id} · Image Evidence
                        </Link>
                        <span className="font-mono text-[10px] text-[#8293A5]">
                          {ev.collectionDateTime || "No collection time"}
                        </span>
                      </div>
                      <p className="mt-1 text-[#D8E2EA]">{ev.evidenceName}</p>
                      <p className="mt-0.5 text-[11px] text-[#8293A5]">
                        Location: {ev.collectionLocation || "Not recorded"}
                      </p>
                    </div>
                  ))}
                  {imageAnalyses.map((img) => (
                    <div
                      key={img.id}
                      className="rounded-md border border-[#00C8E8]/20 bg-[#0B1018] p-3 text-xs"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono font-semibold text-[#00C8E8]">
                          {img.id} · Image Analysis
                        </span>
                        <span className="font-mono text-[10px] text-[#7CB2FF]">
                          {img.reviewStatus}
                        </span>
                      </div>
                      <p className="mt-1 text-[#D8E2EA]">{img.filename}</p>
                      <p className="mt-0.5 text-[11px] text-[#8293A5]">
                        Evidence Ref: {img.evidenceId || "Standalone"} · Analyzed:{" "}
                        {img.createdAt
                          ? new Date(img.createdAt).toLocaleString()
                          : "Unknown"}
                      </p>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* CCTV Column */}
            <div className="rounded-lg border border-[#6E96B4]/20 bg-[#0D141E] p-4">
              <div className="flex items-center justify-between border-b border-[#6E96B4]/15 pb-2.5">
                <div className="flex items-center gap-2">
                  <Video className="h-4 w-4 text-[#7CB2FF]" />
                  <h3 className="text-sm font-semibold text-[#D8E2EA]">
                    CCTV Video Evidence &amp; Intelligence (
                    {videoEvidence.length + videoAnalyses.length})
                  </h3>
                </div>
                <Link
                  to="/video-intelligence"
                  className="font-mono text-[11px] text-[#7CB2FF] hover:underline"
                >
                  Open CCTV Workspace →
                </Link>
              </div>

              {videoEvidence.length === 0 && videoAnalyses.length === 0 ? (
                <p className="mt-4 text-xs text-[#8293A5]">
                  No CCTV video evidence or video analysis records found for{" "}
                  {caseRecord.id}.
                </p>
              ) : (
                <div className="mt-3 space-y-2.5">
                  {videoEvidence.map((ev) => (
                    <div
                      key={ev.id}
                      className="rounded-md border border-[#6E96B4]/15 bg-[#0B1018] p-3 text-xs"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <Link
                          to={`/evidence/${ev.id}`}
                          className="font-mono font-semibold text-[#7CB2FF] hover:underline"
                        >
                          {ev.id} · Video Evidence
                        </Link>
                        <span className="font-mono text-[10px] text-[#8293A5]">
                          {ev.collectionDateTime || "No collection time"}
                        </span>
                      </div>
                      <p className="mt-1 text-[#D8E2EA]">{ev.evidenceName}</p>
                      <p className="mt-0.5 text-[11px] text-[#8293A5]">
                        Location: {ev.collectionLocation || "Not recorded"}
                      </p>
                    </div>
                  ))}
                  {videoAnalyses.map((vid) => (
                    <div
                      key={vid.id}
                      className="rounded-md border border-[#267BFF]/25 bg-[#0B1018] p-3 text-xs"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono font-semibold text-[#7CB2FF]">
                          {vid.id} · CCTV Analysis
                        </span>
                        <span className="font-mono text-[10px] text-[#00C8E8]">
                          {vid.capturedFrames?.length || 0} frame(s)
                        </span>
                      </div>
                      <p className="mt-1 text-[#D8E2EA]">{vid.filename}</p>
                      <p className="mt-0.5 text-[11px] text-[#8293A5]">
                        Evidence Ref: {vid.evidenceId || "Standalone"} · Events:{" "}
                        {vid.events?.length || 0} · Status: {vid.reviewStatus}
                      </p>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* View B: Fingerprint & DNA */}
      {activeSubTab === "fp-dna" && (
        <div className="space-y-4">
          <div className="flex items-start gap-2.5 rounded-lg border border-amber-400/30 bg-amber-950/20 px-4 py-2.5 text-xs text-amber-200">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-300" />
            <span>
              Manual Metadata Index Only — automated biometric / DNA matching
              is not connected, and no identity determination is performed here.
              Verify official laboratory and examiner reports separately.
            </span>
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            {/* Fingerprint Column */}
            <div className="rounded-lg border border-[#6E96B4]/20 bg-[#0D141E] p-4">
              <div className="flex items-center gap-2 border-b border-[#6E96B4]/15 pb-2.5">
                <Fingerprint className="h-4 w-4 text-[#7CB2FF]" />
                <h3 className="text-sm font-semibold text-[#D8E2EA]">
                  Fingerprint Records ({fingerprintRecords.length})
                </h3>
              </div>
              {fingerprintRecords.length === 0 ? (
                <p className="mt-4 text-xs text-[#8293A5]">
                  No fingerprint records registered for {caseRecord.id}.
                </p>
              ) : (
                <div className="mt-3 space-y-2.5">
                  {fingerprintRecords.map((fp) => (
                    <div
                      key={fp.id}
                      className="rounded-md border border-[#6E96B4]/15 bg-[#0B1018] p-3 text-xs"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <Link
                          to={`/fingerprints/${fp.id}`}
                          className="font-mono font-semibold text-[#7CB2FF] hover:underline"
                        >
                          {fp.id} ({fp.category})
                        </Link>
                        <span className="font-mono text-[10px] text-[#00C8E8]">
                          {fp.status}
                        </span>
                      </div>
                      <p className="mt-1 text-[11px] text-[#8293A5]">
                        Evidence: {fp.evidenceId || "Standalone"} · Location:{" "}
                        {fp.collectionLocation}
                      </p>
                      <p className="mt-0.5 text-[11px] text-[#D8E2EA]">
                        Supporting Exam Doc:{" "}
                        {fp.supportingDoc
                          ? `Available (${fp.supportingDoc.filename})`
                          : "None uploaded"}
                      </p>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* DNA Column */}
            <div className="rounded-lg border border-[#6E96B4]/20 bg-[#0D141E] p-4">
              <div className="flex items-center gap-2 border-b border-[#6E96B4]/15 pb-2.5">
                <Dna className="h-4 w-4 text-[#00C8E8]" />
                <h3 className="text-sm font-semibold text-[#D8E2EA]">
                  DNA Records &amp; Laboratory Reports ({dnaRecords.length})
                </h3>
              </div>
              {dnaRecords.length === 0 ? (
                <p className="mt-4 text-xs text-[#8293A5]">
                  No DNA sample records registered for {caseRecord.id}.
                </p>
              ) : (
                <div className="mt-3 space-y-2.5">
                  {dnaRecords.map((dna) => {
                    const profCount = dnaProfiles.filter(
                      (p) => p.dnaRecordId === dna.id
                    ).length;
                    return (
                      <div
                        key={dna.id}
                        className="rounded-md border border-[#6E96B4]/15 bg-[#0B1018] p-3 text-xs"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <Link
                            to={`/dna-records/${dna.id}`}
                            className="font-mono font-semibold text-[#00C8E8] hover:underline"
                          >
                            {dna.id} ({dna.sampleType})
                          </Link>
                          <span className="font-mono text-[10px] text-amber-300">
                            {dna.reportStatus}
                          </span>
                        </div>
                        <p className="mt-1 text-[11px] text-[#8293A5]">
                          Lab: {dna.laboratoryName} · Ref:{" "}
                          {dna.laboratoryRefNumber} · Evidence:{" "}
                          {dna.evidenceId || "Standalone"}
                        </p>
                        <p className="mt-0.5 text-[11px] text-[#D8E2EA]">
                          Lab PDF Reports:{" "}
                          {dna.labReports?.length
                            ? `${dna.labReports.length} PDF available`
                            : "Awaiting laboratory PDF"}{" "}
                          · Profiles logged: {profCount}
                        </p>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* View C: Evidence & Case Timeline Date Completeness */}
      {activeSubTab === "timeline-matrix" && (
        <div className="rounded-lg border border-[#6E96B4]/20 bg-[#0D141E] p-4">
          <div className="flex items-center gap-2 border-b border-[#6E96B4]/15 pb-2.5">
            <Clock className="h-4 w-4 text-[#00C8E8]" />
            <h3 className="text-sm font-semibold text-[#D8E2EA]">
              Evidence &amp; Case Timestamp Matrix (Missing Date Audit)
            </h3>
          </div>

          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-[#6E96B4]/20 font-mono text-[10px] uppercase tracking-wider text-[#8293A5]">
                  <th className="py-2 pr-3">Record</th>
                  <th className="py-2 pr-3">Module</th>
                  <th className="py-2 pr-3">Collection / Incident</th>
                  <th className="py-2 pr-3">Upload / Created</th>
                  <th className="py-2 pr-3">Analysis / Lab Date</th>
                  <th className="py-2 pr-3">Review Date</th>
                  <th className="py-2">Completeness Note</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#6E96B4]/10">
                {timelineRows.map((row) => (
                  <tr key={`${row.module}-${row.recordId}`}>
                    <td className="py-2.5 pr-3 font-mono font-medium">
                      <Link
                        to={row.route}
                        className="text-[#00C8E8] hover:underline"
                      >
                        {row.recordId}
                      </Link>
                    </td>
                    <td className="py-2.5 pr-3 text-[#D8E2EA]">{row.module}</td>
                    <td className="py-2.5 pr-3 font-mono text-[11px] text-[#8293A5]">
                      {row.collectionDate}
                    </td>
                    <td className="py-2.5 pr-3 font-mono text-[11px] text-[#8293A5]">
                      {row.uploadDate && row.uploadDate !== "Recorded" && row.uploadDate !== "Missing" && row.uploadDate !== "Not recorded"
                        ? new Date(row.uploadDate).toLocaleString()
                        : row.uploadDate}
                    </td>
                    <td className="py-2.5 pr-3 font-mono text-[11px] text-[#8293A5]">
                      {row.analysisDate &&
                      !["N/A", "See linked modules", "Pending", "Awaiting Lab Report", "Missing"].includes(row.analysisDate)
                        ? new Date(row.analysisDate).toLocaleString()
                        : row.analysisDate}
                    </td>
                    <td className="py-2.5 pr-3 font-mono text-[11px] text-[#8293A5]">
                      {row.reviewDate && !["Pending", "Pending Review"].includes(row.reviewDate)
                        ? new Date(row.reviewDate).toLocaleString()
                        : row.reviewDate}
                    </td>
                    <td className="py-2.5">
                      {row.missingNote ? (
                        <span className="inline-flex rounded border border-amber-400/35 bg-amber-950/25 px-2 py-0.5 text-[10px] text-amber-200">
                          {row.missingNote}
                        </span>
                      ) : (
                        <span className="font-mono text-[10px] text-[#00C8E8]">
                          Timestamps recorded
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
