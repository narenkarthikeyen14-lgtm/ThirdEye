import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  CheckCircle2,
  Database,
  Download,
  Eye,
  FileText,
  History,
  Info,
  ShieldAlert,
  ShieldCheck,
  Trash2,
  X,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { canPerformWriteAction } from "../utils/permissions";
import { isValidUuid } from "../utils/uuid";
import { listCases } from "../services/caseService";
import { formatFileSize } from "../services/evidenceHash";
import {
  downloadEvidenceBlob,
  getEvidenceById,
  listEvidence,
} from "../services/evidenceService";
import {
  DEFAULT_ENHANCEMENTS,
  createAnalysisReview,
  createDerivative,
  createImageAnalysis,
  deleteAnalysis,
  downloadDerivativeBlob,
  getAllImageAnalyses,
  getAnalysis,
  getAnalysisStatus,
  listAnalysisReviews,
  listDerivatives,
  listPendingAnalysisReviews,
  verifyDerivative,
} from "../services/imageAnalysisService";
import { formatDateTime } from "../components/cases/caseBadges";
import {
  createReport,
  downloadReportPdfBlob,
  getReportById,
  listReportVersions,
} from "../services/reportService";
import ImageWorkspaceCanvas from "../components/image-analysis/ImageWorkspaceCanvas";
import { renderEnhancedWorkingCopyBlob } from "../services/imageCanvasRenderer";
import AnalysisToolsPanel from "../components/image-analysis/AnalysisToolsPanel";
import InvestigatorReviewPanel from "../components/image-analysis/InvestigatorReviewPanel";

const TERMINAL_STATUSES = new Set(["Completed", "Failed", "Cancelled"]);

