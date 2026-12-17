import { useState } from "react";
import { AlertCircle, CheckCircle2, ClipboardCheck, History } from "lucide-react";
import { ANALYSIS_REVIEW_OUTCOMES } from "../../services/imageAnalysisService";
import { formatDateTime } from "../cases/caseBadges";

function getReviewStatusClass(status) {
  switch (status) {
    case "Accepted":
    case "Reviewed":
      return "border-[#00C8E8]/55 bg-[#00C8E8]/12 text-[#00C8E8]";
    case "Requires Further Analysis":
      return "border-[#267BFF]/50 bg-[#267BFF]/15 text-[#7CB2FF]";
    case "Rejected":
      return "border-red-500/40 bg-red-950/30 text-red-300";
    case "Pending Review":
    default:
      return "border-amber-500/40 bg-amber-950/30 text-amber-300";
  }
}

/**
 * Investigator Review & Case Association panel.
 * Records human observations, comments, review decision, and timestamped history.
 */
export default function InvestigatorReviewPanel({
  hasImage,
  cases = [],
  selectedCaseId,
  onCaseIdChange,
  defaultInvestigatorName = "",
  activeSavedRecord = null,
  reviews = [],
  canReview = true,
  submittingReview = false,
  onAppendReview,
}) {
  const [investigatorName, setInvestigatorName] = useState(
    defaultInvestigatorName || "Investigator"
  );
  const [reviewStatus, setReviewStatus] = useState("Reviewed");
  const [observations, setObservations] = useState("");
  const [comments, setComments] = useState("");
  const [errors, setErrors] = useState({});
  const [savedFeedback, setSavedFeedback] = useState("");

  const handleSubmit = async (e) => {
    e.preventDefault();
    setSavedFeedback("");

    const nextErrors = {};
    if (!hasImage) {
      nextErrors.image = "Load an authorized evidence image first.";
    }
    if (!activeSavedRecord) {
      nextErrors.image = "Queue or select a backend analysis record first.";
    }
    if (!canReview) {
      nextErrors.submit = "Your account does not have permission to submit reviews.";
    }
    if (!observations.trim()) {
      nextErrors.observations = "Investigator observations are required.";
    }

    setErrors(nextErrors);
    if (Object.keys(nextErrors).length > 0) return;

    if (activeSavedRecord && onAppendReview) {
      const res = await onAppendReview(activeSavedRecord.id, {
        reviewStatus,
        observations,
        comments,
      });
      if (res?.ok) {
        setSavedFeedback(
          `Review appended to ${activeSavedRecord.analysisCode} (${reviewStatus}).`
        );
        setObservations("");
        setComments("");
      } else if (res?.errors) {
        setErrors(res.errors);
      }
    }
  };

  return (
    <section
      aria-label="Investigator Review & Case Association"
      className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-4 sm:p-5 space-y-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[rgba(110,150,180,0.14)] pb-3">
        <div className="flex items-center gap-2">
          <ClipboardCheck className="h-4 w-4 text-[#00C8E8]" />
          <h2 className="text-sm font-semibold uppercase tracking-wider text-[#D8E2EA]">
            Investigator Review
          </h2>
        </div>
        {activeSavedRecord && (
          <span
            className={`font-mono-tech rounded border px-2 py-0.5 text-[10px] font-medium ${getReviewStatusClass(
              activeSavedRecord.reviewStatus
            )}`}
          >
            {activeSavedRecord.id} • {activeSavedRecord.reviewStatus}
          </span>
        )}
      </div>

      <p className="text-[11px] text-[#8293A5] leading-relaxed">
        AI suggestions are advisory only and never establish identity, guilt, or
        forensic conclusions. Record human investigator observations below.
      </p>

      <form onSubmit={handleSubmit} noValidate className="space-y-3.5">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          {/* Case Association */}
          <div className="space-y-1">
            <label
              htmlFor="analysis-case-id"
              className="block text-xs font-medium text-[#D8E2EA]"
            >
              Associated Case
            </label>
            <select
              id="analysis-case-id"
              value={selectedCaseId}
              onChange={(e) => onCaseIdChange(e.target.value)}
              className="te-input w-full px-3 py-2 text-xs cursor-pointer"
            >
              <option value="" className="bg-[#0B1018]">
                Unassigned (Optional)
              </option>
              {cases.map((c) => (
                <option key={c.id} value={c.id} className="bg-[#0B1018]">
                  {c.id} — {c.title}
                </option>
              ))}
            </select>
          </div>

          {/* Review Status */}
          <div className="space-y-1">
            <label
              htmlFor="review-status"
              className="block text-xs font-medium text-[#D8E2EA]"
            >
              Review Status <span className="text-[#00C8E8]">*</span>
            </label>
            <select
              id="review-status"
              value={reviewStatus}
              onChange={(e) => setReviewStatus(e.target.value)}
              className="te-input w-full px-3 py-2 text-xs cursor-pointer"
            >
              {ANALYSIS_REVIEW_OUTCOMES.map((st) => (
                <option key={st} value={st} className="bg-[#0B1018]">
                  {st}
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* Investigator Name */}
        <div className="space-y-1">
          <label
            htmlFor="review-investigator"
            className="block text-xs font-medium text-[#D8E2EA]"
          >
            Investigator Name <span className="text-[#00C8E8]">*</span>
          </label>
          <input
            id="review-investigator"
            type="text"
            value={investigatorName}
            onChange={(e) => {
              setInvestigatorName(e.target.value);
              setErrors((prev) => ({ ...prev, investigatorName: undefined }));
            }}
            aria-invalid={Boolean(errors.investigatorName)}
            placeholder="e.g., Dr. A. Menon (Demo)"
            className="te-input w-full px-3 py-2 text-xs"
          />
          {errors.investigatorName && (
            <p
              role="alert"
              className="flex items-center gap-1 text-xs text-red-400"
            >
              <AlertCircle className="h-3.5 w-3.5 shrink-0" />
              <span>{errors.investigatorName}</span>
            </p>
          )}
        </div>

        {/* Observations */}
        <div className="space-y-1">
          <label
            htmlFor="review-observations"
            className="block text-xs font-medium text-[#D8E2EA]"
          >
            Investigator Observations <span className="text-[#00C8E8]">*</span>
          </label>
          <textarea
            id="review-observations"
            rows={3}
            value={observations}
            onChange={(e) => {
              setObservations(e.target.value);
              setErrors((prev) => ({ ...prev, observations: undefined }));
            }}
            aria-invalid={Boolean(errors.observations)}
            placeholder="Record visual findings, lighting/clarity assessment, or ROI verification notes..."
            className="te-input w-full px-3 py-2 text-xs leading-relaxed"
          />
          {errors.observations && (
            <p
              role="alert"
              className="flex items-center gap-1 text-xs text-red-400"
            >
              <AlertCircle className="h-3.5 w-3.5 shrink-0" />
              <span>{errors.observations}</span>
            </p>
          )}
        </div>

        {/* Comments */}
        <div className="space-y-1">
          <label
            htmlFor="review-comments"
            className="block text-xs font-medium text-[#D8E2EA]"
          >
            Additional Comments{" "}
            <span className="text-[#8293A5] font-normal">(optional)</span>
          </label>
          <input
            id="review-comments"
            type="text"
            value={comments}
            onChange={(e) => setComments(e.target.value)}
            placeholder="Follow-up instructions or peer review notes..."
            className="te-input w-full px-3 py-2 text-xs"
          />
        </div>

        {(errors.image || errors.submit) && (
          <p
            role="alert"
            className="flex items-center gap-1.5 text-xs text-red-400"
          >
            <AlertCircle className="h-3.5 w-3.5 shrink-0" />
            <span>{errors.image || errors.submit}</span>
          </p>
        )}

        {savedFeedback && (
          <p
            role="status"
            className="flex items-center gap-1.5 rounded-lg border border-[rgba(0,200,232,0.35)] bg-[#101D2B] px-3 py-2 text-xs text-[#00C8E8]"
          >
            <CheckCircle2 className="h-4 w-4 shrink-0" />
            <span>{savedFeedback}</span>
          </p>
        )}

        {canReview ? (
          <button
            type="submit"
            disabled={submittingReview || !activeSavedRecord}
            className="te-btn-primary w-full px-4 py-2 text-xs font-semibold cursor-pointer disabled:opacity-50"
          >
            {submittingReview
              ? "Submitting Review..."
              : "Submit Human Forensic Review"}
          </button>
        ) : (
          <p className="rounded-lg border border-amber-500/35 bg-amber-950/20 px-3 py-2 text-xs text-amber-300">
            Read-only access: your account cannot submit analysis reviews.
          </p>
        )}
      </form>

      {/* Review History */}
      {reviews.length > 0 && (
        <div className="border-t border-[rgba(110,150,180,0.14)] pt-4 space-y-3">
          <div className="flex items-center justify-between">
            <span className="flex items-center gap-1.5 text-xs font-semibold text-[#D8E2EA]">
              <History className="h-3.5 w-3.5 text-[#00C8E8]" />
              <span>Append-Only Review History</span>
            </span>
            <span className="font-mono-tech text-[10px] text-[#8293A5]">
              {reviews.length} ENTRIES
            </span>
          </div>

          <div className="space-y-2.5 max-h-60 overflow-y-auto pr-1">
            {reviews.map((entry) => (
              <div
                key={entry.id}
                className="rounded-lg border border-[rgba(110,150,180,0.14)] bg-[#0B1018] p-3 text-xs space-y-1"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-mono-tech text-[11px] text-[#D8E2EA]">
                    Reviewer: {entry.reviewerId}
                  </span>
                  <span
                    className={`rounded border px-1.5 py-0.5 text-[10px] font-medium ${getReviewStatusClass(
                      entry.reviewStatus
                    )}`}
                  >
                    {entry.reviewStatus}
                  </span>
                </div>
                {entry.observations && (
                  <p className="text-[#D8E2EA] leading-relaxed">
                    {entry.observations}
                  </p>
                )}
                {entry.comments && (
                  <p className="text-[11px] text-[#8293A5]">
                    Note: {entry.comments}
                  </p>
                )}
                <p className="font-mono-tech text-[10px] text-[#5B6D80]">
                  {formatDateTime(entry.reviewedAt)}
                </p>
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}
