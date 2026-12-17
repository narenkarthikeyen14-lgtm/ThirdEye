import {
  Crosshair,
  Download,
  Eye,
  Layers,
  Play,
  RotateCcw,
  ScanSearch,
  Sliders,
  SplitSquareHorizontal,
  Sparkles,
} from "lucide-react";
import { ANALYSIS_TOOLS } from "../../services/imageAnalysisService";

const TOOL_ICONS = {
  object_detection: ScanSearch,
  scene_classification: Layers,
  image_enhancement: Sliders,
  quality_assessment: Sparkles,
  roi_selection: Crosshair,
  image_comparison: SplitSquareHorizontal,
};

/**
 * Forensic Image Analysis Tools panel housing the 6 workspace tools,
 * non-destructive enhancement sliders, ROI controls, comparison slider,
 * and simulated analysis runner.
 */
export default function AnalysisToolsPanel({
  activeTool,
  onSelectTool,
  hasImage,
  enhancements,
  onEnhancementChange,
  onResetEnhancements,
  onDownloadEnhanced,
  downloadingEnhanced,
  showBoxes,
  onToggleBoxes,
  roiDrawActive,
  onToggleRoiDraw,
  roi,
  onClearRoi,
  comparisonActive,
  onToggleComparison,
  comparisonSplit,
  onComparisonSplitChange,
  runningAnalysis,
  onRunSimulatedAnalysis,
}) {
  const handleSlider = (key) => (e) => {
    onEnhancementChange({
      ...enhancements,
      [key]: Number(e.target.value),
    });
  };

  return (
    <aside
      aria-label="Image Analysis Tools"
      className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-4 sm:p-5 space-y-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[rgba(110,150,180,0.14)] pb-3">
        <div>
          <h2 className="text-sm font-semibold uppercase tracking-wider text-[#D8E2EA]">
            Image Analysis Tools
          </h2>
          <p className="mt-0.5 text-[11px] text-[#8293A5]">
            Frontend prototype tools — original evidence remains untouched
          </p>
        </div>
        <button
          type="button"
          onClick={onRunSimulatedAnalysis}
          disabled={!hasImage || runningAnalysis}
          className="te-btn-primary inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-semibold disabled:opacity-50 cursor-pointer"
        >
          <Play className="h-3.5 w-3.5" />
          <span>
            {runningAnalysis
              ? "Running Demo..."
              : "Run Simulated Analysis"}
          </span>
        </button>
      </div>

      {/* Tool Selector Grid */}
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
        {ANALYSIS_TOOLS.map((tool) => {
          const Icon = TOOL_ICONS[tool.id] || ScanSearch;
          const isActive = activeTool === tool.id;
          return (
            <button
              key={tool.id}
              type="button"
              onClick={() => onSelectTool(tool.id)}
              className={`flex items-start gap-2.5 rounded-lg border p-3 text-left transition-colors cursor-pointer ${
                isActive
                  ? "border-[#00C8E8]/60 bg-[#101D2B]"
                  : "border-[rgba(110,150,180,0.16)] bg-[#0B1018] hover:border-[rgba(0,200,232,0.35)]"
              }`}
            >
              <Icon
                className={`mt-0.5 h-4 w-4 shrink-0 ${
                  isActive ? "text-[#00C8E8]" : "text-[#8293A5]"
                }`}
              />
              <div className="min-w-0">
                <p className="text-xs font-medium text-[#D8E2EA]">
                  {tool.label}
                </p>
                <p className="mt-0.5 text-[11px] text-[#8293A5] leading-snug">
                  {tool.shortDesc}
                </p>
              </div>
            </button>
          );
        })}
      </div>

      {/* Active Tool Control Strip */}
      <div className="rounded-lg border border-[rgba(110,150,180,0.16)] bg-[#0B1018] p-4 space-y-4">
        {activeTool === "image_enhancement" && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-xs font-semibold text-[#D8E2EA]">
                  Working Copy Adjustments (Non-Destructive)
                </h3>
                <p className="text-[11px] text-[#8293A5]">
                  Adjustments apply only to the working copy; original evidence
                  is never modified.
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={onResetEnhancements}
                  disabled={!hasImage}
                  className="inline-flex items-center gap-1 rounded border border-[rgba(110,150,180,0.25)] bg-[#0D141E] px-2.5 py-1.5 text-[11px] font-medium text-[#D8E2EA] hover:border-[#00C8E8]/50 disabled:opacity-50 cursor-pointer"
                >
                  <RotateCcw className="h-3 w-3 text-[#00C8E8]" />
                  <span>Reset</span>
                </button>
                <button
                  type="button"
                  onClick={onDownloadEnhanced}
                  disabled={!hasImage || downloadingEnhanced}
                  className="inline-flex items-center gap-1.5 rounded border border-[rgba(0,200,232,0.45)] bg-[#101D2B] px-3 py-1.5 text-[11px] font-semibold text-[#00C8E8] hover:border-[#00C8E8] disabled:opacity-50 cursor-pointer"
                >
                  <Download className="h-3 w-3" />
                  <span>
                    {downloadingEnhanced
                      ? "Exporting..."
                      : "Download Enhanced Working Copy"}
                  </span>
                </button>
              </div>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
              {[
                {
                  key: "brightness",
                  label: "Brightness",
                  min: 50,
                  max: 160,
                  unit: "%",
                },
                {
                  key: "contrast",
                  label: "Contrast",
                  min: 50,
                  max: 160,
                  unit: "%",
                },
                {
                  key: "sharpness",
                  label: "Sharpness",
                  min: 0,
                  max: 100,
                  unit: "%",
                },
                {
                  key: "grayscale",
                  label: "Grayscale",
                  min: 0,
                  max: 100,
                  unit: "%",
                },
                {
                  key: "zoom",
                  label: "Zoom",
                  min: 100,
                  max: 250,
                  unit: "%",
                },
              ].map((ctrl) => (
                <div key={ctrl.key} className="space-y-1">
                  <div className="flex items-center justify-between text-[11px]">
                    <label
                      htmlFor={`slider-${ctrl.key}`}
                      className="text-[#D8E2EA]"
                    >
                      {ctrl.label}
                    </label>
                    <span className="font-mono-tech text-[#00C8E8]">
                      {enhancements[ctrl.key]}
                      {ctrl.unit}
                    </span>
                  </div>
                  <input
                    id={`slider-${ctrl.key}`}
                    type="range"
                    min={ctrl.min}
                    max={ctrl.max}
                    value={enhancements[ctrl.key]}
                    disabled={!hasImage}
                    onChange={handleSlider(ctrl.key)}
                    className="w-full accent-[#00C8E8] cursor-pointer"
                  />
                </div>
              ))}
            </div>
          </div>
        )}

        {activeTool === "roi_selection" && (
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div className="space-y-1">
              <h3 className="text-xs font-semibold text-[#D8E2EA]">
                Region of Interest (ROI) Selection
              </h3>
              <p className="text-[11px] text-[#8293A5]">
                {roi && roi.width > 1
                  ? `Selected ROI: X=${Math.round(roi.x)}%, Y=${Math.round(
                      roi.y
                    )}%, W=${Math.round(roi.width)}%, H=${Math.round(
                      roi.height
                    )}%`
                  : "Enable ROI draw mode and drag across the preview image to highlight a target region."}
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                disabled={!hasImage}
                onClick={onToggleRoiDraw}
                className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium disabled:opacity-50 cursor-pointer ${
                  roiDrawActive
                    ? "border-amber-400 bg-amber-950/35 text-amber-300"
                    : "border-[rgba(0,200,232,0.45)] bg-[#101D2B] text-[#00C8E8]"
                }`}
              >
                <Crosshair className="h-3.5 w-3.5" />
                <span>
                  {roiDrawActive ? "Exit ROI Draw Mode" : "Draw ROI on Image"}
                </span>
              </button>
              {roi && (
                <button
                  type="button"
                  onClick={onClearRoi}
                  className="rounded-lg border border-[rgba(110,150,180,0.25)] bg-[#0D141E] px-3 py-1.5 text-xs text-[#D8E2EA] hover:border-red-400/50 cursor-pointer"
                >
                  Clear ROI
                </button>
              )}
            </div>
          </div>
        )}

        {activeTool === "image_comparison" && (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-xs font-semibold text-[#D8E2EA]">
                  Original vs Enhanced Working Copy Comparison
                </h3>
                <p className="text-[11px] text-[#8293A5]">
                  Compare the unmodified original side-by-side with the
                  enhanced working copy.
                </p>
              </div>
              <button
                type="button"
                disabled={!hasImage}
                onClick={onToggleComparison}
                className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium disabled:opacity-50 cursor-pointer ${
                  comparisonActive
                    ? "border-[#00C8E8] bg-[#101D2B] text-[#00C8E8]"
                    : "border-[rgba(110,150,180,0.28)] bg-[#0D141E] text-[#D8E2EA]"
                }`}
              >
                <SplitSquareHorizontal className="h-3.5 w-3.5" />
                <span>
                  {comparisonActive
                    ? "Disable Split View"
                    : "Enable Split View"}
                </span>
              </button>
            </div>

            {comparisonActive && (
              <div className="space-y-1">
                <div className="flex justify-between text-[11px]">
                  <span className="text-[#8293A5]">Original</span>
                  <span className="font-mono-tech text-[#00C8E8]">
                    Split: {comparisonSplit}%
                  </span>
                  <span className="text-[#8293A5]">Working Copy</span>
                </div>
                <input
                  type="range"
                  min={10}
                  max={90}
                  value={comparisonSplit}
                  onChange={(e) =>
                    onComparisonSplitChange(Number(e.target.value))
                  }
                  aria-label="Comparison split position"
                  className="w-full accent-[#00C8E8] cursor-pointer"
                />
              </div>
            )}
          </div>
        )}

        {activeTool === "object_detection" && (
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h3 className="text-xs font-semibold text-[#D8E2EA]">
                Object Detection (Simulated Demo Interface)
              </h3>
              <p className="text-[11px] text-[#8293A5]">
                No Deep Learning model is running locally. Click &ldquo;Run
                Simulated Analysis&rdquo; to preview bounding-box overlays.
              </p>
            </div>
            <button
              type="button"
              disabled={!hasImage}
              onClick={onToggleBoxes}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[rgba(0,200,232,0.4)] bg-[#101D2B] px-3 py-1.5 text-xs font-medium text-[#00C8E8] disabled:opacity-50 cursor-pointer"
            >
              <Eye className="h-3.5 w-3.5" />
              <span>
                {showBoxes ? "Hide Overlay Boxes" : "Show Overlay Boxes"}
              </span>
            </button>
          </div>
        )}

        {(activeTool === "scene_classification" ||
          activeTool === "quality_assessment") && (
          <div className="space-y-1">
            <h3 className="text-xs font-semibold text-[#D8E2EA]">
              {activeTool === "scene_classification"
                ? "Scene Classification (Simulated Demo Interface)"
                : "Image Quality Assessment"}
            </h3>
            <p className="text-[11px] text-[#8293A5] leading-relaxed">
              {activeTool === "scene_classification"
                ? "In production, this module routes the working copy to the Python FastAPI Deep Learning classifier. Click 'Run Simulated Analysis' above to preview simulated environment tags."
                : "Inspects real image dimensions and byte density alongside simulated exposure and clarity advisories. Click 'Run Simulated Analysis' above to generate quality notes."}
            </p>
          </div>
        )}
      </div>
    </aside>
  );
}
