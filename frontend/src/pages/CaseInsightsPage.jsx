import { useCallback, useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Cpu, Plus, ShieldAlert, Sparkles } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { canPerformWriteAction } from "../utils/permissions";
import { listCases } from "../services/caseService";
import {
  INSIGHT_CATEGORIES,
  INSIGHT_ORIGINS,
  createInvestigatorInsight,
  generateSystemInsight,
  listCaseInsights,
} from "../services/caseInsightsService";
import { formatDateTime } from "../components/cases/caseBadges";

export default function CaseInsightsPage() {
  const { user, hasPermission } = useAuth();
  const canCreateInsight = canPerformWriteAction(
    user,
    hasPermission,
    "insights:create"
  );
  const [searchParams] = useSearchParams();
  const initialCaseId = searchParams.get("caseId") || "";

  const [cases, setCases] = useState([]);
  const [caseId, setCaseId] = useState(initialCaseId);
  const [categoryFilter, setCategoryFilter] = useState("");
  const [originFilter, setOriginFilter] = useState("");
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [total, setTotal] = useState(0);

  const [insights, setInsights] = useState([]);
  const [selectedInsight, setSelectedInsight] = useState(null);
  const [loading, setLoading] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  // Investigator-authored insight form
  const [category, setCategory] = useState("INVESTIGATOR_NOTE");
  const [summaryText, setSummaryText] = useState("");
  const [uncertaintyText, setUncertaintyText] = useState(
    "Preliminary investigator observation subject to corroboration and forensic review."
  );

  useEffect(() => {
    listCases({ page: 1, pageSize: 100 })
      .then((res) => setCases(res?.items || []))
      .catch(() => setCases([]));
  }, []);

  const loadInsights = useCallback(async () => {
    if (!caseId) {
      setInsights([]);
      setTotal(0);
      setTotalPages(1);
      return;
    }
    setLoading(true);
    setError("");
    try {
      const res = await listCaseInsights(caseId, {
        insightCategory: categoryFilter,
        sourceOrigin: originFilter,
        page,
        pageSize: 20,
      });
      setInsights(res.items || []);
      setTotal(res.total || 0);
      setTotalPages(res.totalPages || 1);
    } catch (err) {
      setError(err?.message || "Failed to load case insights.");
      setInsights([]);
    } finally {
      setLoading(false);
    }
  }, [caseId, categoryFilter, originFilter, page]);

  useEffect(() => {
    Promise.resolve().then(() => loadInsights());
  }, [loadInsights]);

  const handleGenerateSystem = async () => {
    if (!canCreateInsight || !caseId || generating) return;
    setGenerating(true);
    setError("");
    setNotice("");
    try {
      const created = await generateSystemInsight(caseId);
      setSelectedInsight(created);
      setNotice("Generated deterministic system completeness insight snapshot.");
      await loadInsights();
    } catch (err) {
      setError(err?.message || "Failed to generate system insight.");
    } finally {
      setGenerating(false);
    }
  };

  const handleCreateInvestigator = async (e) => {
    e.preventDefault();
    if (!canCreateInsight || !caseId) return;
    setError("");
    setNotice("");
    if (summaryText.trim().length < 5) {
      setError("Insight summary must be at least 5 characters.");
      return;
    }
    if (uncertaintyText.trim().length < 10) {
      setError("Uncertainty statement must be at least 10 characters.");
      return;
    }
    setCreating(true);
    try {
      const created = await createInvestigatorInsight(caseId, {
        insightCategory: category,
        insightDataJson: { summary: summaryText.trim() },
        uncertaintyStatement: uncertaintyText.trim(),
        provenanceJson: { authored_in: "CaseInsightsPage" },
      });
      setSummaryText("");
      setSelectedInsight(created);
      setNotice("Investigator-authored insight snapshot saved.");
      await loadInsights();
    } catch (err) {
      setError(err?.message || "Failed to create investigator insight.");
    } finally {
      setCreating(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="rounded-xl border border-[rgba(0,200,232,0.3)] bg-[#0B1018] px-4 py-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-start gap-2.5 text-xs text-[#D8E2EA]">
          <ShieldAlert className="h-4 w-4 text-[#00C8E8] shrink-0 mt-0.5" />
          <p className="leading-relaxed">
            <span className="font-semibold text-[#00C8E8]">
              Deterministic Completeness &amp; Provenance Notice:
            </span>{" "}
            System insights are rule-based completeness checks—never forensic
            conclusions. Investigator-authored notes remain visibly distinct.
          </p>
        </div>
        <span className="font-mono-tech rounded border border-[rgba(0,200,232,0.35)] bg-[#101D2B] px-2 py-0.5 text-[10px] text-[#00C8E8]">
          {total} SNAPSHOTS
        </span>
      </div>

      {/* Filters & Generate */}
      <div className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-4 grid grid-cols-1 gap-3 sm:grid-cols-4 items-center">
        <select
          value={caseId}
          onChange={(e) => {
            setPage(1);
            setCaseId(e.target.value);
            setSelectedInsight(null);
          }}
          className="te-input px-3 py-2 text-xs cursor-pointer"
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

        <select
          value={categoryFilter}
          onChange={(e) => {
            setPage(1);
            setCategoryFilter(e.target.value);
          }}
          className="te-input px-3 py-2 text-xs cursor-pointer"
        >
          <option value="" className="bg-[#0B1018]">
            All Categories
          </option>
          {INSIGHT_CATEGORIES.map((c) => (
            <option key={c} value={c} className="bg-[#0B1018]">
              {c}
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
          {INSIGHT_ORIGINS.map((o) => (
            <option key={o} value={o} className="bg-[#0B1018]">
              {o}
            </option>
          ))}
        </select>

        {canCreateInsight ? (
          <button
            type="button"
            disabled={!caseId || generating}
            onClick={handleGenerateSystem}
            className="te-btn-primary inline-flex items-center justify-center gap-1.5 px-4 py-2 text-xs font-semibold cursor-pointer disabled:opacity-50"
          >
            <Sparkles className="h-3.5 w-3.5" />
            <span>
              {generating ? "Generating..." : "Generate Completeness Snapshot"}
            </span>
          </button>
        ) : (
          <span className="text-xs text-amber-300">
            Read-only (<code>insights:create</code> required)
          </span>
        )}
      </div>

      {error && <p className="text-xs text-red-400">{error}</p>}
      {notice && <p className="text-xs text-[#00C8E8]">{notice}</p>}

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
        <div className="xl:col-span-7 space-y-4">
          <div className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-4 space-y-3">
            <h2 className="flex items-center gap-2 text-sm font-semibold uppercase tracking-wider text-[#D8E2EA]">
              <Cpu className="h-4 w-4 text-[#00C8E8]" />
              <span>Case Insight Snapshots</span>
            </h2>
            {!caseId ? (
              <p className="text-xs text-[#8293A5]">
                Select a case above to view insight snapshots.
              </p>
            ) : loading ? (
              <p className="text-xs text-[#8293A5]">Loading insights...</p>
            ) : insights.length === 0 ? (
              <p className="text-xs text-[#8293A5]">
                No insight snapshots recorded for this case yet.
              </p>
            ) : (
              <div className="space-y-2.5">
                {insights.map((ins) => (
                  <div
                    key={ins.id}
                    onClick={() => setSelectedInsight(ins)}
                    className={`rounded-lg border p-3.5 text-xs space-y-1.5 cursor-pointer ${
                      selectedInsight?.id === ins.id
                        ? "border-[#00C8E8] bg-[#101D2B]"
                        : "border-[rgba(110,150,180,0.16)] bg-[#0B1018] hover:border-[#00C8E8]/50"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-mono-tech text-[11px] font-semibold text-[#00C8E8]">
                        {ins.insightCategory}
                      </span>
                      <span className="rounded border border-[rgba(110,150,180,0.3)] px-1.5 py-0.5 text-[10px] text-[#D8E2EA]">
                        {ins.sourceOrigin}
                      </span>
                    </div>
                    <p className="text-[#D8E2EA]">
                      {ins.insightDataJson?.summary ||
                        JSON.stringify(ins.insightDataJson)}
                    </p>
                    <p className="text-[11px] text-amber-300/90">
                      Uncertainty: {ins.uncertaintyStatement}
                    </p>
                    <p className="font-mono-tech text-[10px] text-[#5B6D80]">
                      {formatDateTime(ins.createdAt)}
                    </p>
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

          {selectedInsight && (
            <div className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-4 space-y-2 text-xs">
              <h3 className="font-semibold text-[#00C8E8]">
                Selected Snapshot Details ({selectedInsight.sourceOrigin})
              </h3>
              <pre className="rounded bg-[#050608] p-3 text-[11px] text-[#D8E2EA] overflow-x-auto">
                {JSON.stringify(selectedInsight.insightDataJson, null, 2)}
              </pre>
              <p className="text-[11px] text-[#8293A5]">
                Provenance: {JSON.stringify(selectedInsight.provenanceJson)}
              </p>
            </div>
          )}
        </div>

        {/* Investigator-Authored Insight Form */}
        <div className="xl:col-span-5">
          <form
            onSubmit={handleCreateInvestigator}
            className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-5 space-y-3.5"
          >
            <div className="flex items-center gap-2 border-b border-[rgba(110,150,180,0.14)] pb-3">
              <Plus className="h-4 w-4 text-[#00C8E8]" />
              <h2 className="text-sm font-semibold uppercase tracking-wider text-[#D8E2EA]">
                Add Investigator Insight
              </h2>
            </div>

            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="te-input w-full px-3 py-2 text-xs"
            >
              {INSIGHT_CATEGORIES.map((c) => (
                <option key={c} value={c} className="bg-[#0B1018]">
                  {c}
                </option>
              ))}
            </select>

            <textarea
              rows={3}
              value={summaryText}
              onChange={(e) => setSummaryText(e.target.value)}
              placeholder="Investigator observation or gap note (never assert guilt) *"
              className="te-input w-full px-3 py-2 text-xs"
            />

            <textarea
              rows={2}
              value={uncertaintyText}
              onChange={(e) => setUncertaintyText(e.target.value)}
              placeholder="Uncertainty & human-review statement *"
              className="te-input w-full px-3 py-2 text-xs"
            />

            {canCreateInsight ? (
              <button
                type="submit"
                disabled={creating || !caseId}
                className="te-btn-primary w-full py-2 text-xs font-semibold cursor-pointer disabled:opacity-50"
              >
                {creating ? "Saving..." : "Save Investigator Insight"}
              </button>
            ) : (
              <p className="text-xs text-amber-300">
                Read-only access: Restricted Reviewer cannot create insights.
              </p>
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