export default function ImageAnalysisPage() {
  const { user, hasPermission } = useAuth();
  const canSubmitOrReview = canPerformWriteAction(
    user,
    hasPermission,
    "analysis:image"
  );
  const [searchParams] = useSearchParams();
  const rawEvidenceId = searchParams.get("evidenceId") || "";
  const rawCaseId = searchParams.get("caseId") || "";
  const initialEvidenceId = isValidUuid(rawEvidenceId) ? rawEvidenceId : "";
  const initialCaseId = isValidUuid(rawCaseId) ? rawCaseId : "";
  const hasInvalidQueryEvidence = Boolean(rawEvidenceId) && !initialEvidenceId;

  const objectUrlRef = useRef("");
  const pollTimerRef = useRef(null);

  const [cases, setCases] = useState([]);
  const [repositoryImages, setRepositoryImages] = useState([]);
  const [loadingInit, setLoadingInit] = useState(true);

  const [selectedRepoId, setSelectedRepoId] = useState(initialEvidenceId);
  const [loadingSource, setLoadingSource] = useState(Boolean(initialEvidenceId));
  const [sourceError, setSourceError] = useState(
    hasInvalidQueryEvidence
      ? "Invalid evidence identifier in URL query parameter. Select an evidence image from the repository dropdown."
      : ""
  );
  const [imageMeta, setImageMeta] = useState(null);
  const [imageUrl, setImageUrl] = useState("");
  const [caseId, setCaseId] = useState(initialCaseId);

  const [activeTool, setActiveTool] = useState("image_enhancement");
  const [enhancements, setEnhancements] = useState(DEFAULT_ENHANCEMENTS);
  const [roi, setRoi] = useState(null);
  const [roiDrawActive, setRoiDrawActive] = useState(false);
  const [showBoxes, setShowBoxes] = useState(true);
  const [comparisonActive, setComparisonActive] = useState(false);
  const [comparisonSplit, setComparisonSplit] = useState(50);

  const [submitting, setSubmitting] = useState(false);
  const [statusInfo, setStatusInfo] = useState(null);
  const [downloadingEnhanced, setDownloadingEnhanced] = useState(false);
  const [workspaceNotice, setWorkspaceNotice] = useState("");

  const [savedAnalyses, setSavedAnalyses] = useState([]);
  const [pendingReviews, setPendingReviews] = useState([]);
  const [activeRecord, setActiveRecord] = useState(null);
  const [derivatives, setDerivatives] = useState([]);
  const [reviews, setReviews] = useState([]);
  const [verifyMap, setVerifyMap] = useState({});
  const [submittingReview, setSubmittingReview] = useState(false);
  const [previewDerivative, setPreviewDerivative] = useState(null);
  const [previewUrl, setPreviewUrl] = useState("");
  const [previewLoading, setPreviewLoading] = useState(false);

  // Crime-scene report state. A report is created only after an explicit click.
  const [imageReport, setImageReport] = useState(null);
  const [creatingImageReport, setCreatingImageReport] = useState(false);
  const [reportPdfBusy, setReportPdfBusy] = useState("");
  const [reportPreviewUrl, setReportPreviewUrl] = useState("");

  const replaceObjectUrl = useCallback((nextUrl) => {
    if (objectUrlRef.current) {
      URL.revokeObjectURL(objectUrlRef.current);
    }
    objectUrlRef.current = nextUrl;
    setImageUrl(nextUrl);
  }, []);

  const stopPolling = useCallback(() => {
    if (pollTimerRef.current) {
      window.clearTimeout(pollTimerRef.current);
      pollTimerRef.current = null;
    }
  }, []);

  useEffect(() => {
    return () => {
      if (objectUrlRef.current) URL.revokeObjectURL(objectUrlRef.current);
      stopPolling();
    };
  }, [stopPolling]);

  // Release the temporary preview URL when it changes or this page unmounts.
  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  useEffect(() => {
    return () => {
      if (reportPreviewUrl) URL.revokeObjectURL(reportPreviewUrl);
    };
  }, [reportPreviewUrl]);

  // Do not carry a report association across different analysis records.
  useEffect(() => {
    setImageReport(null);
    setReportPreviewUrl("");
  }, [activeRecord?.id]);

  const refreshAnalysisDetails = useCallback(async (analysisId) => {
    if (!analysisId) return null;
    const [detail, derivRes, revRes] = await Promise.all([
      getAnalysis(analysisId),
      listDerivatives(analysisId).catch(() => ({ items: [] })),
      listAnalysisReviews(analysisId).catch(() => ({ items: [] })),
    ]);
    setActiveRecord(detail);
    setStatusInfo({
      id: detail.id,
      analysisCode: detail.analysisCode,
      processingStatus: detail.processingStatus,
      reviewStatus: detail.reviewStatus,
      hasError: detail.processingStatus === "Failed",
      errorSummary: detail.preliminaryResultsJson?.error || null,
    });
    setDerivatives(derivRes.items || []);
    setReviews(revRes.items || []);
    setSavedAnalyses((prev) => {
      const others = prev.filter((item) => item.id !== detail.id);
      return [detail, ...others];
    });
    if (TERMINAL_STATUSES.has(detail.processingStatus)) {
      listPendingAnalysisReviews({ modality: "Image", pageSize: 20 })
        .then((pendRes) => setPendingReviews(pendRes?.items || []))
        .catch(() => {});
    }
    return detail;
  }, []);

  const startStatusPolling = useCallback(
    (analysisId) => {
      stopPolling();
      const poll = async () => {
        try {
          const st = await getAnalysisStatus(analysisId);
          setStatusInfo(st);
          setSavedAnalyses((prev) =>
            prev.map((item) =>
              item.id === analysisId
                ? {
                    ...item,
                    processingStatus: st.processingStatus,
                    reviewStatus: st.reviewStatus,
                  }
                : item
            )
          );
          if (TERMINAL_STATUSES.has(st.processingStatus)) {
            stopPolling();
            await refreshAnalysisDetails(analysisId);
            return;
          }
          pollTimerRef.current = window.setTimeout(poll, 2500);
        } catch (err) {
          stopPolling();
          setSourceError(err?.message || "Failed to poll analysis status.");
        }
      };
      pollTimerRef.current = window.setTimeout(poll, 2500);
    },
    [refreshAnalysisDetails, stopPolling]
  );

  const loadRepositoryEvidence = useCallback(
    async (evidenceId) => {
      if (!evidenceId) return;
      if (!isValidUuid(evidenceId)) {
        setSelectedRepoId("");
        setSourceError(
          "Invalid evidence identifier. Select an evidence image from the repository dropdown."
        );
        return;
      }
      setSourceError("");
      setWorkspaceNotice("");
      setLoadingSource(true);
      try {
        const meta = await getEvidenceById(evidenceId);
        if (!meta || meta.evidenceType !== "Image") {
          setSelectedRepoId("");
          replaceObjectUrl("");
          setImageMeta(null);
          setSourceError("Selected evidence item is unavailable or not an Image.");
          return;
        }
        const { blob } = await downloadEvidenceBlob(evidenceId);
        const nextUrl = URL.createObjectURL(blob);
        replaceObjectUrl(nextUrl);
        setImageMeta({
          evidenceId: meta.id,
          caseId: meta.caseId,
          filename: meta.originalFilename,
          fileSize: meta.fileSizeBytes,
          sha256: meta.sha256Hash,
          uploadDate: meta.uploadedAt,
        });
        setCaseId(meta.caseId || "");
        setEnhancements(DEFAULT_ENHANCEMENTS);
        setRoi(null);
      } catch (err) {
        setSelectedRepoId("");
        replaceObjectUrl("");
        setImageMeta(null);
        setSourceError(
          err?.message || "Unable to load authorized evidence image."
        );
      } finally {
        setLoadingSource(false);
      }
    },
    [replaceObjectUrl]
  );

  useEffect(() => {
    let active = true;
    async function init() {
      setLoadingInit(true);
      try {
        const [caseRes, evRes, listRes, pendRes] = await Promise.allSettled([
          listCases({ page: 1, pageSize: 100 }),
          listEvidence({
            caseId: initialCaseId || undefined,
            evidenceType: "Image",
            page: 1,
            pageSize: 100,
          }),
          getAllImageAnalyses({ caseId: initialCaseId || undefined }),
          listPendingAnalysisReviews({ modality: "Image", pageSize: 20 }),
        ]);
        if (!active) return;
        if (caseRes.status === "fulfilled") {
          setCases(caseRes.value?.items || []);
        }
        if (evRes.status === "fulfilled") {
          setRepositoryImages(evRes.value?.items || []);
        }
        if (listRes.status === "fulfilled") {
          setSavedAnalyses(listRes.value || []);
        }
        if (pendRes.status === "fulfilled") {
          setPendingReviews(pendRes.value?.items || []);
        }
        if (initialEvidenceId) {
          await loadRepositoryEvidence(initialEvidenceId);
        }
      } finally {
        if (active) setLoadingInit(false);
      }
    }
    init();
    return () => {
      active = false;
    };
  }, [initialCaseId, initialEvidenceId, loadRepositoryEvidence]);

  useEffect(() => {
    if (!caseId) return;
    let active = true;
    Promise.allSettled([
      listEvidence({ caseId, evidenceType: "Image", page: 1, pageSize: 100 }),
      getAllImageAnalyses({ caseId }),
    ]).then(([evRes, listRes]) => {
      if (!active) return;
      setRepositoryImages(
        evRes.status === "fulfilled" ? evRes.value?.items || [] : []
      );
      if (listRes.status === "fulfilled") {
        setSavedAnalyses(listRes.value || []);
      }
    });
    return () => {
      active = false;
    };
  }, [caseId]);

  useEffect(() => {
    const hasActiveJobs = savedAnalyses.some(
      (item) => !TERMINAL_STATUSES.has(item.processingStatus)
    );
    if (!hasActiveJobs) return undefined;
    const timer = window.setTimeout(() => {
      getAllImageAnalyses({ caseId: caseId || undefined })
        .then((items) => {
          setSavedAnalyses(items || []);
        })
        .catch(() => {});
    }, 4000);
    return () => window.clearTimeout(timer);
  }, [savedAnalyses, caseId]);

  const handleQueueAnalysis = async () => {
    if (!imageMeta?.evidenceId || !caseId || !canSubmitOrReview || submitting) {
      setSourceError("Select an authorized case and Image evidence record first.");
      return;
    }
    setSourceError("");
    setWorkspaceNotice("");
    setSubmitting(true);
    try {
      const created = await createImageAnalysis({
        caseId,
        evidenceId: imageMeta.evidenceId,
        dimensions: imageMeta.dimensions || null,
        roi: roi || null,
        enhancements,
        aiInferenceMode: "AI_ENGINE_PRELIMINARY",
      });
      setActiveRecord(created);
      setStatusInfo({
        id: created.id,
        analysisCode: created.analysisCode,
        processingStatus: created.processingStatus,
        reviewStatus: created.reviewStatus,
        hasError: false,
        errorSummary: null,
      });
      setSavedAnalyses((prev) => [
        created,
        ...prev.filter((i) => i.id !== created.id),
      ]);
      setWorkspaceNotice(
        `Queued ${created.analysisCode} for backend AI examination.`
      );
      if (!TERMINAL_STATUSES.has(created.processingStatus)) {
        startStatusPolling(created.id);
      } else {
        await refreshAnalysisDetails(created.id);
      }
    } catch (err) {
      setSourceError(err?.message || "Failed to submit image analysis.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleSaveEnhancedDerivative = async () => {
    if (!activeRecord || !imageUrl || !canSubmitOrReview || downloadingEnhanced) {
      return;
    }
    setDownloadingEnhanced(true);
    setSourceError("");
    try {
      const blob = await renderEnhancedWorkingCopyBlob(imageUrl, enhancements);
      const file = new File(
        [blob],
        `${activeRecord.analysisCode}-enhanced.png`,
        { type: "image/png" }
      );
      await createDerivative(activeRecord.id, {
        derivativeType: roi ? "CROPPED_ROI" : "ENHANCED_IMAGE",
        sourceOrigin: "INVESTIGATOR_CAPTURED",
        note: `Enhancement snapshot (brightness=${enhancements.brightness}%, contrast=${enhancements.contrast}%)`,
        file,
      });
      await refreshAnalysisDetails(activeRecord.id);
      setWorkspaceNotice("Saved non-destructive derivative to Evidence Vault.");
    } catch (err) {
      setSourceError(err?.message || "Failed to save derivative.");
    } finally {
      setDownloadingEnhanced(false);
    }
  };

  
const handleDownloadDerivative = async (deriv) => {
  let url = "";
  try {
    const { blob, contentDisposition, contentType } =
      await downloadDerivativeBlob(deriv.id);

    // Prefer the original filename supplied by the backend.
    let filename = "";
    const filenameMatch = contentDisposition?.match(
      /filename\*?=(?:UTF-8''|")?([^";]+)/i
    );

    if (filenameMatch?.[1]) {
      filename = decodeURIComponent(
        filenameMatch[1].replace(/["']/g, "").trim()
      );
    }

    // Determine the correct file extension.
    const mimeType = (
      deriv.mimeType ||
      contentType ||
      blob.type ||
      ""
    ).split(";")[0].toLowerCase();

    const extensions = {
      "image/png": ".png",
      "image/jpeg": ".jpg",
      "image/webp": ".webp",
      "image/bmp": ".bmp",
      "image/tiff": ".tiff",
      "application/pdf": ".pdf",
      "video/mp4": ".mp4",
    };

    const extension = extensions[mimeType] || ".bin";

    if (!filename) {
      const baseName =
        deriv.frameCode ||
        `${deriv.derivativeType || "derivative"}-${deriv.id}`;

      filename = baseName.toLowerCase().endsWith(extension)
        ? baseName
        : `${baseName}${extension}`;
    }

    url = URL.createObjectURL(blob);

    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();

    // Allow the browser to begin the download before releasing the URL.
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  } catch (err) {
    if (url) URL.revokeObjectURL(url);
    setSourceError(err?.message || "Failed to download derivative.");
  }
};


  const handleViewDerivative = async (deriv) => {
    setPreviewLoading(true);
    setSourceError("");

    try {
      const { blob, contentType } = await downloadDerivativeBlob(deriv.id);
      if (!blob || blob.size === 0) {
        throw new Error("The derivative file is empty.");
      }

      const mimeType = (
        deriv.mimeType || contentType || blob.type || ""
      ).split(";")[0].toLowerCase();

      if (!mimeType.startsWith("image/")) {
        throw new Error(
          `This derivative is not an image (${mimeType || "unknown file type"}).`
        );
      }

      setPreviewDerivative(deriv);
      setPreviewUrl(URL.createObjectURL(blob));
    } catch (err) {
      setSourceError(err?.message || "Unable to preview derivative.");
    } finally {
      setPreviewLoading(false);
    }
  };

  const closeDerivativePreview = () => {
    setPreviewUrl("");
    setPreviewDerivative(null);
  };

  const handleVerifyDerivative = async (derivativeId) => {
    try {
      const res = await verifyDerivative(derivativeId);
      setVerifyMap((prev) => ({ ...prev, [derivativeId]: res }));
    } catch (err) {
      setSourceError(err?.message || "Derivative verification failed.");
    }
  };

  const handleDeleteAnalysis = async () => {
    if (!activeRecord || !canSubmitOrReview) return;
    try {
      await deleteAnalysis(activeRecord.id);
      stopPolling();
      setSavedAnalyses((prev) => prev.filter((a) => a.id !== activeRecord.id));
      setActiveRecord(null);
      setDerivatives([]);
      setReviews([]);
      setStatusInfo(null);
      setWorkspaceNotice("Analysis record archived.");
    } catch (err) {
      setSourceError(err?.message || "Unable to delete/cancel analysis.");
    }
  };

  const handleAppendReview = async (analysisId, payload) => {
    setSubmittingReview(true);
    try {
      await createAnalysisReview(analysisId, payload);
      await refreshAnalysisDetails(analysisId);
      return { ok: true };
    } catch (err) {
      return { ok: false, errors: { submit: err?.message || "Review failed." } };
    } finally {
      setSubmittingReview(false);
    }
  };

  const handleGenerateImageReport = async () => {
    if (
      !activeRecord ||
      activeRecord.processingStatus !== "Completed" ||
      !caseId ||
      !canPerformWriteAction(user, hasPermission, "reports:generate") ||
      creatingImageReport
    ) {
      return;
    }

    setCreatingImageReport(true);
    setSourceError("");
    setWorkspaceNotice("");
    try {
      // The CRIME_SCENE_IMAGE template auto-assembles authorized image
      // analyses, derivatives, reviews, evidence and case metadata server-side.
      const created = await createReport({
        caseId,
        title: `${activeRecord.analysisCode} - Crime Scene Image Analysis Report`,
        templateId: "CRIME_SCENE_IMAGE",
        initialContentJson: {},
        persistArtifact: true,
      });

      let versions = Array.isArray(created?.versions) ? created.versions : [];
      if (!versions.length && created?.id) {
        const versionRes = await listReportVersions(created.id);
        versions = versionRes.items || [];
      }

      let report = created;
      // Reload canonical server state so the version list and report code
      // reflect what was actually persisted.
      if (created?.id) {
        try {
          report = await getReportById(created.id);
          if (Array.isArray(report?.versions) && report.versions.length) {
            versions = report.versions;
          }
        } catch {
          // The create response and version endpoint remain valid fallbacks.
        }
      }

      const latestVersion = versions[versions.length - 1];
      if (!report?.id || !latestVersion?.id) {
        throw new Error(
          "The report was created, but its version could not be loaded. Open Investigation Reports to check the new report."
        );
      }

      setImageReport({
        reportId: report.id,
        reportCode: report.reportCode || "Image analysis report",
        title: report.title,
        versionId: latestVersion.id,
        versionNumber: latestVersion.versionNumber || 1,
        analysisId: activeRecord.id,
      });
      setWorkspaceNotice(
        `Created ${report.reportCode || "image analysis report"} using the Crime Scene Image template.`
      );
    } catch (err) {
      setSourceError(err?.message || "Failed to generate the crime scene image report.");
    } finally {
      setCreatingImageReport(false);
    }
  };

  const fetchImageReportPdf = async () => {
    if (!imageReport?.reportId || !imageReport?.versionId) {
      throw new Error("Generate the image analysis report first.");
    }
    const result = await downloadReportPdfBlob(
      imageReport.reportId,
      imageReport.versionId
    );
    const blob = result?.blob;
    if (!blob || blob.size === 0) {
      throw new Error("The report PDF returned by the server is empty.");
    }
    const contentType = (result.contentType || blob.type || "").toLowerCase();
    if (contentType && !contentType.includes("pdf") && !blob.type.includes("pdf")) {
      throw new Error(`The report export did not return a PDF (${contentType}).`);
    }
    return { blob, contentDisposition: result.contentDisposition };
  };

  const handleViewImageReport = async () => {
    if (reportPdfBusy) return;
    setReportPdfBusy("view");
    setSourceError("");
    try {
      const { blob } = await fetchImageReportPdf();
      setReportPreviewUrl(URL.createObjectURL(blob));
    } catch (err) {
      setSourceError(err?.message || "Unable to preview the report PDF.");
    } finally {
      setReportPdfBusy("");
    }
  };

  const handleDownloadImageReport = async () => {
    if (reportPdfBusy) return;
    setReportPdfBusy("download");
    setSourceError("");
    let url = "";
    try {
      const { blob, contentDisposition } = await fetchImageReportPdf();
      const filenameMatch = contentDisposition?.match(
        /filename\\*?=(?:UTF-8''|")?([^";]+)/i
      );
      let filename = filenameMatch?.[1]
        ? decodeURIComponent(filenameMatch[1].replace(/["']/g, "").trim())
        : "";
      if (!filename || !filename.toLowerCase().endsWith(".pdf")) {
        filename = `${imageReport.reportCode || "crime-scene-image-report"}-v${imageReport.versionNumber}.pdf`
          .replace(/[^a-zA-Z0-9._-]+/g, "-");
      }

      url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = filename;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      url = "";
      setWorkspaceNotice(`Downloaded ${filename}.`);
    } catch (err) {
      if (url) URL.revokeObjectURL(url);
      setSourceError(err?.message || "Failed to download the report PDF.");
    } finally {
      setReportPdfBusy("");
    }
  };

  const closeReportPreview = () => setReportPreviewUrl("");

  const prelim = activeRecord?.preliminaryResultsJson || null;
  const observations = Array.isArray(prelim?.observations)
    ? prelim.observations
    : Array.isArray(prelim?.detections)
    ? prelim.detections
    : [];
  const overlayBoxes = observations
    .filter((o) => o && o.bbox)
    .map((o, idx) => ({
      id: `obs-${idx}`,
      label: o.detection_class || o.label || "object",
      confidence: o.confidence,
      bbox: o.bbox,
    }));

  return (
    <div className="space-y-5">
      <div className="rounded-xl border border-[rgba(0,200,232,0.3)] bg-[#0B1018] px-4 py-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-start gap-2.5 text-xs text-[#D8E2EA]">
          <ShieldAlert className="h-4 w-4 text-[#00C8E8] shrink-0 mt-0.5" />
          <p className="leading-relaxed">
            <span className="font-semibold text-[#00C8E8]">
              Preliminary AI Assistance Notice:
            </span>{" "}
            Backend AI detections and authenticity cues are preliminary only (
            <code className="font-mono-tech">human_review_required: true</code>)
            and never replace qualified human forensic examination.
          </p>
        </div>
        <span className="font-mono-tech rounded border border-[rgba(0,200,232,0.35)] bg-[#101D2B] px-2 py-0.5 text-[10px] uppercase tracking-wider text-[#00C8E8]">
          {activeRecord?.aiInferenceMode || "FASTAPI WORKER"}
        </span>
      </div>

      {/* Case + Evidence Selection */}
      <section className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-4 sm:p-5 space-y-4">
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12 items-end">
          <div className="lg:col-span-4 space-y-1.5">
            <label
              htmlFor="img-case-select"
              className="flex items-center gap-1.5 text-xs font-medium text-[#D8E2EA]"
            >
              <Database className="h-3.5 w-3.5 text-[#00C8E8]" />
              <span>1. Select Case (UUID)</span>
            </label>
            <select
              id="img-case-select"
              value={caseId}
              onChange={(e) => {
                setCaseId(e.target.value);
                setSelectedRepoId("");
              }}
              className="te-input w-full px-3 py-2 text-xs cursor-pointer"
            >
              <option value="" className="bg-[#0B1018]">
                {loadingInit ? "Loading cases..." : "Select authorized case..."}
              </option>
              {cases.map((c) => (
                <option key={c.id} value={c.id} className="bg-[#0B1018]">
                  {c.caseCode} — {c.title}
                </option>
              ))}
            </select>
          </div>

          <div className="lg:col-span-5 space-y-1.5">
            <label
              htmlFor="repo-image-select"
              className="flex items-center gap-1.5 text-xs font-medium text-[#D8E2EA]"
            >
              <Database className="h-3.5 w-3.5 text-[#00C8E8]" />
              <span>2. Select Evidence Image (UUID)</span>
            </label>
            <select
              id="repo-image-select"
              value={selectedRepoId}
              onChange={(e) => {
                setSelectedRepoId(e.target.value);
                loadRepositoryEvidence(e.target.value);
              }}
              className="te-input w-full px-3 py-2 text-xs cursor-pointer"
            >
              <option value="" className="bg-[#0B1018]">
                {repositoryImages.length > 0
                  ? "Select Image evidence from vault..."
                  : "No Image evidence found"}
              </option>
              {repositoryImages.map((item) => (
                <option key={item.id} value={item.id} className="bg-[#0B1018]">
                  {item.evidenceCode} — {item.originalFilename}
                </option>
              ))}
            </select>
          </div>

          <div className="lg:col-span-3 flex items-center gap-2">
            {canSubmitOrReview ? (
              <button
                type="button"
                disabled={submitting || !imageMeta?.evidenceId || !caseId}
                onClick={handleQueueAnalysis}
                className="te-btn-primary w-full px-4 py-2 text-xs font-semibold cursor-pointer disabled:opacity-50"
              >
                {submitting ? "Queueing..." : "Queue AI Image Analysis"}
              </button>
            ) : (
              <span className="text-xs text-amber-300">
                Read-only role (analysis submission disabled)
              </span>
            )}
          </div>
        </div>

        {loadingSource && (
          <p className="text-xs text-[#00C8E8]">Loading evidence from vault...</p>
        )}
        {sourceError && (
          <p role="alert" className="text-xs text-red-400">
            {sourceError}
          </p>
        )}
        {workspaceNotice && (
          <p
            role="status"
            className="flex items-center gap-1.5 text-xs text-[#00C8E8]"
          >
            <Info className="h-3.5 w-3.5 shrink-0" />
            <span>{workspaceNotice}</span>
          </p>
        )}
      </section>

      {/* Active Analysis Status Banner */}
      {activeRecord && (
        <section className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-4 flex flex-wrap items-center justify-between gap-3">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono-tech text-xs font-semibold text-[#00C8E8]">
                {activeRecord.analysisCode}
              </span>
              <span className="rounded border border-[rgba(0,200,232,0.35)] bg-[#101D2B] px-2 py-0.5 text-[10px] font-mono-tech text-[#D8E2EA]">
                Status: {statusInfo?.processingStatus || activeRecord.processingStatus}
              </span>
              <span className="rounded border border-amber-500/35 bg-amber-950/20 px-2 py-0.5 text-[10px] font-mono-tech text-amber-300">
                {activeRecord.aiInferenceMode}
              </span>
              {activeRecord.modelVersion && (
                <span className="text-[11px] text-[#8293A5]">
                  Model: {activeRecord.modelVersion}
                </span>
              )}
            </div>
            {statusInfo?.hasError && statusInfo.errorSummary && (
              <p className="text-xs text-red-400">{statusInfo.errorSummary}</p>
            )}
          </div>
          {canSubmitOrReview && (
            <button
              type="button"
              onClick={handleDeleteAnalysis}
              className="inline-flex items-center gap-1.5 rounded-lg border border-red-500/40 bg-red-950/30 px-3 py-1.5 text-xs text-red-300 hover:bg-red-950/50 cursor-pointer"
            >
              <Trash2 className="h-3.5 w-3.5" />
              <span>Archive / Cancel</span>
            </button>
          )}
        </section>
      )}

      {/* Workspace Grid */}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12 items-start">
        <div className="xl:col-span-8 space-y-5">
          <ImageWorkspaceCanvas
            imageUrl={imageUrl}
            imageName={imageMeta?.filename || ""}
            enhancements={enhancements}
            roi={roi}
            roiDrawActive={roiDrawActive}
            onRoiChange={setRoi}
            showBoxes={showBoxes}
            detections={overlayBoxes}
            comparisonActive={comparisonActive}
            comparisonSplit={comparisonSplit}
            fileError={sourceError}
          />

          {/* Preliminary Results from Backend */}
          <section className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-4 sm:p-5 space-y-3">
            <div className="flex items-center justify-between border-b border-[rgba(110,150,180,0.14)] pb-2.5">
              <h2 className="text-sm font-semibold uppercase tracking-wider text-[#D8E2EA]">
                Backend Preliminary Observations
              </h2>
              <span className="font-mono-tech text-[10px] text-[#00C8E8]">
                {prelim?.human_review_required !== false
                  ? "HUMAN REVIEW REQUIRED"
                  : "REVIEWED"}
              </span>
            </div>

            {!prelim ? (
              <p className="text-xs text-[#8293A5]">
                No preliminary AI results available yet. Queue an analysis and
                wait for worker completion.
              </p>
            ) : (
              <div className="space-y-3">
                {prelim.uncertainty_statement && (
                  <p className="rounded-lg border border-amber-500/30 bg-amber-950/20 px-3 py-2 text-xs text-amber-200">
                    {prelim.uncertainty_statement}
                  </p>
                )}
                {observations.length > 0 ? (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                    {observations.map((obs, idx) => (
                      <div
                        key={idx}
                        className="rounded-lg border border-[rgba(110,150,180,0.16)] bg-[#0B1018] p-3 text-xs space-y-1"
                      >
                        <div className="flex items-center justify-between">
                          <span className="font-semibold text-[#D8E2EA]">
                            {obs.detection_class || obs.label || "Observation"}
                          </span>
                          {typeof obs.confidence === "number" && (
                            <span className="font-mono-tech text-[#00C8E8]">
                              {(obs.confidence * 100).toFixed(1)}%
                            </span>
                          )}
                        </div>
                        {obs.source && (
                          <p className="text-[11px] text-[#8293A5]">
                            Source: {obs.source}
                          </p>
                        )}
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-xs text-[#8293A5]">
                    No object detections returned in preliminary payload.
                  </p>
                )}
              </div>
            )}
          </section>

          {/* Derivatives & Integrity */}
          {activeRecord && (
            <section className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-4 sm:p-5 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[rgba(110,150,180,0.14)] pb-2.5">
                <h2 className="text-sm font-semibold uppercase tracking-wider text-[#D8E2EA]">
                  Authorized Derivatives ({derivatives.length})
                </h2>
                {canSubmitOrReview && imageUrl && (
                  <button
                    type="button"
                    disabled={downloadingEnhanced}
                    onClick={handleSaveEnhancedDerivative}
                    className="rounded-lg border border-[rgba(0,200,232,0.4)] bg-[#101D2B] px-3 py-1.5 text-xs font-medium text-[#00C8E8] hover:border-[#00C8E8] cursor-pointer disabled:opacity-50"
                  >
                    {downloadingEnhanced
                      ? "Saving..."
                      : "Save Enhanced Derivative"}
                  </button>
                )}
              </div>

              {derivatives.length === 0 ? (
                <p className="text-xs text-[#8293A5]">
                  No derivatives recorded for this analysis yet.
                </p>
              ) : (
                <div className="space-y-2">
                  {derivatives.map((d) => {
                    const v = verifyMap[d.id];
                    return (
                      <div
                        key={d.id}
                        className="rounded-lg border border-[rgba(110,150,180,0.16)] bg-[#0B1018] p-3 flex flex-wrap items-center justify-between gap-2 text-xs"
                      >
                        <div className="space-y-0.5">
                          <p className="font-medium text-[#D8E2EA]">
                            {d.derivativeType} • {d.sourceOrigin}
                          </p>
                          {d.note && <p className="text-[#8293A5]">{d.note}</p>}
                          {d.sha256Hash && (
                            <p className="font-mono-tech text-[10px] text-[#5B6D80]">
                              SHA-256: {d.sha256Hash.slice(0, 16)}... (
                              {formatFileSize(d.fileSizeBytes || 0)})
                            </p>
                          )}
                          {v && (
                            <p className="flex items-center gap-1 text-[11px] text-[#00C8E8]">
                              <CheckCircle2 className="h-3.5 w-3.5" />
                              <span>Integrity: {v.integrityStatus}</span>
                            </p>
                          )}
                        </div>
                        {d.sha256Hash && (
                          <div className="flex items-center gap-2">
                            <button
                              type="button"
                              onClick={() => handleViewDerivative(d)}
                              disabled={previewLoading}
                              className="inline-flex items-center gap-1 rounded border border-[rgba(0,200,232,0.4)] bg-[#101D2B] px-2.5 py-1 text-[11px] text-[#00C8E8] hover:border-[#00C8E8] cursor-pointer disabled:opacity-50"
                            >
                              <Eye className="h-3.5 w-3.5" />
                              <span>{previewLoading ? "Loading..." : "View"}</span>
                            </button>
                            <button
                              type="button"
                              onClick={() => handleVerifyDerivative(d.id)}
                              className="inline-flex items-center gap-1 rounded border border-[rgba(110,150,180,0.25)] px-2.5 py-1 text-[11px] text-[#D8E2EA] hover:border-[#00C8E8] cursor-pointer"
                            >
                              <ShieldCheck className="h-3.5 w-3.5 text-[#00C8E8]" />
                              <span>Verify</span>
                            </button>
                            <button
                              type="button"
                              onClick={() => handleDownloadDerivative(d)}
                              className="inline-flex items-center gap-1 rounded border border-[rgba(0,200,232,0.4)] bg-[#101D2B] px-2.5 py-1 text-[11px] text-[#00C8E8] hover:border-[#00C8E8] cursor-pointer"
                            >
                              <Download className="h-3.5 w-3.5" />
                              <span>Download</span>
                            </button>
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </section>
          )}

          {/* Crime Scene Image Report */}
          {activeRecord && (
            <section className="rounded-xl border border-[rgba(0,200,232,0.28)] bg-[#0D141E] p-4 sm:p-5 space-y-3">
              <div className="flex items-center gap-2 border-b border-[rgba(110,150,180,0.14)] pb-2.5">
                <FileText className="h-4 w-4 text-[#00C8E8]" />
                <h2 className="text-sm font-semibold uppercase tracking-wider text-[#D8E2EA]">
                  Crime Scene Image Report
                </h2>
              </div>
              <p className="text-xs leading-relaxed text-[#8293A5]">
                Generate a case-linked report using the server's Crime Scene Image template.
                The report includes available backend image-analysis records and their review
                status. Preliminary AI observations remain subject to human verification.
              </p>

              {imageReport?.analysisId === activeRecord.id ? (
                <>
                  <div className="rounded-lg border border-[rgba(0,200,232,0.2)] bg-[#0B1018] p-3 text-xs">
                    <p className="font-semibold text-[#00C8E8]">{imageReport.reportCode}</p>
                    <p className="mt-1 text-[#D8E2EA]">{imageReport.title}</p>
                    <p className="mt-1 text-[10px] text-[#8293A5]">
                      Version {imageReport.versionNumber}
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={handleViewImageReport}
                      disabled={Boolean(reportPdfBusy)}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-[rgba(0,200,232,0.4)] bg-[#101D2B] px-3 py-2 text-xs text-[#00C8E8] hover:border-[#00C8E8] disabled:opacity-50"
                    >
                      <Eye className="h-3.5 w-3.5" />
                      {reportPdfBusy === "view" ? "Preparing..." : "View Report"}
                    </button>
                    <button
                      type="button"
                      onClick={handleDownloadImageReport}
                      disabled={Boolean(reportPdfBusy)}
                      className="te-btn-primary inline-flex items-center gap-1.5 px-3 py-2 text-xs font-semibold disabled:opacity-50"
                    >
                      <Download className="h-3.5 w-3.5" />
                      {reportPdfBusy === "download" ? "Downloading..." : "Download PDF"}
                    </button>
                  </div>
                </>
              ) : (
                <button
                  type="button"
                  onClick={handleGenerateImageReport}
                  disabled={
                    creatingImageReport ||
                    activeRecord.processingStatus !== "Completed" ||
                    !caseId ||
                    !canPerformWriteAction(user, hasPermission, "reports:generate")
                  }
                  className="te-btn-primary inline-flex items-center gap-1.5 px-3 py-2 text-xs font-semibold disabled:opacity-50"
                >
                  <FileText className="h-3.5 w-3.5" />
                  {creatingImageReport
                    ? "Generating Report..."
                    : activeRecord.processingStatus !== "Completed"
                    ? "Waiting for Analysis Completion"
                    : "Generate Image Analysis Report"}
                </button>
              )}
              {!canPerformWriteAction(user, hasPermission, "reports:generate") && (
                <p className="text-[10px] text-amber-300">
                  Your role does not have permission to generate investigation reports.
                </p>
              )}
            </section>
          )}
        </div>

        <div className="xl:col-span-4 space-y-5">
          <AnalysisToolsPanel
            activeTool={activeTool}
            onSelectTool={setActiveTool}
            hasImage={Boolean(imageUrl)}
            enhancements={enhancements}
            onEnhancementChange={(k, v) =>
              setEnhancements((prev) => ({ ...prev, [k]: v }))
            }
            onResetEnhancements={() => setEnhancements(DEFAULT_ENHANCEMENTS)}
            onDownloadEnhanced={handleSaveEnhancedDerivative}
            downloadingEnhanced={downloadingEnhanced}
            showBoxes={showBoxes}
            onToggleBoxes={() => setShowBoxes((p) => !p)}
            roiDrawActive={roiDrawActive}
            onToggleRoiDraw={() => setRoiDrawActive((p) => !p)}
            roi={roi}
            onClearRoi={() => setRoi(null)}
            comparisonActive={comparisonActive}
            onToggleComparison={() => setComparisonActive((p) => !p)}
            comparisonSplit={comparisonSplit}
            onComparisonSplitChange={setComparisonSplit}
            runningAnalysis={submitting}
            onRunSimulatedAnalysis={handleQueueAnalysis}
          />

          <InvestigatorReviewPanel
            hasImage={Boolean(imageUrl)}
            cases={cases}
            selectedCaseId={caseId}
            onCaseIdChange={setCaseId}
            defaultInvestigatorName={user?.full_name || user?.official_email || ""}
            activeSavedRecord={activeRecord}
            reviews={reviews}
            canReview={canSubmitOrReview}
            submittingReview={submittingReview}
            onAppendReview={handleAppendReview}
          />
        </div>
      </div>

      {/* Saved & Pending Image Analyses */}
      <section className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-4 sm:p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="flex items-center gap-2 text-sm font-semibold uppercase tracking-wider text-[#D8E2EA]">
            <History className="h-4 w-4 text-[#00C8E8]" />
            <span>
              Image Analyses ({savedAnalyses.length}) • Pending Reviews (
              {pendingReviews.length})
            </span>
          </h2>
          {caseId && (
            <Link
              to={`/cases/${caseId}`}
              className="text-xs text-[#00C8E8] hover:underline"
            >
              Back to Case Dossier →
            </Link>
          )}
        </div>

        {savedAnalyses.length === 0 ? (
          <p className="text-xs text-[#8293A5]">
            No image analysis records found.
          </p>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
            {savedAnalyses.map((rec) => (
              <button
                key={rec.id}
                type="button"
                onClick={async () => {
                  setCaseId(rec.caseId);
                  setSelectedRepoId(rec.evidenceId);
                  const [fresh] = await Promise.all([
                    refreshAnalysisDetails(rec.id),
                    loadRepositoryEvidence(rec.evidenceId),
                  ]);
                  const currentStatus = fresh?.processingStatus || rec.processingStatus;
                  if (!TERMINAL_STATUSES.has(currentStatus)) {
                    startStatusPolling(rec.id);
                  } else {
                    stopPolling();
                  }
                }}
                className={`text-left rounded-lg border p-3 text-xs transition-colors cursor-pointer ${
                  activeRecord?.id === rec.id
                    ? "border-[#00C8E8] bg-[#101D2B]"
                    : "border-[rgba(110,150,180,0.16)] bg-[#0B1018] hover:border-[#00C8E8]/50"
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="font-mono-tech font-semibold text-[#00C8E8]">
                    {rec.analysisCode}
                  </span>
                  <span className="text-[10px] text-[#8293A5]">
                    {rec.processingStatus}
                  </span>
                </div>
                <p className="mt-1 truncate text-[#D8E2EA]">
                  {rec.sourceFilename}
                </p>
                <p className="mt-0.5 text-[10px] text-[#8293A5]">
                  {rec.reviewStatus} • {formatDateTime(rec.createdAt)}
                </p>
              </button>
            ))}
          </div>
        )}
      </section>

      {/* In-app derivative image preview */}
      {previewUrl && (
        <div
          className="fixed inset-0 z-[100] flex items-center justify-center bg-black/90 p-4"
          onClick={closeDerivativePreview}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-label="Derivative image preview"
            className="w-full max-w-5xl rounded-xl border border-[rgba(0,200,232,0.35)] bg-[#0D141E] p-4 space-y-3 shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between gap-3">
              <div className="min-w-0">
                <h2 className="text-sm font-semibold text-[#00C8E8]">
                  Image Derivative Preview
                </h2>
                <p className="text-xs text-[#8293A5] break-words">
                  {previewDerivative?.derivativeType || "Processed image"}
                  {previewDerivative?.note ? ` • ${previewDerivative.note}` : ""}
                </p>
              </div>
              <button
                type="button"
                onClick={closeDerivativePreview}
                aria-label="Close preview"
                className="shrink-0 rounded-lg p-2 text-[#D8E2EA] hover:bg-[#1B2938]"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="flex max-h-[75vh] items-center justify-center overflow-auto rounded-lg border border-[rgba(110,150,180,0.16)] bg-black p-2">
              <img
                src={previewUrl}
                alt={previewDerivative?.derivativeType || "Image derivative"}
                className="max-h-[70vh] max-w-full object-contain"
              />
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 text-[10px] font-mono-tech text-[#8293A5]">
              <span>{formatFileSize(previewDerivative?.fileSizeBytes || 0)}</span>
              <span className="break-all">
                SHA-256: {previewDerivative?.sha256Hash || "Not available"}
              </span>
            </div>
          </div>
        </div>
      )}

      {/* In-app PDF report preview */}
      {reportPreviewUrl && (
        <div
          className="fixed inset-0 z-[110] flex items-center justify-center bg-black/90 p-3 sm:p-5"
          onClick={closeReportPreview}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-label="Crime scene image report PDF preview"
            className="flex h-[92vh] w-full max-w-6xl flex-col overflow-hidden rounded-xl border border-[rgba(0,200,232,0.35)] bg-[#0D141E] shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between gap-3 border-b border-[rgba(110,150,180,0.16)] p-3">
              <div className="min-w-0">
                <h2 className="text-sm font-semibold text-[#00C8E8]">
                  Crime Scene Image Analysis Report
                </h2>
                <p className="text-[10px] text-[#8293A5]">
                  {imageReport?.reportCode} • Version {imageReport?.versionNumber}
                </p>
              </div>
              <button
                type="button"
                onClick={closeReportPreview}
                aria-label="Close report preview"
                className="shrink-0 rounded-lg p-2 text-[#D8E2EA] hover:bg-[#1B2938]"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <iframe
              title="Crime Scene Image Analysis Report PDF"
              src={reportPreviewUrl}
              className="min-h-0 w-full flex-1 bg-white"
            />
          </div>
        </div>
      )}
    </div>
  );
}
