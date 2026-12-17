import {
  Activity,
  AlertTriangle,
  Eye,
  Layers,
  Play,
  Plus,
  Route,
  ScanSearch,
} from "lucide-react";
import { VIDEO_ANALYSIS_TOOLS } from "../../services/videoIntelligenceService";

const TOOL_ICONS = {
  object_detection: ScanSearch,
  object_tracking: Route,
  activity_analysis: Activity,
  scene_analysis: Layers,
};

/**
 * AI Video Analysis tools & simulated results panel covering Object Detection,
 * Object Tracking (temporary IDs), Activity & Event Analysis, and Scene Analysis.
 */
export default function VideoAnalysisToolsPanel({
  activeTool,
  onSelectTool,
  hasVideo,
  running,
  onRunSimulatedAnalysis,
  simulatedResults,
  showBoxesOnFrames,
  onToggleBoxesOnFrames,
  onImportSimulatedEvents,
  sceneNotes,
  onSceneNotesChange,
}) {
  return (
    <aside
      aria-label="AI Video Analysis Tools"
      className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-4 sm:p-5 space-y-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[rgba(110,150,180,0.14)] pb-3">
        <div>
          <h2 className="text-sm font-semibold uppercase tracking-wider text-[#D8E2EA]">
            AI Video Analysis
          </h2>
          <p className="mt-0.5 text-[11px] text-[#8293A5]">
            Simulated prototype outputs — no live CV model connected
          </p>
        </div>

        <button
          type="button"
          onClick={onRunSimulatedAnalysis}
          disabled={!hasVideo || running}
          className="te-btn-primary inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-semibold disabled:opacity-50 cursor-pointer"
        >
          <Play className="h-3.5 w-3.5" />
          <span>
            {running ? "Running Demo..." : "Run Simulated Analysis"}
          </span>
        </button>
      </div>

      {/* 4 Tool Tabs */}
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
        {VIDEO_ANALYSIS_TOOLS.map((tool) => {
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

      {/* Simulated Banner */}
      {running ? (
        <div className="rounded-lg border border-[rgba(0,200,232,0.3)] bg-[#0B1018] p-6 text-center space-y-2">
          <div className="mx-auto h-6 w-6 animate-spin rounded-full border-2 border-[#00C8E8] border-t-transparent" />
          <p className="text-xs font-medium text-[#D8E2EA]">
            Generating simulated CCTV analysis indicators...
          </p>
        </div>
      ) : !simulatedResults ? (
        <div className="rounded-lg border border-[rgba(110,150,180,0.14)] bg-[#0B1018] p-5 text-center space-y-1.5">
          <p className="text-xs font-medium text-[#D8E2EA]">
            No Simulated Video Analysis Run Yet
          </p>
          <p className="text-[11px] text-[#8293A5]">
            Load a video and click &ldquo;Run Simulated Analysis&rdquo; to
            preview demo object detections, temporary tracking trails, activity
            cues, and scene observations.
          </p>
        </div>
      ) : (
        <div className="space-y-3.5">
          <div className="flex items-start gap-2 rounded-lg border border-amber-500/40 bg-amber-950/25 px-3 py-2.5 text-[11px] text-amber-200">
            <AlertTriangle className="h-4 w-4 shrink-0 text-amber-300 mt-0.5" />
            <p className="leading-relaxed">{simulatedResults.disclaimer}</p>
          </div>

          {/* A. Object Detection */}
          {activeTool === "object_detection" && (
            <div className="rounded-lg border border-[rgba(110,150,180,0.16)] bg-[#0B1018] p-3.5 space-y-2.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-xs font-semibold text-[#D8E2EA]">
                  Simulated Object Detections
                </span>
                <button
                  type="button"
                  onClick={onToggleBoxesOnFrames}
                  className="inline-flex items-center gap-1 rounded border border-[rgba(0,200,232,0.4)] bg-[#101D2B] px-2 py-0.5 text-[11px] text-[#00C8E8] cursor-pointer"
                >
                  <Eye className="h-3 w-3" />
                  <span>
                    {showBoxesOnFrames
                      ? "Hide Frame Boxes"
                      : "Show Boxes on Frames"}
                  </span>
                </button>
              </div>
              {simulatedResults.detectedObjects.map((obj) => (
                <div
                  key={obj.id}
                  className="flex items-center justify-between gap-2 rounded border border-[rgba(110,150,180,0.12)] bg-[#0D141E] px-3 py-2 text-xs"
                >
                  <div className="min-w-0">
                    <p className="font-medium text-[#D8E2EA]">
                      {obj.label}{" "}
                      <span className="font-mono-tech text-[10px] text-[#00C8E8]">
                        [{obj.tempTrackingId}]
                      </span>
                    </p>
                    <p className="text-[11px] text-[#8293A5]">
                      Category: {obj.category} • {obj.note}
                    </p>
                  </div>
                  <span className="font-mono-tech shrink-0 rounded border border-[#267BFF]/45 bg-[#267BFF]/15 px-2 py-0.5 text-[11px] text-[#7CB2FF]">
                    {Math.round(obj.confidence * 100)}%
                  </span>
                </div>
              ))}
            </div>
          )}

          {/* B. Object Tracking */}
          {activeTool === "object_tracking" && (
            <div className="rounded-lg border border-[rgba(110,150,180,0.16)] bg-[#0B1018] p-3.5 space-y-3">
              <p className="text-xs font-semibold text-[#D8E2EA]">
                Temporary Tracking Movement History (Simulated Demo)
              </p>
              {simulatedResults.trackingHistory.map((trk) => (
                <div
                  key={trk.tempId}
                  className="rounded border border-[rgba(110,150,180,0.14)] bg-[#0D141E] p-3 text-xs space-y-2"
                >
                  <div className="flex flex-wrap items-center justify-between gap-1">
                    <span className="font-mono-tech font-semibold text-[#00C8E8]">
                      {trk.tempId} — {trk.objectClass}
                    </span>
                    <span className="text-[10px] text-amber-300">
                      Temporary Demo ID
                    </span>
                  </div>
                  <ul className="space-y-1 text-[11px] text-[#8293A5]">
                    {trk.path.map((step, idx) => (
                      <li key={idx} className="flex items-center gap-2">
                        <span className="font-mono-tech text-[#00C8E8]">
                          {step.timestampFormatted}
                        </span>
                        <span>→ {step.zone}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
          )}

          {/* C. Activity & Event Analysis */}
          {activeTool === "activity_analysis" && (
            <div className="rounded-lg border border-[rgba(110,150,180,0.16)] bg-[#0B1018] p-3.5 space-y-2.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-xs font-semibold text-[#D8E2EA]">
                  Simulated Activity Events
                </span>
                <button
                  type="button"
                  onClick={() =>
                    onImportSimulatedEvents(simulatedResults.suggestedEvents)
                  }
                  className="inline-flex items-center gap-1 rounded border border-[rgba(0,200,232,0.45)] bg-[#101D2B] px-2.5 py-1 text-[11px] font-medium text-[#00C8E8] hover:border-[#00C8E8] cursor-pointer"
                >
                  <Plus className="h-3 w-3" />
                  <span>Add to Event Timeline</span>
                </button>
              </div>
              {simulatedResults.suggestedEvents.map((ev) => (
                <div
                  key={ev.id}
                  className="rounded border border-[rgba(110,150,180,0.12)] bg-[#0D141E] px-3 py-2 text-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium text-[#D8E2EA]">
                      {ev.category}
                    </span>
                    <span className="font-mono-tech text-[10px] text-[#00C8E8]">
                      {ev.timestampFormatted}
                    </span>
                  </div>
                  <p className="mt-0.5 text-[11px] text-[#8293A5]">
                    {ev.description}
                  </p>
                </div>
              ))}
            </div>
          )}

          {/* D. Scene Analysis */}
          {activeTool === "scene_analysis" && (
            <div className="rounded-lg border border-[rgba(110,150,180,0.16)] bg-[#0B1018] p-3.5 space-y-2.5">
              <p className="text-xs font-semibold text-[#D8E2EA]">
                Simulated Scene Observations
              </p>
              <ul className="space-y-1 text-[11px] text-[#8293A5] list-disc pl-4">
                {simulatedResults.sceneObservations.map((obs, idx) => (
                  <li key={idx}>{obs}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}

      {/* Investigator Scene Observations Input */}
      <div className="border-t border-[rgba(110,150,180,0.14)] pt-3.5 space-y-1.5">
        <label
          htmlFor="investigator-scene-notes"
          className="block text-xs font-medium text-[#D8E2EA]"
        >
          Investigator Scene Observations
        </label>
        <textarea
          id="investigator-scene-notes"
          rows={2}
          value={sceneNotes}
          onChange={(e) => onSceneNotesChange(e.target.value)}
          placeholder="Record camera angle, lighting, blind spots, or scene context notes..."
          className="te-input w-full px-3 py-2 text-xs leading-relaxed"
        />
      </div>
    </aside>
  );
}
