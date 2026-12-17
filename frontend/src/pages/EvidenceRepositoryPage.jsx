import { useEffect, useMemo, useRef, useState } from "react";
import {
  Link,
  useNavigate,
  useOutletContext,
  useSearchParams,
} from "react-router-dom";
import {
  ChevronLeft,
  ChevronRight,
  Eye,
  RotateCcw,
  Search,
  ShieldAlert,
  Trash2,
  Upload,
} from "lucide-react";
import { listCases } from "../services/caseService";
import {
  EVIDENCE_STATUSES,
  EVIDENCE_TYPES,
  archiveEvidence,
  listEvidence,
} from "../services/evidenceService";
import { formatFileSize } from "../services/evidenceHash";
import { formatShortDate } from "../components/cases/caseBadges";
import {
  getEvidenceStatusBadgeClass,
  getEvidenceTypeBadgeClass,
  getEvidenceTypeIcon,
} from "../components/evidence/evidenceBadges";
import DeleteEvidenceModal from "../components/evidence/DeleteEvidenceModal";
import { useAuth } from "../context/AuthContext";
import { canPerformWriteAction } from "../utils/permissions";

const PAGE_SIZE = 20;

/**
 * Searchable and filterable Evidence Repository table backed by
 * authenticated FastAPI /api/v1/evidence endpoints and server-side pagination.
 */
