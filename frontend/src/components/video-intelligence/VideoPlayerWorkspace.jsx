import { useState } from "react";
import {
  Camera,
  Pause,
  Play,
  Upload,
  Volume2,
  VolumeX,
} from "lucide-react";
import { formatVideoTimestamp } from "../../services/videoIntelligenceService";

const PLAYBACK_SPEEDS = [0.25, 0.5, 1, 1.5, 2];

/**
 * Main forensic HTML5 video player with custom transport controls,
 * interactive timeline markers, playback speed, and non-destructive
 * single-frame extraction onto an offscreen canvas.
 */
export default function VideoPlayerWorkspace({
  videoRef,
  videoUrl,
  videoName,
  evidenceId = "",
  evidenceCode = "",
  duration,
  currentTime,
  onDurationLoaded,
  onTimeUpdate,
  onSeekTo,
  onCaptureFrame,
  onFallbackExtractFrame,
  onSaveCapturedFrame,
  savingFrameId = "",
  capturedFrames = [],
  events = [],
  onFileSelected,
  fileError = "",
}) {
  const [dragActive, setDragActive] = useState(false);
  const [isPlaying, setIsPlaying] = useState(false);
  const [volume, setVolume] = useState(1);
  const [muted, setMuted] = useState(false);
  const [playbackRate, setPlaybackRate] = useState(1);
  const [captureError, setCaptureError] = useState("");
  const [capturingFrame, setCapturingFrame] = useState(false);
  const [playbackError, setPlaybackError] = useState("");

  const handleTogglePlay = async () => {
    const el = videoRef.current;
    if (!el) return;
    setPlaybackError("");
    if (el.paused || el.ended) {
      try {
        await el.play();
        setIsPlaying(true);
      } catch (err) {
        setIsPlaying(false);
        setPlaybackError(
          err?.message ||
            "Browser unable to play this video format/codec. Original file download and backend AI analysis remain available."
        );
      }
    } else {
      el.pause();
      setIsPlaying(false);
    }
  };

  const handleSpeedChange = (speed) => {
    setPlaybackRate(speed);
    if (videoRef.current) {
      videoRef.current.playbackRate = speed;
    }
  };

  const handleVolumeChange = (e) => {
    const nextVol = Number(e.target.value);
    setVolume(nextVol);
    setMuted(nextVol === 0);
    if (videoRef.current) {
      videoRef.current.volume = nextVol;
      videoRef.current.muted = nextVol === 0;
    }
  };

  const handleToggleMute = () => {
    const nextMuted = !muted;
    setMuted(nextMuted);
    if (videoRef.current) {
      videoRef.current.muted = nextMuted;
    }
  };

  const handleCaptureClick = async () => {
    if (capturingFrame) return;
    setCaptureError("");
    const el = videoRef.current;
    if (!el) return;

    const timestamp = Number.isFinite(el.currentTime) ? el.currentTime : 0;
    const timestampFormatted = formatVideoTimestamp(timestamp);
    setCapturingFrame(true);

    try {
      let captured = null;
      const vw = el.videoWidth || 0;
      const vh = el.videoHeight || 0;

      if (vw > 0 && vh > 0) {
        try {
          const maxWidth = 640;
          const scale = vw > maxWidth ? maxWidth / vw : 1;
          const canvas = document.createElement("canvas");
          canvas.width = Math.round(vw * scale);
          canvas.height = Math.round(vh * scale);

          const ctx = canvas.getContext("2d");
          if (ctx) {
            ctx.drawImage(el, 0, 0, canvas.width, canvas.height);
            const dataUrl = canvas.toDataURL("image/png");
            const blob = await new Promise((resolve) =>
              canvas.toBlob(resolve, "image/png")
            );
            if (dataUrl && blob && blob.size > 0) {
              captured = {
                timestamp,
                timestampFormatted,
                dataUrl,
                blob,
                width: vw,
                height: vh,
                source: "browser",
              };
            }
          }
        } catch {
          captured = null;
        }
      }

      if (!captured && typeof onFallbackExtractFrame === "function") {
        const { blob } = await onFallbackExtractFrame(timestamp);
        if (blob && blob.size > 0) {
          const dataUrl = URL.createObjectURL(blob);
          captured = {
            timestamp,
            timestampFormatted,
            dataUrl,
            blob,
            isObjectUrl: true,
            width: vw || null,
            height: vh || null,
            source: "backend",
          };
        }
      }

      if (!captured) {
        setCaptureError(
          "Unable to extract frame from this video codec in the browser or backend."
        );
        return;
      }

      if (typeof onCaptureFrame === "function") {
        await onCaptureFrame(captured);
      }
    } catch (err) {
      setCaptureError(
        err?.message ||
          "Unable to extract frame from this video codec in the browser."
      );
    } finally {
      setCapturingFrame(false);
    }
  };

  const handleDrop = (e) => {
    e.preventDefault();
    setDragActive(false);
    const file = e.dataTransfer?.files?.[0];
    if (file && onFileSelected) {
      onFileSelected(file);
    }
  };

  if (!videoUrl) {
    return (
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragActive(true);
        }}
        onDragLeave={() => setDragActive(false)}
        onDrop={handleDrop}
        className={`flex min-h-[340px] flex-col items-center justify-center rounded-xl border border-dashed px-6 py-10 text-center transition-colors ${
          fileError
            ? "border-red-500/60 bg-red-950/10"
            : dragActive
              ? "border-[#00C8E8] bg-[#101D2B]/70"
              : "border-[rgba(110,150,180,0.3)] bg-[#0B1018]"
        }`}
      >
        <div className="flex h-12 w-12 items-center justify-center rounded-xl border border-[rgba(0,200,232,0.35)] bg-[#101D2B] text-[#00C8E8]">
          <Upload className="h-6 w-6" />
        </div>
        <h2 className="mt-3 text-sm font-semibold text-[#D8E2EA]">
          Drag &amp; Drop CCTV Footage or Select from Evidence Repository
        </h2>
        <p className="mt-1 max-w-md text-xs text-[#8293A5]">
          Accepts MP4, MOV, and AVI formats. Original uploaded video files are
          played locally without modification or external upload.
        </p>

        <label className="te-btn-primary mt-4 inline-flex items-center gap-2 px-4 py-2 text-xs font-semibold cursor-pointer">
          <Upload className="h-3.5 w-3.5" />
          <span>Upload Video File</span>
          <input
            type="file"
            accept=".mp4,.mov,.avi"
            onChange={(e) => {
              const f = e.target.files?.[0];
              e.target.value = "";
              if (f && onFileSelected) onFileSelected(f);
            }}
            className="sr-only"
          />
        </label>

        {fileError && (
          <p role="alert" className="mt-3 text-xs text-red-400">
            {fileError}
          </p>
        )}
      </div>
    );
  }

  const safeDuration = duration > 0 ? duration : 0;

  return (
    <div className="space-y-4">
      {/* Main Video Viewport */}
      <div className="relative overflow-hidden rounded-xl border border-[rgba(110,150,180,0.2)] bg-[#050608]">
        <video
          key={videoUrl}
          ref={videoRef}
          src={videoUrl}
          preload="metadata"
          playsInline
          onLoadStart={() => {
            setIsPlaying(false);
            setPlaybackError("");
            setCaptureError("");
          }}
          onLoadedMetadata={(e) => {
            setPlaybackError("");
            const d = e.currentTarget.duration;
            if (typeof onDurationLoaded === "function") {
              onDurationLoaded(Number.isFinite(d) ? d : 0);
            }
          }}
          onTimeUpdate={(e) => {
            if (typeof onTimeUpdate === "function") {
              onTimeUpdate(e.currentTarget.currentTime);
            }
          }}
          onPlay={() => setIsPlaying(true)}
          onPause={() => setIsPlaying(false)}
          onEnded={() => setIsPlaying(false)}
          onError={(e) => {
            setIsPlaying(false);
            const code = e.currentTarget?.error?.code;
            const detail =
              code === 4
                ? "Video format or codec is not supported by this browser."
                : code === 3
                  ? "Video decoding failed in the browser."
                  : "Video playback error occurred in the browser.";
            setPlaybackError(
              `${detail} You can still download the original file or queue backend AI analysis.`
            );
          }}
          aria-label={`CCTV preview player for ${videoName || "video evidence"}`}
          className="block max-h-[420px] w-full bg-black object-contain"
        />

        {playbackError && (
          <div
            role="alert"
            className="border-t border-red-500/40 bg-red-950/50 px-3 py-2 text-xs text-red-300"
          >
            {playbackError}
          </div>
        )}

        {/* Subtle timestamp telemetry overlay */}
        <div className="pointer-events-none absolute left-3 top-3 flex items-center gap-2 rounded border border-[rgba(110,150,180,0.3)] bg-[#050608]/80 px-2.5 py-1">
          <span className="h-1.5 w-1.5 rounded-full bg-[#00C8E8]" />
          <span className="font-mono-tech text-[11px] text-[#D8E2EA]">
            {formatVideoTimestamp(currentTime)} /{" "}
            {formatVideoTimestamp(safeDuration)}
          </span>
        </div>
      </div>

      {/* Interactive Timeline & Transport Controls */}
      <div className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0B1018] p-4 space-y-3">
        {/* Scrubber + Marker Track */}
        <div className="space-y-1.5">
          <div className="flex items-center justify-between text-[11px]">
            <span className="font-mono-tech text-[#00C8E8]">
              CURRENT: {formatVideoTimestamp(currentTime)}
            </span>
            <span className="font-mono-tech text-[#8293A5]">
              DURATION: {formatVideoTimestamp(safeDuration)}
            </span>
          </div>

          <input
            type="range"
            min={0}
            max={safeDuration || 100}
            step={0.05}
            value={Math.min(currentTime, safeDuration || 100)}
            disabled={safeDuration === 0}
            onChange={(e) => onSeekTo(Number(e.target.value))}
            aria-label="Seek video timeline"
            className="w-full accent-[#00C8E8] cursor-pointer"
          />

          {/* Interactive Timeline Marker Strip */}
          {safeDuration > 0 &&
            (capturedFrames.length > 0 || events.length > 0) && (
              <div className="relative h-6 rounded border border-[rgba(110,150,180,0.14)] bg-[#050608] px-1">
                {capturedFrames.map((frame) => {
                  const pct = Math.min(
                    98,
                    Math.max(1, (frame.timestamp / safeDuration) * 100)
                  );
                  return (
                    <button
                      key={frame.id}
                      type="button"
                      onClick={() => onSeekTo(frame.timestamp)}
                      title={`Frame ${frame.id} (${frame.timestampFormatted})`}
                      style={{ left: `${pct}%` }}
                      className="absolute top-1 h-4 w-1.5 -translate-x-1/2 rounded-xs bg-[#00C8E8] hover:scale-125 transition-transform cursor-pointer"
                    />
                  );
                })}
                {events.map((evt) => {
                  const pct = Math.min(
                    98,
                    Math.max(1, (evt.timestamp / safeDuration) * 100)
                  );
                  return (
                    <button
                      key={evt.id}
                      type="button"
                      onClick={() => onSeekTo(evt.timestamp)}
                      title={`${evt.category}: ${evt.description} (${evt.timestampFormatted})`}
                      style={{ left: `${pct}%` }}
                      className="absolute bottom-1 h-2 w-2 -translate-x-1/2 rounded-full bg-amber-400 hover:scale-125 transition-transform cursor-pointer"
                    />
                  );
                })}
              </div>
            )}

          {safeDuration > 0 &&
            (capturedFrames.length > 0 || events.length > 0) && (
              <div className="flex flex-wrap items-center gap-4 text-[10px] text-[#8293A5]">
                <span className="inline-flex items-center gap-1.5">
                  <span className="inline-block h-2.5 w-1.5 rounded-xs bg-[#00C8E8]" />
                  Captured Frames ({capturedFrames.length})
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="inline-block h-2 w-2 rounded-full bg-amber-400" />
                  Timeline Events ({events.length})
                </span>
              </div>
            )}
        </div>

        {/* Transport Bar: Play/Pause, Volume, Playback Speed, Capture Frame */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[rgba(110,150,180,0.14)] pt-3">
          <div className="flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              onClick={handleTogglePlay}
              className="te-btn-primary inline-flex items-center gap-1.5 px-3.5 py-1.5 text-xs font-semibold cursor-pointer"
            >
              {isPlaying ? (
                <>
                  <Pause className="h-3.5 w-3.5" />
                  <span>Pause</span>
                </>
              ) : (
                <>
                  <Play className="h-3.5 w-3.5" />
                  <span>Play</span>
                </>
              )}
            </button>

            {/* Volume */}
            <div className="flex items-center gap-1.5 rounded-lg border border-[rgba(110,150,180,0.2)] bg-[#0D141E] px-2.5 py-1">
              <button
                type="button"
                onClick={handleToggleMute}
                aria-label={muted ? "Unmute video" : "Mute video"}
                className="text-[#8293A5] hover:text-[#00C8E8] cursor-pointer"
              >
                {muted || volume === 0 ? (
                  <VolumeX className="h-3.5 w-3.5" />
                ) : (
                  <Volume2 className="h-3.5 w-3.5" />
                )}
              </button>
              <input
                type="range"
                min={0}
                max={1}
                step={0.05}
                value={muted ? 0 : volume}
                onChange={handleVolumeChange}
                aria-label="Video volume"
                className="w-16 accent-[#00C8E8] cursor-pointer"
              />
            </div>

            {/* Playback Speed */}
            <div className="flex items-center gap-1.5">
              <label
                htmlFor="video-speed-select"
                className="text-[11px] text-[#8293A5]"
              >
                Speed:
              </label>
              <select
                id="video-speed-select"
                value={playbackRate}
                onChange={(e) => handleSpeedChange(Number(e.target.value))}
                className="te-input px-2 py-1 text-xs cursor-pointer"
              >
                {PLAYBACK_SPEEDS.map((spd) => (
                  <option key={spd} value={spd} className="bg-[#0B1018]">
                    {spd}x
                  </option>
                ))}
              </select>
            </div>
          </div>

          <button
            type="button"
            disabled={capturingFrame}
            onClick={handleCaptureClick}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[rgba(0,200,232,0.45)] bg-[#101D2B] px-3.5 py-1.5 text-xs font-semibold text-[#00C8E8] transition-colors hover:border-[#00C8E8] cursor-pointer disabled:opacity-50"
          >
            <Camera className="h-3.5 w-3.5" />
            <span>{capturingFrame ? "Capturing Frame..." : "Capture Current Frame"}</span>
          </button>
        </div>

        {captureError && (
          <p role="alert" className="text-xs text-red-400">
            {captureError}
          </p>
        )}

        {capturedFrames.length > 0 && (
          <div className="border-t border-[rgba(110,150,180,0.14)] pt-3 space-y-2.5">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-[#D8E2EA]">
              Captured Frames ({capturedFrames.length})
            </p>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {capturedFrames.map((frame) => (
                <div
                  key={frame.id}
                  className="rounded-lg border border-[rgba(110,150,180,0.18)] bg-[#050608] p-2.5 space-y-2 text-xs"
                >
                  <img
                    src={frame.dataUrl}
                    alt={`Captured frame at ${frame.timestampFormatted}`}
                    className="h-36 w-full rounded object-contain bg-black border border-[rgba(110,150,180,0.14)]"
                  />
                  <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                    <span className="font-mono-tech text-[#00C8E8]">
                      @ {frame.timestampFormatted}
                    </span>
                    <span className="font-mono-tech text-[#8293A5]">
                      {frame.evidenceCode || evidenceCode || frame.evidenceId || evidenceId}
                    </span>
                  </div>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-mono-tech text-[10px] uppercase text-[#5B6D80]">
                      Capture: {frame.source === "backend" ? "Backend FFmpeg/CV" : "Browser"}
                    </span>
                    {onSaveCapturedFrame ? (
                      <button
                        type="button"
                        disabled={savingFrameId === frame.id || frame.saved}
                        onClick={() => onSaveCapturedFrame(frame)}
                        className="rounded border border-[rgba(0,200,232,0.45)] bg-[#101D2B] px-2.5 py-1 text-[11px] font-medium text-[#00C8E8] hover:border-[#00C8E8] cursor-pointer disabled:opacity-50"
                      >
                        {frame.saved
                          ? "Saved as Derivative"
                          : savingFrameId === frame.id
                            ? "Saving..."
                            : "Save as Derivative"}
                      </button>
                    ) : (
                      <span className="text-[10px] text-[#8293A5]">
                        Queue or select an analysis to save derivative
                      </span>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
