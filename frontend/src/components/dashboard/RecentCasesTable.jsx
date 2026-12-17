import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Filter, FolderPlus, RotateCcw, Search } from "lucide-react";
import { ALL_CASE_STATUSES, listCases } from "../../services/caseService";
import {
  formatShortDate,
  getPriorityBadgeClass,
  getStatusBadgeClass,
} from "../cases/caseBadges";

const RECENT_CASES_LIMIT = 6;

/**
 * Filterable Recent Cases table backed by GET /api/v1/cases
 * (ordered by created_at descending).
 */
export default function RecentCasesTable({
  globalSearch = "",
  onResetGlobalSearch,
}) {
  const [localSearch, setLocalSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("All");
  const [recentCases, setRecentCases] = useState([]);
  const [totalCases, setTotalCases] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const requestSeqRef = useRef(0);
  const effectiveQuery = (localSearch || globalSearch).trim();

  const fetchRecentCases = useCallback(async () => {
    const requestId = ++requestSeqRef.current;

    try {
      const result = await listCases({
        page: 1,
        pageSize: RECENT_CASES_LIMIT,
        search: effectiveQuery || undefined,
        status: statusFilter,
        sortBy: "created_at",
        sortOrder: "desc",
      });

      if (requestId !== requestSeqRef.current) return;
      setRecentCases(result.items);
      setTotalCases(result.total);
      setError("");
    } catch (err) {
      if (requestId !== requestSeqRef.current) return;
      setError(err?.message || "Unable to load recent cases.");
      setRecentCases([]);
      setTotalCases(0);
    } finally {
      if (requestId === requestSeqRef.current) {
        setLoading(false);
      }
    }
  }, [effectiveQuery, statusFilter]);

  useEffect(() => {
    Promise.resolve().then(() => {
      setLoading(true);
      fetchRecentCases();
    });
  }, [fetchRecentCases]);

  const handleReset = () => {
    setLocalSearch("");
    setStatusFilter("All");
    if (onResetGlobalSearch) {
      onResetGlobalSearch();
    }
  };

  const hasFilters = Boolean(effectiveQuery) || statusFilter !== "All";

  return (
    <section
      aria-label="Recent Investigation Cases"
      className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E]"
    >
      {/* Table Header & Controls */}
      <div className="flex flex-col gap-3 border-b border-[rgba(110,150,180,0.14)] p-4 sm:p-5 lg:flex-row lg:items-center lg:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-base font-semibold text-[#D8E2EA]">
              Recent Cases
            </h2>
            <span className="font-mono-tech rounded border border-[rgba(0,200,232,0.35)] bg-[#101D2B] px-2 py-0.5 text-[10px] uppercase tracking-wider text-[#00C8E8]">
              LIVE POSTGRESQL · {totalCases}
            </span>
          </div>
          <p className="mt-1 text-xs text-[#8293A5]">
            Most recently registered cases from the ThirdEye backend registry.
          </p>
        </div>

        {/* Search & Status Filter */}
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
          <div className="relative w-full sm:w-56">
            <Search
              aria-hidden="true"
              className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#8293A5]"
            />
            <input
              type="search"
              value={localSearch}
              onChange={(e) => setLocalSearch(e.target.value)}
              placeholder="Filter cases..."
              aria-label="Filter recent cases"
              className="te-input w-full py-1.5 pl-8 pr-3 text-xs"
            />
          </div>

          <div className="relative flex shrink-0 items-center">
            <Filter
              aria-hidden="true"
              className="pointer-events-none absolute left-2.5 h-3.5 w-3.5 text-[#8293A5]"
            />
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              aria-label="Filter cases by status"
              className="te-input w-full sm:min-w-[168px] py-1.5 pl-8 pr-6 text-xs whitespace-nowrap cursor-pointer"
            >
              <option value="All" className="bg-[#0B1018]">
                All Statuses
              </option>
              {ALL_CASE_STATUSES.map((status) => (
                <option key={status} value={status} className="bg-[#0B1018]">
                  {status}
                </option>
              ))}
            </select>
          </div>
        </div>
      </div>

      {/* Responsive Table */}
      <div className="overflow-x-auto">
        <table className="w-full min-w-[680px] text-left border-collapse">
          <thead>
            <tr className="border-b border-[rgba(110,150,180,0.14)] bg-[#0B1018]/70 text-[11px] font-medium uppercase tracking-wider text-[#8293A5]">
              <th scope="col" className="px-3.5 py-3 sm:px-4">
                Case ID
              </th>
              <th scope="col" className="px-3.5 py-3">
                Case Title
              </th>
              <th scope="col" className="px-3.5 py-3">
                Investigation Category
              </th>
              <th scope="col" className="px-3.5 py-3">
                Assigned Investigator
              </th>
              <th scope="col" className="px-3.5 py-3">
                Priority
              </th>
              <th scope="col" className="px-3.5 py-3">
                Current Status
              </th>
              <th scope="col" className="px-3.5 py-3 sm:px-4 text-right">
                Registered
              </th>
            </tr>
          </thead>

          <tbody className="divide-y divide-[rgba(110,150,180,0.1)] text-xs">
            {loading ? (
              <tr>
                <td
                  colSpan={7}
                  className="px-5 py-10 text-center font-mono-tech text-xs uppercase tracking-wider text-[#00C8E8]"
                >
                  Loading Recent Cases...
                </td>
              </tr>
            ) : error ? (
              <tr>
                <td colSpan={7} className="px-5 py-10 text-center text-xs text-red-300">
                  {error}
                </td>
              </tr>
            ) : recentCases.length > 0 ? (
              recentCases.map((row) => (
                <tr
                  key={row.id}
                  className="transition-colors hover:bg-[#101D2B]/70"
                >
                  <td className="px-3.5 py-3 sm:px-4 font-mono-tech font-medium text-[#00C8E8] whitespace-nowrap">
                    <Link to={`/cases/${row.id}`} className="hover:underline">
                      {row.caseCode || row.id}
                    </Link>
                  </td>
                  <td className="px-3.5 py-3 font-medium text-[#D8E2EA] max-w-[230px]">
                    <Link
                      to={`/cases/${row.id}`}
                      className="line-clamp-1 hover:text-[#00C8E8] transition-colors"
                      title={row.title}
                    >
                      {row.title}
                    </Link>
                  </td>
                  <td className="px-3.5 py-3 text-[#8293A5] whitespace-nowrap">
                    {row.category}
                  </td>
                  <td className="px-3.5 py-3 text-[#D8E2EA] whitespace-nowrap">
                    {row.investigator}
                  </td>
                  <td className="px-3.5 py-3 whitespace-nowrap">
                    <span
                      className={`inline-flex items-center rounded border px-2 py-0.5 text-[11px] font-medium ${getPriorityBadgeClass(
                        row.priority
                      )}`}
                    >
                      {row.priority}
                    </span>
                  </td>
                  <td className="px-3.5 py-3 whitespace-nowrap">
                    <span
                      className={`inline-flex items-center rounded border px-2 py-0.5 text-[11px] font-medium ${getStatusBadgeClass(
                        row.status
                      )}`}
                    >
                      {row.status}
                    </span>
                  </td>
                  <td className="px-3.5 py-3 sm:px-4 text-right font-mono-tech text-[11px] text-[#8293A5] whitespace-nowrap">
                    {formatShortDate(row.createdAt)}
                  </td>
                </tr>
              ))
            ) : (
              <tr>
                <td colSpan={7} className="px-5 py-10 text-center">
                  <p className="text-sm font-medium text-[#D8E2EA]">
                    {!hasFilters
                      ? "No registered cases yet."
                      : "No cases match your search or filter."}
                  </p>
                  <p className="mt-1 text-xs text-[#8293A5]">
                    {!hasFilters
                      ? "Register a new case to populate the investigation dashboard."
                      : "Adjust your query or reset filters to view registered cases."}
                  </p>
                  <div className="mt-3 flex justify-center gap-2">
                    {hasFilters && (
                      <button
                        type="button"
                        onClick={handleReset}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-[rgba(0,200,232,0.35)] bg-[#101D2B] px-3 py-1.5 text-xs font-medium text-[#00C8E8] hover:border-[#00C8E8]/60 cursor-pointer"
                      >
                        <RotateCcw className="h-3.5 w-3.5" />
                        <span>Reset filters</span>
                      </button>
                    )}
                    <Link
                      to="/cases/new"
                      className="te-btn-primary inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold"
                    >
                      <FolderPlus className="h-3.5 w-3.5" />
                      <span>Register New Case</span>
                    </Link>
                  </div>
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
}
