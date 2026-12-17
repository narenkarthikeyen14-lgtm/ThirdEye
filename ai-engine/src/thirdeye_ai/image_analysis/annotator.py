"""Non-destructive annotated image derivative generator for human forensic review."""

from __future__ import annotations

import hashlib
from io import BytesIO
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from thirdeye_ai.core.exceptions import AiEngineError, ImageValidationError
from thirdeye_ai.core.preprocessing import detect_image_format
from thirdeye_ai.core.validation import DetectionObservation

_PALETTE = (
    (0, 212, 255),    # cyan
    (255, 179, 0),    # amber
    (80, 250, 123),   # emerald
    (255, 85, 85),    # coral
    (189, 147, 249),  # violet
)


class AnnotatedImageResult(BaseModel):
    """Annotated working-copy image bytes paired with AnalysisDerivative-ready metadata."""

    model_config = ConfigDict(extra="forbid")

    annotated_bytes: bytes
    image_format: str = Field(..., min_length=1, max_length=16)
    mime_type: str = Field(..., min_length=1, max_length=64)
    width: int = Field(..., gt=0)
    height: int = Field(..., gt=0)
    file_size_bytes: int = Field(..., gt=0)
    sha256_hash: str = Field(..., min_length=64, max_length=64)
    source_sha256: str = Field(..., min_length=64, max_length=64)
    observation_count: int = Field(..., ge=0)
    derivative_metadata: dict[str, Any] = Field(default_factory=dict)


def annotate_image_detections(
    raw_bytes: bytes,
    observations: list[DetectionObservation],
    *,
    declared_extension: str | None = None,
    output_format: str = "PNG",
) -> AnnotatedImageResult:
    """Draw bounding boxes and labels onto a separate working copy, preserving raw_bytes."""
    if not raw_bytes:
        raise ImageValidationError("Input image bytes cannot be empty.")

    detect_image_format(raw_bytes, declared_extension=declared_extension)
    source_sha256 = hashlib.sha256(raw_bytes).hexdigest()

    fmt_upper = output_format.strip().upper()
    if fmt_upper not in ("PNG", "JPEG"):
        raise AiEngineError(f"Unsupported annotated output format {output_format!r}; use PNG or JPEG.")
    mime_type = "image/png" if fmt_upper == "PNG" else "image/jpeg"

    try:
        from PIL import Image, ImageDraw, ImageFont  # type: ignore[import-not-found]
    except ImportError as exc:
        raise AiEngineError("Pillow is required to generate annotated image derivatives.") from exc

    with Image.open(BytesIO(raw_bytes)) as src_img:
        working_copy = src_img.convert("RGB").copy()

    width, height = working_copy.size
    draw = ImageDraw.Draw(working_copy)
    font = ImageFont.load_default()
    line_width = max(2, min(width, height) // 250)

    for idx, obs in enumerate(observations):
        color = _PALETTE[idx % len(_PALETTE)]
        x1 = max(0.0, min(float(width - 1), obs.bbox.x1))
        y1 = max(0.0, min(float(height - 1), obs.bbox.y1))
        x2 = max(0.0, min(float(width), obs.bbox.x2))
        y2 = max(0.0, min(float(height), obs.bbox.y2))

        draw.rectangle([x1, y1, x2, y2], outline=color, width=line_width)
        label = f"{obs.detection_class} {obs.confidence:.2f}"
        text_bbox = draw.textbbox((0, 0), label, font=font)
        text_w = text_bbox[2] - text_bbox[0]
        text_h = text_bbox[3] - text_bbox[1]

        pad = 3
        label_top = max(0.0, y1 - text_h - (pad * 2))
        label_right = min(float(width), x1 + text_w + (pad * 2))
        draw.rectangle(
            [x1, label_top, label_right, label_top + text_h + (pad * 2)],
            fill=color,
        )
        draw.text((x1 + pad, label_top + pad), label, fill=(10, 12, 16), font=font)

    out_buf = BytesIO()
    working_copy.save(out_buf, format=fmt_upper)
    annotated_bytes = out_buf.getvalue()
    annotated_sha256 = hashlib.sha256(annotated_bytes).hexdigest()

    derivative_metadata = {
        "derivative_type": "ENHANCED_IMAGE",
        "source_origin": "SYSTEM_GENERATED",
        "mime_type": mime_type,
        "file_size_bytes": len(annotated_bytes),
        "sha256_hash": annotated_sha256,
        "source_sha256": source_sha256,
        "dimensions_json": {"width": width, "height": height},
        "observation_count": len(observations),
        "human_review_required": True,
    }

    return AnnotatedImageResult(
        annotated_bytes=annotated_bytes,
        image_format=fmt_upper,
        mime_type=mime_type,
        width=width,
        height=height,
        file_size_bytes=len(annotated_bytes),
        sha256_hash=annotated_sha256,
        source_sha256=source_sha256,
        observation_count=len(observations),
        derivative_metadata=derivative_metadata,
    )
