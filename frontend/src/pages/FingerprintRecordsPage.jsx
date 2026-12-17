import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Eye,
  Fingerprint,
  Plus,
  Search,
  ShieldAlert,
  SplitSquareHorizontal,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { canPerformWriteAction } from "../utils/permissions";
import {
  FINGERPRINT_CATEGORIES,
  FINGERPRINT_STATUSES,
  listFingerprints,
} from "../services/fingerprintService";
import {
  getFingerprintCategoryBadgeClass,
  getFingerprintStatusBadgeClass,
} from "../components/fingerprint/fingerprintBadges";
import { formatDateTime } from "../components/cases/caseBadges";

export default function FingerprintRecordsPage() {
  const { user, hasPermission } = useAuth();
  const canWriteFingerprint = canPerformWriteAction(
    user,
    hasPermission,
    "biometrics:fingerprint"
  );

  const [records, setRecords] = useState([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [search, setSearch] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadRecords = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await listFingerprints({
        page,
        pageSize: 20,
        category: categoryFilter,
        status: statusFilter,
        search,
      });
      setRecords(res.items || []);
      setTotal(res.total || 0);
      setTotalPages(res.totalPages || 1);
    } catch (err) {
      setError(err?.message || "Failed to load fingerprint records.");
      setRecords([]);
    } finally {
      setLoading(false);
    }
  }, [page, categoryFilter, statusFilter, search]);

  useEffect(() => {
    Promise.resolve().then(() => loadRecords());
  }, [loadRecords]);

  return (
    <div className="space-y-5">
      <div className="rounded-xl border border-[rgba(0,200,232,0.3)] bg-[#0B1018] px-4 py-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-start gap-2.5 text-xs text-[#D8E2EA]">
          <ShieldAlert className="h-4 w-4 text-[#00C8E8] shrink-0 mt-0.5" />
          <p className="leading-relaxed">
            <span className="font-semibold text-[#00C8E8]">
              Manual Forensic Examination Only:
            </span>{" "}
            ThirdEye stores case-scoped fingerprint records and{" "}
            <strong>manual side-by-side comparisons</strong>. Automated
            AFIS/NAFIS matching is not performed.
          </p>
        </div>
        <span className="font-mono-tech rounded border border-[rgba(0,200,232,0.35)] bg-[#101D2B] px-2 py-0.5 text-[10px] uppercase tracking-wider text-[#00C8E8]">
          {total} RECORDS
        </span>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <Link
            to="/fingerprints/compare"
            className="inline-flex items-center gap-1.5 rounded-lg border border-[rgba(0,200,232,0.4)] bg-[#101D2B] px-3.5 py-2 text-xs font-medium text-[#00C8E8] hover:border-[#00C8E8]"
          >
            <SplitSquareHorizontal className="h-4 w-4" />
            <span>Manual Comparison</span>
          </Link>
        </div>
        {canWriteFingerprint && (
          <Link
            to="/fingerprints/register"
            className="te-btn-primary inline-flex items-center gap-2 px-4 py-2 text-xs font-semibold"
          >
            <Plus className="h-4 w-4" />
            <span>Register Fingerprint Record</span>
          </Link>
        )}
      </div>

      {/* Filters */}
      <div className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#8293A5]" />
          <input
            type="text"
            value={search}
            onChange={(e) => {
              setPage(1);
              setSearch(e.target.value);
            }}
            placeholder="Search TE-FP code, location, collector..."
            className="te-input w-full pl-9 pr-3 py-2 text-xs"
          />
        </div>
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
          {FINGERPRINT_CATEGORIES.map((c) => (
            <option key={c} value={c} className="bg-[#0B1018]">
              {c}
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
          {FINGERPRINT_STATUSES.map((s) => (
            <option key={s} value={s} className="bg-[#0B1018]">
              {s}
            </option>
          ))}
        </select>
      </div>

      {error && (
        <p role="alert" className="text-xs text-red-400">
          {error}
        </p>
      )}

      {/* Registry Table */}
      <div className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] overflow-x-auto">
        {loading ? (
          <div className="p-8 text-center text-xs text-[#8293A5]">
            Loading fingerprint records...
          </div>
        ) : records.length === 0 ? (
          <div className="p-8 text-center space-y-2">
            <Fingerprint className="h-7 w-7 text-[#00C8E8] mx-auto" />
            <p className="text-sm font-medium text-[#D8E2EA]">
              No Fingerprint Records Found
            </p>
            <p className="text-xs text-[#8293A5]">
              Register a fingerprint examination record or adjust filters.
            </p>
          </div>
        ) : (
          <table className="w-full text-left text-xs">
            <thead className="border-b border-[rgba(110,150,180,0.16)] bg-[#0B1018] text-[10px] uppercase tracking-wider text-[#8293A5]">
              <tr>
                <th className="px-4 py-3">Record Code</th>
                <th className="px-4 py-3">Category</th>
                <th className="px-4 py-3">Location</th>
                <th className="px-4 py-3">Collected By</th>
                <th className="px-4 py-3">Assets</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Created</th>
                <th className="px-4 py-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[rgba(110,150,180,0.12)]">
              {records.map((rec) => (
                <tr key={rec.id} className="hover:bg-[#101D2B]/60">
                  <td className="px-4 py-3 font-mono-tech font-semibold text-[#00C8E8]">
                    {rec.recordCode}
                  </td>
                  <td className="px-4 py-3">
                    <span
                      className={`rounded border px-2 py-0.5 text-[10px] ${getFingerprintCategoryBadgeClass(
                        rec.category
                      )}`}
                    >
                      {rec.category}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-[#D8E2EA]">
                    {rec.collectionLocation}
                  </td>
                  <td className="px-4 py-3 text-[#8293A5]">
                    {rec.collectedBy}
                  </td>
                  <td className="px-4 py-3 font-mono-tech text-[10px] text-[#8293A5]">
                    {rec.hasImage ? "IMG " : ""}
                    {rec.hasSupportingDoc ? "DOC" : ""}
                    {!rec.hasImage && !rec.hasSupportingDoc ? "Metadata Only" : ""}
                  </td>
                  <td className="px-4 py-3">
                    <span
                      className={`rounded border px-2 py-0.5 text-[10px] ${getFingerprintStatusBadgeClass(
                        rec.status
                      )}`}
                    >
                      {rec.status}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-[#8293A5]">
                    {formatDateTime(rec.createdAt)}
                  </td>
                  <td className="px-4 py-3 text-right">
                    <Link
                      to={`/fingerprints/${rec.id}`}
                      className="inline-flex items-center gap-1 rounded border border-[rgba(0,200,232,0.35)] bg-[#0B1018] px-2.5 py-1 text-[11px] text-[#00C8E8] hover:border-[#00C8E8]"
                    >
                      <Eye className="h-3.5 w-3.5" />
                      <span>Examine</span>
                    </Link>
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
              Previous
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
