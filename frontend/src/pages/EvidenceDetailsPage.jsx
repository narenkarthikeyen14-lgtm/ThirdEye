import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import {
  AlertTriangle,
  ArrowLeft,
  Check,
  Copy,
  Download,
  FileText,
  Fingerprint,
  History,
  Info,
  Pencil,
  ScanSearch,
  ShieldAlert,
  ShieldCheck,
  Trash2,
  Video,
} from "lucide-react";
import { getCaseById } from "../services/caseService";
import { formatFileSize } from "../services/evidenceHash";
import {
  EVIDENCE_STATUSES,
  archiveEvidence,
  downloadEvidence,
  getEvidenceById,
  getEvidenceCustodyHistory,
  updateEvidence,
  verifyEvidenceIntegrity,
} from "../services/evidenceService";
import { Dna } from "lucide-react";
import { getFingerprintRecordsByEvidenceId } from "../services/fingerprintService";
import { getDnaRecordsByEvidenceId } from "../services/dnaService";
import {
  getFingerprintCategoryBadgeClass,
  getFingerprintStatusBadgeClass,
} from "../components/fingerprint/fingerprintBadges";
import {
  getDnaSampleBadgeClass,
  getDnaStatusBadgeClass,
} from "../components/dna/dnaBadges";
import { formatDateTime } from "../components/cases/caseBadges";
import EvidenceTypeIcon from "../components/evidence/EvidenceTypeIcon";
import {
  getEvidenceStatusBadgeClass,
  getEvidenceTypeBadgeClass,
} from "../components/evidence/evidenceBadges";
import DeleteEvidenceModal from "../components/evidence/DeleteEvidenceModal";
import { useAuth } from "../context/AuthContext";
import { canPerformWriteAction } from "../utils/permissions";

/**
 * Evidence Details page showing cryptographic SHA-256 integrity, backend
 * integrity verification, authenticated download & preview, editable metadata,
 * and append-only Chain-of-Custody history.
 */