export default function EvidenceRepositoryPage() {
  const navigate = useNavigate();
  const { user, hasPermission } = useAuth();
  const canUploadEvidence = canPerformWriteAction(user, hasPermission, "evidence:upload");
  const canUpdateEvidence = canPerformWriteAction(user, hasPermission, "evidence:update");
  const [searchParams] = useSearchParams();
  const outletContext = useOutletContext() || {};
  const { globalSearch = "", setGlobalSearch } = outletContext;

  const [evidenceList, setEvidenceList] = useState([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [reloadTick, setReloadTick] = useState(0);

  const [cases, setCases] = useState([]);

  const [searchTerm, setSearchTerm] = useState("");
  const [typeFilter, setTypeFilter] = useState("All");
  const [caseFilter, setCaseFilter] = useState("All");
  const [statusFilter, setStatusFilter] = useState("All");

  const [pendingDelete, setPendingDelete] = useState(null);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState("");

  const requestSeqRef = useRef(0);

  useEffect(() => {
    if (searchParams.get("action") === "upload") {
      navigate("/evidence/upload", { replace: true });
    }
  }, [navigate, searchParams]);

  useEffect(() => {
    let active = true;
    listCases({ page: 1, pageSize: 100 })
      .then((res) => {
        if (!active) return;
        setCases(Array.isArray(res?.items) ? res.items : []);
      })
      .catch(() => {
        // Non-blocking: table still works with UUID fallback if case list fails
      });
    return () => {
      active = false;
    };
  }, []);

  const casesById = useMemo(() => {
    const map = {};
    cases.forEach((c) => {
      map[c.id] = c;
    });
    return map;
  }, [cases]);

  const effectiveQuery = (searchTerm || globalSearch).trim();

  useEffect(() => {
    let active = true;
    const seq = ++requestSeqRef.current;

    Promise.resolve()
      .then(() => {
        if (!active || seq !== requestSeqRef.current) return null;
        setLoading(true);
        setError("");
        return listEvidence({
          page,
          pageSize: PAGE_SIZE,
          caseId: caseFilter,
          evidenceType: typeFilter,
          status: statusFilter,
          search: effectiveQuery,
        });
      })
      .then((res) => {
        if (!active || !res || seq !== requestSeqRef.current) return;
        setEvidenceList(Array.isArray(res.items) ? res.items : []);
        setTotal(typeof res.total === "number" ? res.total : 0);
        setTotalPages(Math.max(1, res.totalPages || 1));
      })
      .catch((err) => {
        if (!active || seq !== requestSeqRef.current) return;
        setError(
          err?.message || "Failed to load evidence records from the backend."
        );
      })
      .finally(() => {
        if (active && seq === requestSeqRef.current) {
          setLoading(false);
        }
      });

    return () => {
      active = false;
    };
  }, [page, caseFilter, typeFilter, statusFilter, effectiveQuery, reloadTick]);

  const handleResetFilters = () => {
    setSearchTerm("");
    setTypeFilter("All");
    setCaseFilter("All");
    setStatusFilter("All");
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
      await archiveEvidence(pendingDelete.id);
      setPendingDelete(null);
      if (evidenceList.length === 1 && page > 1) {
        setPage((p) => Math.max(1, p - 1));
      } else {
        setReloadTick((n) => n + 1);
      }
    } catch (err) {
      setDeleteError(
        err?.message || "Failed to archive the selected evidence item."
      );
    } finally {
      setDeleting(false);
    }
  };

  const hasActiveFilters =
    Boolean(effectiveQuery) ||
    typeFilter !== "All" ||
    caseFilter !== "All" ||
    statusFilter !== "All";

  return (
    <div className="space-y-5">
      {/* Header & Upload Action */}
      <div className="flex flex-col gap-3 rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-4 sm:p-5 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-lg font-semibold text-[#D8E2EA]">
              Evidence Repository
            </h2>
            <span className="font-mono-tech rounded border border-[rgba(0,200,232,0.35)] bg-[#101D2B] px-2 py-0.5 text-[10px] uppercase tracking-wider text-[#00C8E8]">
              {total} {total === 1 ? "ITEM" : "ITEMS"}
            </span>
          </div>
          <p className="mt-1 flex items-center gap-1.5 text-xs text-[#8293A5]">
            <ShieldAlert className="h-3.5 w-3.5 shrink-0 text-[#00C8E8]" />
            <span>
              Centralized Forensic Evidence Vault — original bytes are sealed
              with SHA-256 and tracked via append-only chain of custody.
            </span>
          </p>
        </div>

        {canUploadEvidence && (
          <Link
            to="/evidence/upload"
            className="te-btn-primary inline-flex items-center justify-center gap-2 px-4 py-2.5 text-xs sm:text-sm font-semibold shrink-0"
          >
            <Upload className="h-4 w-4" />
            <span>Upload Evidence</span>
          </Link>
        )}
      </div>

      {/* Search & Multi-Facet Filters */}
      <div className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-4">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-12">
          {/* Search by Evidence Code, name or filename */}
          <div className="relative lg:col-span-5">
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
              placeholder="Search Evidence Code, name, or filename..."
              aria-label="Search evidence"
              className="te-input w-full py-2 pl-9 pr-3 text-xs"
            />
          </div>

          {/* Filter by Evidence Type */}
          <div className="lg:col-span-2">
            <select
              value={typeFilter}
              onChange={(e) => {
                setTypeFilter(e.target.value);
                setPage(1);
              }}
              aria-label="Filter by evidence type"
              className="te-input w-full px-3 py-2 text-xs cursor-pointer"
            >
              <option value="All" className="bg-[#0B1018]">
                All Types
              </option>
              {EVIDENCE_TYPES.map((type) => (
                <option key={type} value={type} className="bg-[#0B1018]">
                  {type}
                </option>
              ))}
            </select>
          </div>

          {/* Filter by Associated Case */}
          <div className="lg:col-span-3">
            <select
              value={caseFilter}
              onChange={(e) => {
                setCaseFilter(e.target.value);
                setPage(1);
              }}
              aria-label="Filter by associated case"
              className="te-input w-full px-3 py-2 text-xs cursor-pointer"
            >
              <option value="All" className="bg-[#0B1018]">
                All Cases
              </option>
              {cases.map((c) => (
                <option key={c.id} value={c.id} className="bg-[#0B1018]">
                  {c.caseCode || c.id} — {c.title}
                </option>
              ))}
            </select>
          </div>

          {/* Filter by Status */}
          <div className="lg:col-span-2">
            <select
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setPage(1);
              }}
              aria-label="Filter by evidence status"
              className="te-input w-full px-3 py-2 text-xs cursor-pointer"
            >
              <option value="All" className="bg-[#0B1018]">
                All Statuses
              </option>
              {EVIDENCE_STATUSES.map((st) => (
                <option key={st} value={st} className="bg-[#0B1018]">
                  {st}
                </option>
              ))}
            </select>
          </div>
        </div>
      </div>

      {/* Evidence Table or Loading / Error / Empty State */}
      <div className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E]">
        {loading ? (
          <div className="px-6 py-12 text-center text-xs text-[#8293A5]">
            Loading evidence records...
          </div>
        ) : error ? (
          <div role="alert" className="px-6 py-12 text-center space-y-3">
            <p className="text-sm font-semibold text-red-300">
              Unable to Load Evidence Repository
            </p>
            <p className="text-xs text-red-200/80">{error}</p>
            <button
              type="button"
              onClick={() => setReloadTick((n) => n + 1)}
              className="te-btn-primary inline-flex items-center gap-2 px-4 py-2 text-xs font-semibold cursor-pointer"
            >
              Retry
            </button>
          </div>
        ) : evidenceList.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[960px] text-left border-collapse">
              <thead>
                <tr className="border-b border-[rgba(110,150,180,0.14)] bg-[#0B1018]/75 text-[11px] font-medium uppercase tracking-wider text-[#8293A5]">
                  <th scope="col" className="px-4 py-3">
                    Evidence ID
                  </th>
                  <th scope="col" className="px-4 py-3">
                    Evidence Name
                  </th>
                  <th scope="col" className="px-4 py-3">
                    Evidence Type
                  </th>
                  <th scope="col" className="px-4 py-3">
                    Associated Case ID
                  </th>
                  <th scope="col" className="px-4 py-3">
                    Uploaded By
                  </th>
                  <th scope="col" className="px-4 py-3">
                    Upload Date
                  </th>
                  <th scope="col" className="px-4 py-3">
                    File Size
                  </th>
                  <th scope="col" className="px-4 py-3">
                    Status
                  </th>
                  <th scope="col" className="px-4 py-3 text-right">
                    Actions
                  </th>
                </tr>
              </thead>

              <tbody className="divide-y divide-[rgba(110,150,180,0.1)] text-xs">
                {evidenceList.map((item) => {
                  const TypeIcon = getEvidenceTypeIcon(item.evidenceType);
                  const displayCode = item.evidenceCode || item.id;
                  const caseLabel =
                    casesById[item.caseId]?.caseCode || item.caseId;
                  const uploaderLabel =
                    item.uploadedByActor?.fullName ||
                    item.uploadedByActor?.email ||
                    item.uploadedBy ||
                    "Unknown";
                  return (
                    <tr
                      key={item.id}
                      className="transition-colors hover:bg-[#101D2B]/70"
                    >
                      <td className="px-4 py-3.5 font-mono-tech font-medium text-[#00C8E8] whitespace-nowrap">
                        <Link
                          to={`/evidence/${item.id}`}
                          className="hover:underline"
                        >
                          {displayCode}
                        </Link>
                      </td>
                      <td className="px-4 py-3.5 max-w-[230px]">
                        <Link
                          to={`/evidence/${item.id}`}
                          className="font-medium text-[#D8E2EA] hover:text-[#00C8E8] transition-colors line-clamp-1"
                          title={`${item.evidenceName} (${item.originalFilename})`}
                        >
                          {item.evidenceName}
                        </Link>
                        <p className="font-mono-tech text-[10px] text-[#8293A5] truncate">
                          {item.originalFilename}
                        </p>
                      </td>
                      <td className="px-4 py-3.5 whitespace-nowrap">
                        <span
                          className={`inline-flex items-center gap-1.5 rounded border px-2 py-0.5 text-[11px] font-medium ${getEvidenceTypeBadgeClass(
                            item.evidenceType
                          )}`}
                        >
                          <TypeIcon className="h-3 w-3" />
                          <span>{item.evidenceType}</span>
                        </span>
                      </td>
                      <td className="px-4 py-3.5 font-mono-tech whitespace-nowrap">
                        <Link
                          to={`/cases/${item.caseId}`}
                          className="text-[#7CB2FF] hover:text-[#00C8E8] hover:underline"
                        >
                          {caseLabel}
                        </Link>
                      </td>
                      <td className="px-4 py-3.5 text-[#D8E2EA] whitespace-nowrap">
                        {uploaderLabel}
                      </td>
                      <td className="px-4 py-3.5 font-mono-tech text-[11px] text-[#8293A5] whitespace-nowrap">
                        {formatShortDate(item.uploadedAt)}
                      </td>
                      <td className="px-4 py-3.5 font-mono-tech text-[11px] text-[#8293A5] whitespace-nowrap">
                        {formatFileSize(item.fileSize)}
                      </td>
                      <td className="px-4 py-3.5 whitespace-nowrap">
                        <span
                          className={`inline-flex items-center rounded border px-2 py-0.5 text-[11px] font-medium ${getEvidenceStatusBadgeClass(
                            item.status
                          )}`}
                        >
                          {item.status}
                        </span>
                      </td>
                      <td className="px-4 py-3.5 whitespace-nowrap text-right">
                        <div className="inline-flex items-center gap-1.5">
                          <Link
                            to={`/evidence/${item.id}`}
                            aria-label={`View ${displayCode}`}
                            title="View evidence details"
                            className="rounded-md border border-[rgba(110,150,180,0.2)] bg-[#0B1018] p-1.5 text-[#8293A5] transition-colors hover:border-[#00C8E8]/50 hover:text-[#00C8E8]"
                          >
                            <Eye className="h-3.5 w-3.5" />
                          </Link>
                          {canUpdateEvidence && (
                            <button
                              type="button"
                              onClick={() => {
                                setDeleteError("");
                                setPendingDelete(item);
                              }}
                              aria-label={`Archive ${displayCode}`}
                              title="Archive evidence"
                              className="rounded-md border border-[rgba(110,150,180,0.2)] bg-[#0B1018] p-1.5 text-[#8293A5] transition-colors hover:border-red-500/50 hover:text-red-400 cursor-pointer"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="px-6 py-12 text-center">
            <p className="text-sm font-semibold text-[#D8E2EA]">
              {!hasActiveFilters
                ? "No evidence items uploaded yet"
                : "No evidence records match your search or filters"}
            </p>
            <p className="mt-1.5 text-xs text-[#8293A5]">
              {!hasActiveFilters
                ? "Upload an original image, video, document, or audio file to seal it in the Evidence Vault and attach it to a registered case."
                : "Adjust your search query or reset active filters to view all registered evidence."}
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
                to="/evidence/upload"
                className="te-btn-primary inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold"
              >
                <Upload className="h-3.5 w-3.5" />
                <span>Upload Evidence</span>
              </Link>
            </div>
          </div>
        )}

        {/* Server-side Pagination */}
        {!loading && !error && total > 0 && (
          <div className="flex flex-col gap-2 border-t border-[rgba(110,150,180,0.14)] px-4 py-3 text-xs text-[#8293A5] sm:flex-row sm:items-center sm:justify-between">
            <span className="font-mono-tech text-[11px]">
              Page {page} of {totalPages} • {total} total{" "}
              {total === 1 ? "item" : "items"}
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="inline-flex items-center gap-1 rounded-md border border-[rgba(110,150,180,0.22)] bg-[#0B1018] px-2.5 py-1.5 text-xs text-[#D8E2EA] hover:border-[#00C8E8]/50 disabled:opacity-40 cursor-pointer disabled:cursor-not-allowed"
              >
                <ChevronLeft className="h-3.5 w-3.5" />
                <span>Prev</span>
              </button>
              <button
                type="button"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                className="inline-flex items-center gap-1 rounded-md border border-[rgba(110,150,180,0.22)] bg-[#0B1018] px-2.5 py-1.5 text-xs text-[#D8E2EA] hover:border-[#00C8E8]/50 disabled:opacity-40 cursor-pointer disabled:cursor-not-allowed"
              >
                <span>Next</span>
                <ChevronRight className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Archive Confirmation Modal */}
      <DeleteEvidenceModal
        evidenceRecord={pendingDelete}
        deleting={deleting}
        error={deleteError}
        onConfirm={handleConfirmDelete}
        onCancel={() => {
          if (!deleting) {
            setDeleteError("");
            setPendingDelete(null);
          }
        }}
      />
    </div>
  );
}
