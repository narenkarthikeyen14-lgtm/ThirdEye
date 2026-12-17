import { useEffect, useRef, useState } from "react";
import { Upload } from "lucide-react";
import { applySharpenToContext } from "../../services/imageCanvasRenderer";

/**
 * Interactive image preview workspace supporting:
 * - Drag-and-drop & file picker upload
 * - Non-destructive enhanced working copy canvas rendering
 * - Original vs Enhanced split comparison slider
 * - Interactive Region of Interest (ROI) drag selection
 * - Simulated bounding-box overlay display
 */
export default function ImageWorkspaceCanvas({
  imageUrl,
  imageName,
  enhancements,
  roi,
  roiDrawActive,
  onRoiChange,
  detections = [],
  showBoxes = false,
  comparisonActive = false,
  comparisonSplit = 50,
  onFileSelected,
  fileError = "",
}) {
  const workingCanvasRef = useRef(null);
  const frameRef = useRef(null);
  const [dragActive, setDragActive] = useState(false);
  const [drawingStart, setDrawingStart] = useState(null);
  const [decodeError, setDecodeError] = useState("");

  const safeBrightness = Number(enhancements?.brightness) || 100;
  const safeContrast = Number(enhancements?.contrast) || 100;
  const safeSharpness = Number(enhancements?.sharpness) || 0;
  const safeGrayscale =
    typeof enhancements?.grayscale === "number"
      ? enhancements.grayscale
      : enhancements?.grayscale
        ? 100
        : 0;
  const safeZoom =
    Number(enhancements?.zoom) >= 100 ? Number(enhancements.zoom) : 100;

  const isEnhanced =
    safeBrightness !== 100 ||
    safeContrast !== 100 ||
    safeSharpness !== 0 ||
    safeGrayscale !== 0 ||
    safeZoom !== 100;

  // Render working copy onto canvas whenever source or enhancement sliders change
  useEffect(() => {
    if (!imageUrl || !workingCanvasRef.current) return;
    let cancelled = false;

    const img = new window.Image();
    img.onload = () => {
      if (cancelled || !workingCanvasRef.current) return;
      setDecodeError("");
      const canvas = workingCanvasRef.current;
      const w = img.naturalWidth || img.width || 640;
      const h = img.naturalHeight || img.height || 480;
      canvas.width = w;
      canvas.height = h;

      const ctx = canvas.getContext("2d");
      if (!ctx) return;

      ctx.clearRect(0, 0, w, h);
      ctx.filter = `brightness(${safeBrightness}%) contrast(${safeContrast}%) grayscale(${safeGrayscale}%)`;
      ctx.drawImage(img, 0, 0, w, h);
      ctx.filter = "none";

      if (safeSharpness > 0) {
        applySharpenToContext(ctx, w, h, safeSharpness);
      }
    };
    img.onerror = () => {
      if (cancelled) return;
      setDecodeError(
        "Unable to decode this image file in the browser preview. You can still download the original evidence."
      );
    };
    img.src = imageUrl;

    return () => {
      cancelled = true;
    };
  }, [
    safeBrightness,
    safeContrast,
    safeGrayscale,
    safeSharpness,
    imageUrl,
  ]);

  const handleDrop = (e) => {
    e.preventDefault();
    setDragActive(false);
    const file = e.dataTransfer?.files?.[0];
    if (file && onFileSelected) {
      onFileSelected(file);
    }
  };

  const toPercentCoords = (clientX, clientY) => {
    const rect = frameRef.current?.getBoundingClientRect();
    if (!rect || rect.width === 0 || rect.height === 0) return { x: 0, y: 0 };
    const x = Math.max(
      0,
      Math.min(100, ((clientX - rect.left) / rect.width) * 100)
    );
    const y = Math.max(
      0,
      Math.min(100, ((clientY - rect.top) / rect.height) * 100)
    );
    return { x, y };
  };

  const handlePointerDown = (e) => {
    if (!roiDrawActive || !imageUrl) return;
    e.preventDefault();
    const pt = toPercentCoords(e.clientX, e.clientY);
    setDrawingStart(pt);
    onRoiChange({ x: pt.x, y: pt.y, width: 0, height: 0 });
  };

  const handlePointerMove = (e) => {
    if (!roiDrawActive || !drawingStart) return;
    const pt = toPercentCoords(e.clientX, e.clientY);
    const x = Math.min(drawingStart.x, pt.x);
    const y = Math.min(drawingStart.y, pt.y);
    const width = Math.abs(pt.x - drawingStart.x);
    const height = Math.abs(pt.y - drawingStart.y);
    onRoiChange({ x, y, width, height });
  };

  const handlePointerUp = () => {
    if (drawingStart) {
      setDrawingStart(null);
    }
  };

  if (!imageUrl) {
    return (
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragActive(true);
        }}
        onDragLeave={() => setDragActive(false)}
        onDrop={handleDrop}
        className={`flex min-h-[380px] flex-col items-center justify-center rounded-xl border border-dashed px-6 py-10 text-center transition-colors ${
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
        <h3 className="mt-3 text-sm font-semibold text-[#D8E2EA]">
          Drag &amp; Drop Crime Scene Image or Select from Repository
        </h3>
        <p className="mt-1 max-w-md text-xs text-[#8293A5]">
          Supports JPG, JPEG, PNG, and WEBP. Original files remain unmodified
          and are hashed locally via Web Crypto SHA-256.
        </p>

        <label className="te-btn-primary mt-4 inline-flex items-center gap-2 px-4 py-2 text-xs font-semibold cursor-pointer">
          <Upload className="h-3.5 w-3.5" />
          <span>Upload Image File</span>
          <input
            type="file"
            accept=".jpg,.jpeg,.png,.webp"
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

  return (
    <div className="space-y-3">
      {/* Preview Mode Badges */}
      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
        <div className="flex flex-wrap items-center gap-2">
          <span
            className={`font-mono-tech rounded border px-2 py-0.5 uppercase tracking-wider ${
              isEnhanced
                ? "border-[#00C8E8]/50 bg-[#101D2B] text-[#00C8E8]"
                : "border-[rgba(110,150,180,0.3)] bg-[#0B1018] text-[#8293A5]"
            }`}
          >
            {isEnhanced
              ? "ENHANCED WORKING COPY (NON-ORIGINAL)"
              : "WORKING COPY PREVIEW (1:1)"}
          </span>
          {comparisonActive && (
            <span className="font-mono-tech rounded border border-[#267BFF]/50 bg-[#267BFF]/15 px-2 py-0.5 text-[#7CB2FF]">
              SPLIT COMPARISON: {comparisonSplit}%
            </span>
          )}
          {roiDrawActive && (
            <span className="font-mono-tech rounded border border-amber-500/45 bg-amber-950/30 px-2 py-0.5 text-amber-300">
              ROI DRAW MODE ACTIVE — DRAG ON IMAGE
            </span>
          )}
        </div>
        <span className="font-mono-tech text-[#8293A5]">
          ZOOM: {safeZoom}%
        </span>
      </div>

      {/* Scrollable Preview Viewport */}
      <div className="relative flex max-h-[500px] min-h-[340px] items-center justify-center overflow-auto rounded-xl border border-[rgba(110,150,180,0.2)] bg-[#050608] p-3">
        {decodeError ? (
          <p role="alert" className="text-xs text-red-400 text-center px-4">
            {decodeError}
          </p>
        ) : (
        <div
          ref={frameRef}
          onPointerDown={handlePointerDown}
          onPointerMove={handlePointerMove}
          onPointerUp={handlePointerUp}
          onPointerLeave={handlePointerUp}
          style={{
            width: `${safeZoom}%`,
            maxWidth: safeZoom === 100 ? "100%" : "none",
          }}
          className={`relative inline-block select-none ${
            roiDrawActive ? "cursor-crosshair touch-none" : "cursor-default"
          }`}
        >
          {/* Base Working Copy Canvas */}
          <canvas
            ref={workingCanvasRef}
            aria-label={`Working copy preview of ${imageName}`}
            className="block h-auto w-full rounded border border-[rgba(110,150,180,0.18)]"
          />

          {/* Continuous Infinite Visual Laser Scanning Overlay */}
          <div
            key={imageUrl}
            aria-hidden="true"
            className="pointer-events-none absolute inset-0 overflow-hidden rounded"
          >
            <style>{`
              @keyframes te-forensic-laser-sweep {
                0% { top: 0%; }
                100% { top: calc(100% - 2px); }
              }
            `}</style>
            <div
              className="absolute left-0 right-0"
              style={{
                animation:
                  "te-forensic-laser-sweep 2.8s ease-in-out infinite alternate",
              }}
            >
              <div className="pointer-events-none -mt-8 h-8 w-full bg-gradient-to-b from-transparent to-[#ff2a3c]/20" />
              <div
                className="h-[2px] w-full bg-[#ff2a3c]"
                style={{
                  boxShadow:
                    "0 0 10px 2px rgba(255, 42, 60, 0.75), 0 0 22px 4px rgba(255, 42, 60, 0.35)",
                }}
              />
              <div className="pointer-events-none h-6 w-full bg-gradient-to-b from-[#ff2a3c]/15 to-transparent" />
            </div>
            <span className="font-mono-tech absolute right-2 top-2 inline-flex items-center gap-1.5 rounded border border-[#ff2a3c]/45 bg-[#050608]/80 px-2 py-0.5 text-[10px] tracking-wider text-[#ff6b78]">
              <span className="h-1.5 w-1.5 rounded-full bg-[#ff2a3c] animate-pulse" />
              LIVE FORENSIC SCANNING
            </span>
          </div>

          {/* Original Image Split Comparison Overlay (Left side) */}
          {comparisonActive && (
            <div
              className="pointer-events-none absolute inset-0 overflow-hidden rounded"
              style={{
                clipPath: `inset(0 ${100 - comparisonSplit}% 0 0)`,
              }}
            >
              <img
                src={imageUrl}
                alt={`Original unmodified ${imageName}`}
                className="block h-full w-full object-contain"
              />
              <span className="font-mono-tech absolute left-2 top-2 rounded border border-[rgba(110,150,180,0.4)] bg-[#050608]/85 px-2 py-0.5 text-[10px] text-[#D8E2EA]">
                ORIGINAL
              </span>
            </div>
          )}

          {/* Split Divider Line */}
          {comparisonActive && (
            <>
              <div
                aria-hidden="true"
                className="pointer-events-none absolute inset-y-0 w-0.5 bg-[#00C8E8]"
                style={{ left: `${comparisonSplit}%` }}
              />
              <span className="font-mono-tech pointer-events-none absolute right-2 top-2 rounded border border-[rgba(0,200,232,0.5)] bg-[#050608]/85 px-2 py-0.5 text-[10px] text-[#00C8E8]">
                WORKING COPY
              </span>
            </>
          )}

          {/* Simulated Object Detection Bounding-Box Overlays */}
          {showBoxes &&
            detections.map((det) => {
              const box = det.box || det.bbox;
              if (!box) return null;
              return (
                <div
                  key={det.id}
                  aria-hidden="true"
                  style={{
                    left: `${box.x}%`,
                    top: `${box.y}%`,
                    width: `${box.width}%`,
                    height: `${box.height}%`,
                  }}
                  className="pointer-events-none absolute border border-[#00C8E8] bg-[#00C8E8]/10"
                >
                  <span className="font-mono-tech absolute -top-5 left-0 whitespace-nowrap rounded bg-[#050608]/90 px-1.5 py-0.5 text-[9px] text-[#00C8E8] border border-[#00C8E8]/50">
                    {det.label} ({Math.round((det.confidence ?? 0) * 100)}%)
                  </span>
                </div>
              );
            })}

          {/* Manual Region of Interest Selection Box */}
          {roi && roi.width > 1 && roi.height > 1 && (
            <div
              aria-hidden="true"
              style={{
                left: `${roi.x}%`,
                top: `${roi.y}%`,
                width: `${roi.width}%`,
                height: `${roi.height}%`,
              }}
              className="pointer-events-none absolute border-2 border-dashed border-amber-400 bg-amber-400/10"
            >
              <span className="font-mono-tech absolute -bottom-5 left-0 whitespace-nowrap rounded bg-[#050608]/90 px-1.5 py-0.5 text-[9px] text-amber-300 border border-amber-400/50">
                ROI {Math.round(roi.width)}% × {Math.round(roi.height)}%
              </span>
            </div>
          )}
        </div>
        )}
      </div>
    </div>
  );
}
