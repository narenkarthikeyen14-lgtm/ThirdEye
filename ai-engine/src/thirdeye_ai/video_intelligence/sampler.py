"""Bounded sequential video frame sampler without full-video memory buffering."""

from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Iterator

import numpy as np
from PIL import Image

from thirdeye_ai.video_intelligence.validation import (
    VideoConfig,
    VideoMetadata,
    VideoValidationError,
)


def format_timestamp(seconds: float) -> str:
    """Format non-negative seconds as HH:MM:SS.mmm."""
    clamped = max(0.0, seconds)
    total_ms = int(round(clamped * 1000.0))
    ms = total_ms % 1000
    total_sec = total_ms // 1000
    sec = total_sec % 60
    total_min = total_sec // 60
    minutes = total_min % 60
    hours = total_min // 60
    return f"{hours:02d}:{minutes:02d}:{sec:02d}.{ms:03d}"


def rgb_frame_to_png_bytes(rgb_frame: np.ndarray) -> bytes:
    """Encode an RGB uint8 numpy frame into lossless PNG bytes."""
    img = Image.fromarray(rgb_frame, mode="RGB")
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


@dataclass(frozen=True)
class SampledFrame:
    """Single sequentially decoded video frame with exact timestamp provenance."""

    frame_index: int
    sampled_index: int
    timestamp_seconds: float
    timestamp_formatted: str
    width: int
    height: int
    rgb_frame: np.ndarray


def iter_sampled_frames(
    video_path: Path,
    metadata: VideoMetadata,
    config: VideoConfig | None = None,
) -> Iterator[SampledFrame]:
    """Yield sampled RGB frames sequentially while bounding memory and frame count."""
    cfg = config or VideoConfig()
    try:
        import cv2  # type: ignore[import-not-found]
    except ImportError as exc:
        raise VideoValidationError(
            "opencv-python-headless is required for frame sampling."
        ) from exc

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise VideoValidationError("Unable to open video for frame sampling.")

    step_frames = max(1, int(round(metadata.fps / cfg.sampling_fps)))
    sampled_index = 0
    raw_frame_idx = 0
    consecutive_failures = 0

    try:
        while sampled_index < cfg.max_sampled_frames and raw_frame_idx < metadata.frame_count:
            ok, bgr_frame = cap.read()
            if not ok or bgr_frame is None or bgr_frame.size == 0:
                consecutive_failures += 1
                raw_frame_idx += 1
                if consecutive_failures >= 5:
                    break
                continue

            consecutive_failures = 0
            if raw_frame_idx % step_frames == 0:
                timestamp_sec = round(raw_frame_idx / metadata.fps, 4)
                if timestamp_sec > cfg.max_duration_seconds:
                    break

                rgb_frame = cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2RGB)
                h, w = rgb_frame.shape[:2]
                if w > cfg.max_width or h > cfg.max_height:
                    raise VideoValidationError(
                        f"Decoded frame dimensions ({w}x{h}) exceed limits ({cfg.max_width}x{cfg.max_height})."
                    )

                yield SampledFrame(
                    frame_index=raw_frame_idx,
                    sampled_index=sampled_index,
                    timestamp_seconds=timestamp_sec,
                    timestamp_formatted=format_timestamp(timestamp_sec),
                    width=w,
                    height=h,
                    rgb_frame=rgb_frame,
                )
                sampled_index += 1

            raw_frame_idx += 1
    finally:
        cap.release()
