import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  CheckCircle2,
  Database,
  Download,
  Eye,
  History,
  Info,
  X,
  ShieldAlert,
  ShieldCheck,
  Trash2,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { canPerformWriteAction } from "../utils/permissions";
import { isValidUuid } from "../utils/uuid";
import { listCases } from "../services/caseService";
import { formatFileSize } from "../services/evidenceHash";
import {
  downloadEvidenceBlob,
  extractVideoFrameBlob,
  getEvidenceById,
  listEvidence,
} from "../services/evidenceService";
import {
  createAnalysisReview,
  createDerivative,
  createVideoAnalysis,
  deleteAnalysis,
  downloadDerivativeBlob,
  getAllVideoAnalyses,
  getAnalysis,
  getAnalysisStatus,
  listAnalysisReviews,
  listDerivatives,
  listPendingAnalysisReviews,
  verifyDerivative,
} from "../services/videoIntelligenceService";
import { formatDateTime } from "../components/cases/caseBadges";
import VideoPlayerWorkspace from "../components/video-intelligence/VideoPlayerWorkspace";
import VideoComparisonPanel from "../components/video-intelligence/VideoComparisonPanel";
import VideoReviewPanel from "../components/video-intelligence/VideoReviewPanel";

const TERMINAL_STATUSES = new Set(["Completed", "Failed", "Cancelled"]);

