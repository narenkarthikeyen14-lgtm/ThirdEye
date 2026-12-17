import { useEffect, useRef, useState } from "react";
import { SplitSquareHorizontal, Upload } from "lucide-react";
import { downloadEvidenceBlob } from "../../services/evidenceService";
import { formatFileSize } from "../../services/evidenceHash";
import {
  formatVideoTimestamp,
  isSupportedVideoFile,
} from "../../services/videoIntelligenceService";

function useComparisonSlot(repoVideos) {
  const [selectedRepoId, setSelectedRepoId] = useState("");
  const [slotMeta, setSlotMeta] = useState(null);
  const [slotUrl, setSlotUrl] = useState("");
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [slotError, setSlotError] = useState("");
  const urlRef = useRef("");

  useEffect(() => {
    return () => {
      if (urlRef.current) {
        URL.revokeObjectURL(urlRef.current);
      }
    };
  }, []);

  const setUrlSafely = (nextUrl) => {
    if (urlRef.current) {
      URL.revokeObjectURL(urlRef.current);
    }
    urlRef.current = nextUrl;
    setSlotUrl(nextUrl);
    setCurrentTime(0);
    setDuration(0);
  };

  const selectRepositoryVideo = async (evidenceId) => {
    setSelectedRepoId(evidenceId);
    setSlotError("");
    if (!evidenceId) {
      setUrlSafely("");
      setSlotMeta(null);
      return;
    }

    const meta = repoVideos.find((v) => v.id === evidenceId);
    if (!meta) return;

    try {
      const { blob } = await downloadEvidenceBlob(evidenceId);
      setUrlSafely(URL.createObjectURL(blob));
      setSlotMeta({
        evidenceId: meta.id,
        caseId: meta.caseId,
        filename: meta.originalFilename,
        fileSize: meta.fileSizeBytes ?? meta.fileSize,
        sha256: meta.sha256Hash ?? meta.sha256,
      });
    } catch (err) {
      setSlotError(err.message || "Failed to load comparison video.");
    }
  };

  const loadLocalFile = (file) => {
    setSlotError("");
    if (!isSupportedVideoFile(file)) {
      setSlotError("Unsupported comparison video format (use MP4, MOV, AVI).");
      return;
    }
    setSelectedRepoId("");
    setUrlSafely(URL.createObjectURL(file));
    setSlotMeta({
      evidenceId: "",
      caseId: "",
      filename: file.name,
      fileSize: file.size,
      sha256: "",
    });
  };

  return {
    selectedRepoId,
    slotMeta,
    slotUrl,
    currentTime,
    setCurrentTime,
    duration,
    setDuration,
    slotError,
    selectRepositoryVideo,
    loadLocalFile,
  };
}

/**
 * Side-by-side CCTV Video Comparison section supporting independent playback,
 * metadata/timestamp readouts, and manual comparison notes.
 */
