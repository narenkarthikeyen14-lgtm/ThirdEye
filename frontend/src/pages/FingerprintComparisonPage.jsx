import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ArrowLeft, ShieldAlert, SplitSquareHorizontal } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { canPerformWriteAction } from "../utils/permissions";
import { listCases } from "../services/caseService";
import {
  BIOMETRIC_REVIEW_STATUSES,
  FINGERPRINT_COMPARISON_OUTCOMES,
  createFingerprintComparison,
  getFingerprintRecordsByCaseId,
  listFingerprintComparisons,
} from "../services/fingerprintService";
import { getFingerprintStatusBadgeClass } from "../components/fingerprint/fingerprintBadges";
import { formatDateTime } from "../components/cases/caseBadges";

export default function FingerprintComparisonPage() {
  const { user, hasPermission } = useAuth();
  const canWrite = canPerformWriteAction(
    user,
    hasPermission,
    "biometrics:fingerprint"
  );
  const [searchParams] = useSearchParams();
  const initialCaseId = searchParams.get("caseId") || "";
  const initialRecordAId = searchParams.get("recordAId") || "";

  const [cases, setCases] = useState([]);
  const [caseId, setCaseId] = useState(initialCaseId);
  const [records, setRecords] = useState([]);
  const [recordAId, setRecordAId] = useState(initialRecordAId);
  const [recordBId, setRecordBId] = useState("");
  const [outcome, setOutcome] = useState("Inconclusive");
  const [reviewStatus, setReviewStatus] = useState("Pending Review");
  const [observations, setObservations] = useState("");
  const [history, setHistory] = useState([]);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [feedback, setFeedback] = useState("");

  useEffect(() => {
    listCases({ page: 1, pageSize: 100 })
      .then((res) => setCases(res?.items || []))
      .catch(() => setCases([]));
  }, []);

  useEffect(() => {
    if (!caseId) {
      Promise.resolve().then(() => setRecords([]));
      return;
    }
    getFingerprintRecordsByCaseId(caseId)
      .then((items) => setRecords(items || []))
      .catch(() => setRecords([]));
  }, [caseId]);

  useEffect(() => {
    if (!recordAId) {
      Promise.resolve().then(() => setHistory([]));
      return;
    }
    listFingerprintComparisons(recordAId)
      .then((res) => setHistory(res.items || []))
      .catch(() => setHistory([]));
  }, [recordAId]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setFeedback("");
    if (!canWrite) {
      setError("Read-only access: cannot create manual comparisons.");
      return;
    }
    if (!recordAId || !recordBId || recordAId === recordBId) {
      setError("Select two distinct fingerprint records from the same case.");
      return;
    }
    if (!observations.trim()) {
      setError("Examiner observations are required.");
      return;
    }
    setSubmitting(true);
    try {
      await createFingerprintComparison(recordAId, {
        recordBId,
        comparisonOutcome: outcome,
        observations: observations.trim(),
        reviewStatus,
      });
      const res = await listFingerprintComparisons(recordAId);
      setHistory(res.items || []);
      setObservations("");
      setFeedback("Append-only manual fingerprint comparison recorded.");
    } catch (err) {
      setError(err?.message || "Failed to save manual comparison.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-5">
      <Link
        to="/fingerprints"
        className="inline-flex items-center gap-1.5 text-xs text-[#00C8E8] hover:underline"
      >
        <ArrowLeft className="h-3.5 w-3.5" />
        <span>Back to Fingerprint Records</span>
      </Link>

      <div className="rounded-xl border border-[rgba(0,200,232,0.3)] bg-[#0B1018] px-4 py-3 flex items-start gap-2.5 text-xs text-[#D8E2EA]">
        <ShieldAlert className="h-4 w-4 text-[#00C8E8] shrink-0 mt-0.5" />
        <p>
          <strong>Manual Comparison Only:</strong> Outcomes reflect human
          examiner judgment and never represent automated AFIS/NAFIS scores.
        </p>
      </div>

      <form
        onSubmit={handleSubmit}
        className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-5 space-y-4"
      >
        <div className="flex items-center gap-2 border-b border-[rgba(110,150,180,0.14)] pb-3">
          <SplitSquareHorizontal className="h-5 w-5 text-[#00C8E8]" />
          <h1 className="text-base font-semibold text-[#D8E2EA]">
            Manual Side-by-Side Fingerprint Comparison
          </h1>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <div className="space-y-1">
            <label className="block text-xs font-medium text-[#D8E2EA]">
              Case *
            </label>
            <select
              value={caseId}
              onChange={(e) => {
                setCaseId(e.target.value);
                setRecordAId("");
                setRecordBId("");
              }}
              className="te-input w-full px-3 py-2 text-xs"
            >
              <option value="" className="bg-[#0B1018]">
                Select case...
              </option>
              {cases.map((c) => (
                <option key={c.id} value={c.id} className="bg-[#0B1018]">
                  {c.caseCode} — {c.title}
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-1">
            <label className="block text-xs font-medium text-[#D8E2EA]">
              Record A *
            </label>
            <select
              value={recordAId}
              onChange={(e) => setRecordAId(e.target.value)}
              className="te-input w-full px-3 py-2 text-xs"
            >
              <option value="" className="bg-[#0B1018]">
                Select Record A...
              </option>
              {records.map((r) => (
                <option key={r.id} value={r.id} className="bg-[#0B1018]">
                  {r.recordCode} ({r.category})
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-1">
            <label className="block text-xs font-medium text-[#D8E2EA]">
              Record B *
            </label>
            <select
              value={recordBId}
              onChange={(e) => setRecordBId(e.target.value)}
              className="te-input w-full px-3 py-2 text-xs"
            >
              <option value="" className="bg-[#0B1018]">
                Select Record B...
              </option>
              {records.map((r) => (
                <option key={r.id} value={r.id} className="bg-[#0B1018]">
                  {r.recordCode} ({r.category})
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div className="space-y-1">
            <label className="block text-xs font-medium text-[#D8E2EA]">
              Comparison Outcome *
            </label>
            <select
              value={outcome}
              onChange={(e) => setOutcome(e.target.value)}
              className="te-input w-full px-3 py-2 text-xs"
            >
              {FINGERPRINT_COMPARISON_OUTCOMES.map((o) => (
                <option key={o} value={o} className="bg-[#0B1018]">
                  {o}
                </option>
              ))}
            </select>
          </div>
          <div className="space-y-1">
            <label className="block text-xs font-medium text-[#D8E2EA]">
              Review Status
            </label>
            <select
              value={reviewStatus}
              onChange={(e) => setReviewStatus(e.target.value)}
              className="te-input w-full px-3 py-2 text-xs"
            >
              {BIOMETRIC_REVIEW_STATUSES.map((s) => (
                <option key={s} value={s} className="bg-[#0B1018]">
                  {s}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="space-y-1">
          <label className="block text-xs font-medium text-[#D8E2EA]">
            Examiner Observations *
          </label>
          <textarea
            rows={3}
            value={observations}
            onChange={(e) => setObservations(e.target.value)}
            placeholder="Document ridge characteristics, minutiae observations, and limitations..."
            className="te-input w-full px-3 py-2 text-xs"
          />
        </div>

        {error && <p className="text-xs text-red-400">{error}</p>}
        {feedback && <p className="text-xs text-[#00C8E8]">{feedback}</p>}

        {canWrite ? (
          <button
            type="submit"
            disabled={submitting}
            className="te-btn-primary px-5 py-2 text-xs font-semibold cursor-pointer disabled:opacity-50"
          >
            {submitting ? "Recording..." : "Record Manual Comparison"}
          </button>
        ) : (
          <p className="text-xs text-amber-300">
            Read-only access: Restricted Reviewer cannot submit comparisons.
          </p>
        )}
      </form>

      {history.length > 0 && (
        <section className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-5 space-y-3">
          <h2 className="text-sm font-semibold uppercase tracking-wider text-[#D8E2EA]">
            Comparison History ({history.length})
          </h2>
          <div className="space-y-2">
            {history.map((c) => (
              <div
                key={c.id}
                className="rounded-lg border border-[rgba(110,150,180,0.16)] bg-[#0B1018] p-3 text-xs space-y-1"
              >
                <div className="flex items-center justify-between">
                  <span
                    className={`rounded border px-1.5 py-0.5 text-[10px] ${getFingerprintStatusBadgeClass(
                      c.reviewStatus
                    )}`}
                  >
                    {c.comparisonOutcome}
                  </span>
                  <span className="text-[10px] text-[#8293A5]">
                    {c.reviewStatus} • {formatDateTime(c.comparedAt)}
                  </span>
                </div>
                <p className="text-[#D8E2EA]">{c.observations}</p>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