export default function EvidenceDetailsPage() {
  const { evidenceId } = useParams();
  const navigate = useNavigate();
  const { user, hasPermission } = useAuth();
  const canUpdateEvidence = canPerformWriteAction(user, hasPermission, "evidence:update");
  const location = useLocation();

  const [record, setRecord] = useState(null);
  const [caseCodeLabel, setCaseCodeLabel] = useState("");
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [reloadTick, setReloadTick] = useState(0);

  const [previewUrl, setPreviewUrl] = useState("");
  const [textPreview, setTextPreview] = useState("");
  const [loadingPreview, setLoadingPreview] = useState(false);
  const [previewError, setPreviewError] = useState("");
  const previewUrlRef = useRef("");

  const [verifying, setVerifying] = useState(false);
  const [verificationResult, setVerificationResult] = useState(null);
  const [verifyError, setVerifyError] = useState("");

  const [downloading, setDownloading] = useState(false);
  const [updatingStatus, setUpdatingStatus] = useState(false);
  const [savingMeta, setSavingMeta] = useState(false);
  const [metaError, setMetaError] = useState("");
  const [actionError, setActionError] = useState("");

  const [copiedHash, setCopiedHash] = useState(false);
  const [feedback, setFeedback] = useState(location.state?.feedback || "");
  const [duplicateWarning, setDuplicateWarning] = useState(
    location.state?.duplicateWarning || null
  );
  const [editingMeta, setEditingMeta] = useState(false);
  const [editName, setEditName] = useState("");
  const [editLocation, setEditLocation] = useState("");
  const [editDescription, setEditDescription] = useState("");
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState("");

  const evidenceUuid = record?.id || "";
  const caseUuid = record?.caseId || "";

  const [linkedFingerprints, setLinkedFingerprints] = useState([]);
  const [linkedDnaRecords, setLinkedDnaRecords] = useState([]);

  useEffect(() => {
    const evId = record?.id;
    if (!evId) return undefined;
    let active = true;
    Promise.allSettled([
      getFingerprintRecordsByEvidenceId(evId),
      getDnaRecordsByEvidenceId(evId),
    ]).then(([fpRes, dnaRes]) => {
      if (!active) return;
      setLinkedFingerprints(
        fpRes.status === "fulfilled" && Array.isArray(fpRes.value)
          ? fpRes.value
          : []
      );
      setLinkedDnaRecords(
        dnaRes.status === "fulfilled" && Array.isArray(dnaRes.value)
          ? dnaRes.value
          : []
      );
    });
    return () => {
      active = false;
    };
  }, [record?.id]);

  const revokePreviewUrl = useCallback(() => {
    if (previewUrlRef.current) {
      URL.revokeObjectURL(previewUrlRef.current);
      previewUrlRef.current = "";
    }
    setPreviewUrl("");
  }, []);

  const loadAuthenticatedPreview = useCallback(
    async (targetRecord) => {
      if (!targetRecord) return;
      setLoadingPreview(true);
      setPreviewError("");
      try {
        const { blob } = await downloadEvidence(
          targetRecord.id,
          targetRecord.originalFilename
        );
        const ext = (targetRecord.fileExtension || "").toLowerCase();
        if (ext === "txt") {
          const text = await blob.text();
          setTextPreview(text.slice(0, 8000));
        } else {
          revokePreviewUrl();
          const url = URL.createObjectURL(blob);
          previewUrlRef.current = url;
          setPreviewUrl(url);
        }
      } catch (err) {
        setPreviewError(
          err?.message || "Failed to load authenticated preview."
        );
      } finally {
        setLoadingPreview(false);
      }
    },
    [revokePreviewUrl]
  );

  useEffect(() => {
    return () => {
      if (previewUrlRef.current) {
        URL.revokeObjectURL(previewUrlRef.current);
        previewUrlRef.current = "";
      }
    };
  }, []);

  useEffect(() => {
    let active = true;

    Promise.resolve()
      .then(() => {
        if (!active) return null;
        setLoading(true);
        setLoadError("");
        revokePreviewUrl();
        setTextPreview("");
        setPreviewError("");
        setVerificationResult(null);
        setVerifyError("");
        return getEvidenceById(evidenceId);
      })
      .then((detail) => {
        if (!active || !detail) return;
        setRecord(detail);
        setEditName(detail.evidenceName || "");
        setEditLocation(detail.collectionLocation || "");
        setEditDescription(detail.description || "");
        if (detail.duplicateWarning) {
          setDuplicateWarning(detail.duplicateWarning);
        }

        if (detail.caseId) {
          getCaseById(detail.caseId)
            .then((c) => {
              if (active && c?.caseCode) {
                setCaseCodeLabel(c.caseCode);
              }
            })
            .catch(() => {
              // Non-blocking: UUID fallback remains in badge
            });
        }

        const ext = (detail.fileExtension || "").toLowerCase();
        const isSmallAutoPreview =
          (detail.evidenceType === "Image" || ext === "txt") &&
          detail.fileSize <= 10 * 1024 * 1024;
        if (isSmallAutoPreview) {
          loadAuthenticatedPreview(detail);
        }
      })
      .catch((err) => {
        if (!active) return;
        setRecord(null);
        setLoadError(
          err?.message || "Failed to load evidence record from the backend."
        );
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [evidenceId, reloadTick, loadAuthenticatedPreview, revokePreviewUrl]);

  const refreshCustody = async (targetId) => {
    try {
      const custodyPage = await getEvidenceCustodyHistory(targetId, {
        page: 1,
        pageSize: 50,
      });
      setRecord((prev) =>
        prev
          ? {
              ...prev,
              custodyEvents: custodyPage.items,
              custodyHistory: custodyPage.items,
            }
          : prev
      );
    } catch {
      // Ignore non-critical refresh failure
    }
  };

  if (loading) {
    return (
      <div className="mx-auto max-w-xl rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-6 text-center text-xs text-[#8293A5]">
        Loading evidence record...
      </div>
    );
  }

  if (loadError || !record) {
    return (
      <div className="mx-auto max-w-xl rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-6 text-center space-y-3">
        <h2 className="text-lg font-semibold text-[#D8E2EA]">
          {loadError ? "Unable to Load Evidence Record" : "Evidence Record Not Found"}
        </h2>
        <p className="text-xs text-[#8293A5]">
          {loadError || (
            <>
              No active evidence record matches{" "}
              <span className="font-mono-tech text-[#00C8E8]">{evidenceId}</span>.
            </>
          )}
        </p>
        <div className="flex flex-wrap items-center justify-center gap-2.5 pt-2">
          {loadError && (
            <button
              type="button"
              onClick={() => setReloadTick((n) => n + 1)}
              className="rounded-lg border border-[rgba(110,150,180,0.25)] bg-[#0B1018] px-4 py-2 text-xs font-medium text-[#D8E2EA] hover:border-[#00C8E8]/50 cursor-pointer"
            >
              Retry
            </button>
          )}
          <Link
            to="/evidence"
            className="te-btn-primary inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            <span>Back to Evidence Repository</span>
          </Link>
        </div>
      </div>
    );
  }

  const handleCopyHash = async () => {
    try {
      await navigator.clipboard.writeText(record.sha256);
      setCopiedHash(true);
      window.setTimeout(() => setCopiedHash(false), 1800);
    } catch {
      // Clipboard unavailable
    }
  };

  const handleDownloadOriginal = async () => {
    if (downloading) return;
    setDownloading(true);
    setActionError("");
    try {
      const { blob, filename } = await downloadEvidence(
        record.id,
        record.originalFilename
      );
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = filename || record.originalFilename;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);

      setFeedback(
        `Downloaded unmodified original "${filename || record.originalFilename}". Download logged in Chain of Custody.`
      );
      await refreshCustody(record.id);
    } catch (err) {
      setActionError(
        err?.message || "Failed to download original evidence file."
      );
    } finally {
      setDownloading(false);
    }
  };

  const handleVerifyIntegrity = async () => {
    if (verifying) return;
    setVerifying(true);
    setVerifyError("");
    try {
      const res = await verifyEvidenceIntegrity(record.id);
      setVerificationResult(res);
      await refreshCustody(record.id);
    } catch (err) {
      setVerifyError(
        err?.message || "Failed to verify evidence integrity on backend."
      );
    } finally {
      setVerifying(false);
    }
  };

  const handleStatusChange = async (nextStatus) => {
    if (updatingStatus || nextStatus === record.status) return;
    setUpdatingStatus(true);
    setActionError("");
    try {
      const updated = await updateEvidence(record.id, { status: nextStatus });
      setRecord((prev) =>
        prev
          ? {
              ...prev,
              ...updated,
              custodyEvents: prev.custodyEvents,
              custodyHistory: prev.custodyHistory,
            }
          : updated
      );
      setFeedback(`Evidence status updated to "${nextStatus}".`);
      await refreshCustody(record.id);
    } catch (err) {
      setActionError(err?.message || "Failed to update evidence status.");
    } finally {
      setUpdatingStatus(false);
    }
  };

  const handleSaveMetadata = async (e) => {
    e.preventDefault();
    if (savingMeta) return;
    setSavingMeta(true);
    setMetaError("");
    try {
      const updated = await updateEvidence(record.id, {
        evidenceName: editName.trim(),
        collectionLocation: editLocation.trim(),
        description: editDescription.trim(),
      });
      setRecord((prev) =>
        prev
          ? {
              ...prev,
              ...updated,
              custodyEvents: prev.custodyEvents,
              custodyHistory: prev.custodyHistory,
            }
          : updated
      );
      setEditingMeta(false);
      setFeedback(
        "Evidence metadata updated; original file & SHA-256 preserved."
      );
      await refreshCustody(record.id);
    } catch (err) {
      setMetaError(err?.message || "Failed to update evidence metadata.");
    } finally {
      setSavingMeta(false);
    }
  };

  const handleConfirmDelete = async () => {
    if (deleting) return;
    setDeleting(true);
    setDeleteError("");
    try {
      await archiveEvidence(record.id);
      navigate("/evidence", { replace: true });
    } catch (err) {
      setDeleteError(
        err?.message || "Failed to archive this evidence record."
      );
    } finally {
      setDeleting(false);
    }
  };

  const displayCode = record.evidenceCode || record.id;
  const uploaderLabel =
    record.uploadedByActor?.fullName ||
    record.uploadedByActor?.email ||
    record.uploadedBy ||
    "Unknown";
  const custodyList = record.custodyEvents || record.custodyHistory || [];

  return (
    <div className="space-y-5">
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

      {duplicateWarning && (
        <div
          role="status"
          className="flex items-start justify-between gap-3 rounded-xl border border-amber-500/40 bg-amber-950/25 px-4 py-3 text-xs text-amber-200"
        >
          <div className="flex items-start gap-2">
            <AlertTriangle className="h-4 w-4 shrink-0 text-amber-400 mt-0.5" />
            <div>
              <p className="font-semibold text-amber-200">
                Duplicate Content Notice
              </p>
              <p className="mt-0.5 text-amber-200/85">
                {typeof duplicateWarning === "string"
                  ? duplicateWarning
                  : duplicateWarning.message ||
                    "Identical SHA-256 content already exists in an accessible evidence record. Both records remain preserved with separate Evidence IDs."}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setDuplicateWarning(null)}
            className="font-mono-tech shrink-0 text-[10px] uppercase text-amber-300 hover:underline cursor-pointer"
          >
            Dismiss
          </button>
        </div>
      )}

      {actionError && (
        <div
          role="alert"
          className="flex items-center justify-between gap-3 rounded-xl border border-red-500/40 bg-red-950/30 px-4 py-2.5 text-xs text-red-300"
        >
          <div className="flex items-center gap-2">
            <ShieldAlert className="h-4 w-4 shrink-0" />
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

      {/* Header */}
      <div className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-5 sm:p-6">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
          <div className="space-y-2">
            <Link
              to="/evidence"
              className="inline-flex items-center gap-1.5 text-xs font-medium text-[#00C8E8] hover:underline"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              <span>Back to Evidence Repository</span>
            </Link>

            <div className="flex flex-wrap items-center gap-2 pt-1">
              <span className="font-mono-tech rounded border border-[rgba(0,200,232,0.4)] bg-[#101D2B] px-2.5 py-1 text-xs font-semibold text-[#00C8E8]">
                {displayCode}
              </span>
              <span
                className={`inline-flex items-center gap-1.5 rounded border px-2.5 py-1 text-xs font-medium ${getEvidenceTypeBadgeClass(
                  record.evidenceType
                )}`}
              >
                <EvidenceTypeIcon
                  evidenceType={record.evidenceType}
                  className="h-3.5 w-3.5"
                />
                <span>{record.evidenceType}</span>
              </span>
              <span
                className={`inline-flex items-center rounded border px-2.5 py-1 text-xs font-medium ${getEvidenceStatusBadgeClass(
                  record.status
                )}`}
              >
                {record.status}
              </span>
              <Link
                to={`/cases/${record.caseId}`}
                className="font-mono-tech rounded border border-[#267BFF]/40 bg-[#267BFF]/15 px-2.5 py-1 text-xs text-[#7CB2FF] hover:border-[#00C8E8] hover:text-[#00C8E8]"
              >
                Case: {caseCodeLabel || record.caseId}
              </Link>
            </div>

            <h2 className="text-xl sm:text-2xl font-semibold text-[#D8E2EA]">
              {record.evidenceName}
            </h2>
            <p className="font-mono-tech text-xs text-[#8293A5]">
              Original Filename: {record.originalFilename}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <div className="flex items-center gap-2">
              <label
                htmlFor="evidence-status-select"
                className="text-[11px] font-medium text-[#8293A5]"
              >
                Status:
              </label>
              <select
                id="evidence-status-select"
                value={record.status}
                disabled={updatingStatus}
                onChange={(e) => handleStatusChange(e.target.value)}
                className="te-input px-2.5 py-1.5 text-xs cursor-pointer disabled:opacity-60"
              >
                {EVIDENCE_STATUSES.map((st) => (
                  <option key={st} value={st} className="bg-[#0B1018]">
                    {st}
                  </option>
                ))}
              </select>
            </div>

            {record.evidenceType === "Image" && (
              <Link
                to={`/image-analysis?evidenceId=${encodeURIComponent(evidenceUuid)}`}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[rgba(0,200,232,0.45)] bg-[#101D2B] px-3.5 py-2 text-xs font-semibold text-[#00C8E8] transition-colors hover:border-[#00C8E8]"
              >
                <ScanSearch className="h-3.5 w-3.5" />
                <span>Open in Image Analysis</span>
              </Link>
            )}

            {record.evidenceType === "Video" && (
              <Link
                to={`/video-intelligence?evidenceId=${encodeURIComponent(evidenceUuid)}`}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[rgba(0,200,232,0.45)] bg-[#101D2B] px-3.5 py-2 text-xs font-semibold text-[#00C8E8] transition-colors hover:border-[#00C8E8]"
              >
                <Video className="h-3.5 w-3.5" />
                <span>Open in Video Intelligence</span>
              </Link>
            )}

            <button
              type="button"
              onClick={handleDownloadOriginal}
              disabled={downloading}
              className="te-btn-primary inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-semibold disabled:opacity-50 cursor-pointer"
            >
              <Download className="h-3.5 w-3.5" />
              <span>
                {downloading ? "Downloading..." : "Download Original"}
              </span>
            </button>

            {canUpdateEvidence && (
              <button
                type="button"
                onClick={() => {
                  setDeleteError("");
                  setDeleteOpen(true);
                }}
                className="inline-flex items-center gap-1.5 rounded-lg border border-red-500/40 bg-red-950/30 px-3 py-2 text-xs font-medium text-red-300 hover:bg-red-950/50 cursor-pointer"
              >
                <Trash2 className="h-3.5 w-3.5" />
                <span>Archive</span>
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Main Content Grid */}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12 items-start">
        <div className="xl:col-span-7 space-y-5">
          {/* File Integrity & Metadata */}
          <section className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[rgba(110,150,180,0.14)] pb-3">
              <div className="flex items-center gap-2">
                <ShieldCheck className="h-4 w-4 text-[#00C8E8]" />
                <h3 className="text-sm font-semibold uppercase tracking-wider text-[#D8E2EA]">
                  File Integrity &amp; Metadata
                </h3>
              </div>

              {canUpdateEvidence && (
                <button
                  type="button"
                  onClick={() => setEditingMeta((prev) => !prev)}
                  className="inline-flex items-center gap-1 rounded border border-[rgba(110,150,180,0.25)] bg-[#0B1018] px-2.5 py-1 text-[11px] font-medium text-[#00C8E8] hover:border-[#00C8E8]/60 cursor-pointer"
                >
                  <Pencil className="h-3 w-3" />
                  <span>{editingMeta ? "Cancel Edit" : "Edit Metadata"}</span>
                </button>
              )}
            </div>

            {/* SHA-256 Digest Block & Backend Integrity Verification */}
            <div className="rounded-lg border border-[rgba(0,200,232,0.3)] bg-[#0B1018] p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-xs font-semibold text-[#D8E2EA]">
                  Original SHA-256 Hash
                </span>
                <div className="flex flex-wrap items-center gap-2">
                  {verificationResult?.integrityStatus === "VERIFIED" && (
                    <span className="font-mono-tech rounded border border-emerald-500/40 bg-emerald-950/30 px-2 py-0.5 text-[10px] text-emerald-300">
                      VERIFIED
                    </span>
                  )}
                  {verificationResult?.integrityStatus === "MISMATCH" && (
                    <span className="font-mono-tech rounded border border-red-500/50 bg-red-950/40 px-2 py-0.5 text-[10px] text-red-300">
                      MISMATCH
                    </span>
                  )}
                  {verificationResult?.integrityStatus === "MISSING" && (
                    <span className="font-mono-tech rounded border border-amber-500/50 bg-amber-950/40 px-2 py-0.5 text-[10px] text-amber-300">
                      MISSING
                    </span>
                  )}
                  <button
                    type="button"
                    onClick={handleVerifyIntegrity}
                    disabled={verifying}
                    className="inline-flex items-center gap-1 rounded border border-[rgba(0,200,232,0.45)] bg-[#101D2B] px-2.5 py-0.5 text-[11px] font-medium text-[#00C8E8] hover:border-[#00C8E8] disabled:opacity-50 cursor-pointer"
                  >
                    <ShieldCheck className="h-3 w-3" />
                    <span>
                      {verifying ? "Verifying..." : "Verify Integrity"}
                    </span>
                  </button>
                  <button
                    type="button"
                    onClick={handleCopyHash}
                    className="inline-flex items-center gap-1 rounded border border-[rgba(110,150,180,0.24)] bg-[#0D141E] px-2 py-0.5 text-[11px] text-[#D8E2EA] hover:border-[#00C8E8]/50 cursor-pointer"
                  >
                    {copiedHash ? (
                      <>
                        <Check className="h-3 w-3 text-[#00C8E8]" />
                        <span>Copied</span>
                      </>
                    ) : (
                      <>
                        <Copy className="h-3 w-3" />
                        <span>Copy</span>
                      </>
                    )}
                  </button>
                </div>
              </div>

              <p className="font-mono-tech break-all text-xs text-[#00C8E8]">
                {record.sha256}
              </p>

              {verifyError && (
                <p
                  role="alert"
                  className="rounded border border-red-500/40 bg-red-950/30 px-2.5 py-1.5 text-[11px] text-red-300"
                >
                  {verifyError}
                </p>
              )}

              {verificationResult && (
                <div
                  className={`rounded border px-3 py-2 text-[11px] leading-relaxed ${
                    verificationResult.integrityStatus === "VERIFIED"
                      ? "border-emerald-500/35 bg-emerald-950/20 text-emerald-200"
                      : verificationResult.integrityStatus === "MISMATCH"
                      ? "border-red-500/40 bg-red-950/30 text-red-200"
                      : "border-amber-500/40 bg-amber-950/30 text-amber-200"
                  }`}
                >
                  {verificationResult.integrityStatus === "VERIFIED" && (
                    <p>
                      Vault verification passed at{" "}
                      {formatDateTime(verificationResult.verifiedAt)}. Computed
                      SHA-256 matches the original sealed digest.
                    </p>
                  )}
                  {verificationResult.integrityStatus === "MISMATCH" && (
                    <p>
                      File-integrity discrepancy detected requiring
                      investigation: computed SHA-256 (
                      <span className="font-mono-tech break-all">
                        {verificationResult.computedSha256 || "unavailable"}
                      </span>
                      ) does not match the recorded digest. A hash mismatch
                      alone does not automatically prove tampering and must be
                      reviewed through forensic investigation.
                    </p>
                  )}
                  {verificationResult.integrityStatus === "MISSING" && (
                    <p>
                      The stored binary object was not found in the Evidence
                      Vault at verification time. Escalate to the vault
                      administrator and review chain of custody.
                    </p>
                  )}
                </div>
              )}

              <p className="text-[11px] text-[#8293A5] leading-relaxed">
                A matching SHA-256 hash indicates that the stored file bytes are
                identical to the originally hashed upload. It does not by itself
                establish authenticity, truthfulness, or lawful collection.
              </p>
            </div>

            {editingMeta ? (
              <form
                onSubmit={handleSaveMetadata}
                className="space-y-3 rounded-lg border border-[rgba(110,150,180,0.2)] bg-[#0B1018] p-4"
              >
                <div className="space-y-1">
                  <label
                    htmlFor="edit-ev-name"
                    className="block text-xs font-medium text-[#D8E2EA]"
                  >
                    Evidence Name
                  </label>
                  <input
                    id="edit-ev-name"
                    type="text"
                    required
                    value={editName}
                    onChange={(e) => setEditName(e.target.value)}
                    className="te-input w-full px-3 py-2 text-xs"
                  />
                </div>
                <div className="space-y-1">
                  <label
                    htmlFor="edit-ev-loc"
                    className="block text-xs font-medium text-[#D8E2EA]"
                  >
                    Collection Location
                  </label>
                  <input
                    id="edit-ev-loc"
                    type="text"
                    required
                    value={editLocation}
                    onChange={(e) => setEditLocation(e.target.value)}
                    className="te-input w-full px-3 py-2 text-xs"
                  />
                </div>
                <div className="space-y-1">
                  <label
                    htmlFor="edit-ev-desc"
                    className="block text-xs font-medium text-[#D8E2EA]"
                  >
                    Description
                  </label>
                  <textarea
                    id="edit-ev-desc"
                    rows={3}
                    required
                    value={editDescription}
                    onChange={(e) => setEditDescription(e.target.value)}
                    className="te-input w-full px-3 py-2 text-xs"
                  />
                </div>
                {metaError && (
                  <p
                    role="alert"
                    className="rounded border border-red-500/40 bg-red-950/30 px-2.5 py-1.5 text-xs text-red-300"
                  >
                    {metaError}
                  </p>
                )}
                <div className="flex justify-end gap-2">
                  <button
                    type="submit"
                    disabled={savingMeta}
                    className="te-btn-primary px-3.5 py-1.5 text-xs font-semibold disabled:opacity-60 cursor-pointer"
                  >
                    {savingMeta ? "Saving..." : "Save Metadata"}
                  </button>
                </div>
              </form>
            ) : (
              <dl className="grid grid-cols-1 gap-3 sm:grid-cols-2 text-xs">
                <div className="rounded-lg border border-[rgba(110,150,180,0.14)] bg-[#0B1018] p-3">
                  <dt className="text-[#8293A5]">File Size</dt>
                  <dd className="font-mono-tech mt-1 text-[#D8E2EA]">
                    {formatFileSize(record.fileSize)} (
                    {record.fileSize.toLocaleString()} bytes)
                  </dd>
                </div>
                <div className="rounded-lg border border-[rgba(110,150,180,0.14)] bg-[#0B1018] p-3">
                  <dt className="text-[#8293A5]">File Format / MIME</dt>
                  <dd className="font-mono-tech mt-1 text-[#D8E2EA]">
                    .{record.fileExtension} ({record.mimeType})
                  </dd>
                </div>
                <div className="rounded-lg border border-[rgba(110,150,180,0.14)] bg-[#0B1018] p-3">
                  <dt className="text-[#8293A5]">Collection Location</dt>
                  <dd className="mt-1 text-[#D8E2EA]">
                    {record.collectionLocation}
                  </dd>
                </div>
                <div className="rounded-lg border border-[rgba(110,150,180,0.14)] bg-[#0B1018] p-3">
                  <dt className="text-[#8293A5]">Collection Date &amp; Time</dt>
                  <dd className="font-mono-tech mt-1 text-[#D8E2EA]">
                    {formatDateTime(record.collectionDateTime)}
                  </dd>
                </div>
                <div className="rounded-lg border border-[rgba(110,150,180,0.14)] bg-[#0B1018] p-3">
                  <dt className="text-[#8293A5]">Uploaded By</dt>
                  <dd className="mt-1 text-[#D8E2EA]">{uploaderLabel}</dd>
                </div>
                <div className="rounded-lg border border-[rgba(110,150,180,0.14)] bg-[#0B1018] p-3">
                  <dt className="text-[#8293A5]">Upload Timestamp</dt>
                  <dd className="font-mono-tech mt-1 text-[#D8E2EA]">
                    {formatDateTime(record.uploadedAt)}
                  </dd>
                </div>
                <div className="rounded-lg border border-[rgba(110,150,180,0.14)] bg-[#0B1018] p-3 sm:col-span-2">
                  <dt className="text-[#8293A5]">Description</dt>
                  <dd className="mt-1.5 text-sm text-[#D8E2EA] leading-relaxed whitespace-pre-line">
                    {record.description}
                  </dd>
                </div>
              </dl>
            )}
          </section>

          {/* Safe Evidence Preview */}
          <section className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-5">
            <div className="flex items-center justify-between gap-2 border-b border-[rgba(110,150,180,0.14)] pb-3">
              <h3 className="text-sm font-semibold uppercase tracking-wider text-[#D8E2EA]">
                Safe Read-Only Preview
              </h3>
              <span className="font-mono-tech text-[10px] text-[#8293A5]">
                ORIGINAL UNMODIFIED COPY
              </span>
            </div>

            <div className="mt-4 rounded-lg border border-[rgba(110,150,180,0.16)] bg-[#050608] p-4">
              {loadingPreview ? (
                <p className="text-xs text-[#8293A5] text-center py-6">
                  Fetching authenticated preview from Evidence Vault...
                </p>
              ) : previewError ? (
                <p className="text-xs text-red-300 text-center py-6">
                  {previewError}
                </p>
              ) : record.evidenceType === "Image" && previewUrl ? (
                <img
                  src={previewUrl}
                  alt={record.evidenceName}
                  className="max-h-96 w-auto mx-auto rounded border border-[rgba(110,150,180,0.18)] object-contain"
                />
              ) : record.evidenceType === "Video" && previewUrl ? (
                <video
                  controls
                  preload="metadata"
                  src={previewUrl}
                  className="max-h-96 w-full rounded bg-black"
                />
              ) : record.evidenceType === "Audio" && previewUrl ? (
                <audio controls preload="metadata" src={previewUrl} className="w-full" />
              ) : record.fileExtension === "txt" && textPreview ? (
                <pre className="max-h-80 overflow-auto font-mono-tech text-xs text-[#D8E2EA] whitespace-pre-wrap break-words">
                  {textPreview}
                </pre>
              ) : (record.evidenceType === "Image" ||
                  record.evidenceType === "Video" ||
                  record.evidenceType === "Audio" ||
                  record.fileExtension === "txt") ? (
                <div className="py-6 text-center space-y-3">
                  <p className="text-xs text-[#8293A5]">
                    Authenticated media preview is loaded on demand to avoid
                    unnecessary large transfers.
                  </p>
                  <button
                    type="button"
                    onClick={() => loadAuthenticatedPreview(record)}
                    className="rounded-lg border border-[rgba(0,200,232,0.45)] bg-[#101D2B] px-3.5 py-1.5 text-xs font-semibold text-[#00C8E8] hover:border-[#00C8E8] cursor-pointer"
                  >
                    Load Authenticated Preview
                  </button>
                </div>
              ) : (
                <div className="py-6 text-center space-y-2">
                  <FileText className="h-8 w-8 text-[#00C8E8] mx-auto" />
                  <p className="text-xs font-medium text-[#D8E2EA]">
                    Safe Sandbox Notice: .{record.fileExtension?.toUpperCase()}{" "}
                    files are not rendered as HTML or executed in-browser.
                  </p>
                  <p className="text-[11px] text-[#8293A5]">
                    Use &ldquo;Download Original&rdquo; above to export the
                    unmodified file for offline forensic inspection.
                  </p>
                </div>
              )}
            </div>
          </section>

          {/* Linked Fingerprint Examination Records */}
          <section className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-5">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[rgba(110,150,180,0.14)] pb-3">
              <div className="flex items-center gap-2">
                <Fingerprint className="h-4 w-4 text-[#00C8E8]" />
                <h3 className="text-sm font-semibold uppercase tracking-wider text-[#D8E2EA]">
                  Fingerprint Examination Records
                </h3>
              </div>
              {record.evidenceType === "Image" && (
                <Link
                  to={`/fingerprints/register?evidenceId=${encodeURIComponent(evidenceUuid)}&caseId=${encodeURIComponent(caseUuid)}`}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[rgba(0,200,232,0.4)] bg-[#101D2B] px-3 py-1 text-xs font-medium text-[#00C8E8] hover:border-[#00C8E8]"
                >
                  <Fingerprint className="h-3.5 w-3.5" />
                  <span>Register Fingerprint</span>
                </Link>
              )}
            </div>

            {linkedFingerprints.length > 0 ? (
              <div className="mt-3 space-y-2">
                {linkedFingerprints.map((fp) => (
                  <Link
                    key={fp.id}
                    to={`/fingerprints/${fp.id}`}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[rgba(110,150,180,0.16)] bg-[#0B1018] p-3 text-xs hover:border-[#00C8E8]/50"
                  >
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono-tech font-semibold text-[#00C8E8]">
                        {fp.id}
                      </span>
                      <span
                        className={`rounded border px-1.5 py-0.5 text-[10px] ${getFingerprintCategoryBadgeClass(
                          fp.category
                        )}`}
                      >
                        {fp.category}
                      </span>
                      <span className="text-[#D8E2EA]">
                        {fp.collectionLocation}
                      </span>
                    </div>
                    <span
                      className={`rounded border px-1.5 py-0.5 text-[10px] font-medium ${getFingerprintStatusBadgeClass(
                        fp.status
                      )}`}
                    >
                      {fp.status}
                    </span>
                  </Link>
                ))}
              </div>
            ) : (
              <p className="mt-3 text-xs text-[#8293A5]">
                No fingerprint examination records linked to {displayCode} yet.
              </p>
            )}
          </section>

          {/* Linked DNA Records & Laboratory Reports */}
          <section className="rounded-lg border border-[#6E96B4]/20 bg-[#0D141E] p-5 shadow-panel">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Dna className="h-4 w-4 text-[#00C8E8]" />
                <h2 className="text-sm font-semibold text-[#D8E2EA]">
                  Linked DNA Records &amp; Lab Reports ({linkedDnaRecords.length})
                </h2>
              </div>
              <Link
                to={`/dna-records/register?evidenceId=${encodeURIComponent(evidenceUuid)}&caseId=${encodeURIComponent(caseUuid)}`}
                className="inline-flex items-center gap-1 rounded-md border border-[#00C8E8]/40 bg-[#00C8E8]/10 px-2.5 py-1 text-[11px] font-medium text-[#00C8E8] transition hover:bg-[#00C8E8]/20"
              >
                Register DNA Record
              </Link>
            </div>

            {linkedDnaRecords.length > 0 ? (
              <div className="mt-4 space-y-2.5">
                {linkedDnaRecords.map((dna) => (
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
                      <p className="mt-1 text-[11px] text-[#8293A5]">
                        {dna.laboratoryName} · Lab Ref: {dna.laboratoryRefNumber || "Pending"} ·{" "}
                        {dna.labReports?.length || 0} lab report(s) uploaded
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
              <p className="mt-3 text-xs text-[#8293A5]">
                No DNA records or laboratory reports linked to {displayCode} yet.
              </p>
            )}
          </section>
        </div>

        {/* Chain of Custody History */}
        <section
          aria-label="Chain of Custody History"
          className="xl:col-span-5 rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-5"
        >
          <div className="flex items-center justify-between gap-2 border-b border-[rgba(110,150,180,0.14)] pb-3">
            <div className="flex items-center gap-2">
              <History className="h-4 w-4 text-[#00C8E8]" />
              <h3 className="text-sm font-semibold text-[#D8E2EA]">
                Chain of Custody
              </h3>
            </div>
            <span className="font-mono-tech text-[10px] text-[#00C8E8]">
              {custodyList.length} {custodyList.length === 1 ? "EVENT" : "EVENTS"}
            </span>
          </div>

          <ol className="mt-4 space-y-4">
            {custodyList.map((evt, idx, arr) => {
              const isLast = idx === arr.length - 1;
              const actorLabel =
                evt.actor && typeof evt.actor === "object"
                  ? evt.actor.investigatorCode
                    ? `${evt.actor.fullName || "Investigator"} (${evt.actor.investigatorCode})`
                    : evt.actor.fullName || evt.actorId || "System"
                  : evt.actor || evt.actorId || "System";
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
                    className="relative z-10 mt-1 h-3.5 w-3.5 shrink-0 rounded-full border-2 border-[#00C8E8] bg-[#0B1018]"
                  />
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center justify-between gap-1">
                      <span className="text-xs font-semibold text-[#D8E2EA]">
                        {evt.eventType}
                      </span>
                      <span className="font-mono-tech text-[10px] text-[#8293A5]">
                        {formatDateTime(
                          evt.occurredAt || evt.createdAt || evt.timestamp
                        )}
                      </span>
                    </div>
                    <p className="mt-1 text-xs text-[#8293A5] leading-relaxed">
                      {evt.description || evt.eventDetails}
                    </p>
                    <p className="mt-1 font-mono-tech text-[10px] text-[#5B6D80]">
                      {actorLabel}
                    </p>
                  </div>
                </li>
              );
            })}
          </ol>
        </section>
      </div>

      {/* Archive Confirmation Modal */}
      <DeleteEvidenceModal
        evidenceRecord={deleteOpen ? record : null}
        deleting={deleting}
        error={deleteError}
        onConfirm={handleConfirmDelete}
        onCancel={() => {
          if (!deleting) {
            setDeleteError("");
            setDeleteOpen(false);
          }
        }}
      />
    </div>
  );
}
