import { useEffect, useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import {
  AlertCircle,
  ArrowLeft,
  Calendar,
  ClipboardCheck,
  Clock,
  Cpu,
  Database,
  Dna,
  FileText,
  Fingerprint,
  History,
  Info,
  MapPin,
  Network,
  Pencil,
  Plus,
  ScanSearch,
  StickyNote,
  Trash2,
  Upload,
  User,
  UserPlus,
  Users,
  Video,
} from "lucide-react";
import {
  ALL_CASE_STATUSES,
  ASSIGNMENT_ROLES,
  CASE_PRIORITIES,
  assignCaseInvestigator,
  deleteCase,
  getCaseAssignments,
  getCaseById,
  getEligibleInvestigators,
  revokeCaseAssignment,
  updateCase,
} from "../services/caseService";
import { listEvidence } from "../services/evidenceService";
import { getImageAnalysesByCaseId } from "../services/imageAnalysisService";
import { getVideoAnalysesByCaseId } from "../services/videoIntelligenceService";
import { getFingerprintRecordsByCaseId } from "../services/fingerprintService";
import { getDnaRecordsByCaseId } from "../services/dnaService";
import { getCaseCorrelationSummary } from "../services/correlationService";
import { getCorrelationStatusBadgeClass } from "../components/correlation/correlationBadges";
import {
  getCaseTimeline,
  getTasksByCaseId,
  isTaskOverdue,
} from "../services/investigationTaskService";
import {
  getTaskPriorityBadgeClass,
  getTaskStatusBadgeClass,
  getTimelineOriginBadgeClass,
} from "../components/tasks/taskBadges";
import { getLatestCaseInsightSummary } from "../services/caseInsightsService";
import { getReportsByCaseId } from "../services/reportService";
import { getReportStatusBadgeClass } from "../components/reports/reportBadges";
import {
  getDnaSampleBadgeClass,
  getDnaStatusBadgeClass,
} from "../components/dna/dnaBadges";
import { formatFileSize } from "../services/evidenceHash";
import {
  formatDateTime,
  getPriorityBadgeClass,
  getStatusBadgeClass,
} from "../components/cases/caseBadges";
import {
  getEvidenceStatusBadgeClass,
  getEvidenceTypeBadgeClass,
  getEvidenceTypeIcon,
} from "../components/evidence/evidenceBadges";
import {
  getFingerprintCategoryBadgeClass,
  getFingerprintStatusBadgeClass,
} from "../components/fingerprint/fingerprintBadges";
import DeleteCaseModal from "../components/cases/DeleteCaseModal";
import { useAuth } from "../context/AuthContext";
import { canPerformWriteAction } from "../utils/permissions";

const FUTURE_MODULES = [
  {
    id: "investigator-notes",
    title: "Investigator Notes",
    icon: StickyNote,
    description:
      "Structured investigator field annotations will be available in an upcoming release.",
    note: "Coming Soon",
  },
];

/**
 * Dedicated Case Details page displaying complete metadata, inline status/priority
 * controls, team assignments, linked forensic modules, and investigation timeline.
 */
export default function CaseDetailsPage() {
  const { caseId } = useParams();
  const navigate = useNavigate();
  const location = useLocation();
  const { user, hasPermission } = useAuth();
  const canUpdateCase = canPerformWriteAction(user, hasPermission, "cases:update");
  const canAssignCase = canPerformWriteAction(user, hasPermission, "cases:assign");
  const canUploadEvidence = canPerformWriteAction(user, hasPermission, "evidence:upload");

  const [caseRecord, setCaseRecord] = useState(null);
  const [assignments, setAssignments] = useState([]);
  const [eligibleUsers, setEligibleUsers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");

  const [feedback, setFeedback] = useState(location.state?.feedback || "");
  const [actionError, setActionError] = useState("");
  const [updatingField, setUpdatingField] = useState("");

  const [selectedUserId, setSelectedUserId] = useState("");
  const [selectedRole, setSelectedRole] = useState("Co-Investigator");
  const [assigning, setAssigning] = useState(false);
  const [revokingId, setRevokingId] = useState("");

  const [deleteOpen, setDeleteOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState("");

  const [associatedEvidence, setAssociatedEvidence] = useState([]);
  const [evidenceLoading, setEvidenceLoading] = useState(false);
  const [evidenceError, setEvidenceError] = useState("");
  const [associatedAnalyses, setAssociatedAnalyses] = useState([]);
  const [associatedVideoAnalyses, setAssociatedVideoAnalyses] = useState([]);
  const [associatedFingerprints, setAssociatedFingerprints] = useState([]);
  const [associatedDnaRecords, setAssociatedDnaRecords] = useState([]);
  const [correlationSummary, setCorrelationSummary] = useState({
    totalRelationships: 0,
    pendingReviews: 0,
    verifiedRelationships: 0,
    items: [],
  });
  const [associatedTasks, setAssociatedTasks] = useState([]);
  const [unifiedCaseTimeline, setUnifiedCaseTimeline] = useState([]);
  const [insightsSnapshot, setInsightsSnapshot] = useState(null);
  const [associatedReports, setAssociatedReports] = useState([]);

  useEffect(() => {
    const targetCaseId = caseRecord?.id;
    if (!targetCaseId) return undefined;
    let active = true;
    Promise.allSettled([
      getImageAnalysesByCaseId(targetCaseId),
      getVideoAnalysesByCaseId(targetCaseId),
      getFingerprintRecordsByCaseId(targetCaseId),
      getDnaRecordsByCaseId(targetCaseId),
      getCaseCorrelationSummary(targetCaseId),
      getTasksByCaseId(targetCaseId),
      getCaseTimeline(targetCaseId, { page: 1, pageSize: 25, sortOrder: "desc" }),
      getLatestCaseInsightSummary(targetCaseId),
      getReportsByCaseId(targetCaseId),
    ]).then(([imgRes, vidRes, fpRes, dnaRes, corrRes, taskRes, tlRes, insRes, rptRes]) => {
      if (!active) return;
      setAssociatedAnalyses(
        imgRes.status === "fulfilled" && Array.isArray(imgRes.value)
          ? imgRes.value
          : []
      );
      setAssociatedVideoAnalyses(
        vidRes.status === "fulfilled" && Array.isArray(vidRes.value)
          ? vidRes.value
          : []
      );
      setAssociatedFingerprints(
        fpRes.status === "fulfilled" && Array.isArray(fpRes.value)
          ? fpRes.value
          : []
      );
      setAssociatedDnaRecords(
        dnaRes.status === "fulfilled" && Array.isArray(dnaRes.value)
          ? dnaRes.value
          : []
      );
      if (corrRes.status === "fulfilled" && corrRes.value) {
        setCorrelationSummary(corrRes.value);
      }
      setAssociatedTasks(
        taskRes.status === "fulfilled" && Array.isArray(taskRes.value)
          ? taskRes.value
          : []
      );
      setUnifiedCaseTimeline(
        tlRes.status === "fulfilled" && Array.isArray(tlRes.value?.items)
          ? tlRes.value.items.map((ev) => ({
              id: ev.sourceId,
              title: ev.eventType,
              detail: ev.displaySummary,
              timestamp: ev.eventTimestamp,
            }))
          : []
      );
      setInsightsSnapshot(insRes.status === "fulfilled" ? insRes.value : null);
      setAssociatedReports(
        rptRes.status === "fulfilled" && Array.isArray(rptRes.value)
          ? rptRes.value
          : []
      );
    });
    return () => {
      active = false;
    };
  }, [caseRecord?.id]);

  useEffect(() => {
    const targetCaseId = caseRecord?.id;
    if (!targetCaseId) return undefined;
    let active = true;

    Promise.resolve()
      .then(() => {
        if (!active) return null;
        setEvidenceLoading(true);
        setEvidenceError("");
        return listEvidence({ caseId: targetCaseId, page: 1, pageSize: 50 });
      })
      .then((res) => {
        if (!active || !res) return;
        setAssociatedEvidence(Array.isArray(res.items) ? res.items : []);
      })
      .catch((err) => {
        if (!active) return;
        setAssociatedEvidence([]);
        setEvidenceError(
          err?.message || "Failed to load evidence records for this case."
        );
      })
      .finally(() => {
        if (active) setEvidenceLoading(false);
      });

    return () => {
      active = false;
    };
  }, [caseRecord?.id]);

  useEffect(() => {
    let active = true;

    Promise.resolve()
      .then(() => {
        if (active) {
          setLoading(true);
          setLoadError("");
        }
        return getCaseById(caseId);
      })
      .then((data) => {
        if (!active) return;
        setCaseRecord(data);
        setAssignments(data.assignments || []);
      })
      .catch((err) => {
        if (!active) return;
        setLoadError(err?.message || "Failed to load case details.");
        setCaseRecord(null);
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    getEligibleInvestigators({ eligibleForLead: false })
      .then((list) => {
        if (active) setEligibleUsers(list);
      })
      .catch(() => {
        // Optional lookup; users without cases:assign/users:view still view dossier
      });

    return () => {
      active = false;
    };
  }, [caseId]);

  if (loading) {
    return (
      <div className="mx-auto max-w-xl rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-6 text-center text-xs font-mono-tech uppercase tracking-wider text-[#00C8E8]">
        Loading Case Dossier...
      </div>
    );
  }

  if (!caseRecord || loadError) {
    return (
      <div className="mx-auto max-w-xl rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-6 text-center">
        <h2 className="text-lg font-semibold text-[#D8E2EA]">
          {loadError ? "Unable to Load Case Record" : "Case Record Not Found"}
        </h2>
        <p className="mt-1.5 text-xs text-[#8293A5]">
          {loadError || (
            <>
              No accessible case matches Case ID{" "}
              <span className="font-mono-tech text-[#00C8E8]">{caseId}</span>.
            </>
          )}
        </p>
        <Link
          to="/cases"
          className="te-btn-primary mt-5 inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          <span>Back to All Cases</span>
        </Link>
      </div>
    );
  }

  // Unmigrated prototype modules still key records by human-readable caseCode
  const protoCaseKey = caseRecord.caseCode || caseRecord.id;

  const handleQuickChange = async (field, nextValue) => {
    if (caseRecord[field] === nextValue || updatingField) return;
    setUpdatingField(field);
    setActionError("");
    setFeedback("");

    try {
      const updated = await updateCase(caseRecord.id, { [field]: nextValue });
      setCaseRecord((prev) => ({
        ...updated,
        assignments: prev?.assignments || updated.assignments || [],
      }));
      setFeedback(
        `${field === "status" ? "Status" : "Priority"} updated to "${nextValue}".`
      );
    } catch (err) {
      setActionError(err?.message || `Failed to update ${field}.`);
    } finally {
      setUpdatingField("");
    }
  };

  const handleAssignInvestigator = async (e) => {
    e.preventDefault();
    if (!selectedUserId || assigning) return;
    setAssigning(true);
    setActionError("");
    setFeedback("");

    try {
      await assignCaseInvestigator(caseRecord.id, {
        userId: selectedUserId,
        assignmentRole: selectedRole,
      });
      const [refreshedCase, refreshedAssignments] = await Promise.all([
        getCaseById(caseRecord.id),
        getCaseAssignments(caseRecord.id),
      ]);
      setCaseRecord(refreshedCase);
      setAssignments(refreshedAssignments.items);
      setSelectedUserId("");
      setFeedback("Investigator assignment updated.");
    } catch (err) {
      setActionError(err?.message || "Failed to assign investigator.");
    } finally {
      setAssigning(false);
    }
  };

  const handleRevokeAssignment = async (assignmentId) => {
    if (revokingId) return;
    setRevokingId(assignmentId);
    setActionError("");
    setFeedback("");

    try {
      await revokeCaseAssignment(caseRecord.id, assignmentId);
      const refreshedAssignments = await getCaseAssignments(caseRecord.id);
      setAssignments(refreshedAssignments.items);
      setFeedback("Case assignment revoked.");
    } catch (err) {
      setActionError(err?.message || "Failed to revoke assignment.");
    } finally {
      setRevokingId("");
    }
  };

  const handleConfirmDelete = async () => {
    if (deleting) return;
    setDeleting(true);
    setDeleteError("");

    try {
      await deleteCase(caseRecord.id);
      navigate("/cases", { replace: true });
    } catch (err) {
      setDeleteError(err?.message || "Unable to soft-delete case.");
    } finally {
      setDeleting(false);
    }
  };

  return (
    <div className="space-y-5">
      {/* Feedback banner */}
      {feedback && (
        <div
          role="status"
          className="te-status-panel flex items-center justify-between gap-3 px-4 py-2.5 text-xs"
        >
          <div className="flex items-center gap-2">
            <Info className="h-4 w-4 shrink-0 text-[#00C8E8]" />
            <span>{feedback}</span>
          </div>
          <button
            type="button"
            onClick={() => setFeedback("")}
            className="font-mono-tech text-[10px] uppercase text-[#00C8E8] hover:underline cursor-pointer"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Action error banner */}
      {actionError && (
        <div
          role="alert"
          className="flex items-center justify-between gap-3 rounded-xl border border-red-500/40 bg-red-950/35 px-4 py-2.5 text-xs text-red-300"
        >
          <div className="flex items-center gap-2">
            <AlertCircle className="h-4 w-4 shrink-0 text-red-400" />
            <span>{actionError}</span>
          </div>
          <button
            type="button"
            onClick={() => setActionError("")}
            className="font-mono-tech text-[10px] uppercase text-red-300 hover:underline cursor-pointer"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Top Action Header */}
      <div className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-5 sm:p-6">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
          <div className="space-y-2">
            <Link
              to="/cases"
              className="inline-flex items-center gap-1.5 text-xs font-medium text-[#00C8E8] hover:underline"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              <span>Back to All Cases</span>
            </Link>

            <div className="flex flex-wrap items-center gap-2.5 pt-1">
              <span className="font-mono-tech rounded border border-[rgba(0,200,232,0.4)] bg-[#101D2B] px-2.5 py-1 text-xs font-semibold text-[#00C8E8]">
                {caseRecord.caseCode}
              </span>
              <span className="rounded border border-[rgba(110,150,180,0.24)] bg-[#0B1018] px-2.5 py-1 text-xs text-[#8293A5]">
                {caseRecord.category}
              </span>
              <span
                className={`inline-flex items-center rounded border px-2.5 py-1 text-xs font-medium ${getPriorityBadgeClass(
                  caseRecord.priority
                )}`}
              >
                {caseRecord.priority} Priority
              </span>
              <span
                className={`inline-flex items-center rounded border px-2.5 py-1 text-xs font-medium ${getStatusBadgeClass(
                  caseRecord.status
                )}`}
              >
                {caseRecord.status}
              </span>
            </div>

            <h2 className="text-xl sm:text-2xl font-semibold text-[#D8E2EA]">
              {caseRecord.title}
            </h2>
            <p className="font-mono-tech text-[11px] text-[#8293A5]">
              UUID: {caseRecord.id}
            </p>
          </div>

          {/* Controls: Quick Status/Priority + Edit & Delete */}
          <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap lg:justify-end">
            <div className="flex items-center gap-2">
              <label
                htmlFor="quick-priority"
                className="text-[11px] font-medium text-[#8293A5]"
              >
                Priority:
              </label>
              <select
                id="quick-priority"
                value={caseRecord.priority}
                disabled={Boolean(updatingField)}
                onChange={(e) => handleQuickChange("priority", e.target.value)}
                className="te-input px-2.5 py-1.5 text-xs cursor-pointer disabled:opacity-60"
              >
                {CASE_PRIORITIES.map((p) => (
                  <option key={p} value={p} className="bg-[#0B1018]">
                    {p}
                  </option>
                ))}
              </select>
            </div>

            <div className="flex items-center gap-2">
              <label
                htmlFor="quick-status"
                className="text-[11px] font-medium text-[#8293A5]"
              >
                Status:
              </label>
              <select
                id="quick-status"
                value={caseRecord.status}
                disabled={Boolean(updatingField)}
                onChange={(e) => handleQuickChange("status", e.target.value)}
                className="te-input px-2.5 py-1.5 text-xs cursor-pointer disabled:opacity-60"
              >
                {ALL_CASE_STATUSES.map((s) => (
                  <option key={s} value={s} className="bg-[#0B1018]">
                    {s}
                  </option>
                ))}
              </select>
            </div>

            {canUpdateCase && (
              <div className="flex items-center gap-2">
                <Link
                  to={`/cases/${caseRecord.id}/edit`}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[rgba(0,200,232,0.4)] bg-[#101D2B] px-3.5 py-1.5 text-xs font-medium text-[#00C8E8] transition-colors hover:border-[#00C8E8]"
                >
                  <Pencil className="h-3.5 w-3.5" />
                  <span>Edit Case</span>
                </Link>
                <button
                  type="button"
                  onClick={() => {
                    setDeleteError("");
                    setDeleteOpen(true);
                  }}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-red-500/40 bg-red-950/30 px-3.5 py-1.5 text-xs font-medium text-red-300 transition-colors hover:bg-red-950/50 cursor-pointer"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                  <span>Delete</span>
                </button>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Metadata + Description + Team Assignments + Investigation Timeline */}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12 items-start">
        <div className="xl:col-span-8 space-y-5">
          {/* Case Metadata & Incident Details */}
          <section className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-5">
            <h3 className="text-sm font-semibold uppercase tracking-wider text-[#D8E2EA] border-b border-[rgba(110,150,180,0.14)] pb-3">
              Incident &amp; Case Information
            </h3>

            <dl className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2 text-xs">
              <div className="rounded-lg border border-[rgba(110,150,180,0.14)] bg-[#0B1018] p-3.5">
                <dt className="flex items-center gap-1.5 text-[#8293A5]">
                  <Calendar className="h-3.5 w-3.5 text-[#00C8E8]" />
                  <span>Incident Date &amp; Time</span>
                </dt>
                <dd className="mt-1.5 font-medium text-[#D8E2EA]">
                  {caseRecord.incidentDate}
                  {caseRecord.incidentTime
                    ? ` at ${caseRecord.incidentTime}`
                    : " (Time not specified)"}
                </dd>
              </div>

              <div className="rounded-lg border border-[rgba(110,150,180,0.14)] bg-[#0B1018] p-3.5">
                <dt className="flex items-center gap-1.5 text-[#8293A5]">
                  <User className="h-3.5 w-3.5 text-[#00C8E8]" />
                  <span>Lead Investigator</span>
                </dt>
                <dd className="mt-1.5 font-medium text-[#D8E2EA]">
                  {caseRecord.investigator}
                  {caseRecord.leadInvestigator?.investigatorCode ? (
                    <span className="ml-2 font-mono-tech text-[11px] text-[#00C8E8]">
                      ({caseRecord.leadInvestigator.investigatorCode})
                    </span>
                  ) : null}
                </dd>
              </div>

              <div className="rounded-lg border border-[rgba(110,150,180,0.14)] bg-[#0B1018] p-3.5 sm:col-span-2">
                <dt className="flex items-center gap-1.5 text-[#8293A5]">
                  <MapPin className="h-3.5 w-3.5 text-[#00C8E8]" />
                  <span>Incident Location</span>
                </dt>
                <dd className="mt-1.5 font-medium text-[#D8E2EA]">
                  {caseRecord.incidentLocation}, {caseRecord.district},{" "}
                  {caseRecord.state}
                </dd>
              </div>

              <div className="rounded-lg border border-[rgba(110,150,180,0.14)] bg-[#0B1018] p-3.5">
                <dt className="flex items-center gap-1.5 text-[#8293A5]">
                  <Clock className="h-3.5 w-3.5 text-[#00C8E8]" />
                  <span>Registration Date</span>
                </dt>
                <dd className="mt-1.5 font-mono-tech text-[#D8E2EA]">
                  {formatDateTime(caseRecord.createdAt)}
                </dd>
              </div>

              <div className="rounded-lg border border-[rgba(110,150,180,0.14)] bg-[#0B1018] p-3.5">
                <dt className="flex items-center gap-1.5 text-[#8293A5]">
                  <Clock className="h-3.5 w-3.5 text-[#267BFF]" />
                  <span>Last Updated</span>
                </dt>
                <dd className="mt-1.5 font-mono-tech text-[#D8E2EA]">
                  {formatDateTime(caseRecord.updatedAt)}
                </dd>
              </div>
            </dl>

            <div className="mt-4 rounded-lg border border-[rgba(110,150,180,0.14)] bg-[#0B1018] p-4">
              <h4 className="text-xs font-medium text-[#8293A5]">
                Detailed Case Description
              </h4>
              <p className="mt-2 text-sm text-[#D8E2EA] leading-relaxed whitespace-pre-line">
                {caseRecord.description}
              </p>
            </div>
          </section>

          {/* Team Assignments Section */}
          <section className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-5">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[rgba(110,150,180,0.14)] pb-3">
              <div className="flex items-center gap-2">
                <Users className="h-4 w-4 text-[#00C8E8]" />
                <h3 className="text-sm font-semibold uppercase tracking-wider text-[#D8E2EA]">
                  Investigation Team Assignments
                </h3>
                <span className="font-mono-tech rounded border border-[rgba(0,200,232,0.35)] bg-[#101D2B] px-2 py-0.5 text-[10px] text-[#00C8E8]">
                  {assignments.length} ACTIVE
                </span>
              </div>
            </div>

            {assignments.length > 0 ? (
              <div className="mt-4 space-y-2.5">
                {assignments.map((item) => (
                  <div
                    key={item.id}
                    className="flex flex-col gap-2 rounded-lg border border-[rgba(110,150,180,0.16)] bg-[#0B1018] p-3.5 sm:flex-row sm:items-center sm:justify-between"
                  >
                    <div className="min-w-0 space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-xs font-semibold text-[#D8E2EA]">
                          {item.user?.fullName || "Unknown Investigator"}
                        </span>
                        <span className="font-mono-tech text-[10px] text-[#00C8E8]">
                          {item.user?.investigatorCode}
                        </span>
                        <span className="rounded border border-[rgba(0,200,232,0.35)] bg-[#101D2B] px-1.5 py-0.5 text-[10px] font-medium text-[#00C8E8]">
                          {item.assignmentRole}
                        </span>
                      </div>
                      <p className="text-[11px] text-[#8293A5]">
                        {item.user?.department} · Assigned{" "}
                        {formatDateTime(item.assignedAt)}
                      </p>
                    </div>

                    {item.assignmentRole !== "Lead" ? (
                      canAssignCase && (
                        <button
                          type="button"
                          disabled={revokingId === item.id}
                          onClick={() => handleRevokeAssignment(item.id)}
                          className="self-start sm:self-center rounded-md border border-red-500/40 bg-red-950/30 px-2.5 py-1 text-[11px] font-medium text-red-300 hover:bg-red-950/50 cursor-pointer disabled:opacity-50"
                        >
                          {revokingId === item.id ? "Revoking..." : "Revoke"}
                        </button>
                      )
                    ) : (
                      <span className="font-mono-tech text-[10px] text-[#8293A5]">
                        PRIMARY LEAD
                      </span>
                    )}
                  </div>
                ))}
              </div>
            ) : (
              <div className="mt-4 rounded-lg border border-[rgba(110,150,180,0.14)] bg-[#0B1018] p-4 text-center text-xs text-[#8293A5]">
                No active team assignments recorded.
              </div>
            )}

            {canAssignCase && eligibleUsers.length > 0 && (
              <form
                onSubmit={handleAssignInvestigator}
                className="mt-4 grid grid-cols-1 gap-2.5 border-t border-[rgba(110,150,180,0.14)] pt-4 sm:grid-cols-12"
              >
                <div className="sm:col-span-6">
                  <select
                    value={selectedUserId}
                    onChange={(e) => setSelectedUserId(e.target.value)}
                    aria-label="Select investigator to assign"
                    className="te-input w-full px-3 py-2 text-xs cursor-pointer"
                  >
                    <option value="" className="bg-[#0B1018]">
                      Select investigator or reviewer...
                    </option>
                    {eligibleUsers.map((u) => (
                      <option key={u.id} value={u.id} className="bg-[#0B1018]">
                        {u.fullName} ({u.investigatorCode} · {u.accountStatus})
                      </option>
                    ))}
                  </select>
                </div>

                <div className="sm:col-span-3">
                  <select
                    value={selectedRole}
                    onChange={(e) => setSelectedRole(e.target.value)}
                    aria-label="Select assignment role"
                    className="te-input w-full px-3 py-2 text-xs cursor-pointer"
                  >
                    {ASSIGNMENT_ROLES.map((role) => (
                      <option key={role} value={role} className="bg-[#0B1018]">
                        {role}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="sm:col-span-3">
                  <button
                    type="submit"
                    disabled={!selectedUserId || assigning}
                    className="te-btn-primary inline-flex w-full items-center justify-center gap-1.5 px-3 py-2 text-xs font-semibold cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
                  >
                    <UserPlus className="h-3.5 w-3.5" />
                    <span>{assigning ? "Assigning..." : "Assign"}</span>
                  </button>
                </div>
              </form>
            )}
          </section>

          {/* Live Evidence Records Linked to Case */}
          <section className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-5">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[rgba(110,150,180,0.14)] pb-3">
              <div className="flex items-center gap-2">
                <Database className="h-4 w-4 text-[#00C8E8]" />
                <h3 className="text-sm font-semibold uppercase tracking-wider text-[#D8E2EA]">
                  Evidence Records
                </h3>
                <span className="font-mono-tech rounded border border-[rgba(0,200,232,0.35)] bg-[#101D2B] px-2 py-0.5 text-[10px] text-[#00C8E8]">
                  {associatedEvidence.length}{" "}
                  {associatedEvidence.length === 1 ? "ITEM" : "ITEMS"}
                </span>
              </div>

              {canUploadEvidence && (
                <Link
                  to={`/evidence/upload?caseId=${caseRecord.id}`}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[rgba(0,200,232,0.4)] bg-[#101D2B] px-3 py-1.5 text-xs font-medium text-[#00C8E8] hover:border-[#00C8E8]"
                >
                  <Upload className="h-3.5 w-3.5" />
                  <span>Upload Evidence</span>
                </Link>
              )}
            </div>

            {evidenceLoading ? (
              <div className="mt-4 rounded-lg border border-[rgba(110,150,180,0.14)] bg-[#0B1018] p-5 text-center text-xs text-[#8293A5]">
                Loading evidence records...
              </div>
            ) : evidenceError ? (
              <div
                role="alert"
                className="mt-4 rounded-lg border border-red-500/40 bg-red-950/30 p-4 text-xs text-red-300"
              >
                {evidenceError}
              </div>
            ) : associatedEvidence.length > 0 ? (
              <div className="mt-4 space-y-2.5">
                {associatedEvidence.map((ev) => {
                  const TypeIcon = getEvidenceTypeIcon(ev.evidenceType);
                  return (
                    <Link
                      key={ev.id}
                      to={`/evidence/${ev.id}`}
                      className="flex flex-col gap-2 rounded-lg border border-[rgba(110,150,180,0.16)] bg-[#0B1018] p-3.5 transition-colors hover:border-[rgba(0,200,232,0.45)] sm:flex-row sm:items-center sm:justify-between"
                    >
                      <div className="min-w-0 space-y-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-mono-tech text-xs font-semibold text-[#00C8E8]">
                            {ev.evidenceCode || ev.id}
                          </span>
                          <span
                            className={`inline-flex items-center gap-1 rounded border px-1.5 py-0.5 text-[10px] font-medium ${getEvidenceTypeBadgeClass(
                              ev.evidenceType
                            )}`}
                          >
                            <TypeIcon className="h-3 w-3" />
                            <span>{ev.evidenceType}</span>
                          </span>
                          <span
                            className={`inline-flex items-center rounded border px-1.5 py-0.5 text-[10px] font-medium ${getEvidenceStatusBadgeClass(
                              ev.status
                            )}`}
                          >
                            {ev.status}
                          </span>
                        </div>
                        <p className="truncate text-xs font-medium text-[#D8E2EA]">
                          {ev.evidenceName}{" "}
                          <span className="font-mono-tech text-[11px] text-[#8293A5]">
                            ({ev.originalFilename})
                          </span>
                        </p>
                      </div>

                      <div className="shrink-0 text-left sm:text-right">
                        <p className="font-mono-tech text-[11px] text-[#D8E2EA]">
                          {formatFileSize(ev.fileSize)}
                        </p>
                        <p className="font-mono-tech text-[10px] text-[#8293A5]">
                          SHA-256: {(ev.sha256 || "").slice(0, 12)}...
                        </p>
                      </div>
                    </Link>
                  );
                })}
              </div>
            ) : (
              <div className="mt-4 rounded-lg border border-[rgba(110,150,180,0.14)] bg-[#0B1018] p-5 text-center">
                <p className="text-xs font-medium text-[#D8E2EA]">
                  No evidence files linked to {caseRecord.caseCode} yet.
                </p>
                <p className="mt-1 text-[11px] text-[#8293A5]">
                  Upload an image, video, document, or audio file to generate a
                  SHA-256 digest and attach it to this case.
                </p>
              </div>
            )}
          </section>

          {/* Live Crime Scene Image Analysis Records Linked to Case */}
          <section className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-5">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[rgba(110,150,180,0.14)] pb-3">
              <div className="flex items-center gap-2">
                <ScanSearch className="h-4 w-4 text-[#00C8E8]" />
                <h3 className="text-sm font-semibold uppercase tracking-wider text-[#D8E2EA]">
                  Image Analysis Records
                </h3>
                <span className="font-mono-tech rounded border border-[rgba(0,200,232,0.35)] bg-[#101D2B] px-2 py-0.5 text-[10px] text-[#00C8E8]">
                  {associatedAnalyses.length}{" "}
                  {associatedAnalyses.length === 1 ? "RECORD" : "RECORDS"}
                </span>
              </div>

              <Link
                to={`/image-analysis?caseId=${protoCaseKey}`}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[rgba(0,200,232,0.4)] bg-[#101D2B] px-3 py-1.5 text-xs font-medium text-[#00C8E8] hover:border-[#00C8E8]"
              >
                <ScanSearch className="h-3.5 w-3.5" />
                <span>Open Image Analysis</span>
              </Link>
            </div>

            {associatedAnalyses.length > 0 ? (
              <div className="mt-4 space-y-2.5">
                {associatedAnalyses.map((an) => (
                  <div
                    key={an.id}
                    className="flex flex-col gap-2 rounded-lg border border-[rgba(110,150,180,0.16)] bg-[#0B1018] p-3.5 sm:flex-row sm:items-center sm:justify-between"
                  >
                    <div className="min-w-0 space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono-tech text-xs font-semibold text-[#00C8E8]">
                          {an.id}
                        </span>
                        <span className="rounded border border-[rgba(0,200,232,0.35)] bg-[#101D2B] px-1.5 py-0.5 text-[10px] font-medium text-[#00C8E8]">
                          {an.reviewStatus}
                        </span>
                        {an.evidenceId && (
                          <Link
                            to={`/evidence/${an.evidenceId}`}
                            className="font-mono-tech text-[10px] text-[#7CB2FF] hover:underline"
                          >
                            {an.evidenceId}
                          </Link>
                        )}
                      </div>
                      <p className="truncate text-xs font-medium text-[#D8E2EA]">
                        {an.filename}
                      </p>
                      <p className="text-[11px] text-[#8293A5] line-clamp-1">
                        {an.reviewHistory?.[0]?.observations ||
                          "Simulated demo review recorded."}
                      </p>
                    </div>
                    <div className="shrink-0 text-left sm:text-right">
                      <p className="text-[11px] text-[#D8E2EA]">
                        {an.investigatorName}
                      </p>
                      <p className="font-mono-tech text-[10px] text-[#8293A5]">
                        {formatDateTime(an.updatedAt)}
                      </p>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="mt-4 rounded-lg border border-[rgba(110,150,180,0.14)] bg-[#0B1018] p-5 text-center">
                <p className="text-xs font-medium text-[#D8E2EA]">
                  No image analyses recorded for {caseRecord.caseCode} yet.
                </p>
                <p className="mt-1 text-[11px] text-[#8293A5]">
                  Open Crime Scene Image Analysis to run simulated triage or
                  record investigator observations for this case.
                </p>
              </div>
            )}
          </section>

          {/* Live CCTV Video Intelligence Records Linked to Case */}
          <section className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-5">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[rgba(110,150,180,0.14)] pb-3">
              <div className="flex items-center gap-2">
                <Video className="h-4 w-4 text-[#00C8E8]" />
                <h3 className="text-sm font-semibold uppercase tracking-wider text-[#D8E2EA]">
                  Video Intelligence Records
                </h3>
                <span className="font-mono-tech rounded border border-[rgba(0,200,232,0.35)] bg-[#101D2B] px-2 py-0.5 text-[10px] text-[#00C8E8]">
                  {associatedVideoAnalyses.length}{" "}
                  {associatedVideoAnalyses.length === 1 ? "RECORD" : "RECORDS"}
                </span>
              </div>

              <Link
                to={`/video-intelligence?caseId=${protoCaseKey}`}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[rgba(0,200,232,0.4)] bg-[#101D2B] px-3 py-1.5 text-xs font-medium text-[#00C8E8] hover:border-[#00C8E8]"
              >
                <Video className="h-3.5 w-3.5" />
                <span>Open Video Intelligence</span>
              </Link>
            </div>

            {associatedVideoAnalyses.length > 0 ? (
              <div className="mt-4 space-y-2.5">
                {associatedVideoAnalyses.map((vid) => (
                  <div
                    key={vid.id}
                    className="flex flex-col gap-2 rounded-lg border border-[rgba(110,150,180,0.16)] bg-[#0B1018] p-3.5 sm:flex-row sm:items-center sm:justify-between"
                  >
                    <div className="min-w-0 space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono-tech text-xs font-semibold text-[#00C8E8]">
                          {vid.id}
                        </span>
                        <span className="rounded border border-[rgba(0,200,232,0.35)] bg-[#101D2B] px-1.5 py-0.5 text-[10px] font-medium text-[#00C8E8]">
                          {vid.reviewStatus}
                        </span>
                        <span className="font-mono-tech text-[10px] text-[#8293A5]">
                          {vid.capturedFrames?.length || 0} frames •{" "}
                          {vid.events?.length || 0} events
                        </span>
                      </div>
                      <p className="truncate text-xs font-medium text-[#D8E2EA]">
                        {vid.filename}
                      </p>
                      <p className="text-[11px] text-[#8293A5] line-clamp-1">
                        {vid.reviewHistory?.[0]?.observations ||
                          "Simulated video analysis recorded."}
                      </p>
                    </div>
                    <div className="shrink-0 text-left sm:text-right">
                      <p className="text-[11px] text-[#D8E2EA]">
                        {vid.investigatorName}
                      </p>
                      <p className="font-mono-tech text-[10px] text-[#8293A5]">
                        {formatDateTime(vid.updatedAt)}
                      </p>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="mt-4 rounded-lg border border-[rgba(110,150,180,0.14)] bg-[#0B1018] p-5 text-center">
                <p className="text-xs font-medium text-[#D8E2EA]">
                  No video analyses recorded for {caseRecord.caseCode} yet.
                </p>
                <p className="mt-1 text-[11px] text-[#8293A5]">
                  Open CCTV Video Intelligence to inspect footage, extract
                  frames, and log timeline events for this case.
                </p>
              </div>
            )}
          </section>

          {/* Live Fingerprint Records Linked to Case */}
          <section className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-5">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[rgba(110,150,180,0.14)] pb-3">
              <div className="flex items-center gap-2">
                <Fingerprint className="h-4 w-4 text-[#00C8E8]" />
                <h3 className="text-sm font-semibold uppercase tracking-wider text-[#D8E2EA]">
                  Fingerprint Records
                </h3>
                <span className="font-mono-tech rounded border border-[rgba(0,200,232,0.35)] bg-[#101D2B] px-2 py-0.5 text-[10px] text-[#00C8E8]">
                  {associatedFingerprints.length}{" "}
                  {associatedFingerprints.length === 1 ? "RECORD" : "RECORDS"}
                </span>
              </div>

              <Link
                to={`/fingerprints/register?caseId=${protoCaseKey}`}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[rgba(0,200,232,0.4)] bg-[#101D2B] px-3 py-1.5 text-xs font-medium text-[#00C8E8] hover:border-[#00C8E8]"
              >
                <Fingerprint className="h-3.5 w-3.5" />
                <span>Register Fingerprint</span>
              </Link>
            </div>

            {associatedFingerprints.length > 0 ? (
              <div className="mt-4 space-y-2.5">
                {associatedFingerprints.map((fp) => (
                  <Link
                    key={fp.id}
                    to={`/fingerprints/${fp.id}`}
                    className="flex flex-col gap-2 rounded-lg border border-[rgba(110,150,180,0.16)] bg-[#0B1018] p-3.5 transition-colors hover:border-[rgba(0,200,232,0.45)] sm:flex-row sm:items-center sm:justify-between"
                  >
                    <div className="min-w-0 space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono-tech text-xs font-semibold text-[#00C8E8]">
                          {fp.id}
                        </span>
                        <span
                          className={`inline-flex items-center rounded border px-1.5 py-0.5 text-[10px] font-medium ${getFingerprintCategoryBadgeClass(
                            fp.category
                          )}`}
                        >
                          {fp.category}
                        </span>
                        <span
                          className={`inline-flex items-center rounded border px-1.5 py-0.5 text-[10px] font-medium ${getFingerprintStatusBadgeClass(
                            fp.status
                          )}`}
                        >
                          {fp.status}
                        </span>
                      </div>
                      <p className="truncate text-xs font-medium text-[#D8E2EA]">
                        {fp.originalFilename} — {fp.collectionLocation}
                      </p>
                    </div>
                    <div className="shrink-0 text-left sm:text-right">
                      <p className="text-[11px] text-[#D8E2EA]">
                        {fp.collectedBy}
                      </p>
                      <p className="font-mono-tech text-[10px] text-[#8293A5]">
                        {formatDateTime(fp.updatedAt)}
                      </p>
                    </div>
                  </Link>
                ))}
              </div>
            ) : (
              <div className="mt-4 rounded-lg border border-[rgba(110,150,180,0.14)] bg-[#0B1018] p-5 text-center">
                <p className="text-xs font-medium text-[#D8E2EA]">
                  No fingerprint records linked to {caseRecord.caseCode} yet.
                </p>
                <p className="mt-1 text-[11px] text-[#8293A5]">
                  Register a latent, patent, plastic, or rolled fingerprint for
                  manual visual examination.
                </p>
              </div>
            )}
          </section>

          {/* Linked DNA Records & Lab Reports Section */}
          <section className="rounded-lg border border-[#6E96B4]/20 bg-[#0D141E] p-5 shadow-panel">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Dna className="h-4 w-4 text-[#00C8E8]" />
                <h2 className="text-sm font-semibold text-[#D8E2EA]">
                  DNA Records &amp; Lab Reports ({associatedDnaRecords.length})
                </h2>
              </div>
              <Link
                to={`/dna-records/register?caseId=${protoCaseKey}`}
                className="inline-flex items-center gap-1.5 rounded-md border border-[#00C8E8]/40 bg-[#00C8E8]/10 px-2.5 py-1 text-[11px] font-medium text-[#00C8E8] transition hover:bg-[#00C8E8]/20"
              >
                <Plus className="h-3.5 w-3.5" />
                Register DNA Evidence
              </Link>
            </div>

            {associatedDnaRecords.length > 0 ? (
              <div className="mt-4 space-y-2.5">
                {associatedDnaRecords.map((dna) => (
                  <div
                    key={dna.id}
                    className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-[#6E96B4]/15 bg-[#0B1018] px-3.5 py-2.5 text-xs"
                  >
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono font-semibold text-[#00C8E8]">
                          {dna.id}
                        </span>
                        <span
                          className={`inline-flex rounded border px-1.5 py-0.5 text-[10px] font-medium ${getDnaSampleBadgeClass(
                            dna.sampleType
                          )}`}
                        >
                          {dna.sampleType}
                        </span>
                        <span
                          className={`inline-flex rounded border px-1.5 py-0.5 text-[10px] font-medium ${getDnaStatusBadgeClass(
                            dna.reportStatus
                          )}`}
                        >
                          {dna.reportStatus}
                        </span>
                      </div>
                      <p className="mt-1 truncate text-[11px] text-[#8293A5]">
                        {dna.laboratoryName} · Ref: {dna.laboratoryRefNumber || "Pending"} ·{" "}
                        {dna.evidenceId ? `Evidence ${dna.evidenceId}` : "No evidence linked"}
                      </p>
                    </div>
                    <Link
                      to={`/dna-records/${dna.id}`}
                      className="inline-flex items-center gap-1 rounded border border-[#6E96B4]/25 bg-[#0D141E] px-2.5 py-1 text-[11px] text-[#D8E2EA] transition hover:border-[#00C8E8]/50 hover:text-[#00C8E8]"
                    >
                      Open DNA Record
                    </Link>
                  </div>
                ))}
              </div>
            ) : (
              <div className="mt-4 rounded-md border border-dashed border-[#6E96B4]/20 bg-[#0B1018] px-4 py-5 text-center">
                <p className="text-xs font-medium text-[#D8E2EA]">
                  No DNA sample records linked to {caseRecord.caseCode} yet
                </p>
                <p className="mt-1 text-[11px] text-[#8293A5]">
                  Register biological sample metadata, upload accredited lab PDF
                  reports, or record manual DNA profiles.
                </p>
              </div>
            )}
          </section>

          {/* Evidence Correlation Engine Summary */}
          {correlationSummary && (
            <section className="rounded-lg border border-[#6E96B4]/20 bg-[#0D141E] p-5 shadow-panel">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Network className="h-4 w-4 text-[#00C8E8]" />
                  <h2 className="text-sm font-semibold text-[#D8E2EA]">
                    Evidence Correlation Summary (
                    {correlationSummary.potentialRelationships})
                  </h2>
                </div>
                <Link
                  to={`/correlation?caseId=${protoCaseKey}`}
                  className="inline-flex items-center gap-1.5 rounded-md border border-[#00C8E8]/40 bg-[#00C8E8]/10 px-2.5 py-1 text-[11px] font-medium text-[#00C8E8] transition hover:bg-[#00C8E8]/20"
                >
                  Open Correlation Engine
                </Link>
              </div>

              <div className="mt-3 grid grid-cols-3 gap-2.5 text-xs">
                <div className="rounded border border-[#6E96B4]/15 bg-[#0B1018] p-2.5">
                  <p className="text-[11px] text-[#8293A5]">Potential Links</p>
                  <p className="mt-0.5 font-mono text-base font-semibold text-[#00C8E8]">
                    {correlationSummary.potentialRelationships}
                  </p>
                </div>
                <div className="rounded border border-[#6E96B4]/15 bg-[#0B1018] p-2.5">
                  <p className="text-[11px] text-[#8293A5]">Pending Review</p>
                  <p className="mt-0.5 font-mono text-base font-semibold text-amber-300">
                    {correlationSummary.pendingReviews}
                  </p>
                </div>
                <div className="rounded border border-[#6E96B4]/15 bg-[#0B1018] p-2.5">
                  <p className="text-[11px] text-[#8293A5]">Verified Relevant</p>
                  <p className="mt-0.5 font-mono text-base font-semibold text-[#7CB2FF]">
                    {correlationSummary.verifiedRelationships}
                  </p>
                </div>
              </div>

              {(correlationSummary.relationships || []).length > 0 && (
                <div className="mt-3 space-y-2">
                  {correlationSummary.relationships.slice(0, 3).map((rel) => (
                    <div
                      key={rel.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded border border-[#6E96B4]/15 bg-[#0B1018] px-3 py-2 text-[11px]"
                    >
                      <span className="truncate text-[#D8E2EA]">
                        {rel.title}
                      </span>
                      <span
                        className={`inline-flex rounded border px-1.5 py-0.5 text-[10px] ${getCorrelationStatusBadgeClass(
                          rel.status
                        )}`}
                      >
                        {rel.status}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </section>
          )}

          {/* Investigation Tasks Section */}
          <section className="rounded-lg border border-[#6E96B4]/20 bg-[#0D141E] p-5 shadow-panel">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <ClipboardCheck className="h-4 w-4 text-[#00C8E8]" />
                <h2 className="text-sm font-semibold text-[#D8E2EA]">
                  Investigation Tasks ({associatedTasks.length})
                </h2>
              </div>
              <Link
                to={`/investigation-management?caseId=${protoCaseKey}`}
                className="inline-flex items-center gap-1.5 rounded-md border border-[#00C8E8]/40 bg-[#00C8E8]/10 px-2.5 py-1 text-[11px] font-medium text-[#00C8E8] transition hover:bg-[#00C8E8]/20"
              >
                Open Task Workspace
              </Link>
            </div>

            {associatedTasks.length > 0 ? (
              <div className="mt-3 space-y-2">
                {associatedTasks.slice(0, 4).map((task) => (
                  <div
                    key={task.id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-[#6E96B4]/15 bg-[#0B1018] px-3 py-2 text-xs"
                  >
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="font-mono text-[10px] text-[#00C8E8]">
                          {task.id}
                        </span>
                        <span
                          className={`inline-flex rounded border px-1.5 py-0.5 text-[10px] ${getTaskPriorityBadgeClass(
                            task.priority
                          )}`}
                        >
                          {task.priority}
                        </span>
                        <span
                          className={`inline-flex rounded border px-1.5 py-0.5 text-[10px] ${getTaskStatusBadgeClass(
                            task.status
                          )}`}
                        >
                          {task.status}
                        </span>
                        {isTaskOverdue(task) && (
                          <span className="rounded border border-red-500/40 bg-red-950/35 px-1.5 py-0.5 text-[10px] text-red-300">
                            Overdue
                          </span>
                        )}
                      </div>
                      <p className="mt-1 truncate text-[#D8E2EA]">
                        {task.title}
                      </p>
                    </div>
                    <span className="font-mono text-[10px] text-[#8293A5]">
                      {task.assignedTo}
                    </span>
                  </div>
                ))}
              </div>
            ) : (
              <p className="mt-3 text-xs text-[#8293A5]">
                No investigation tasks assigned to {caseRecord.caseCode} yet.
              </p>
            )}
          </section>

          {/* AI-Assisted Case Insights Summary */}
          {insightsSnapshot && (
            <section className="rounded-lg border border-[#6E96B4]/20 bg-[#0D141E] p-5 shadow-panel">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Cpu className="h-4 w-4 text-[#00C8E8]" />
                  <h2 className="text-sm font-semibold text-[#D8E2EA]">
                    AI-Assisted Case Insights (Rule-Based Prototype)
                  </h2>
                </div>
                <Link
                  to={`/case-insights?caseId=${protoCaseKey}`}
                  className="inline-flex items-center gap-1.5 rounded-md border border-[#00C8E8]/40 bg-[#00C8E8]/10 px-2.5 py-1 text-[11px] font-medium text-[#00C8E8] transition hover:bg-[#00C8E8]/20"
                >
                  Open Case Insights
                </Link>
              </div>

              <div className="mt-3 grid grid-cols-3 gap-2.5 text-xs">
                <div className="rounded border border-[#6E96B4]/15 bg-[#0B1018] p-2.5">
                  <p className="text-[11px] text-[#8293A5]">
                    Completeness Gaps
                  </p>
                  <p className="mt-0.5 font-mono text-base font-semibold text-amber-300">
                    {insightsSnapshot.completenessFindings.length}
                  </p>
                </div>
                <div className="rounded border border-[#6E96B4]/15 bg-[#0B1018] p-2.5">
                  <p className="text-[11px] text-[#8293A5]">
                    Suggested Actions
                  </p>
                  <p className="mt-0.5 font-mono text-base font-semibold text-[#00C8E8]">
                    {insightsSnapshot.suggestedActions.length}
                  </p>
                </div>
                <div className="rounded border border-[#6E96B4]/15 bg-[#0B1018] p-2.5">
                  <p className="text-[11px] text-[#8293A5]">Review Status</p>
                  <p className="mt-0.5 truncate text-xs font-semibold text-[#7CB2FF]">
                    {insightsSnapshot.reviewState.reviewStatus}
                  </p>
                </div>
              </div>
            </section>
          )}

          {/* Investigation Reports Section */}
          <section className="rounded-lg border border-[#6E96B4]/20 bg-[#0D141E] p-5 shadow-panel">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <FileText className="h-4 w-4 text-[#00C8E8]" />
                <h2 className="text-sm font-semibold text-[#D8E2EA]">
                  Investigation Reports ({associatedReports.length})
                </h2>
              </div>
              <Link
                to={`/reports/new?caseId=${protoCaseKey}`}
                className="inline-flex items-center gap-1.5 rounded-md border border-[#00C8E8]/40 bg-[#00C8E8]/10 px-2.5 py-1 text-[11px] font-medium text-[#00C8E8] transition hover:bg-[#00C8E8]/20"
              >
                <Plus className="h-3.5 w-3.5" />
                Create Report
              </Link>
            </div>

            {associatedReports.length > 0 ? (
              <div className="mt-4 space-y-2.5">
                {associatedReports.map((rpt) => (
                  <div
                    key={rpt.id}
                    className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-[#6E96B4]/15 bg-[#0B1018] px-3.5 py-2.5 text-xs"
                  >
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono font-semibold text-[#00C8E8]">
                          {rpt.id}
                        </span>
                        <span className="font-mono text-[10px] text-[#8293A5]">
                          v{rpt.version}
                        </span>
                        <span
                          className={`inline-flex rounded border px-1.5 py-0.5 text-[10px] font-medium ${getReportStatusBadgeClass(
                            rpt.status
                          )}`}
                        >
                          {rpt.status}
                        </span>
                      </div>
                      <p className="mt-1 font-medium text-[#D8E2EA]">
                        {rpt.title}
                      </p>
                      <p className="mt-0.5 text-[11px] text-[#8293A5]">
                        {rpt.category} · Prepared by: {rpt.preparedBy}
                      </p>
                    </div>

                    <Link
                      to={`/reports/${rpt.id}`}
                      className="inline-flex items-center rounded border border-[#6E96B4]/25 bg-[#0D141E] px-2.5 py-1 text-[11px] text-[#D8E2EA] hover:border-[#00C8E8]/50 hover:text-[#00C8E8]"
                    >
                      Open Report
                    </Link>
                  </div>
                ))}
              </div>
            ) : (
              <div className="mt-4 rounded-md border border-dashed border-[#6E96B4]/20 bg-[#0B1018] px-4 py-5 text-center">
                <p className="text-xs font-medium text-[#D8E2EA]">
                  No investigation reports compiled for {caseRecord.caseCode} yet
                </p>
                <p className="mt-1 text-[11px] text-[#8293A5]">
                  Launch the Report Generation Wizard to draft, review, and
                  export a forensic dossier.
                </p>
              </div>
            )}
          </section>

          {/* Structured Future Integration Modules */}
          <section className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-5">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[rgba(110,150,180,0.14)] pb-3">
              <div>
                <h3 className="text-sm font-semibold uppercase tracking-wider text-[#D8E2EA]">
                  Forensic Intelligence Modules
                </h3>
                <p className="mt-0.5 text-xs text-[#8293A5]">
                  Structured case attachments ready for upcoming ThirdEye
                  analysis modules
                </p>
              </div>
              <span className="font-mono-tech rounded border border-[rgba(110,150,180,0.25)] bg-[#101D2B] px-2 py-0.5 text-[10px] text-[#8293A5]">
                INTEGRATION SLOTS
              </span>
            </div>

            <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
              {FUTURE_MODULES.map((mod) => {
                const Icon = mod.icon;
                return (
                  <div
                    key={mod.id}
                    className="rounded-lg border border-[rgba(110,150,180,0.16)] bg-[#0B1018] p-4"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <Icon className="h-4 w-4 text-[#00C8E8]" />
                        <h4 className="text-xs font-semibold text-[#D8E2EA]">
                          {mod.title}
                        </h4>
                      </div>
                      <span className="font-mono-tech rounded border border-[rgba(110,150,180,0.22)] bg-[#101D2B] px-1.5 py-0.5 text-[9px] uppercase text-[#8293A5]">
                        {mod.note}
                      </span>
                    </div>
                    <p className="mt-2 text-xs text-[#8293A5] leading-relaxed">
                      {mod.description}
                    </p>
                  </div>
                );
              })}
            </div>
          </section>
        </div>

        {/* Investigation Timeline (Unified Cross-Module + Manual Events) */}
        <section
          aria-label="Investigation Timeline"
          className="xl:col-span-4 rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-5"
        >
          <div className="flex items-center justify-between gap-2 border-b border-[rgba(110,150,180,0.14)] pb-3">
            <div className="flex items-center gap-2">
              <History className="h-4 w-4 text-[#00C8E8]" />
              <h3 className="text-sm font-semibold text-[#D8E2EA]">
                Investigation Timeline
              </h3>
            </div>
            <Link
              to={`/investigation-management?caseId=${protoCaseKey}`}
              className="font-mono-tech text-[10px] text-[#00C8E8] hover:underline"
            >
              {unifiedCaseTimeline.length} EVENTS · MANAGE
            </Link>
          </div>

          <ol className="mt-4 max-h-[680px] space-y-4 overflow-y-auto pr-1">
            {unifiedCaseTimeline.map((evt, idx, arr) => {
              const isLast = idx === arr.length - 1;
              return (
                <li key={evt.id} className="relative flex gap-3">
                  {!isLast && (
                    <span
                      aria-hidden="true"
                      className="absolute left-[7px] top-4 bottom-[-16px] w-px bg-[rgba(110,150,180,0.2)]"
                    />
                  )}
                  <span
                    aria-hidden="true"
                    className={`relative z-10 mt-1 h-3.5 w-3.5 shrink-0 rounded-full border-2 bg-[#0B1018] ${
                      evt.originType === "MANUAL"
                        ? "border-amber-300"
                        : "border-[#00C8E8]"
                    }`}
                  />
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span
                        className={`inline-flex rounded border px-1.5 py-0.2 text-[9px] font-mono ${getTimelineOriginBadgeClass(
                          evt.originType
                        )}`}
                      >
                        {evt.originType === "MANUAL" ? "Manual" : "System"}
                      </span>
                      <span className="font-mono text-[9px] text-[#7CB2FF]">
                        {evt.category}
                      </span>
                    </div>
                    <p className="mt-1 text-xs font-medium text-[#D8E2EA]">
                      {evt.title}
                    </p>
                    <p className="mt-0.5 text-[11px] text-[#8293A5]">
                      {evt.description}
                    </p>
                    <p className="mt-1 font-mono-tech text-[10px] text-[#8293A5]">
                      {formatDateTime(evt.timestamp)} · {evt.investigator}
                    </p>
                  </div>
                </li>
              );
            })}
          </ol>
        </section>
      </div>

      {/* Delete Confirmation Modal */}
      <DeleteCaseModal
        caseRecord={deleteOpen ? caseRecord : null}
        deleting={deleting}
        error={deleteError}
        onConfirm={handleConfirmDelete}
        onCancel={() => {
          if (!deleting) {
            setDeleteOpen(false);
            setDeleteError("");
          }
        }}
      />
    </div>
  );
}
