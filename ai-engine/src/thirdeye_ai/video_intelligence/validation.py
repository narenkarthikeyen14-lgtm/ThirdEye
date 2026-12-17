"""Safe video container validation and metadata inspection for ThirdEye."""

from __future__ import annotations

import hashlib
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from thirdeye_ai.core.exceptions import AiEngineError

SUPPORTED_VIDEO_FORMATS = frozenset({"mp4", "avi", "mov", "mkv", "webm"})


class VideoValidationError(AiEngineError):
    """Raised when an input video fails signature, size, codec, or dimension checks."""


class VideoConfig(BaseModel):
    """Conservative video processing limits suited for 8 GB RAM / CPU execution."""

    model_config = ConfigDict(extra="forbid")

    max_file_bytes: int = Field(default=104_857_600, gt=0)  # 100 MiB
    max_duration_seconds: float = Field(default=120.0, gt=0.0)
    max_width: int = Field(default=3840, gt=0)
    max_height: int = Field(default=2160, gt=0)
    min_fps: float = Field(default=0.5, gt=0.0)
    max_fps: float = Field(default=120.0, gt=0.0)
    sampling_fps: float = Field(default=1.0, gt=0.0)
    max_sampled_frames: int = Field(default=60, gt=0)
    max_active_jobs: int = Field(default=1, ge=1, le=1)


class VideoMetadata(BaseModel):
    """Validated metadata extracted from a video without modifying source bytes."""

    model_config = ConfigDict(extra="forbid")

    video_format: str
    source_sha256: str = Field(..., min_length=64, max_length=64)
    file_size_bytes: int = Field(..., gt=0)
    width: int = Field(..., gt=0)
    height: int = Field(..., gt=0)
    fps: float = Field(..., gt=0.0)
    frame_count: int = Field(..., gt=0)
    duration_seconds: float = Field(..., gt=0.0)
    codec_fourcc: str = Field(..., min_length=1, max_length=16)


def compute_stream_sha256(video_path: Path) -> str:
    """Compute SHA-256 hex digest of a video file using 1 MiB streaming reads."""
    hasher = hashlib.sha256()
    with video_path.open("rb") as handle:
        while True:
            chunk = handle.read(1024 * 1024)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest()


def detect_video_format(
    header_bytes: bytes,
    *,
    declared_extension: str | None = None,
) -> str:
    """Identify and validate video container format from magic bytes."""
    if len(header_bytes) < 12:
        raise VideoValidationError("Video file is empty or too small to inspect container header.")

    detected: str | None = None
    if header_bytes[4:8] == b"ftyp":
        major_brand = header_bytes[8:12]
        detected = "mov" if major_brand == b"qt  " else "mp4"
    elif header_bytes[:4] == b"RIFF" and header_bytes[8:12] == b"AVI ":
        detected = "avi"
    elif header_bytes.startswith(b"\x1a\x45\xdf\xa3"):
        lower_hdr = header_bytes[:64].lower()
        detected = "webm" if b"webm" in lower_hdr else "mkv"

    if detected is None:
        raise VideoValidationError("Unsupported or unrecognized video container signature.")

    if declared_extension is not None:
        ext = declared_extension.strip().lower().lstrip(".")
        if ext not in SUPPORTED_VIDEO_FORMATS:
            raise VideoValidationError(f"Unsupported video extension '.{ext}'.")
        # Allow mp4/mov ISO BMFF interoperability if extension is mp4 or mov
        if {ext, detected} <= {"mp4", "mov"}:
            return ext
        if ext != detected:
            raise VideoValidationError(
                f"Video container signature ({detected}) does not match declared extension (.{ext})."
            )
    return detected


def _decode_fourcc(fourcc_int: int) -> str:
    chars = [chr((fourcc_int >> (8 * i)) & 0xFF) for i in range(4)]
    cleaned = "".join(c if 32 <= ord(c) < 127 else "?" for c in chars).strip()
    return cleaned or "unknown"


def validate_video_file(
    video_path: Path,
    *,
    declared_extension: str | None = None,
    config: VideoConfig | None = None,
) -> VideoMetadata:
    """Validate video container, size, codec, duration, FPS, and frame dimensions."""
    cfg = config or VideoConfig()
    path = Path(video_path)
    if not path.is_file():
        raise VideoValidationError(f"Video file not found: {path.name}")

    file_size = path.stat().st_size
    if file_size <= 0:
        raise VideoValidationError("Video file is empty.")
    if file_size > cfg.max_file_bytes:
        raise VideoValidationError(
            f"Video size ({file_size} bytes) exceeds maximum allowed {cfg.max_file_bytes} bytes."
        )

    with path.open("rb") as handle:
        header = handle.read(64)

    ext = declared_extension if declared_extension is not None else (path.suffix or None)
    video_format = detect_video_format(header, declared_extension=ext)
    source_sha256 = compute_stream_sha256(path)

    try:
        import cv2  # type: ignore[import-not-found]
    except ImportError as exc:
        raise VideoValidationError(
            "opencv-python-headless is required for video decoding."
        ) from exc

    cap = cv2.VideoCapture(str(path))
    try:
        if not cap.isOpened():
            raise VideoValidationError("Unable to open video container; codec or file may be corrupt.")

        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        fourcc_int = int(cap.get(cv2.CAP_PROP_FOURCC) or 0)

        if width <= 0 or height <= 0:
            raise VideoValidationError("Video reports invalid frame dimensions.")
        if width > cfg.max_width or height > cfg.max_height:
            raise VideoValidationError(
                f"Video dimensions ({width}x{height}) exceed maximum ({cfg.max_width}x{cfg.max_height})."
            )
        if fps < cfg.min_fps or fps > cfg.max_fps:
            raise VideoValidationError(
                f"Video frame rate ({fps:.2f} FPS) is outside allowed range [{cfg.min_fps}, {cfg.max_fps}]."
            )
        if frame_count <= 0:
            raise VideoValidationError("Video contains zero frames or unreadable frame count.")

        duration_seconds = frame_count / fps
        if duration_seconds > cfg.max_duration_seconds:
            raise VideoValidationError(
                f"Video duration ({duration_seconds:.2f}s) exceeds maximum {cfg.max_duration_seconds:.2f}s."
            )

        ok, first_frame = cap.read()
        if not ok or first_frame is None or first_frame.size == 0:
            raise VideoValidationError("Failed to decode initial video frame; codec unavailable or stream corrupt.")
    finally:
        cap.release()

    return VideoMetadata(
        video_format=video_format,
        source_sha256=source_sha256,
        file_size_bytes=file_size,
        width=width,
        height=height,
        fps=round(fps, 4),
        frame_count=frame_count,
        duration_seconds=round(duration_seconds, 4),
        codec_fourcc=_decode_fourcc(fourcc_int),
    )
