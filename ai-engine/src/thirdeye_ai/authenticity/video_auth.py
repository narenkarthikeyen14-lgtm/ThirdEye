"""Independent video authenticity examination (temporal discontinuities, duplicates, noise)."""

from __future__ import annotations

import hashlib
import time
import uuid
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from thirdeye_ai.authenticity.schemas import (
    AnomalyIndicator,
    AuthenticityAnalysisResult,
    AuthenticityDerivative,
    AuthenticityStatus,
)
from thirdeye_ai.video_intelligence.sampler import iter_sampled_frames
from thirdeye_ai.video_intelligence.validation import VideoConfig, validate_video_file

VIDEO_AUTH_UNCERTAINTY = (
    "Technical video encoding and temporal-consistency indicators only; these "
    "measurements distinguish technical anomalies from confirmed manipulation and "
    "cannot establish intent, tampering, or authenticity conclusively. Legitimate "
    "scene cuts, camera auto-exposure, motion blur, or variable-bitrate encoding can "
    "produce similar patterns. Qualified human forensic examination is required."
)


def _render_timeline_png(
    timestamps: list[float],
    frame_diffs: list[float],
    noise_stds: list[float],
) -> AuthenticityDerivative:
    width, height = 640, 240
    img = Image.new("RGB", (width, height), color=(14, 18, 26))
    draw = ImageDraw.Draw(img)

    # Grid baseline
    draw.line([(40, 190), (610, 190)], fill=(70, 82, 100), width=1)
    draw.line([(40, 20), (40, 190)], fill=(70, 82, 100), width=1)

    if len(timestamps) >= 2:
        max_diff = max(max(frame_diffs, default=1.0), 1e-3)
        max_noise = max(max(noise_stds, default=1.0), 1e-3)
        n = len(timestamps)
        x_step = 560.0 / max(1, n - 1)

        diff_pts = []
        noise_pts = []
        for i in range(n):
            x = 45.0 + i * x_step
            y_d = 185.0 - (frame_diffs[i] / max_diff) * 150.0
            y_n = 185.0 - (noise_stds[i] / max_noise) * 150.0
            diff_pts.append((x, y_d))
            noise_pts.append((x, y_n))

        if len(diff_pts) >= 2:
            draw.line(diff_pts, fill=(0, 212, 255), width=2)
            draw.line(noise_pts, fill=(255, 179, 0), width=2)

    draw.text((48, 10), "Frame MAD (cyan) & Noise Residual Std (amber)", fill=(210, 220, 235))

    buf = BytesIO()
    img.save(buf, format="PNG")
    raw = buf.getvalue()
    return AuthenticityDerivative(
        derivative_kind="VIDEO_ANOMALY_TIMELINE",
        image_format="PNG",
        mime_type="image/png",
        width=width,
        height=height,
        duration_seconds=timestamps[-1] if timestamps else 0.0,
        file_size_bytes=len(raw),
        sha256_hash=hashlib.sha256(raw).hexdigest(),
        image_bytes=raw,
    )