export default function VideoIntelligencePage() {
  const { user, hasPermission } = useAuth();
  const canSubmitOrReview = canPerformWriteAction(
    user,
    hasPermission,
    "analysis:video"
  );
  const [searchParams] = useSearchParams();
  const rawEvidenceId = searchParams.get("evidenceId") || "";
  const rawCaseId = searchParams.get("caseId") || "";
  const initialEvidenceId = isValidUuid(rawEvidenceId) ? rawEvidenceId : "";
  const initialCaseId = isValidUuid(rawCaseId) ? rawCaseId : "";
  const hasInvalidQueryEvidence = Boolean(rawEvidenceId) && !initialEvidenceId;

  const videoRef = useRef(null);
  const objectUrlRef = useRef("");
  const pollTimerRef = useRef(null);
  const skipInitialCaseEffectRef = useRef(true);

  const [cases, setCases] = useState([]);
  const [repositoryVideos, setRepositoryVideos] = useState([]);
  const [loadingInit, setLoadingInit] = useState(true);

  const [selectedRepoId, setSelectedRepoId] = useState(initialEvidenceId);
  const [loadingSource, setLoadingSource] = useState(Boolean(initialEvidenceId));
  const [sourceError, setSourceError] = useState(
    hasInvalidQueryEvidence
      ? "Invalid evidence identifier in URL query parameter. Select a video evidence item from the repository dropdown."
      : ""
  );
  const [videoMeta, setVideoMeta] = useState(null);
  const [videoUrl, setVideoUrl] = useState("");
  const [duration, setDuration] = useState(0);
  const [currentTime, setCurrentTime] = useState(0);
  const [caseId, setCaseId] = useState(initialCaseId);

  const [submitting, setSubmitting] = useState(false);
  const [statusInfo, setStatusInfo] = useState(null);
  const [workspaceNotice, setWorkspaceNotice] = useState("");
  const [savedAnalyses, setSavedAnalyses] = useState([]);
  const [pendingReviews, setPendingReviews] = useState([]);
  const [activeRecord, setActiveRecord] = useState(null);
  const [derivatives, setDerivatives] = useState([]);
  const [reviews, setReviews] = useState([]);
  const [previewDerivative, setPreviewDerivative] = useState(null);
  const [previewLoadingId, setPreviewLoadingId] = useState("");
  const [verifyMap, setVerifyMap] = useState({});
  const [submittingReview, setSubmittingReview] = useState(false);
  const [capturedFrames, setCapturedFrames] = useState([]);
  const [savingFrameId, setSavingFrameId] = useState("");
  const capturedFramesRef = useRef([]);

  const clearCapturedFrames = useCallback(() => {
    for (const f of capturedFramesRef.current) {
      if (f?.isObjectUrl && f.dataUrl) {
        URL.revokeObjectURL(f.dataUrl);
      }
    }
    capturedFramesRef.current = [];
    setCapturedFrames([]);
  }, []);

  const replaceObjectUrl = useCallback((nextUrl) => {
    if (objectUrlRef.current) {
      URL.revokeObjectURL(objectUrlRef.current);
    }
    objectUrlRef.current = nextUrl;
    setVideoUrl(nextUrl);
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
      clearCapturedFrames();
      stopPolling();
    };
  }, [clearCapturedFrames, stopPolling]);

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
      listPendingAnalysisReviews({ modality: "Video", pageSize: 20 })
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
          setSourceError(err?.message || "Failed to poll video analysis status.");
        }
      };
      pollTimerRef.current = window.setTimeout(poll, 2500);
    },
    [refreshAnalysisDetails, stopPolling]
  );

  const loadRepositoryVideo = useCallback(
    async (evidenceId) => {
      if (!evidenceId) {
        replaceObjectUrl("");
        setVideoMeta(null);
        setSourceError("");
        return;
      }
      if (!isValidUuid(evidenceId)) {
        setSelectedRepoId("");
        replaceObjectUrl("");
        setVideoMeta(null);
        setSourceError(
          "Invalid evidence identifier. Select a video evidence item from the repository dropdown."
        );
        return;
      }
      setSourceError("");
      setWorkspaceNotice("");
      setLoadingSource(true);
      try {
        const meta = await getEvidenceById(evidenceId);
        if (!meta || meta.evidenceType !== "Video") {
          setSelectedRepoId("");
          replaceObjectUrl("");
          setVideoMeta(null);
          setSourceError("Selected evidence item is unavailable or not a Video.");
          return;
        }
        setSelectedRepoId(meta.id);
        setCaseId(meta.caseId || "");
        const { blob } = await downloadEvidenceBlob(evidenceId);
        replaceObjectUrl(URL.createObjectURL(blob));
        setVideoMeta({
          evidenceId: meta.id,
          caseId: meta.caseId,
          filename: meta.originalFilename,
          fileSize: meta.fileSizeBytes,
          sha256: meta.sha256Hash,
          uploadDate: meta.uploadedAt,
        });
        setDuration(0);
        setCurrentTime(0);
      } catch (err) {
        replaceObjectUrl("");
        setVideoMeta(null);
        setSourceError(err?.message || "Unable to load authorized video.");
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
            evidenceType: "Video",
            page: 1,
            pageSize: 100,
          }),
          getAllVideoAnalyses({ caseId: initialCaseId || undefined }),
          listPendingAnalysisReviews({ modality: "Video", pageSize: 20 }),
        ]);
        if (!active) return;
        if (caseRes.status === "fulfilled") setCases(caseRes.value?.items || []);
        if (evRes.status === "fulfilled") {
          setRepositoryVideos(evRes.value?.items || []);
        }
        if (listRes.status === "fulfilled") {
          setSavedAnalyses(listRes.value || []);
        }
        if (pendRes.status === "fulfilled") {
          setPendingReviews(pendRes.value?.items || []);
        }
        if (initialEvidenceId) {
          await loadRepositoryVideo(initialEvidenceId);
        }
      } finally {
        if (active) setLoadingInit(false);
      }
    }
    init();
    return () => {
      active = false;
    };
  }, [initialCaseId, initialEvidenceId, loadRepositoryVideo]);

  useEffect(() => {
    if (skipInitialCaseEffectRef.current) {
      skipInitialCaseEffectRef.current = false;
      return undefined;
    }
    let active = true;
    Promise.allSettled([
      listEvidence({
        caseId: caseId || undefined,
        evidenceType: "Video",
        page: 1,
        pageSize: 100,
      }),
      getAllVideoAnalyses({ caseId: caseId || undefined }),
    ]).then(([evRes, listRes]) => {
      if (!active) return;
      setRepositoryVideos(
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
      getAllVideoAnalyses({ caseId: caseId || undefined })
        .then((items) => {
          setSavedAnalyses(items || []);
        })
        .catch(() => {});
    }, 4000);
    return () => window.clearTimeout(timer);
  }, [savedAnalyses, caseId]);

  const handleQueueVideoAnalysis = async () => {
    if (!videoMeta?.evidenceId || !caseId || !canSubmitOrReview || submitting) {
      setSourceError("Select an authorized case and Video evidence record first.");
      return;
    }
    setSourceError("");
    setWorkspaceNotice("");
    setSubmitting(true);
    try {
      const created = await createVideoAnalysis({
        caseId,
        evidenceId: videoMeta.evidenceId,
        durationSeconds: duration > 0 ? duration : null,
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
        `Queued ${created.analysisCode} for CCTV backend intelligence processing.`
      );
      if (!TERMINAL_STATUSES.has(created.processingStatus)) {
        startStatusPolling(created.id);
      } else {
        await refreshAnalysisDetails(created.id);
      }
    } catch (err) {
      setSourceError(err?.message || "Failed to queue CCTV video analysis.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleFrameCaptured = (frame) => {
    const selectedEv = repositoryVideos.find(
      (item) => item.id === (videoMeta?.evidenceId || selectedRepoId)
    );
    const nextFrame = {
      ...frame,
      id: `cap-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
      evidenceId: videoMeta?.evidenceId || selectedRepoId || "",
      evidenceCode: selectedEv?.evidenceCode || "",
      saved: false,
    };
    setCapturedFrames((prev) => {
      const next = [nextFrame, ...prev];
      capturedFramesRef.current = next;
      return next;
    });
    setWorkspaceNotice(
      `Captured frame at ${frame.timestampFormatted} (${frame.source === "backend" ? "backend extraction" : "browser capture"}).`
    );
  };

  const handleSaveCapturedFrameDerivative = async (frame) => {
    if (!activeRecord || !canSubmitOrReview || !frame?.blob) return;
    setSavingFrameId(frame.id);
    setSourceError("");
    try {
      const file = new File(
        [frame.blob],
        `${activeRecord.analysisCode}-frame-${frame.timestamp.toFixed(3)}s.png`,
        { type: "image/png" }
      );
      await createDerivative(activeRecord.id, {
        derivativeType: "EXTRACTED_FRAME",
        sourceOrigin: "INVESTIGATOR_CAPTURED",
        timestampSeconds: frame.timestamp,
        timestampFormatted: frame.timestampFormatted,
        note: `Investigator-captured frame at ${frame.timestampFormatted}`,
        file,
      });
      await refreshAnalysisDetails(activeRecord.id);
      setCapturedFrames((prev) => {
        const next = prev.map((f) =>
          f.id === frame.id ? { ...f, saved: true } : f
        );
        capturedFramesRef.current = next;
        return next;
      });
      setWorkspaceNotice(
        `Saved captured frame at ${frame.timestampFormatted} as derivative on ${activeRecord.analysisCode}.`
      );
    } catch (err) {
      setSourceError(err?.message || "Failed to save frame derivative.");
    } finally {
      setSavingFrameId("");
    }
  };

  const getDerivativeFileInfo = (deriv, blob, contentType, contentDisposition) => {
    let mimeType = (
      deriv.mimeType ||
      contentType ||
      blob.type ||
      ""
    ).split(";")[0].toLowerCase();

    // CCTV frame and visualization derivatives are generated as PNG images.
    // Some download responses return application/octet-stream instead of image/png.
    if (!mimeType || mimeType === "application/octet-stream" || mimeType === "binary/octet-stream") {
      mimeType = "image/png";
    }

    const extensions = {
      "image/png": ".png",
      "image/jpeg": ".jpg",
      "image/webp": ".webp",
      "image/bmp": ".bmp",
      "image/tiff": ".tiff",
      "application/pdf": ".pdf",
      "video/mp4": ".mp4",
    };
    const extension = extensions[mimeType] || ".png";

    const filenameMatch = contentDisposition?.match(
      /filename\*?=(?:UTF-8''|\")?([^\";]+)/i
    );
    let filename = "";
    if (filenameMatch?.[1]) {
      try {
        filename = decodeURIComponent(
          filenameMatch[1].replace(/[\"']/g, "").trim()
        );
      } catch {
        filename = filenameMatch[1].replace(/[\"']/g, "").trim();
      }
    }

    if (!filename) {
      const baseName = deriv.frameCode || deriv.derivativeType || "cctv-derivative";
      filename = `${baseName}-${deriv.id}`;
    }

    // Replace a generic or incorrect .bin suffix with the real image extension.
    if (/\.bin$/i.test(filename)) {
      filename = filename.replace(/\.bin$/i, extension);
    } else if (!/\.[a-z0-9]{2,5}$/i.test(filename)) {
      filename += extension;
    }

    return { mimeType, filename };
  };

  const handleDownloadDerivative = async (deriv) => {
    let url = "";
    try {
      const { blob, contentDisposition, contentType } =
        await downloadDerivativeBlob(deriv.id);

      if (!blob || blob.size === 0) {
        throw new Error("The derivative file is empty.");
      }

      const { mimeType, filename } = getDerivativeFileInfo(
        deriv, blob, contentType, contentDisposition
      );
      const downloadBlob = blob.type
        ? blob
        : new Blob([blob], { type: mimeType });

      url = URL.createObjectURL(downloadBlob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (err) {
      if (url) URL.revokeObjectURL(url);
      setSourceError(err?.message || "Failed to download derivative.");
    }
  };

  const handleViewDerivative = async (deriv) => {
    setPreviewLoadingId(deriv.id);
    setSourceError("");

    try {
      const { blob, contentType } = await downloadDerivativeBlob(deriv.id);
      if (!blob || blob.size === 0) {
        throw new Error("The derivative file is empty.");
      }

      const { mimeType } = getDerivativeFileInfo(deriv, blob, contentType, null);
      if (!mimeType.startsWith("image/")) {
        throw new Error(`Preview is unavailable for this file type: ${mimeType}`);
      }

      const previewBlob = blob.type
        ? blob
        : new Blob([blob], { type: mimeType });
      const url = URL.createObjectURL(previewBlob);
      setPreviewDerivative({
        id: deriv.id,
        title: deriv.frameCode || deriv.derivativeType || "CCTV derivative",
        url,
      });
    } catch (err) {
      setSourceError(err?.message || "Unable to preview derivative.");
    } finally {
      setPreviewLoadingId("");
    }
  };

  const closeDerivativePreview = () => {
    setPreviewDerivative(null);
  };

  useEffect(() => {
    return () => {
      if (previewDerivative?.url) {
        URL.revokeObjectURL(previewDerivative.url);
      }
    };
  }, [previewDerivative]);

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
      setWorkspaceNotice("Video analysis record archived.");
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

  const prelim = activeRecord?.preliminaryResultsJson || null;
  const tracks = Array.isArray(prelim?.tracks)
    ? prelim.tracks
    : Array.isArray(prelim?.tracking_summaries)
    ? prelim.tracking_summaries
    : [];

  return (
    <div className="space-y-5">
      <div className="rounded-xl border border-[rgba(0,200,232,0.3)] bg-[#0B1018] px-4 py-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-start gap-2.5 text-xs text-[#D8E2EA]">
          <ShieldAlert className="h-4 w-4 text-[#00C8E8] shrink-0 mt-0.5" />
          <p className="leading-relaxed">
            <span className="font-semibold text-[#00C8E8]">
              CCTV Tracking &amp; AI Disclaimer:
            </span>{" "}
            Temporary tracking IDs are trajectory labels only and{" "}
            <strong>never establish personal identity</strong>. All AI outputs
            require human forensic review (
            <code className="font-mono-tech">human_review_required: true</code>).
          </p>
        </div>
        <span className="font-mono-tech rounded border border-[rgba(0,200,232,0.35)] bg-[#101D2B] px-2 py-0.5 text-[10px] uppercase tracking-wider text-[#00C8E8]">
          {activeRecord?.aiInferenceMode || "FASTAPI WORKER"}
        </span>
      </div>

      {/* Case + Video Selection */}
      <section className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-4 sm:p-5 space-y-4">
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12 items-end">
          <div className="lg:col-span-4 space-y-1.5">
            <label
              htmlFor="vid-case-select"
              className="flex items-center gap-1.5 text-xs font-medium text-[#D8E2EA]"
            >
              <Database className="h-3.5 w-3.5 text-[#00C8E8]" />
              <span>1. Select Case (UUID)</span>
            </label>
            <select
              id="vid-case-select"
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
              htmlFor="repo-video-select"
              className="flex items-center gap-1.5 text-xs font-medium text-[#D8E2EA]"
            >
              <Database className="h-3.5 w-3.5 text-[#00C8E8]" />
              <span>2. Select Video Evidence (UUID)</span>
            </label>
            <select
              id="repo-video-select"
              value={selectedRepoId}
              onChange={(e) => {
                setSelectedRepoId(e.target.value);
                loadRepositoryVideo(e.target.value);
              }}
              className="te-input w-full px-3 py-2 text-xs cursor-pointer"
            >
              <option value="" className="bg-[#0B1018]">
                {repositoryVideos.length > 0
                  ? "Select Video evidence from vault..."
                  : "No Video evidence found"}
              </option>
              {repositoryVideos.map((item) => (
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
                disabled={submitting || !videoMeta?.evidenceId || !caseId}
                onClick={handleQueueVideoAnalysis}
                className="te-btn-primary w-full px-4 py-2 text-xs font-semibold cursor-pointer disabled:opacity-50"
              >
                {submitting ? "Queueing..." : "Queue CCTV Video Analysis"}
              </button>
            ) : (
              <span className="text-xs text-amber-300">
                Read-only role (submission disabled)
              </span>
            )}
          </div>
        </div>

        {loadingSource && (
          <p className="text-xs text-[#00C8E8]">Loading video from vault...</p>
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

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12 items-start">
        <div className="xl:col-span-8 space-y-5">
          <VideoPlayerWorkspace
            videoRef={videoRef}
            videoUrl={videoUrl}
            videoName={videoMeta?.filename || ""}
            evidenceId={videoMeta?.evidenceId || ""}
            evidenceCode={
              repositoryVideos.find((v) => v.id === videoMeta?.evidenceId)
                ?.evidenceCode || ""
            }
            duration={duration}
            currentTime={currentTime}
            onDurationLoaded={setDuration}
            onTimeUpdate={setCurrentTime}
            onSeekTo={(t) => {
              if (videoRef.current) {
                videoRef.current.currentTime = t;
              }
              setCurrentTime(t);
            }}
            fileError={sourceError}
            capturedFrames={capturedFrames}
            onCaptureFrame={handleFrameCaptured}
            onFallbackExtractFrame={
              videoMeta?.evidenceId
                ? (ts) => extractVideoFrameBlob(videoMeta.evidenceId, ts)
                : undefined
            }
            onSaveCapturedFrame={
              activeRecord && canSubmitOrReview
                ? handleSaveCapturedFrameDerivative
                : undefined
            }
            savingFrameId={savingFrameId}
          />

          {/* Tracking Summaries */}
          <section className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-4 sm:p-5 space-y-3">
            <div className="flex items-center justify-between border-b border-[rgba(110,150,180,0.14)] pb-2.5">
              <h2 className="text-sm font-semibold uppercase tracking-wider text-[#D8E2EA]">
                Backend CCTV Tracking &amp; Analysis Summary
              </h2>
              <span className="font-mono-tech text-[10px] text-[#00C8E8]">
                TRACKING ≠ IDENTITY
              </span>
            </div>
            {!prelim ? (
              <p className="text-xs text-[#8293A5]">
                No preliminary CCTV tracking results available yet.
              </p>
            ) : tracks.length > 0 ? (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                {tracks.map((tr, idx) => (
                  <div
                    key={idx}
                    className="rounded-lg border border-[rgba(110,150,180,0.16)] bg-[#0B1018] p-3 text-xs space-y-1"
                  >
                    <p className="font-semibold text-[#D8E2EA]">
                      Track #{tr.track_id ?? idx + 1} •{" "}
                      {tr.object_class || tr.class_name || "Object"}
                    </p>
                    <p className="text-[11px] text-[#8293A5]">
                      Frames: {tr.frame_count ?? "—"}
                    </p>
                  </div>
                ))}
              </div>
            ) : activeRecord?.processingStatus === "Failed" ? (
              <p className="text-xs text-red-400">
                Video processing failed{prelim.error ? `: ${prelim.error}` : "."}
              </p>
            ) : (
              <div className="space-y-2 text-xs text-[#8293A5]">
                <p>
                  Backend processing completed with 0 detected object tracks
                  {typeof prelim.sampled_frame_count === "number"
                    ? ` across ${prelim.sampled_frame_count} sampled frame(s)`
                    : ""}
                  .
                </p>
                <div className="flex flex-wrap gap-3 font-mono-tech text-[11px] text-[#D8E2EA]">
                  {prelim.model_name && <span>Model: {prelim.model_name}</span>}
                  {typeof prelim.processing_duration_ms === "number" && (
                    <span>Duration: {prelim.processing_duration_ms} ms</span>
                  )}
                  {Array.isArray(prelim.authenticity?.indicators) && (
                    <span>
                      Authenticity checks: {prelim.authenticity.indicators.length}
                    </span>
                  )}
                </div>
                {prelim.uncertainty_statement && (
                  <p className="text-[11px] text-[#8293A5]">
                    {prelim.uncertainty_statement}
                  </p>
                )}
              </div>
            )}
          </section>

          {/* Derivatives */}
          {activeRecord && (
            <section className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-4 sm:p-5 space-y-3">
              <h2 className="text-sm font-semibold uppercase tracking-wider text-[#D8E2EA] border-b border-[rgba(110,150,180,0.14)] pb-2.5">
                Extracted Frames &amp; Derivatives ({derivatives.length})
              </h2>
              {derivatives.length === 0 ? (
                <p className="text-xs text-[#8293A5]">
                  No derivatives recorded yet.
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
                            {d.derivativeType}{" "}
                            {d.timestampFormatted ? `@ ${d.timestampFormatted}` : ""}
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
                        <div className="flex items-center gap-2">
                          <button
                            type="button"
                            onClick={() => handleViewDerivative(d)}
                            disabled={Boolean(previewLoadingId)}
                            className="inline-flex items-center gap-1 rounded border border-[rgba(0,200,232,0.4)] bg-[#101D2B] px-2.5 py-1 text-[11px] text-[#00C8E8] hover:border-[#00C8E8] cursor-pointer disabled:opacity-50"
                          >
                            <Eye className="h-3.5 w-3.5" />
                            <span>{previewLoadingId === d.id ? "Loading..." : "View"}</span>
                          </button>
                          {d.sha256Hash && (
                            <button
                              type="button"
                              onClick={() => handleVerifyDerivative(d.id)}
                              className="inline-flex items-center gap-1 rounded border border-[rgba(110,150,180,0.25)] px-2.5 py-1 text-[11px] text-[#D8E2EA] hover:border-[#00C8E8] cursor-pointer"
                            >
                              <ShieldCheck className="h-3.5 w-3.5 text-[#00C8E8]" />
                              <span>Verify</span>
                            </button>
                          )}
                          <button
                            type="button"
                            onClick={() => handleDownloadDerivative(d)}
                            className="inline-flex items-center gap-1 rounded border border-[rgba(0,200,232,0.4)] bg-[#101D2B] px-2.5 py-1 text-[11px] text-[#00C8E8] hover:border-[#00C8E8] cursor-pointer"
                          >
                            <Download className="h-3.5 w-3.5" />
                            <span>Download</span>
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </section>
          )}

          <VideoComparisonPanel repoVideos={repositoryVideos} />
        </div>

        <div className="xl:col-span-4 space-y-5">
          <VideoReviewPanel
            hasVideo={Boolean(videoUrl)}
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

      {/* Saved Video Analyses */}
      <section className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-4 sm:p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="flex items-center gap-2 text-sm font-semibold uppercase tracking-wider text-[#D8E2EA]">
            <History className="h-4 w-4 text-[#00C8E8]" />
            <span>
              Video Analyses ({savedAnalyses.length}) • Pending Reviews (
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
            No CCTV video analysis records found.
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
                    loadRepositoryVideo(rec.evidenceId),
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

      {previewDerivative && (
        <div
          className="fixed inset-0 z-[100] flex items-center justify-center bg-black/85 p-4"
          onClick={closeDerivativePreview}
        >
          <div
            className="relative w-full max-w-5xl rounded-xl border border-[rgba(0,200,232,0.4)] bg-[#0D141E] p-4 shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="mb-3 flex items-center justify-between gap-3">
              <h3 className="text-sm font-semibold text-[#D8E2EA]">
                {previewDerivative.title} — Preview
              </h3>
              <button
                type="button"
                onClick={closeDerivativePreview}
                className="rounded border border-white/20 p-1.5 text-[#D8E2EA] hover:border-[#00C8E8] hover:text-[#00C8E8]"
                aria-label="Close preview"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="flex max-h-[75vh] items-center justify-center overflow-auto rounded-lg bg-black/40 p-2">
              <img
                src={previewDerivative.url}
                alt={previewDerivative.title}
                className="max-h-[70vh] max-w-full rounded object-contain"
              />
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
