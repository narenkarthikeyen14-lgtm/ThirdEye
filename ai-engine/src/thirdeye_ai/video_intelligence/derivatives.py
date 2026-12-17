"""Non-destructive extracted frame derivative generator for CCTV video analysis."""

from __future__ import annotations

import hashlib
from io import BytesIO
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from pydantic import BaseModel, ConfigDict, Field

from thirdeye_ai.video_intelligence.sampler import SampledFrame
from thirdeye_ai.video_intelligence.tracker import TrackedObservation

_PALETTE = (
    (0, 212, 255),
    (255, 179, 0),
    (80, 250, 123),
    (255, 85, 85),
    (189, 147, 249),
)


class ExtractedFrameDerivative(BaseModel):
    """Extracted frame PNG/JPEG paired with AnalysisDerivative-compatible metadata."""

    model_config = ConfigDict(extra="forbid")

    frame_index: int = Field(..., ge=0)
    timestamp_seconds: float = Field(..., ge=0.0)
    timestamp_formatted: str = Field(..., min_length=1, max_length=32)
    image_format: str = Field(..., min_length=1, max_length=16)
    mime_type: str = Field(..., min_length=1, max_length=64)
    width: int = Field(..., gt=0)
    height: int = Field(..., gt=0)
    file_size_bytes: int = Field(..., gt=0)
    sha256_hash: str = Field(..., min_length=64, max_length=64)
    image_bytes: bytes
    derivative_metadata: dict[str, Any] = Field(default_factory=dict)


def export_sampled_frame_derivative(
    frame: SampledFrame,
    tracked_observations: list[TrackedObservation] | None = None,
    *,
    draw_annotations: bool = True,
    output_format: str = "PNG",
) -> ExtractedFrameDerivative:
    """Export a sampled video frame as a separate EXTRACTED_FRAME image derivative."""
    fmt_upper = output_format.strip().upper()
    if fmt_upper not in ("PNG", "JPEG"):
        raise ValueError(f"Unsupported derivative format {output_format!r}; use PNG or JPEG.")
    mime_type = "image/png" if fmt_upper == "PNG" else "image/jpeg"

    working_img = Image.fromarray(np.array(frame.rgb_frame, copy=True), mode="RGB")
    if draw_annotations and tracked_observations:
        draw = ImageDraw.Draw(working_img)
        font = ImageFont.load_default()
        line_width = max(2, min(frame.width, frame.height) // 250)
        for obs in tracked_observations:
            color = _PALETTE[(obs.track_id - 1) % len(_PALETTE)]
            x1 = max(0.0, min(float(frame.width - 1), obs.bbox.x1))
            y1 = max(0.0, min(float(frame.height - 1), obs.bbox.y1))
            x2 = max(0.0, min(float(frame.width), obs.bbox.x2))
            y2 = max(0.0, min(float(frame.height), obs.bbox.y2))
            draw.rectangle([x1, y1, x2, y2], outline=color, width=line_width)
            label = f"#{obs.track_id} {obs.detection_class} {obs.confidence:.2f}"
            tb = draw.textbbox((0, 0), label, font=font)
            tw, th = tb[2] - tb[0], tb[3] - tb[1]
            top = max(0.0, y1 - th - 6)
            draw.rectangle([x1, top, min(float(frame.width), x1 + tw + 6), top + th + 6], fill=color)
            draw.text((x1 + 3, top + 3), label, fill=(10, 12, 16), font=font)

    out_buf = BytesIO()
    working_img.save(out_buf, format=fmt_upper)
    img_bytes = out_buf.getvalue()
    sha256_hash = hashlib.sha256(img_bytes).hexdigest()

    derivative_metadata = {
        "derivative_type": "EXTRACTED_FRAME",
        "source_origin": "SYSTEM_GENERATED",
        "frame_index": frame.frame_index,
        "timestamp_seconds": frame.timestamp_seconds,
        "timestamp_formatted": frame.timestamp_formatted,
        "mime_type": mime_type,
        "file_size_bytes": len(img_bytes),
        "sha256_hash": sha256_hash,
        "dimensions_json": {"width": frame.width, "height": frame.height},
        "human_review_required": True,
    }

    return ExtractedFrameDerivative(
        frame_index=frame.frame_index,
        timestamp_seconds=frame.timestamp_seconds,
        timestamp_formatted=frame.timestamp_formatted,
        image_format=fmt_upper,
        mime_type=mime_type,
        width=frame.width,
        height=frame.height,
        file_size_bytes=len(img_bytes),
        sha256_hash=sha256_hash,
        image_bytes=img_bytes,
        derivative_metadata=derivative_metadata,
    )
