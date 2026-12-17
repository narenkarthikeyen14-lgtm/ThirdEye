import { useCallback, useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  CheckCircle2,
  Database,
  History,
  Network,
  Plus,
  ShieldAlert,
  Trash2,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { canPerformWriteAction } from "../utils/permissions";
import { listCases } from "../services/caseService";
import { listEvidence } from "../services/evidenceService";
import { listAnalyses } from "../services/analysisApiService";
import { getFingerprintRecordsByCaseId } from "../services/fingerprintService";
import { getDnaRecordsByCaseId } from "../services/dnaService";
import {
  CORRELATION_ENTITY_TYPES,
  CORRELATION_ORIGINS,
  CORRELATION_REVIEW_DECISIONS,
  createCorrelation,
  createCorrelationReview,
  deleteCorrelation,
  getCorrelationById,
  listCorrelations,
} from "../services/correlationService";
import { formatDateTime } from "../components/cases/caseBadges";

function getDecisionBadgeClass(decision) {
  switch (decision) {
    case "ACCEPTED":
      return "border-[#00C8E8]/55 bg-[#00C8E8]/12 text-[#00C8E8]";
    case "REJECTED":
      return "border-red-500/40 bg-red-950/30 text-red-300";
    case "NEEDS_MORE_INFORMATION":
      return "border-amber-500/40 bg-amber-950/30 text-amber-300";
    default:
      return "border-[rgba(110,150,180,0.35)] bg-[#101D2B] text-[#8293A5]";
  }
}

export default function EvidenceCorrelationPage() {
  const { user, hasPermission } = useAuth();
  const canReviewCorrelation = canPerformWriteAction(
    user,
    hasPermission,
    "correlation:review"
  );
  const canViewFp = hasPermission("biometrics:fingerprint");
  const canViewDna = hasPermission("biometrics:dna");

  const [searchParams] = useSearchParams();
  const initialCaseId = searchParams.get("caseId") || "";

  const [cases, setCases] = useState([]);
  const [caseId, setCaseId] = useState(initialCaseId);
  const [originFilter, setOriginFilter] = useState("");
  const [decisionFilter, setDecisionFilter] = useState("");
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [total, setTotal] = useState(0);

  const [correlations, setCorrelations] = useState([]);
  const [selectedDetail, setSelectedDetail] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  // Case-scoped entities for investigator-created correlation form
  const [caseEntities, setCaseEntities] = useState({
    EVIDENCE_ITEM: [],
    AI_ANALYSIS: [],
    ANALYSIS_DERIVATIVE: [],
    FINGERPRINT_RECORD: [],
    DNA_RECORD: [],
  });

  const [sourceType, setSourceType] = useState("EVIDENCE_ITEM");
  const [sourceId, setSourceId] = useState("");
  const [targetType, setTargetType] = useState("AI_ANALYSIS");
  const [targetId, setTargetId] = useState("");
  const [correlationType, setCorrelationType] = useState("TEMPORAL_PROXIMITY");
  const [confidenceScore, setConfidenceScore] = useState("");
  const [rationale, setRationale] = useState("");
  const [creating, setCreating] = useState(false);

  // Review form
  const [reviewDecision, setReviewDecision] = useState("ACCEPTED");
  const [reviewRationale, setReviewRationale] = useState("");
  const [submittingReview, setSubmittingReview] = useState(false);

  useEffect(() => {
    listCases({ page: 1, pageSize: 100 })
      .then((res) => setCases(res?.items || []))
      .catch(() => setCases([]));
  }, []);

  const loadCorrelations = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await listCorrelations({
        caseId,
        sourceOrigin: originFilter,
        reviewDecision: decisionFilter,
        page,
        pageSize: 20,
      });
      setCorrelations(res.items || []);
      setTotal(res.total || 0);
      setTotalPages(res.totalPages || 1);
    } catch (err) {
      setError(err?.message || "Failed to load evidence correlations.");
      setCorrelations([]);
    } finally {
      setLoading(false);
    }
  }, [caseId, originFilter, decisionFilter, page]);

  useEffect(() => {
    Promise.resolve().then(() => loadCorrelations());
  }, [loadCorrelations]);

  useEffect(() => {
    if (!caseId) {
      Promise.resolve().then(() =>
        setCaseEntities({
          EVIDENCE_ITEM: [],
          AI_ANALYSIS: [],
          ANALYSIS_DERIVATIVE: [],
          FINGERPRINT_RECORD: [],
          DNA_RECORD: [],
        })
      );
      return;
    }
    let active = true;
    Promise.allSettled([
      listEvidence({ caseId, page: 1, pageSize: 100 }),
      listAnalyses({ caseId, page: 1, pageSize: 100 }),
      canViewFp ? getFingerprintRecordsByCaseId(caseId) : Promise.resolve([]),
      canViewDna ? getDnaRecordsByCaseId(caseId) : Promise.resolve([]),
    ]).then(([evRes, anRes, fpRes, dnaRes]) => {
      if (!active) return;
      setCaseEntities({
        EVIDENCE_ITEM:
          evRes.status === "fulfilled"
            ? (evRes.value?.items || []).map((e) => ({
                id: e.id,
                label: `${e.evidenceCode} — ${e.originalFilename}`,
              }))
            : [],
        AI_ANALYSIS:
          anRes.status === "fulfilled"
            ? (anRes.value?.items || []).map((a) => ({
                id: a.id,
                label: `${a.analysisCode} (${a.modality})`,
              }))
            : [],
        ANALYSIS_DERIVATIVE: [],
        FINGERPRINT_RECORD:
          fpRes.status === "fulfilled"
            ? (fpRes.value || []).map((f) => ({
                id: f.id,
                label: `${f.recordCode} (${f.category})`,
              }))
            : [],
        DNA_RECORD:
          dnaRes.status === "fulfilled"
            ? (dnaRes.value || []).map((d) => ({
                id: d.id,
                label: `${d.recordCode} (${d.sampleType})`,
              }))
            : [],
      });
    });
    return () => {
      active = false;
    };
  }, [caseId, canViewFp, canViewDna]);

  const handleSelectCorrelation = async (id) => {
    setError("");
    try {
      const detail = await getCorrelationById(id);
      setSelectedDetail(detail);
    } catch (err) {
      setError(err?.message || "Failed to load correlation details.");
    }
  };

  const handleCreateCorrelation = async (e) => {
    e.preventDefault();
    if (!canReviewCorrelation) return;
    setError("");
    setNotice("");
    if (!caseId || !sourceId || !targetId) {
      setError("Select a case, source entity, and target entity.");
      return;
    }
    if (rationale.trim().length < 5) {
      setError("Correlation rationale must be at least 5 characters.");
      return;
    }
    setCreating(true);
    try {
      const created = await createCorrelation({
        caseId,
        sourceEntityType: sourceType,
        sourceEntityId: sourceId,
        targetEntityType: targetType,
        targetEntityId: targetId,
        correlationType: correlationType.trim(),
        rationale: rationale.trim(),
        confidenceScore: confidenceScore === "" ? null : Number(confidenceScore),
      });
      setRationale("");
      setConfidenceScore("");
      setNotice(`Created investigator correlation ${created.correlationCode}.`);
      await loadCorrelations();
      await handleSelectCorrelation(created.id);
    } catch (err) {
      setError(err?.message || "Failed to create correlation.");
    } finally {
      setCreating(false);
    }
  };

  const handleSubmitReview = async (e) => {
    e.preventDefault();
    if (!canReviewCorrelation || !selectedDetail) return;
    setError("");
    setNotice("");
    if (reviewRationale.trim().length < 5) {
      setError("Review rationale must be at least 5 characters.");
      return;
    }
    setSubmittingReview(true);
    try {
      await createCorrelationReview(selectedDetail.id, {
        reviewDecision,
        rationale: reviewRationale.trim(),
      });
      setReviewRationale("");
      setNotice(`Recorded review (${reviewDecision}) on ${selectedDetail.correlationCode}.`);
      await Promise.all([
        loadCorrelations(),
        handleSelectCorrelation(selectedDetail.id),
      ]);
    } catch (err) {
      setError(err?.message || "Failed to submit correlation review.");
    } finally {
      setSubmittingReview(false);
    }
  };

  const handleDelete = async (corrId) => {
    if (!canReviewCorrelation) return;
    setError("");
    try {
      await deleteCorrelation(corrId);
      if (selectedDetail?.id === corrId) setSelectedDetail(null);
      setNotice("Correlation soft-deleted.");
      await loadCorrelations();
    } catch (err) {
      setError(err?.message || "Failed to delete correlation.");
    }
  };

  const allowedEntityTypes = CORRELATION_ENTITY_TYPES.filter((t) => {
    if (t === "FINGERPRINT_RECORD" && !canViewFp) return false;
    if (t === "DNA_RECORD" && !canViewDna) return false;
    return true;
  });

  return (
    <div className="space-y-5">
      <div className="rounded-xl border border-[rgba(0,200,232,0.3)] bg-[#0B1018] px-4 py-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-start gap-2.5 text-xs text-[#D8E2EA]">
          <ShieldAlert className="h-4 w-4 text-[#00C8E8] shrink-0 mt-0.5" />
          <p className="leading-relaxed">
            <span className="font-semibold text-[#00C8E8]">
              Uncalibrated Indicator Notice:
            </span>{" "}
            Correlations are exploratory investigative links only—never proof,
            guilt, or confirmed causal relationships. System-suggested links
            require human review.
          </p>
        </div>
        <span className="font-mono-tech rounded border border-[rgba(0,200,232,0.35)] bg-[#101D2B] px-2 py-0.5 text-[10px] uppercase tracking-wider text-[#00C8E8]">
          {total} CORRELATIONS
        </span>
      </div>

      {/* Filters */}
      <div className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
        <select
          value={caseId}
          onChange={(e) => {
            setPage(1);
            setCaseId(e.target.value);
            setSourceId("");
            setTargetId("");
          }}
          className="te-input px-3 py-2 text-xs cursor-pointer"
        >
          <option value="" className="bg-[#0B1018]">
            All Accessible Cases
          </option>
          {cases.map((c) => (
            <option key={c.id} value={c.id} className="bg-[#0B1018]">
              {c.caseCode} — {c.title}
            </option>
          ))}
        </select>

        <select
          value={originFilter}
          onChange={(e) => {
            setPage(1);
            setOriginFilter(e.target.value);
          }}
          className="te-input px-3 py-2 text-xs cursor-pointer"
        >
          <option value="" className="bg-[#0B1018]">
            All Origins
          </option>
          {CORRELATION_ORIGINS.map((o) => (
            <option key={o} value={o} className="bg-[#0B1018]">
              {o}
            </option>
          ))}
        </select>

        <select
          value={decisionFilter}
          onChange={(e) => {
            setPage(1);
            setDecisionFilter(e.target.value);
          }}
          className="te-input px-3 py-2 text-xs cursor-pointer"
        >
          <option value="" className="bg-[#0B1018]">
            All Review Decisions
          </option>
          <option value="UNREVIEWED" className="bg-[#0B1018]">
            UNREVIEWED
          </option>
          {CORRELATION_REVIEW_DECISIONS.map((d) => (
            <option key={d} value={d} className="bg-[#0B1018]">
              {d}
            </option>
          ))}
        </select>
      </div>

      {error && <p className="text-xs text-red-400">{error}</p>}
      {notice && <p className="text-xs text-[#00C8E8]">{notice}</p>}

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
        {/* Correlations List */}
        <div className="xl:col-span-7 space-y-4">
          <div className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-4 space-y-3">
            <h2 className="flex items-center gap-2 text-sm font-semibold uppercase tracking-wider text-[#D8E2EA]">
              <Network className="h-4 w-4 text-[#00C8E8]" />
              <span>Evidence Correlations</span>
            </h2>
            {loading ? (
              <p className="text-xs text-[#8293A5]">Loading correlations...</p>
            ) : correlations.length === 0 ? (
              <p className="text-xs text-[#8293A5]">
                No correlations found for the current filters.
              </p>
            ) : (
              <div className="space-y-2.5">
                {correlations.map((c) => (
                  <div
                    key={c.id}
                    onClick={() => handleSelectCorrelation(c.id)}
                    className={`rounded-lg border p-3.5 text-xs space-y-2 cursor-pointer transition-colors ${
                      selectedDetail?.id === c.id
                        ? "border-[#00C8E8] bg-[#101D2B]"
                        : "border-[rgba(110,150,180,0.16)] bg-[#0B1018] hover:border-[#00C8E8]/50"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="font-mono-tech font-semibold text-[#00C8E8]">
                          {c.correlationCode}
                        </span>
                        <span className="rounded border border-[rgba(110,150,180,0.25)] px-1.5 py-0.5 text-[10px] text-[#D8E2EA]">
                          {c.sourceOrigin}
                        </span>
                        <span className="text-[11px] text-[#8293A5]">
                          {c.correlationType}
                        </span>
                      </div>
                      <span
                        className={`rounded border px-2 py-0.5 text-[10px] ${getDecisionBadgeClass(
                          c.latestReviewDecision
                        )}`}
                      >
                        {c.latestReviewDecision || "UNREVIEWED"}
                      </span>
                    </div>
                    <p className="text-[#D8E2EA]">{c.rationale}</p>
                    <div className="flex flex-wrap items-center justify-between gap-2 text-[10px] text-[#8293A5]">
                      <span>
                        {c.sourceEntityType} → {c.targetEntityType}
                      </span>
                      {typeof c.confidenceScore === "number" && (
                        <span className="font-mono-tech text-[#00C8E8]">
                          Uncalibrated Score: {(c.confidenceScore * 100).toFixed(0)}%
                        </span>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}

            {totalPages > 1 && (
              <div className="flex items-center justify-between pt-2 text-xs text-[#8293A5]">
                <span>
                  Page {page} of {totalPages}
                </span>
                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={page <= 1}
                    onClick={() => setPage((p) => p - 1)}
                    className="rounded border border-[rgba(110,150,180,0.2)] px-3 py-1 disabled:opacity-40 cursor-pointer"
                  >
                    Prev
                  </button>
                  <button
                    type="button"
                    disabled={page >= totalPages}
                    onClick={() => setPage((p) => p + 1)}
                    className="rounded border border-[rgba(110,150,180,0.2)] px-3 py-1 disabled:opacity-40 cursor-pointer"
                  >
                    Next
                  </button>
                </div>
              </div>
            )}
          </div>

          {/* Selected Correlation Review & History */}
          {selectedDetail && (
            <div className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-5 space-y-4">
              <div className="flex items-center justify-between border-b border-[rgba(110,150,180,0.14)] pb-3">
                <div>
                  <h3 className="font-mono-tech text-sm font-semibold text-[#00C8E8]">
                    {selectedDetail.correlationCode} •{" "}
                    {selectedDetail.sourceOrigin}
                  </h3>
                  <p className="text-[11px] text-[#8293A5]">
                    {selectedDetail.confidenceNote}
                  </p>
                </div>
                {canReviewCorrelation && (
                  <button
                    type="button"
                    onClick={() => handleDelete(selectedDetail.id)}
                    className="inline-flex items-center gap-1 rounded border border-red-500/40 bg-red-950/30 px-2.5 py-1 text-xs text-red-300 cursor-pointer"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                    <span>Archive</span>
                  </button>
                )}
              </div>

              {canReviewCorrelation ? (
                <form onSubmit={handleSubmitReview} className="space-y-3">
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <select
                      value={reviewDecision}
                      onChange={(e) => setReviewDecision(e.target.value)}
                      className="te-input px-3 py-2 text-xs"
                    >
                      {CORRELATION_REVIEW_DECISIONS.map((d) => (
                        <option key={d} value={d} className="bg-[#0B1018]">
                          {d}
                        </option>
                      ))}
                    </select>
                    <button
                      type="submit"
                      disabled={submittingReview}
                      className="te-btn-primary px-4 py-2 text-xs font-semibold cursor-pointer disabled:opacity-50"
                    >
                      {submittingReview ? "Submitting..." : "Submit Review Decision"}
                    </button>
                  </div>
                  <textarea
                    rows={2}
                    value={reviewRationale}
                    onChange={(e) => setReviewRationale(e.target.value)}
                    placeholder="Document review rationale (never assert guilt or proof)..."
                    className="te-input w-full px-3 py-2 text-xs"
                  />
                </form>
              ) : (
                <p className="text-xs text-amber-300">
                  Read-only access: your account cannot review or modify correlations.
                </p>
              )}

              <div className="space-y-2 border-t border-[rgba(110,150,180,0.14)] pt-3">
                <h4 className="flex items-center gap-1.5 text-xs font-semibold text-[#D8E2EA]">
                  <History className="h-3.5 w-3.5 text-[#00C8E8]" />
                  <span>
                    Append-Only Review History ({selectedDetail.reviews.length})
                  </span>
                </h4>
                {selectedDetail.reviews.map((rev) => (
                  <div
                    key={rev.id}
                    className="rounded-lg border border-[rgba(110,150,180,0.14)] bg-[#0B1018] p-3 text-xs space-y-1"
                  >
                    <div className="flex items-center justify-between">
                      <span
                        className={`rounded border px-1.5 py-0.5 text-[10px] ${getDecisionBadgeClass(
                          rev.reviewDecision
                        )}`}
                      >
                        {rev.reviewDecision}
                      </span>
                      <span className="font-mono-tech text-[10px] text-[#5B6D80]">
                        {formatDateTime(rev.reviewedAt)}
                      </span>
                    </div>
                    <p className="text-[#D8E2EA]">{rev.rationale}</p>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Investigator-Created Correlation Form */}
        <div className="xl:col-span-5">
          <form
            onSubmit={handleCreateCorrelation}
            className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-5 space-y-3.5"
          >
            <div className="flex items-center gap-2 border-b border-[rgba(110,150,180,0.14)] pb-3">
              <Plus className="h-4 w-4 text-[#00C8E8]" />
              <h2 className="text-sm font-semibold uppercase tracking-wider text-[#D8E2EA]">
                Create Investigator Correlation
              </h2>
            </div>

            {!caseId ? (
              <p className="text-xs text-[#8293A5] flex items-center gap-1.5">
                <Database className="h-3.5 w-3.5 text-[#00C8E8]" />
                <span>Select a specific Case above to link same-case entities.</span>
              </p>
            ) : (
              <>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div className="space-y-1">
                    <label className="block text-xs text-[#D8E2EA]">
                      Source Type
                    </label>
                    <select
                      value={sourceType}
                      onChange={(e) => {
                        setSourceType(e.target.value);
                        setSourceId("");
                      }}
                      className="te-input w-full px-3 py-2 text-xs"
                    >
                      {allowedEntityTypes.map((t) => (
                        <option key={t} value={t} className="bg-[#0B1018]">
                          {t}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="space-y-1">
                    <label className="block text-xs text-[#D8E2EA]">
                      Source Entity
                    </label>
                    <select
                      value={sourceId}
                      onChange={(e) => setSourceId(e.target.value)}
                      className="te-input w-full px-3 py-2 text-xs"
                    >
                      <option value="" className="bg-[#0B1018]">
                        Select source...
                      </option>
                      {(caseEntities[sourceType] || []).map((ent) => (
                        <option key={ent.id} value={ent.id} className="bg-[#0B1018]">
                          {ent.label}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="space-y-1">
                    <label className="block text-xs text-[#D8E2EA]">
                      Target Type
                    </label>
                    <select
                      value={targetType}
                      onChange={(e) => {
                        setTargetType(e.target.value);
                        setTargetId("");
                      }}
                      className="te-input w-full px-3 py-2 text-xs"
                    >
                      {allowedEntityTypes.map((t) => (
                        <option key={t} value={t} className="bg-[#0B1018]">
                          {t}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="space-y-1">
                    <label className="block text-xs text-[#D8E2EA]">
                      Target Entity
                    </label>
                    <select
                      value={targetId}
                      onChange={(e) => setTargetId(e.target.value)}
                      className="te-input w-full px-3 py-2 text-xs"
                    >
                      <option value="" className="bg-[#0B1018]">
                        Select target...
                      </option>
                      {(caseEntities[targetType] || []).map((ent) => (
                        <option key={ent.id} value={ent.id} className="bg-[#0B1018]">
                          {ent.label}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div className="space-y-1">
                    <label className="block text-xs text-[#D8E2EA]">
                      Correlation Type *
                    </label>
                    <input
                      type="text"
                      value={correlationType}
                      onChange={(e) => setCorrelationType(e.target.value)}
                      className="te-input w-full px-3 py-2 text-xs"
                    />
                  </div>
                  <div className="space-y-1">
                    <label className="block text-xs text-[#D8E2EA]">
                      Uncalibrated Score (0.0–1.0)
                    </label>
                    <input
                      type="number"
                      step="0.01"
                      min="0"
                      max="1"
                      value={confidenceScore}
                      onChange={(e) => setConfidenceScore(e.target.value)}
                      placeholder="Optional"
                      className="te-input w-full px-3 py-2 text-xs"
                    />
                  </div>
                </div>

                <div className="space-y-1">
                  <label className="block text-xs text-[#D8E2EA]">
                    Investigator Rationale *
                  </label>
                  <textarea
                    rows={3}
                    value={rationale}
                    onChange={(e) => setRationale(e.target.value)}
                    placeholder="Explain the investigative link (never assert guilt or conclusive proof)..."
                    className="te-input w-full px-3 py-2 text-xs"
                  />
                </div>

                {canReviewCorrelation ? (
                  <button
                    type="submit"
                    disabled={creating}
                    className="te-btn-primary w-full py-2 text-xs font-semibold cursor-pointer disabled:opacity-50"
                  >
                    <CheckCircle2 className="inline h-3.5 w-3.5 mr-1.5" />
                    {creating
                      ? "Creating..."
                      : "Create Investigator Correlation"}
                  </button>
                ) : (
                  <p className="text-xs text-amber-300">
                    Read-only access: correlation creation requires{" "}
                    <code>correlation:review</code>.
                  </p>
                )}
              </>
            )}
          </form>

          {caseId && (
            <div className="mt-3 text-right">
              <Link
                to={`/cases/${caseId}`}
                className="text-xs text-[#00C8E8] hover:underline"
              >
                Back to Case Dossier →
              </Link>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
