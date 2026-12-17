import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Eye, FileText, Plus, ShieldAlert, Trash2 } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { canPerformWriteAction } from "../utils/permissions";
import { listCases } from "../services/caseService";
import {
  REPORT_STATUSES,
  deleteReport,
  listReports,
} from "../services/reportService";
import { getReportStatusBadgeClass } from "../components/reports/reportBadges";
import { formatDateTime } from "../components/cases/caseBadges";

export default function InvestigationReportsPage() {
  const { user, hasPermission } = useAuth();
  const canGenerate = canPerformWriteAction(
    user,
    hasPermission,
    "reports:generate"
  );

  const [cases, setCases] = useState([]);
  const [caseId, setCaseId] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [total, setTotal] = useState(0);
  const [reports, setReports] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    listCases({ page: 1, pageSize: 100 })
      .then((res) => setCases(res?.items || []))
      .catch(() => setCases([]));
  }, []);

  const loadReports = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await listReports({
        caseId,
        status: statusFilter,
        page,
        pageSize: 20,
      });
      setReports(res.items || []);
      setTotal(res.total || 0);
      setTotalPages(res.totalPages || 1);
    } catch (err) {
      setError(err?.message || "Failed to load investigation reports.");
      setReports([]);
    } finally {
      setLoading(false);
    }
  }, [caseId, statusFilter, page]);

  useEffect(() => {
    Promise.resolve().then(() => loadReports());
  }, [loadReports]);

  const handleDeleteDraft = async (reportId) => {
    if (!canGenerate) return;
    setError("");
    try {
      await deleteReport(reportId);
      await loadReports();
    } catch (err) {
      setError(err?.message || "Failed to delete draft report.");
    }
  };

  return (
    <div className="space-y-5">
      <div className="rounded-xl border border-[rgba(0,200,232,0.3)] bg-[#0B1018] px-4 py-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-start gap-2.5 text-xs text-[#D8E2EA]">
          <ShieldAlert className="h-4 w-4 text-[#00C8E8] shrink-0 mt-0.5" />
          <p>
            Immutable versioned forensic reports with 7 specialized templates,
            biometric-aware server sanitization, and SHA-256 verified PDF
            export.
          </p>
        </div>
        <span className="font-mono-tech rounded border border-[rgba(0,200,232,0.35)] bg-[#101D2B] px-2 py-0.5 text-[10px] text-[#00C8E8]">
          {total} REPORTS
        </span>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-3">
          <select
            value={caseId}
            onChange={(e) => {
              setPage(1);
              setCaseId(e.target.value);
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
            value={statusFilter}
            onChange={(e) => {
              setPage(1);
              setStatusFilter(e.target.value);
            }}
            className="te-input px-3 py-2 text-xs cursor-pointer"
          >
            <option value="" className="bg-[#0B1018]">
              All Statuses
            </option>
            {REPORT_STATUSES.map((s) => (
              <option key={s} value={s} className="bg-[#0B1018]">
                {s}
              </option>
            ))}
          </select>
        </div>

        {canGenerate && (
          <Link
            to="/reports/new"
            className="te-btn-primary inline-flex items-center gap-2 px-4 py-2 text-xs font-semibold"
          >
            <Plus className="h-4 w-4" />
            <span>Create Forensic Report</span>
          </Link>
        )}
      </div>

      {error && <p className="text-xs text-red-400">{error}</p>}

      <div className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] overflow-x-auto">
        {loading ? (
          <div className="p-8 text-center text-xs text-[#8293A5]">
            Loading investigation reports...
          </div>
        ) : reports.length === 0 ? (
          <div className="p-8 text-center space-y-2">
            <FileText className="h-7 w-7 text-[#00C8E8] mx-auto" />
            <p className="text-sm font-medium text-[#D8E2EA]">
              No Investigation Reports Found
            </p>
            <p className="text-xs text-[#8293A5]">
              Create a new forensic report or adjust your filters.
            </p>
          </div>
        ) : (
          <table className="w-full text-left text-xs">
            <thead className="border-b border-[rgba(110,150,180,0.16)] bg-[#0B1018] text-[10px] uppercase tracking-wider text-[#8293A5]">
              <tr>
                <th className="px-4 py-3">Report Code</th>
                <th className="px-4 py-3">Title</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Latest Version</th>
                <th className="px-4 py-3">Updated</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[rgba(110,150,180,0.12)]">
              {reports.map((r) => (
                <tr key={r.id} className="hover:bg-[#101D2B]/60">
                  <td className="px-4 py-3 font-mono-tech font-semibold text-[#00C8E8]">
                    {r.reportCode}
                  </td>
                  <td className="px-4 py-3 text-[#D8E2EA]">{r.title}</td>
                  <td className="px-4 py-3">
                    <span
                      className={`rounded border px-2 py-0.5 text-[10px] ${getReportStatusBadgeClass(
                        r.status
                      )}`}
                    >
                      {r.status}
                    </span>
                  </td>
                  <td className="px-4 py-3 font-mono-tech text-[#8293A5]">
                    v{r.latestVersionNumber}
                  </td>
                  <td className="px-4 py-3 text-[#8293A5]">
                    {formatDateTime(r.updatedAt)}
                  </td>
                  <td className="px-4 py-3 text-right space-x-2">
                    <Link
                      to={`/reports/${r.id}`}
                      className="inline-flex items-center gap-1 rounded border border-[rgba(0,200,232,0.35)] bg-[#0B1018] px-2.5 py-1 text-[11px] text-[#00C8E8]"
                    >
                      <Eye className="h-3.5 w-3.5" />
                      <span>Open</span>
                    </Link>
                    {canGenerate && r.status === "DRAFT" && (
                      <button
                        type="button"
                        onClick={() => handleDeleteDraft(r.id)}
                        className="inline-flex items-center gap-1 rounded border border-red-500/40 bg-red-950/30 px-2.5 py-1 text-[11px] text-red-300 cursor-pointer"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                        <span>Delete</span>
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {totalPages > 1 && (
        <div className="flex items-center justify-between text-xs text-[#8293A5]">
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
  );
}
