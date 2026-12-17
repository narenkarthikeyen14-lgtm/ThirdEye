import { AlertTriangle, Eye, Layers, ScanSearch, Sparkles } from "lucide-react";
import { formatDateTime } from "../cases/caseBadges";

/**
 * Displays clearly labelled simulated AI analysis results.
 * Never presents simulated detections as actual forensic findings.
 */
export default function AnalysisResultsPanel({
  results,
  running,
  showBoxes,
  onToggleBoxes,
}) {
  return (
    <section
      aria-label="Simulated AI Analysis Results"
      className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-4 sm:p-5 space-y-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[rgba(110,150,180,0.14)] pb-3">
        <div>
          <h2 className="text-sm font-semibold uppercase tracking-wider text-[#D8E2EA]">
            AI Analysis Results
          </h2>
          <p className="mt-0.5 text-[11px] text-[#8293A5]">
            Preliminary indicators requiring human forensic expert verification
          </p>
        </div>
        <span className="font-mono-tech rounded border border-amber-500/40 bg-amber-950/30 px-2 py-0.5 text-[10px] uppercase tracking-wider text-amber-300">
          SIMULATED DEMO OUTPUT
        </span>
      </div>

      {running ? (
        <div className="rounded-lg border border-[rgba(0,200,232,0.3)] bg-[#0B1018] p-6 text-center space-y-2">
          <div className="mx-auto h-6 w-6 animate-spin rounded-full border-2 border-[#00C8E8] border-t-transparent" />
          <p className="text-xs font-medium text-[#D8E2EA]">
            Generating simulated frontend analysis cues...
          </p>
          <p className="text-[11px] text-[#8293A5]">
            Original image remains unmodified.
          </p>
        </div>
      ) : !results ? (
        <div className="rounded-lg border border-[rgba(110,150,180,0.14)] bg-[#0B1018] p-6 text-center space-y-1.5">
          <ScanSearch className="h-6 w-6 text-[#00C8E8] mx-auto" />
          <p className="text-xs font-medium text-[#D8E2EA]">
            No Simulated Analysis Run Yet
          </p>
          <p className="text-[11px] text-[#8293A5]">
            Load an image and click &ldquo;Run Simulated Analysis&rdquo; to
            preview demo object detections, scene tags, and quality notes.
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          {/* Mandatory Simulated Disclaimer */}
          <div className="flex items-start gap-2.5 rounded-lg border border-amber-500/40 bg-amber-950/25 px-3.5 py-2.5 text-xs text-amber-200">
            <AlertTriangle className="h-4 w-4 shrink-0 text-amber-300 mt-0.5" />
            <p className="leading-relaxed">{results.modelDisclaimer}</p>
          </div>

          {/* Processing Status & Timestamp */}
          <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 text-xs">
            <div className="rounded-lg border border-[rgba(110,150,180,0.14)] bg-[#0B1018] p-3">
              <p className="text-[#8293A5]">Processing Status</p>
              <p className="font-mono-tech mt-1 font-medium text-[#00C8E8]">
                {results.processingStatus}
              </p>
            </div>
            <div className="rounded-lg border border-[rgba(110,150,180,0.14)] bg-[#0B1018] p-3">
              <p className="text-[#8293A5]">Analysis Timestamp</p>
              <p className="font-mono-tech mt-1 text-[#D8E2EA]">
                {formatDateTime(results.analyzedAt)}
              </p>
            </div>
          </div>

          {/* Scene Classification */}
          <div className="rounded-lg border border-[rgba(110,150,180,0.16)] bg-[#0B1018] p-3.5 space-y-1.5">
            <div className="flex items-center justify-between gap-2">
              <span className="flex items-center gap-1.5 text-xs font-semibold text-[#D8E2EA]">
                <Layers className="h-3.5 w-3.5 text-[#00C8E8]" />
                <span>Scene Classification (Demo)</span>
              </span>
              <span className="font-mono-tech text-[11px] text-[#00C8E8]">
                {Math.round(results.sceneClassification.confidence * 100)}%
                simulated confidence
              </span>
            </div>
            <p className="text-xs text-[#D8E2EA]">
              {results.sceneClassification.label}
            </p>
            <p className="text-[11px] text-[#8293A5]">
              {results.sceneClassification.secondaryTag}
            </p>
          </div>

          {/* Detected Objects with Confidence Scores */}
          <div className="rounded-lg border border-[rgba(110,150,180,0.16)] bg-[#0B1018] p-3.5 space-y-2.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="flex items-center gap-1.5 text-xs font-semibold text-[#D8E2EA]">
                <ScanSearch className="h-3.5 w-3.5 text-[#00C8E8]" />
                <span>Simulated Object Detections</span>
              </span>
              <button
                type="button"
                onClick={onToggleBoxes}
                className="inline-flex items-center gap-1 rounded border border-[rgba(0,200,232,0.35)] bg-[#101D2B] px-2 py-0.5 text-[11px] text-[#00C8E8] cursor-pointer"
              >
                <Eye className="h-3 w-3" />
                <span>{showBoxes ? "Hide Boxes" : "Show Boxes"}</span>
              </button>
            </div>

            <div className="space-y-2">
              {results.detections.map((det) => (
                <div
                  key={det.id}
                  className="flex items-center justify-between gap-2 rounded border border-[rgba(110,150,180,0.12)] bg-[#0D141E] px-3 py-2 text-xs"
                >
                  <div className="min-w-0">
                    <p className="font-medium text-[#D8E2EA] truncate">
                      {det.label}
                    </p>
                    <p className="text-[11px] text-[#8293A5]">{det.note}</p>
                  </div>
                  <span className="font-mono-tech shrink-0 rounded border border-[#267BFF]/45 bg-[#267BFF]/15 px-2 py-0.5 text-[11px] text-[#7CB2FF]">
                    {Math.round(det.confidence * 100)}%
                  </span>
                </div>
              ))}
            </div>
          </div>

          {/* Image Quality Observations */}
          <div className="rounded-lg border border-[rgba(110,150,180,0.16)] bg-[#0B1018] p-3.5 space-y-2">
            <span className="flex items-center gap-1.5 text-xs font-semibold text-[#D8E2EA]">
              <Sparkles className="h-3.5 w-3.5 text-[#00C8E8]" />
              <span>Image Quality Observations</span>
            </span>
            <ul className="space-y-1.5 text-xs text-[#8293A5] list-disc pl-4">
              {results.qualityObservations.map((obs, idx) => (
                <li key={idx} className="leading-relaxed">
                  {obs}
                </li>
              ))}
            </ul>
          </div>

          {/* Potential Areas Requiring Investigator Review */}
          <div className="rounded-lg border border-[rgba(0,200,232,0.28)] bg-[#101D2B]/65 p-3.5 space-y-2">
            <p className="text-xs font-semibold text-[#D8E2EA]">
              Suggested Areas for Human Investigator Review
            </p>
            <ul className="space-y-1.5 text-xs text-[#8293A5] list-disc pl-4">
              {results.reviewSuggestions.map((item, idx) => (
                <li key={idx} className="leading-relaxed">
                  {item}
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}
    </section>
  );
}
