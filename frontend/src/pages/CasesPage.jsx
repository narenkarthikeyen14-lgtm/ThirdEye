import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useOutletContext, useSearchParams } from "react-router-dom";
import {
  AlertCircle,
  ArrowUpDown,
  ChevronLeft,
  ChevronRight,
  Eye,
  FolderPlus,
  Pencil,
  RotateCcw,
  Search,
  ShieldCheck,
  Trash2,
} from "lucide-react";
import {
  ALL_CASE_STATUSES,
  CASE_CATEGORIES,
  CASE_PRIORITIES,
  deleteCase,
  getEligibleInvestigators,
  listCases,
} from "../services/caseService";
import {
  formatShortDate,
  getPriorityBadgeClass,
  getStatusBadgeClass,
} from "../components/cases/caseBadges";
import DeleteCaseModal from "../components/cases/DeleteCaseModal";
import { useAuth } from "../context/AuthContext";
import { canPerformWriteAction } from "../utils/permissions";

const PAGE_SIZE = 20;

/**
 * All Cases Management page backed by FastAPI paginated search,
 * multi-facet filtering, sorting, and audited soft-deletion.
 */
export default function CasesPage() {
  const navigate = useNavigate();
  const { user, hasPermission } = useAuth();
  const canCreateCase = canPerformWriteAction(user, hasPermission, "cases:create");
  const canUpdateCase = canPerformWriteAction(user, hasPermission, "cases:update");
  const [searchParams] = useSearchParams();
  const outletContext = useOutletContext() || {};
  const { globalSearch = "", setGlobalSearch } = outletContext;

  const [cases, setCases] = useState([]);
  const [total, setTotal] = useState(0);
  const [totalPages, setTotalPages] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [searchTerm, setSearchTerm] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("All");
  const [priorityFilter, setPriorityFilter] = useState("All");
  const [statusFilter, setStatusFilter] = useState("All");
  const [investigatorFilter, setInvestigatorFilter] = useState("");
  const [investigators, setInvestigators] = useState([]);
  const [sortOption, setSortOption] = useState("created_at:desc");

  const [pendingDelete, setPendingDelete] = useState(null);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState("");

  const requestSeqRef = useRef(0);

  useEffect(() => {
    if (searchParams.get("action") === "register") {
      navigate("/cases/new", { replace: true });
    }
  }, [navigate, searchParams]);

  useEffect(() => {
    let active = true;
    getEligibleInvestigators({ eligibleForLead: true })
      .then((list) => {
        if (active) setInvestigators(list);
      })
      .catch(() => {
        // Optional filter; users without users:view/cases:create still use page cleanly
      });
    return () => {
      active = false;
    };
  }, []);

  const effectiveQuery = (searchTerm || globalSearch).trim();
  const [sortBy, sortOrder] = sortOption.split(":");

  const fetchCases = useCallback(async () => {
    const requestId = ++requestSeqRef.current;
    setLoading(true);
    setError("");

    try {
      const result = await listCases({
        page,
        pageSize: PAGE_SIZE,
        search: effectiveQuery || undefined,
        category: categoryFilter,
        priority: priorityFilter,
        status: statusFilter,
        leadInvestigatorId: investigatorFilter || undefined,
        sortBy,
        sortOrder,
      });

      if (requestId !== requestSeqRef.current) return;
      setCases(result.items);
      setTotal(result.total);
      setTotalPages(result.totalPages);
    } catch (err) {
      if (requestId !== requestSeqRef.current) return;
      setError(err?.message || "Failed to load investigation cases.");
      setCases([]);
      setTotal(0);
      setTotalPages(0);
    } finally {
      if (requestId === requestSeqRef.current) {
        setLoading(false);
      }
    }
  }, [
    categoryFilter,
    effectiveQuery,
    investigatorFilter,
    page,
    priorityFilter,
    sortBy,
    sortOrder,
    statusFilter,
  ]);

  useEffect(() => {
    Promise.resolve().then(() => {
      fetchCases();
    });
  }, [fetchCases]);

  const handleResetFilters = () => {
    setSearchTerm("");
    setCategoryFilter("All");
    setPriorityFilter("All");
    setStatusFilter("All");
    setInvestigatorFilter("");
    setSortOption("created_at:desc");
    setPage(1);
    if (setGlobalSearch) {
      setGlobalSearch("");
    }
  };

  const handleConfirmDelete = async () => {
    if (!pendingDelete || deleting) return;
    setDeleting(true);
    setDeleteError("");

    try {
      await deleteCase(pendingDelete.id);
      setPendingDelete(null);
      if (cases.length === 1 && page > 1) {
        setPage((prev) => prev - 1);
      } else {
        await fetchCases();
      }
    } catch (err) {
      setDeleteError(err?.message || "Unable to delete case.");
    } finally {
      setDeleting(false);
    }
  };

  const hasActiveFilters =
    Boolean(effectiveQuery) ||
    categoryFilter !== "All" ||
    priorityFilter !== "All" ||
    statusFilter !== "All" ||
    Boolean(investigatorFilter);

  return (
    <div className="space-y-5">
      {/* Header & Primary Action */}
      <div className="flex flex-col gap-3 rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-4 sm:p-5 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-lg font-semibold text-[#D8E2EA]">
              Case Registry
            </h2>
            <span className="font-mono-tech rounded border border-[rgba(0,200,232,0.35)] bg-[#101D2B] px-2 py-0.5 text-[10px] uppercase tracking-wider text-[#00C8E8]">
              {total} {total === 1 ? "CASE" : "CASES"}
            </span>
          </div>
          <p className="mt-1 flex items-center gap-1.5 text-xs text-[#8293A5]">
            <ShieldCheck className="h-3.5 w-3.5 shrink-0 text-[#00C8E8]" />
            <span>
              Live PostgreSQL case registry — RBAC scoped and audit-logged.
            </span>
          </p>
        </div>

        {canCreateCase && (
          <Link
            to="/cases/new"
            className="te-btn-primary inline-flex items-center justify-center gap-2 px-4 py-2.5 text-xs sm:text-sm font-semibold shrink-0"
          >
            <FolderPlus className="h-4 w-4" />
            <span>Register New Case</span>
          </Link>
        )}
      </div>

      {/* Search, Filters & Sort Controls */}
      <div className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-4">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-12">
          {/* Search by Case Code, Title, Location, or District */}
          <div className="relative lg:col-span-4">
            <Search
              aria-hidden="true"
              className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#8293A5]"
            />
            <input
              type="search"
              value={searchTerm}
              onChange={(e) => {
                setSearchTerm(e.target.value);
                setPage(1);
              }}
              placeholder="Search by Case ID, title, location..."
              aria-label="Search by Case ID, title, or location"
              className="te-input w-full py-2 pl-9 pr-3 text-xs"
            />
          </div>

          {/* Category Filter */}
          <div className="lg:col-span-2">
            <select
              value={categoryFilter}
              onChange={(e) => {
                setCategoryFilter(e.target.value);
                setPage(1);
              }}
              aria-label="Filter by category"
              className="te-input w-full px-3 py-2 text-xs cursor-pointer"
            >
              <option value="All" className="bg-[#0B1018]">
                All Categories
              </option>
              {CASE_CATEGORIES.map((category) => (
                <option key={category} value={category} className="bg-[#0B1018]">
                  {category}
                </option>
              ))}
            </select>
          </div>

          {/* Priority Filter */}
          <div className="lg:col-span-2">
            <select
              value={priorityFilter}
              onChange={(e) => {
                setPriorityFilter(e.target.value);
                setPage(1);
              }}
              aria-label="Filter by priority"
              className="te-input w-full px-3 py-2 text-xs cursor-pointer"
            >
              <option value="All" className="bg-[#0B1018]">
                All Priorities
              </option>
              {CASE_PRIORITIES.map((priority) => (
                <option key={priority} value={priority} className="bg-[#0B1018]">
                  {priority}
                </option>
              ))}
            </select>
          </div>

          {/* Status Filter */}
          <div className="lg:col-span-2">
            <select
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setPage(1);
              }}
              aria-label="Filter by status"
              className="te-input w-full px-3 py-2 text-xs cursor-pointer"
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

          {/* Sort */}
          <div className="relative lg:col-span-2">
            <ArrowUpDown
              aria-hidden="true"
              className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#8293A5]"
            />
            <select
              value={sortOption}
              onChange={(e) => {
                setSortOption(e.target.value);
                setPage(1);
              }}
              aria-label="Sort cases"
              className="te-input w-full py-2 pl-8 pr-3 text-xs cursor-pointer"
            >
              <option value="created_at:desc" className="bg-[#0B1018]">
                Newest Registered
              </option>
              <option value="created_at:asc" className="bg-[#0B1018]">
                Oldest Registered
              </option>
              <option value="updated_at:desc" className="bg-[#0B1018]">
                Recently Updated
              </option>
              <option value="incident_date:desc" className="bg-[#0B1018]">
                Latest Incident
              </option>
            </select>
          </div>

          {investigators.length > 0 && (
            <div className="lg:col-span-3">
              <select
                value={investigatorFilter}
                onChange={(e) => {
                  setInvestigatorFilter(e.target.value);
                  setPage(1);
                }}
                aria-label="Filter by lead investigator"
                className="te-input w-full px-3 py-2 text-xs cursor-pointer"
              >
                <option value="" className="bg-[#0B1018]">
                  All Lead Investigators
                </option>
                {investigators.map((inv) => (
                  <option key={inv.id} value={inv.id} className="bg-[#0B1018]">
                    {inv.fullName} ({inv.investigatorCode})
                  </option>
                ))}
              </select>
            </div>
          )}
        </div>
      </div>

      {/* API Error Banner */}
      {error && (
        <div
          role="alert"
          className="flex items-center justify-between gap-3 rounded-xl border border-red-500/40 bg-red-950/35 px-4 py-3 text-xs text-red-300"
        >
          <div className="flex items-center gap-2">
            <AlertCircle className="h-4 w-4 shrink-0 text-red-400" />
            <span>{error}</span>
          </div>
          <button
            type="button"
            onClick={fetchCases}
            className="font-mono-tech text-[11px] uppercase text-[#00C8E8] hover:underline cursor-pointer"
          >
            Retry
          </button>
        </div>
      )}

      {/* Cases Table, Loading State, or Empty State */}
      <div className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E]">
        {loading ? (
          <div className="px-6 py-12 text-center text-xs font-mono-tech uppercase tracking-wider text-[#00C8E8]">
            Loading Investigation Cases...
          </div>
        ) : cases.length > 0 ? (
          <>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[960px] text-left border-collapse">
                <thead>
                  <tr className="border-b border-[rgba(110,150,180,0.14)] bg-[#0B1018]/75 text-[11px] font-medium uppercase tracking-wider text-[#8293A5]">
                    <th scope="col" className="px-4 py-3">
                      Case ID
                    </th>
                    <th scope="col" className="px-4 py-3">
                      Case Title
                    </th>
                    <th scope="col" className="px-4 py-3">
                      Category
                    </th>
                    <th scope="col" className="px-4 py-3">
                      Incident Location
                    </th>
                    <th scope="col" className="px-4 py-3">
                      Lead Investigator
                    </th>
                    <th scope="col" className="px-4 py-3">
                      Priority
                    </th>
                    <th scope="col" className="px-4 py-3">
                      Status
                    </th>
                    <th scope="col" className="px-4 py-3">
                      Date Registered
                    </th>
                    <th scope="col" className="px-4 py-3 text-right">
                      Actions
                    </th>
                  </tr>
                </thead>

                <tbody className="divide-y divide-[rgba(110,150,180,0.1)] text-xs">
                  {cases.map((item) => (
                    <tr
                      key={item.id}
                      className="transition-colors hover:bg-[#101D2B]/70"
                    >
                      <td className="px-4 py-3.5 font-mono-tech font-medium text-[#00C8E8] whitespace-nowrap">
                        <Link
                          to={`/cases/${item.id}`}
                          className="hover:underline"
                        >
                          {item.caseCode}
                        </Link>
                      </td>
                      <td className="px-4 py-3.5 font-medium text-[#D8E2EA] max-w-[230px]">
                        <Link
                          to={`/cases/${item.id}`}
                          className="line-clamp-1 hover:text-[#00C8E8] transition-colors"
                          title={item.title}
                        >
                          {item.title}
                        </Link>
                      </td>
                      <td className="px-4 py-3.5 text-[#8293A5] whitespace-nowrap">
                        {item.category}
                      </td>
                      <td
                        className="px-4 py-3.5 text-[#8293A5] max-w-[200px]"
                        title={`${item.incidentLocation}, ${item.district}, ${item.state}`}
                      >
                        <span className="line-clamp-1">
                          {item.incidentLocation}, {item.district}
                        </span>
                      </td>
                      <td className="px-4 py-3.5 text-[#D8E2EA] whitespace-nowrap">
                        {item.investigator}
                      </td>
                      <td className="px-4 py-3.5 whitespace-nowrap">
                        <span
                          className={`inline-flex items-center rounded border px-2 py-0.5 text-[11px] font-medium ${getPriorityBadgeClass(
                            item.priority
                          )}`}
                        >
                          {item.priority}
                        </span>
                      </td>
                      <td className="px-4 py-3.5 whitespace-nowrap">
                        <span
                          className={`inline-flex items-center rounded border px-2 py-0.5 text-[11px] font-medium ${getStatusBadgeClass(
                            item.status
                          )}`}
                        >
                          {item.status}
                        </span>
                      </td>
                      <td className="px-4 py-3.5 font-mono-tech text-[11px] text-[#8293A5] whitespace-nowrap">
                        {formatShortDate(item.createdAt)}
                      </td>
                      <td className="px-4 py-3.5 whitespace-nowrap text-right">
                        <div className="inline-flex items-center gap-1.5">
                          <Link
                            to={`/cases/${item.id}`}
                            aria-label={`View ${item.caseCode}`}
                            title="View case details"
                            className="rounded-md border border-[rgba(110,150,180,0.2)] bg-[#0B1018] p-1.5 text-[#8293A5] transition-colors hover:border-[#00C8E8]/50 hover:text-[#00C8E8]"
                          >
                            <Eye className="h-3.5 w-3.5" />
                          </Link>
                          {canUpdateCase && (
                            <>
                              <Link
                                to={`/cases/${item.id}/edit`}
                                aria-label={`Edit ${item.caseCode}`}
                                title="Edit case details"
                                className="rounded-md border border-[rgba(110,150,180,0.2)] bg-[#0B1018] p-1.5 text-[#8293A5] transition-colors hover:border-[#267BFF]/60 hover:text-[#7CB2FF]"
                              >
                                <Pencil className="h-3.5 w-3.5" />
                              </Link>
                              <button
                                type="button"
                                onClick={() => {
                                  setDeleteError("");
                                  setPendingDelete(item);
                                }}
                                aria-label={`Delete ${item.caseCode}`}
                                title="Delete case"
                                className="rounded-md border border-[rgba(110,150,180,0.2)] bg-[#0B1018] p-1.5 text-[#8293A5] transition-colors hover:border-red-500/50 hover:text-red-400 cursor-pointer"
                              >
                                <Trash2 className="h-3.5 w-3.5" />
                              </button>
                            </>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {/* Pagination Footer */}
            {totalPages > 1 && (
              <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[rgba(110,150,180,0.14)] px-4 py-3 text-xs text-[#8293A5]">
                <span className="font-mono-tech text-[11px]">
                  Page {page} of {totalPages} ({total} total)
                </span>
                <div className="inline-flex items-center gap-2">
                  <button
                    type="button"
                    disabled={page <= 1}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                    className="inline-flex items-center gap-1 rounded-md border border-[rgba(110,150,180,0.22)] bg-[#0B1018] px-2.5 py-1.5 text-xs text-[#D8E2EA] hover:border-[#00C8E8]/50 disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer"
                  >
                    <ChevronLeft className="h-3.5 w-3.5" />
                    <span>Previous</span>
                  </button>
                  <button
                    type="button"
                    disabled={page >= totalPages}
                    onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                    className="inline-flex items-center gap-1 rounded-md border border-[rgba(110,150,180,0.22)] bg-[#0B1018] px-2.5 py-1.5 text-xs text-[#D8E2EA] hover:border-[#00C8E8]/50 disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer"
                  >
                    <span>Next</span>
                    <ChevronRight className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            )}
          </>
        ) : (
          <div className="px-6 py-12 text-center">
            <p className="text-sm font-semibold text-[#D8E2EA]">
              {!hasActiveFilters
                ? "No cases registered yet"
                : "No cases match your current search or filters"}
            </p>
            <p className="mt-1.5 text-xs text-[#8293A5]">
              {!hasActiveFilters
                ? "Register a new investigation case to begin tracking progress."
                : "Adjust your search criteria or reset active filters to view all accessible cases."}
            </p>
            <div className="mt-4 flex flex-wrap items-center justify-center gap-2.5">
              {hasActiveFilters && (
                <button
                  type="button"
                  onClick={handleResetFilters}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[rgba(110,150,180,0.25)] bg-[#0B1018] px-3.5 py-2 text-xs font-medium text-[#D8E2EA] hover:border-[#00C8E8]/50 cursor-pointer"
                >
                  <RotateCcw className="h-3.5 w-3.5 text-[#00C8E8]" />
                  <span>Reset Filters</span>
                </button>
              )}
              <Link
                to="/cases/new"
                className="te-btn-primary inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold"
              >
                <FolderPlus className="h-3.5 w-3.5" />
                <span>Register New Case</span>
              </Link>
            </div>
          </div>
        )}
      </div>

      {/* Delete Confirmation Dialog */}
      <DeleteCaseModal
        caseRecord={pendingDelete}
        deleting={deleting}
        error={deleteError}
        onConfirm={handleConfirmDelete}
        onCancel={() => {
          if (!deleting) {
            setPendingDelete(null);
            setDeleteError("");
          }
        }}
      />
    </div>
  );
}
