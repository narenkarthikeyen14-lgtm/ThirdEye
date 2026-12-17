import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ArrowLeft, ShieldAlert, SplitSquareHorizontal } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { canPerformWriteAction } from "../utils/permissions";
import { listCases } from "../services/caseService";
import {
  BIOMETRIC_REVIEW_STATUSES,
  DNA_COMPARISON_OUTCOMES,
  createDnaManualComparison,
  getDnaRecordsByCaseId,
  listDnaComparisons,
  listDnaProfiles,
} from "../services/dnaService";
import { getDnaStatusBadgeClass } from "../components/dna/dnaBadges";
import { formatDateTime } from "../components/cases/caseBadges";

export default function DnaComparisonPage() {
  const { user, hasPermission } = useAuth();
  const canWrite = canPerformWriteAction(user, hasPermission, "biometrics:dna");
  const [searchParams] = useSearchParams();
  const initialCaseId = searchParams.get("caseId") || "";

  const [cases, setCases] = useState([]);
  const [caseId, setCaseId] = useState(initialCaseId);
  const [dnaRecords, setDnaRecords] = useState([]);
  const [profiles, setProfiles] = useState([]);
  const [profileAId, setProfileAId] = useState("");
  const [profileBId, setProfileBId] = useState("");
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
      Promise.resolve().then(() => {
        setDnaRecords([]);
        setProfiles([]);
      });
      return;
    }
    let active = true;
    async function loadCaseProfiles() {
      try {
        const recs = await getDnaRecordsByCaseId(caseId);
        if (!active) return;
        setDnaRecords(recs);
        const profLists = await Promise.all(
          recs.map((r) => listDnaProfiles(r.id).catch(() => ({ items: [] })))
        );
        if (!active) return;
        const allProfs = profLists.flatMap((res, idx) =>
          (res.items || []).map((p) => ({
            ...p,
            dnaCode: recs[idx]?.recordCode || "",
          }))
        );
        setProfiles(allProfs);
      } catch {
        if (active) {
          setDnaRecords([]);
          setProfiles([]);
        }
      }
    }
    loadCaseProfiles();
    return () => {
      active = false;
    };
  }, [caseId]);

  useEffect(() => {
    if (!dnaRecords.length) {
      Promise.resolve().then(() => setHistory([]));
      return;
    }
    Promise.all(
      dnaRecords.map((r) => listDnaComparisons(r.id).catch(() => ({ items: [] })))
    ).then((results) => {
      const seen = new Set();
      const merged = [];
      for (const r of results) {
        for (const item of r.items || []) {
          if (!seen.has(item.id)) {
            seen.add(item.id);
            merged.push(item);
          }
        }
      }
      setHistory(merged);
    });
  }, [dnaRecords]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setFeedback("");
    if (!canWrite) {
      setError("Read-only access: cannot submit manual DNA comparisons.");
      return;
    }
    if (!profileAId || !profileBId || profileAId === profileBId) {
      setError("Select two distinct DNA profile summaries from the same case.");
      return;
    }
    if (!observations.trim()) {
      setError("Examiner observations are required.");
      return;
    }
    setSubmitting(true);
    try {
      const created = await createDnaManualComparison({
        profileAId,
        profileBId,
        comparisonOutcome: outcome,
        observations: observations.trim(),
        reviewStatus,
      });
      setHistory((prev) => [created, ...prev]);
      setObservations("");
      setFeedback("Append-only manual DNA profile comparison recorded.");
    } catch (err) {
      setError(err?.message || "Failed to record manual DNA comparison.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-5">
      <Link
        to="/dna-records"
        className="inline-flex items-center gap-1.5 text-xs text-[#00C8E8] hover:underline"
      >
        <ArrowLeft className="h-3.5 w-3.5" />
        <span>Back to DNA Records</span>
      </Link>

      <div className="rounded-xl border border-[rgba(0,200,232,0.3)] bg-[#0B1018] px-4 py-3 flex items-start gap-2.5 text-xs text-[#D8E2EA]">
        <ShieldAlert className="h-4 w-4 text-[#00C8E8] shrink-0 mt-0.5" />
        <p>
          <strong>Manual Profile Comparison Only:</strong> Outcomes reflect
          qualified human review of laboratory profile summaries and never
          automated STR/CODIS matching.
        </p>
      </div>

      <form
        onSubmit={handleSubmit}
        className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-5 space-y-4"
      >
        <div className="flex items-center gap-2 border-b border-[rgba(110,150,180,0.14)] pb-3">
          <SplitSquareHorizontal className="h-5 w-5 text-[#00C8E8]" />
          <h1 className="text-base font-semibold text-[#D8E2EA]">
            Manual DNA Profile Comparison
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
                setProfileAId("");
                setProfileBId("");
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
              Profile A *
            </label>
            <select
              value={profileAId}
              onChange={(e) => setProfileAId(e.target.value)}
              className="te-input w-full px-3 py-2 text-xs"
            >
              <option value="" className="bg-[#0B1018]">
                Select Profile A...
              </option>
              {profiles.map((p) => (
                <option key={p.id} value={p.id} className="bg-[#0B1018]">
                  {p.dnaCode} — {p.profileLabel} ({p.profileType})
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-1">
            <label className="block text-xs font-medium text-[#D8E2EA]">
              Profile B *
            </label>
            <select
              value={profileBId}
              onChange={(e) => setProfileBId(e.target.value)}
              className="te-input w-full px-3 py-2 text-xs"
            >
              <option value="" className="bg-[#0B1018]">
                Select Profile B...
              </option>
              {profiles.map((p) => (
                <option key={p.id} value={p.id} className="bg-[#0B1018]">
                  {p.dnaCode} — {p.profileLabel} ({p.profileType})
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
              {DNA_COMPARISON_OUTCOMES.map((o) => (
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
            placeholder="Document manual comparison observations and lab confirmation requirements..."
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
                    className={`rounded border px-1.5 py-0.5 text-[10px] ${getDnaStatusBadgeClass(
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
