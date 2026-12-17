import { useState } from "react";
import {
  Camera,
  Clock,
  Download,
  Maximize2,
  Trash2,
  X,
} from "lucide-react";

/**
 * Thumbnail gallery for extracted video frames with frame notes, larger
 * lightbox preview (with optional simulated bounding-box overlay), timestamp
 * seek, and separate PNG export.
 */
export default function CapturedFramesGallery({
  frames = [],
  onUpdateFrameNote,
  onDeleteFrame,
  onSeekToFrame,
  onExportFrame,
  simulatedObjects = [],
  showBoxesOnPreview = false,
}) {
  const [previewFrame, setPreviewFrame] = useState(null);

  return (
    <section
      aria-label="Captured Frames Gallery"
      className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-4 sm:p-5 space-y-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[rgba(110,150,180,0.14)] pb-3">
        <div className="flex items-center gap-2">
          <Camera className="h-4 w-4 text-[#00C8E8]" />
          <h2 className="text-sm font-semibold uppercase tracking-wider text-[#D8E2EA]">
            Captured Frame Gallery
          </h2>
        </div>
        <span className="font-mono-tech rounded border border-[rgba(0,200,232,0.35)] bg-[#101D2B] px-2 py-0.5 text-[10px] text-[#00C8E8]">
          {frames.length} {frames.length === 1 ? "FRAME" : "FRAMES"}
        </span>
      </div>

      {frames.length === 0 ? (
        <div className="rounded-lg border border-[rgba(110,150,180,0.14)] bg-[#0B1018] p-6 text-center">
          <p className="text-xs font-medium text-[#D8E2EA]">
            No frames captured yet
          </p>
          <p className="mt-1 text-[11px] text-[#8293A5]">
            Seek to a relevant moment in the video and click &ldquo;Capture
            Current Frame&rdquo; to extract an independent frame copy.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {frames.map((frame) => (
            <article
              key={frame.id}
              className="flex flex-col rounded-lg border border-[rgba(110,150,180,0.18)] bg-[#0B1018] overflow-hidden"
            >
              <div className="relative bg-[#050608]">
                <img
                  src={frame.dataUrl}
                  alt={`Captured frame at ${frame.timestampFormatted}`}
                  className="h-36 w-full object-contain"
                />
                <span className="font-mono-tech absolute left-2 top-2 rounded border border-[rgba(0,200,232,0.45)] bg-[#050608]/85 px-1.5 py-0.5 text-[10px] text-[#00C8E8]">
                  {frame.timestampFormatted}
                </span>
                <button
                  type="button"
                  onClick={() => setPreviewFrame(frame)}
                  aria-label={`Inspect frame ${frame.id}`}
                  title="Open larger preview"
                  className="absolute right-2 top-2 rounded border border-[rgba(110,150,180,0.35)] bg-[#050608]/85 p-1 text-[#D8E2EA] hover:border-[#00C8E8] hover:text-[#00C8E8] cursor-pointer"
                >
                  <Maximize2 className="h-3.5 w-3.5" />
                </button>
              </div>

              <div className="flex flex-1 flex-col justify-between p-3 space-y-2.5">
                <div className="space-y-1.5">
                  <div className="flex items-center justify-between gap-2 text-[11px]">
                    <span className="font-mono-tech font-medium text-[#D8E2EA]">
                      {frame.id}
                    </span>
                    <button
                      type="button"
                      onClick={() => onSeekToFrame(frame.timestamp)}
                      className="inline-flex items-center gap-1 text-[10px] text-[#00C8E8] hover:underline cursor-pointer"
                    >
                      <Clock className="h-3 w-3" />
                      <span>Seek</span>
                    </button>
                  </div>

                  <input
                    type="text"
                    value={frame.note || ""}
                    onChange={(e) =>
                      onUpdateFrameNote(frame.id, e.target.value)
                    }
                    placeholder="Add investigator note for this frame..."
                    aria-label={`Note for frame ${frame.id}`}
                    className="te-input w-full px-2.5 py-1.5 text-xs"
                  />
                </div>

                <div className="flex items-center justify-between gap-2 border-t border-[rgba(110,150,180,0.12)] pt-2">
                  <button
                    type="button"
                    onClick={() => onExportFrame(frame)}
                    className="inline-flex items-center gap-1 text-[11px] font-medium text-[#00C8E8] hover:underline cursor-pointer"
                  >
                    <Download className="h-3 w-3" />
                    <span>Export PNG</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => onDeleteFrame(frame.id)}
                    aria-label={`Remove frame ${frame.id}`}
                    className="inline-flex items-center gap-1 text-[11px] text-[#8293A5] hover:text-red-400 cursor-pointer"
                  >
                    <Trash2 className="h-3 w-3" />
                    <span>Remove</span>
                  </button>
                </div>
              </div>
            </article>
          ))}
        </div>
      )}

      {/* Large Frame Preview Modal */}
      {previewFrame && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={`Large preview of ${previewFrame.id}`}
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 px-4 backdrop-blur-xs"
        >
          <div className="w-full max-w-3xl rounded-xl border border-[rgba(110,150,180,0.28)] bg-[#0D141E] p-4 sm:p-5 space-y-4">
            <div className="flex items-center justify-between gap-3 border-b border-[rgba(110,150,180,0.14)] pb-3">
              <div>
                <h3 className="text-sm font-semibold text-[#D8E2EA]">
                  Frame Inspection —{" "}
                  <span className="font-mono-tech text-[#00C8E8]">
                    {previewFrame.id}
                  </span>
                </h3>
                <p className="font-mono-tech text-[11px] text-[#8293A5]">
                  Timestamp: {previewFrame.timestampFormatted} • Extracted
                  Working Copy
                </p>
              </div>
              <button
                type="button"
                onClick={() => setPreviewFrame(null)}
                aria-label="Close frame preview"
                className="rounded-md p-1.5 text-[#8293A5] hover:bg-[#101D2B] hover:text-[#D8E2EA]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="relative flex justify-center rounded-lg border border-[rgba(110,150,180,0.18)] bg-[#050608] p-3">
              <div className="relative inline-block">
                <img
                  src={previewFrame.dataUrl}
                  alt={`Large preview ${previewFrame.id}`}
                  className="max-h-[60vh] w-auto rounded object-contain"
                />
                {showBoxesOnPreview &&
                  simulatedObjects.map((obj) => (
                    <div
                      key={obj.id}
                      style={{
                        left: `${obj.box.x}%`,
                        top: `${obj.box.y}%`,
                        width: `${obj.box.width}%`,
                        height: `${obj.box.height}%`,
                      }}
                      className="pointer-events-none absolute border border-[#00C8E8] bg-[#00C8E8]/10"
                    >
                      <span className="font-mono-tech absolute -top-4 left-0 whitespace-nowrap bg-[#050608]/90 px-1 text-[9px] text-[#00C8E8]">
                        {obj.tempTrackingId} ({obj.category})
                      </span>
                    </div>
                  ))}
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <p className="text-[#8293A5]">
                Note:{" "}
                <span className="text-[#D8E2EA]">
                  {previewFrame.note || "No investigator note added."}
                </span>
              </p>
              <button
                type="button"
                onClick={() => onExportFrame(previewFrame)}
                className="te-btn-primary inline-flex items-center gap-1.5 px-3.5 py-1.5 text-xs font-semibold cursor-pointer"
              >
                <Download className="h-3.5 w-3.5" />
                <span>Export Frame PNG</span>
              </button>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