class VideoAuthenticityAnalyzer:
    """Bounded sequential video authenticity indicator analyzer."""

    def __init__(self, *, video_config: VideoConfig | None = None) -> None:
        self._config = video_config or VideoConfig()

    def examine(
        self,
        video_path: Path,
        *,
        declared_extension: str | None = None,
        analysis_id: uuid.UUID | None = None,
    ) -> AuthenticityAnalysisResult:
        t0 = time.perf_counter()
        metadata = validate_video_file(
            video_path,
            declared_extension=declared_extension,
            config=self._config,
        )

        timestamps: list[float] = []
        frame_diffs: list[float] = []
        noise_stds: list[float] = []
        shapes: set[tuple[int, int]] = set()
        duplicate_pairs: list[dict[str, float | int]] = []
        prev_gray: np.ndarray | None = None
        prev_ts: float = 0.0

        for frame in iter_sampled_frames(video_path, metadata, self._config):
            shapes.add((frame.width, frame.height))
            gray = np.mean(frame.rgb_frame.astype(np.float32), axis=2)

            # High-pass 3x3 Laplacian-style residual std
            if gray.shape[0] >= 3 and gray.shape[1] >= 3:
                center = gray[1:-1, 1:-1]
                neigh = (
                    gray[:-2, 1:-1] + gray[2:, 1:-1] + gray[1:-1, :-2] + gray[1:-1, 2:]
                ) * 0.25
                noise_std = float(np.std(center - neigh))
            else:
                noise_std = 0.0

            if prev_gray is not None and prev_gray.shape == gray.shape:
                mad = float(np.mean(np.abs(gray - prev_gray)))
                if mad < 0.25:
                    duplicate_pairs.append(
                        {
                            "from_timestamp": prev_ts,
                            "to_timestamp": frame.timestamp_seconds,
                            "mad": round(mad, 4),
                        }
                    )
            else:
                mad = 0.0

            timestamps.append(frame.timestamp_seconds)
            frame_diffs.append(mad)
            noise_stds.append(noise_std)
            prev_gray = gray
            prev_ts = frame.timestamp_seconds

        # Temporal discontinuity check (excluding frame 0 where mad=0)
        deltas = frame_diffs[1:]
        discontinuities: list[dict[str, float]] = []
        if len(deltas) >= 3:
            mean_d = float(np.mean(deltas))
            std_d = float(np.std(deltas))
            threshold = mean_d + (2.5 * std_d)
            for idx in range(1, len(frame_diffs)):
                if std_d > 1.0 and frame_diffs[idx] > threshold and frame_diffs[idx] > 15.0:
                    discontinuities.append(
                        {"timestamp_seconds": timestamps[idx], "mad": round(frame_diffs[idx], 4)}
                    )

        noise_cv = (
            float(np.std(noise_stds) / (np.mean(noise_stds) + 1e-6))
            if len(noise_stds) > 1
            else 0.0
        )

        indicators = [
            AnomalyIndicator(
                technique="frame_property_consistency",
                status="POTENTIAL_ANOMALY_INDICATOR" if len(shapes) > 1 else "NO_ANOMALY_DETECTED",
                summary=(
                    "Inconsistent frame dimensions observed across sampled frames."
                    if len(shapes) > 1
                    else "Sampled frames share consistent spatial dimensions."
                ),
                measurements={"unique_dimensions": [list(s) for s in sorted(shapes)]},
                legitimate_explanations=["Adaptive resolution stream or concatenated exports"],
                limitations="Container-level codec transitions may not change decoded frame size.",
            ),
            AnomalyIndicator(
                technique="temporal_discontinuity",
                status=(
                    "POTENTIAL_ANOMALY_INDICATOR" if discontinuities else "NO_ANOMALY_DETECTED"
                ),
                summary=(
                    f"Detected {len(discontinuities)} abrupt inter-frame transition(s)."
                    if discontinuities
                    else "No abrupt inter-frame MAD discontinuity spikes detected."
                ),
                temporal_window={"events": discontinuities} if discontinuities else None,
                measurements={
                    "sampled_frames": len(timestamps),
                    "mean_interframe_mad": round(float(np.mean(deltas)) if deltas else 0.0, 4),
                    "discontinuity_count": len(discontinuities),
                },
                legitimate_explanations=[
                    "Legitimate camera cuts, lighting changes, or motion bursts",
                    "Low sampling FPS causing large scene changes between sampled frames",
                ],
                limitations="Pixel MAD spikes cannot distinguish legitimate scene cuts from frame drops or splicing.",
            ),
            AnomalyIndicator(
                technique="duplicate_frame_indicator",
                status=(
                    "POTENTIAL_ANOMALY_INDICATOR" if duplicate_pairs else "NO_ANOMALY_DETECTED"
                ),
                summary=(
                    f"Observed {len(duplicate_pairs)} near-identical consecutive sampled frame pair(s)."
                    if duplicate_pairs
                    else "No near-identical consecutive sampled frames detected."
                ),
                temporal_window={"pairs": duplicate_pairs} if duplicate_pairs else None,
                measurements={"duplicate_pair_count": len(duplicate_pairs)},
                legitimate_explanations=[
                    "Static CCTV scene with no motion",
                    "Frame-rate conversion (CFR padding) or camera keep-alive frames",
                ],
                limitations="Static scenes naturally yield near-zero inter-frame pixel differences.",
            ),
            AnomalyIndicator(
                technique="temporal_noise_consistency",
                status=(
                    "POTENTIAL_ANOMALY_INDICATOR"
                    if noise_cv > 0.6 and float(np.mean(noise_stds)) > 1.0
                    else "NO_ANOMALY_DETECTED"
                ),
                summary="Recorded per-frame high-pass spatial noise residual dispersion over time.",
                measurements={
                    "mean_noise_std": round(float(np.mean(noise_stds)) if noise_stds else 0.0, 4),
                    "noise_cv": round(noise_cv, 4),
                },
                legitimate_explanations=[
                    "Camera auto-ISO/gain shifts in changing lighting",
                    "Variable bitrate (VBR) quantization changes during motion",
                ],
                limitations="Does not isolate sensor noise from scene texture changes.",
            ),
        ]

        any_potential = any(i.status == "POTENTIAL_ANOMALY_INDICATOR" for i in indicators)
        overall: AuthenticityStatus = (
            "POTENTIAL_ANOMALY_INDICATOR" if any_potential else "NO_ANOMALY_DETECTED"
        )
        timeline_deriv = _render_timeline_png(timestamps, frame_diffs, noise_stds)
        duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        return AuthenticityAnalysisResult(
            analysis_id=analysis_id or uuid.uuid4(),
            media_type="VIDEO",
            techniques_used=[ind.technique for ind in indicators],
            model_name=None,
            model_version=None,
            overall_status=overall,
            indicators=indicators,
            supporting_measurements={
                "source_sha256": metadata.source_sha256,
                "video_format": metadata.video_format,
                "duration_seconds": metadata.duration_seconds,
                "fps": metadata.fps,
                "sampled_frame_count": len(timestamps),
            },
            processing_metadata={
                "duration_ms": duration_ms,
                "sampling_fps": self._config.sampling_fps,
                "max_sampled_frames": self._config.max_sampled_frames,
            },
            derivatives=[timeline_deriv],
            uncertainty_statement=VIDEO_AUTH_UNCERTAINTY,
            human_review_required=True,
        )
