import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Dna,
  Eye,
  Plus,
  Search,
  ShieldAlert,
  SplitSquareHorizontal,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { canPerformWriteAction } from "../utils/permissions";
import {
  DNA_REPORT_STATUSES,
  DNA_SAMPLE_TYPES,
  listDnaRecords,
} from "../services/dnaService";
import {
  getDnaSampleBadgeClass,
  getDnaStatusBadgeClass,
} from "../components/dna/dnaBadges";
import { formatDateTime } from "../components/cases/caseBadges";

export default function DnaRecordsPage() {
  const { user, hasPermission } = useAuth();
  const canWriteDna = canPerformWriteAction(user, hasPermission, "biometrics:dna");

  const [records, setRecords] = useState([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [search, setSearch] = useState("");
  const [sampleTypeFilter, setSampleTypeFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadRecords = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await listDnaRecords({
        page,
        pageSize: 20,
        sampleType: sampleTypeFilter,
        reportStatus: statusFilter,
        search,
      });
      setRecords(res.items || []);
      setTotal(res.total || 0);
      setTotalPages(res.totalPages || 1);
    } catch (err) {
      setError(err?.message || "Failed to load DNA records.");
      setRecords([]);
    } finally {
      setLoading(false);
    }
  }, [page, sampleTypeFilter, statusFilter, search]);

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
              Laboratory Summary &amp; Manual Review Only:
            </span>{" "}
            ThirdEye stores biological sample metadata, laboratory PDF reports,
            and structured profile summaries without raw STR allele vectors or
            automated CODIS/external database matching.
          </p>
        </div>
        <span className="font-mono-tech rounded border border-[rgba(0,200,232,0.35)] bg-[#101D2B] px-2 py-0.5 text-[10px] uppercase tracking-wider text-[#00C8E8]">
          {total} RECORDS
        </span>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          to="/dna-records/compare"
          className="inline-flex items-center gap-1.5 rounded-lg border border-[rgba(0,200,232,0.4)] bg-[#101D2B] px-3.5 py-2 text-xs font-medium text-[#00C8E8] hover:border-[#00C8E8]"
        >
          <SplitSquareHorizontal className="h-4 w-4" />
          <span>Manual Profile Comparison</span>
        </Link>
        {canWriteDna && (
          <Link
            to="/dna-records/register"
            className="te-btn-primary inline-flex items-center gap-2 px-4 py-2 text-xs font-semibold"
          >
            <Plus className="h-4 w-4" />
            <span>Register DNA Sample</span>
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
            placeholder="Search TE-DNA code, laboratory, location..."
            className="te-input w-full pl-9 pr-3 py-2 text-xs"
          />
        </div>
        <select
          value={sampleTypeFilter}
          onChange={(e) => {
            setPage(1);
            setSampleTypeFilter(e.target.value);
          }}
          className="te-input px-3 py-2 text-xs cursor-pointer"
        >
          <option value="" className="bg-[#0B1018]">
            All Sample Types
          </option>
          {DNA_SAMPLE_TYPES.map((st) => (
            <option key={st} value={st} className="bg-[#0B1018]">
              {st}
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
            All Report Statuses
          </option>
          {DNA_REPORT_STATUSES.map((s) => (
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

      <div className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] overflow-x-auto">
        {loading ? (
          <div className="p-8 text-center text-xs text-[#8293A5]">
            Loading DNA records...
          </div>
        ) : records.length === 0 ? (
          <div className="p-8 text-center space-y-2">
            <Dna className="h-7 w-7 text-[#00C8E8] mx-auto" />
            <p className="text-sm font-medium text-[#D8E2EA]">
              No DNA Records Found
            </p>
            <p className="text-xs text-[#8293A5]">
              Register a biological sample record or adjust search filters.
            </p>
          </div>
        ) : (
          <table className="w-full text-left text-xs">
            <thead className="border-b border-[rgba(110,150,180,0.16)] bg-[#0B1018] text-[10px] uppercase tracking-wider text-[#8293A5]">
              <tr>
                <th className="px-4 py-3">DNA Code</th>
                <th className="px-4 py-3">Sample Type</th>
                <th className="px-4 py-3">Laboratory</th>
                <th className="px-4 py-3">Location</th>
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
                      className={`rounded border px-2 py-0.5 text-[10px] ${getDnaSampleBadgeClass(
                        rec.sampleType
                      )}`}
                    >
                      {rec.sampleType}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-[#D8E2EA]">
                    {rec.laboratoryName}
                  </td>
                  <td className="px-4 py-3 text-[#8293A5]">
                    {rec.collectionLocation}
                  </td>
                  <td className="px-4 py-3">
                    <span
                      className={`rounded border px-2 py-0.5 text-[10px] ${getDnaStatusBadgeClass(
                        rec.reportStatus
                      )}`}
                    >
                      {rec.reportStatus}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-[#8293A5]">
                    {formatDateTime(rec.createdAt)}
                  </td>
                  <td className="px-4 py-3 text-right">
                    <Link
                      to={`/dna-records/${rec.id}`}
                      className="inline-flex items-center gap-1 rounded border border-[rgba(0,200,232,0.35)] bg-[#0B1018] px-2.5 py-1 text-[11px] text-[#00C8E8] hover:border-[#00C8E8]"
                    >
                      <Eye className="h-3.5 w-3.5" />
                      <span>Open</span>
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