export default function VideoComparisonPanel({
  repoVideos = [],
  comparisonNotes,
  onComparisonNotesChange,
}) {
  const slotA = useComparisonSlot(repoVideos);
  const slotB = useComparisonSlot(repoVideos);
  const [comparisonResult, setComparisonResult] = useState(null);
const [comparisonHistory, setComparisonHistory] = useState([]);

const canCompare = Boolean(slotA.slotMeta && slotB.slotMeta);

const runComparison = () => {
  if (!canCompare) return;

  const a = slotA.slotMeta;
  const b = slotB.slotMeta;

  const findings = [];

  if (a.evidenceId && b.evidenceId && a.evidenceId === b.evidenceId) {
    findings.push("Both streams reference the same evidence item.");
  } else {
    findings.push("The streams reference separate video selections.");
  }

  if (a.sha256 && b.sha256) {
    findings.push(
      a.sha256 === b.sha256
        ? "SHA-256 hashes match: both files have identical content."
        : "SHA-256 hashes differ: the files are not byte-for-byte identical."
    );
  } else {
    findings.push("Hash comparison unavailable for one or both local clips.");
  }

  if (a.caseId && b.caseId) {
    findings.push(
      a.caseId === b.caseId
        ? "Both evidence items belong to the same case."
        : "The evidence items belong to different cases."
    );
  }

  const durationDifference = Math.abs(slotA.duration - slotB.duration);

  findings.push(
    `Duration difference: ${durationDifference.toFixed(2)} seconds.`
  );

  if (a.fileSize != null && b.fileSize != null) {
    findings.push(
      `File size difference: ${Math.abs(a.fileSize - b.fileSize)} bytes.`
    );
  }

  const result = {
    id: `VC-${Date.now()}`,
    createdAt: new Date().toLocaleString(),
    videoA: a.filename,
    videoB: b.filename,
    findings,
    notes: comparisonNotes || "No investigator notes provided.",
    status: "METADATA_COMPARISON",
  };

  setComparisonResult(result);
  setComparisonHistory((previous) => [result, ...previous]);
};

  const slots = [
    { key: "A", label: "Comparison Stream A", state: slotA },
    { key: "B", label: "Comparison Stream B", state: slotB },
  ];

  return (
    <section
      aria-label="Side-by-Side Video Comparison"
      className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-4 sm:p-5 space-y-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[rgba(110,150,180,0.14)] pb-3">
        <div className="flex items-center gap-2">
          <SplitSquareHorizontal className="h-4 w-4 text-[#00C8E8]" />
          <div>
            <h2 className="text-sm font-semibold uppercase tracking-wider text-[#D8E2EA]">
              Video Comparison
            </h2>
            <p className="text-[11px] text-[#8293A5]">
              Independent side-by-side playback — no automatic synchronization or
              matching is claimed
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={runComparison}
          disabled={!canCompare}
          className="rounded-lg bg-[#00BBD8] px-4 py-2 text-xs font-semibold text-[#06121A] hover:bg-[#35DDF2] disabled:cursor-not-allowed disabled:opacity-40"
        >
        Run Comparison
        </button>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {slots.map(({ key, label, state }) => (
          <div
            key={key}
            className="rounded-lg border border-[rgba(110,150,180,0.16)] bg-[#0B1018] p-3.5 space-y-3"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs font-semibold text-[#D8E2EA]">
                {label}
              </span>
              <span className="font-mono-tech text-[11px] text-[#00C8E8]">
                {formatVideoTimestamp(state.currentTime)} /{" "}
                {formatVideoTimestamp(state.duration)}
              </span>
            </div>

            <div className="flex flex-col gap-2 sm:flex-row">
              <select
                value={state.selectedRepoId}
                onChange={(e) => state.selectRepositoryVideo(e.target.value)}
                aria-label={`${label} repository video`}
                className="te-input flex-1 px-2.5 py-1.5 text-xs cursor-pointer"
              >
                <option value="" className="bg-[#0B1018]">
                  {repoVideos.length > 0
                    ? "Select repository video..."
                    : "No repository videos"}
                </option>
                {repoVideos.map((v) => (
                  <option key={v.id} value={v.id} className="bg-[#0B1018]">
                    {v.id} — {v.evidenceName}
                  </option>
                ))}
              </select>

              <label className="inline-flex items-center justify-center gap-1 rounded-lg border border-[rgba(110,150,180,0.25)] bg-[#0D141E] px-2.5 py-1.5 text-[11px] font-medium text-[#D8E2EA] hover:border-[#00C8E8]/50 cursor-pointer shrink-0">
                <Upload className="h-3 w-3 text-[#00C8E8]" />
                <span>Load Clip</span>
                <input
                  type="file"
                  accept=".mp4,.mov,.avi"
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    e.target.value = "";
                    if (f) state.loadLocalFile(f);
                  }}
                  className="sr-only"
                />
              </label>
            </div>

            {state.slotError && (
              <p role="alert" className="text-xs text-red-400">
                {state.slotError}
              </p>
            )}

            {state.slotUrl ? (
              <div className="space-y-2">
                <video
                  controls
                  preload="metadata"
                  src={state.slotUrl}
                  onLoadedMetadata={(e) =>
                    state.setDuration(
                      Number.isFinite(e.currentTarget.duration)
                        ? e.currentTarget.duration
                        : 0
                    )
                  }
                  onTimeUpdate={(e) =>
                    state.setCurrentTime(e.currentTarget.currentTime)
                  }
                  className="max-h-52 w-full rounded border border-[rgba(110,150,180,0.18)] bg-black"
                />
                {state.slotMeta && (
                  <div className="flex flex-wrap justify-between gap-2 text-[11px] text-[#8293A5]">
                    <span className="font-mono-tech text-[#D8E2EA] truncate max-w-[200px]">
                      {state.slotMeta.filename}
                    </span>
                    <span className="font-mono-tech">
                      {formatFileSize(state.slotMeta.fileSize)}
                      {state.slotMeta.evidenceId
                        ? ` • ${state.slotMeta.evidenceId}`
                        : ""}
                    </span>
                  </div>
                )}
              </div>
            ) : (
              <div className="flex h-40 items-center justify-center rounded border border-dashed border-[rgba(110,150,180,0.22)] bg-[#050608] text-xs text-[#8293A5] text-center px-4">
                Select a repository video or load a local clip for independent
                side-by-side review.
              </div>
            )}
          </div>
        ))}
      </div>
      {comparisonResult && (
  <div className="rounded-lg border border-[#00C8E8]/30 bg-[#101D2B] p-4 space-y-3">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h3 className="text-sm font-semibold text-[#00C8E8]">
        VIDEO COMPARISON REPORT
      </h3>
      <span className="text-[10px] text-amber-300">
        METADATA-BASED • NOT AI AUTHENTICITY VERIFICATION
      </span>
    </div>

    <p className="text-xs text-[#D8E2EA]">
      Comparison ID: {comparisonResult.id}
    </p>

    <div className="grid gap-3 sm:grid-cols-2">
      <div className="rounded border border-white/10 p-3">
        <p className="text-[10px] text-[#8293A5]">VIDEO A</p>
        <p className="break-all text-xs text-white">
          {comparisonResult.videoA}
        </p>
      </div>

      <div className="rounded border border-white/10 p-3">
        <p className="text-[10px] text-[#8293A5]">VIDEO B</p>
        <p className="break-all text-xs text-white">
          {comparisonResult.videoB}
        </p>
      </div>
    </div>

    <h4 className="text-xs font-semibold text-white">
      Comparison Findings
    </h4>

    <ul className="list-disc space-y-2 pl-5 text-xs text-[#D8E2EA]">
      {comparisonResult.findings.map((finding, index) => (
        <li key={index}>{finding}</li>
      ))}
    </ul>

    <div className="rounded border border-white/10 p-3">
      <p className="text-[10px] text-[#8293A5]">INVESTIGATOR NOTES</p>
      <p className="whitespace-pre-wrap text-xs text-[#D8E2EA]">
        {comparisonResult.notes}
      </p>
    </div>

    <p className="text-[10px] text-amber-300">
      This report does not establish video authenticity, manipulation,
      or event identity. Frame-level and forensic authenticity analysis
      must be performed separately.
    </p>
  </div>
)}

{comparisonHistory.length > 0 && (
  <div className="rounded-lg border border-white/10 p-3 space-y-2">
    <h3 className="text-xs font-semibold text-[#00C8E8]">
      SESSION COMPARISON HISTORY ({comparisonHistory.length})
    </h3>

    {comparisonHistory.map((item) => (
      <div key={item.id} className="border-b border-white/10 py-2">
        <p className="text-xs text-white">{item.id}</p>
        <p className="text-[10px] text-[#8293A5]">
          {item.createdAt} • {item.videoA} vs {item.videoB}
        </p>
      </div>
    ))}
  </div>
)}
      {/* Manual Comparison Notes */}
      <div className="space-y-1.5">
        <label
          htmlFor="video-comparison-notes"
          className="block text-xs font-medium text-[#D8E2EA]"
        >
          Manual Comparison Notes
        </label>
        <textarea
          id="video-comparison-notes"
          rows={2}
          value={comparisonNotes}
          onChange={(e) => onComparisonNotesChange(e.target.value)}
          placeholder="Document manual timestamp offsets, camera viewpoint differences, or visual observations between the two clips..."
          className="te-input w-full px-3 py-2 text-xs leading-relaxed"
        />
      </div>
    </section>
  );
}
