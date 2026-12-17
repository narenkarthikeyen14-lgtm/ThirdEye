import { Link } from "react-router-dom";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  ClipboardCheck,
  Clock,
  ShieldAlert,
} from "lucide-react";
import { updateCompletenessFindingStatus } from "../../services/caseInsightsService";

/**
 * Displays:
 * 1. Evidence Completeness Review (12 structured metadata & workflow checks)
 * 2. Timeline Consistency Review (with exact supporting record timestamps)
 */
export default function CompletenessAndTimelinePanel({
  insights,
  onFindingsUpdated,
}) {
  if (!insights) return null;

  const { caseRecord, completenessFindings, timelineObservations } = insights;

  const handleToggleStatus = (finding) => {
    const nextStatus =
      finding.reviewStatus === "Reviewed" ? "Pending Review" : "Reviewed";
    updateCompletenessFindingStatus(caseRecord.id, finding.id, nextStatus);
    if (onFindingsUpdated) onFindingsUpdated();
  };

  return (
    <div className="space-y-6">
      {/* Section 3: Evidence Completeness Review */}
      <section className="rounded-lg border border-[#6E96B4]/20 bg-[#0D141E] p-5 shadow-panel">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#6E96B4]/15 pb-3">
          <div className="flex items-center gap-2">
            <ClipboardCheck className="h-4 w-4 text-[#00C8E8]" />
            <h2 className="text-sm font-semibold text-[#D8E2EA]">
              Evidence Completeness Review ({completenessFindings.length})
            </h2>
          </div>
          <span className="font-mono text-[10px] text-[#8293A5]">
            Deterministic metadata &amp; workflow completeness checks
          </span>
        </div>

        <div className="mt-3 flex items-start gap-2 rounded border border-amber-400/30 bg-amber-950/20 px-3 py-2 text-[11px] text-amber-200">
          <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-300" />
          <span>
            These checks flag missing fields, unlinked items, and pending
            examinations. Incomplete records do NOT prove misconduct or
            evidence tampering.
          </span>
        </div>

        {completenessFindings.length === 0 ? (
          <div className="mt-4 flex items-center gap-2 rounded border border-[#00C8E8]/35 bg-[#0B1018] p-4 text-xs text-[#00C8E8]">
            <CheckCircle2 className="h-4 w-4 shrink-0" />
            <span>
              All checked fields, case associations, examination links, and task
              assignments for {caseRecord.id} appear complete.
            </span>
          </div>
        ) : (
          <div className="mt-4 space-y-2.5">
            {completenessFindings.map((f) => {
              const isReviewed = f.reviewStatus === "Reviewed";
              return (
                <div
                  key={f.id}
                  className="rounded-md border border-[#6E96B4]/15 bg-[#0B1018] p-3.5 text-xs"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="rounded border border-amber-400/35 bg-amber-950/25 px-2 py-0.5 font-mono text-[10px] text-amber-200">
                        {f.category}
                      </span>
                      <span className="font-mono font-semibold text-[#00C8E8]">
                        {f.relatedRecordId}
                      </span>
                      <span
                        className={`inline-flex rounded border px-2 py-0.5 text-[10px] font-medium ${
                          isReviewed
                            ? "border-[#00C8E8]/50 bg-[#00C8E8]/15 text-[#00C8E8]"
                            : "border-[#6E96B4]/30 bg-[#0D141E] text-[#8293A5]"
                        }`}
                      >
                        {f.reviewStatus}
                      </span>
                    </div>

                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => handleToggleStatus(f)}
                        className="rounded border border-[#6E96B4]/30 bg-[#0D141E] px-2.5 py-1 text-[11px] text-[#D8E2EA] hover:border-[#00C8E8]/50 hover:text-[#00C8E8]"
                      >
                        {isReviewed ? "Reopen" : "Mark Reviewed"}
                      </button>
                      <Link
                        to={f.actionRoute}
                        className="inline-flex items-center gap-1 rounded border border-[#00C8E8]/40 bg-[#00C8E8]/10 px-2.5 py-1 text-[11px] font-medium text-[#00C8E8] hover:bg-[#00C8E8]/20"
                      >
                        Go to Record
                        <ArrowRight className="h-3 w-3" />
                      </Link>
                    </div>
                  </div>

                  <p className="mt-2 text-[#D8E2EA]">{f.explanation}</p>
                  <p className="mt-1 text-[11px] text-[#7CB2FF]">
                    Recommended Action: {f.recommendedAction}
                  </p>
                </div>
              );
            })}
          </div>
        )}
      </section>

      {/* Section 4: Timeline Consistency Review */}
      <section className="rounded-lg border border-[#6E96B4]/20 bg-[#0D141E] p-5 shadow-panel">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#6E96B4]/15 pb-3">
          <div className="flex items-center gap-2">
            <Clock className="h-4 w-4 text-[#00C8E8]" />
            <h2 className="text-sm font-semibold text-[#D8E2EA]">
              Timeline Consistency Review ({timelineObservations.length})
            </h2>
          </div>
          <span className="font-mono text-[10px] text-[#8293A5]">
            Traceable to exact recorded timestamps
          </span>
        </div>

        <div className="mt-3 flex items-start gap-2 rounded border border-amber-400/30 bg-amber-950/20 px-3 py-2 text-[11px] text-amber-200">
          <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-300" />
          <span>
            Timestamp discrepancies are NOT labeled as fraud or tampering. They
            frequently reflect manual entry differences, device clock drift,
            time-zone offsets, or incomplete records.
          </span>
        </div>

        {timelineObservations.length === 0 ? (
          <p className="mt-4 rounded border border-[#6E96B4]/15 bg-[#0B1018] p-4 text-xs text-[#00C8E8]">
            No timestamp ordering inconsistencies or missing deadlines detected
            across {caseRecord.id} records.
          </p>
        ) : (
          <div className="mt-4 space-y-3">
            {timelineObservations.map((obs) => (
              <div
                key={obs.id}
                className="rounded-md border border-[#6E96B4]/15 bg-[#0B1018] p-3.5 text-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span
                    className={`rounded border px-2 py-0.5 font-mono text-[10px] font-medium ${
                      obs.severity === "Warning"
                        ? "border-amber-400/40 bg-amber-950/25 text-amber-200"
                        : "border-[#267BFF]/40 bg-[#101D2B] text-[#7CB2FF]"
                    }`}
                  >
                    {obs.issueType}
                  </span>
                  <span className="font-mono text-[10px] text-[#8293A5]">
                    {obs.id}
                  </span>
                </div>

                <p className="mt-2 text-[#D8E2EA]">{obs.explanation}</p>

                <div className="mt-2.5 grid grid-cols-1 gap-2 sm:grid-cols-2">
                  {obs.supportingRecords.map((sr, i) => (
                    <div
                      key={`${obs.id}-sr-${i}`}
                      className="rounded border border-[#6E96B4]/15 bg-[#0D141E] px-2.5 py-1.5 font-mono text-[10px]"
                    >
                      <span className="text-[#00C8E8]">{sr.recordId}</span> ·{" "}
                      <span className="text-[#8293A5]">{sr.label}:</span>{" "}
                      <span className="text-[#D8E2EA]">{sr.timestamp}</span>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
