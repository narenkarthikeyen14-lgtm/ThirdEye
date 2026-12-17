"""Non-destructive image preprocessing utilities for the ThirdEye AI Engine."""

from __future__ import annotations

import hashlib
import struct
import zlib
from dataclasses import dataclass

from thirdeye_ai.core.exceptions import ImageValidationError

SUPPORTED_IMAGE_FORMATS = frozenset({"png", "jpg", "jpeg", "webp"})


@dataclass(frozen=True)
class TransformMetadata:
    """Provenance and geometric transform metadata for a preprocessed working copy."""

    image_format: str
    source_sha256: str
    source_size_bytes: int
    original_width: int
    original_height: int
    processed_width: int
    processed_height: int
    scale_x: float
    scale_y: float
    normalized: bool


@dataclass(frozen=True)
class PreprocessedImage:
    """In-memory preprocessed RGB pixel buffer paired with transform metadata."""

    width: int
    height: int
    channels: int
    data: list[float] | bytearray
    metadata: TransformMetadata


def detect_image_format(raw_bytes: bytes, *, declared_extension: str | None = None) -> str:
    """Identify and validate image format from magic bytes (and optional extension)."""
    if len(raw_bytes) < 12:
        raise ImageValidationError("Image payload is empty or too small to inspect.")

    detected: str | None = None
    if raw_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        detected = "png"
    elif raw_bytes.startswith(b"\xff\xd8\xff"):
        detected = "jpeg"
    elif raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WEBP":
        detected = "webp"

    if detected is None:
        raise ImageValidationError("Unsupported or unrecognized image signature.")

    if declared_extension is not None:
        ext = declared_extension.strip().lower().lstrip(".")
        if ext not in SUPPORTED_IMAGE_FORMATS:
            raise ImageValidationError(f"Unsupported image extension '.{ext}'.")
        normalized_ext = "jpeg" if ext in ("jpg", "jpeg") else ext
        if normalized_ext != detected:
            raise ImageValidationError(
                f"Image signature ({detected}) does not match declared extension (.{ext})."
            )
    return detected


def _paeth_predictor(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa = abs(p - a)
    pb = abs(p - b)
    pc = abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def _decode_png_rgb_stdlib(raw_bytes: bytes) -> tuple[int, int, bytearray]:
    """Decode uncompressed/zlib 8-bit RGB or RGBA PNG using Python stdlib only."""
    if not raw_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ImageValidationError("Invalid PNG header.")

    pos = 8
    width = height = 0
    bit_depth = color_type = 0
    idat_chunks: list[bytes] = []

    while pos + 8 <= len(raw_bytes):
        length = struct.unpack("!I", raw_bytes[pos : pos + 4])[0]
        chunk_type = raw_bytes[pos + 4 : pos + 8]
        data_start = pos + 8
        data_end = data_start + length
        if data_end + 4 > len(raw_bytes):
            raise ImageValidationError("Truncated PNG chunk.")
        chunk_data = raw_bytes[data_start:data_end]
        pos = data_end + 4

        if chunk_type == b"IHDR":
            if length != 13:
                raise ImageValidationError("Malformed PNG IHDR chunk.")
            width, height, bit_depth, color_type, comp, flt, interlace = struct.unpack(
                "!IIBBBBB", chunk_data
            )
            if comp != 0 or flt != 0 or interlace != 0:
                raise ImageValidationError("Unsupported PNG compression or interlacing.")
        elif chunk_type == b"IDAT":
            idat_chunks.append(chunk_data)
        elif chunk_type == b"IEND":
            break

    if width <= 0 or height <= 0:
        raise ImageValidationError("PNG dimensions must be positive.")
    if bit_depth != 8 or color_type not in (2, 6):
        raise ImageValidationError("Only 8-bit RGB/RGBA PNGs are supported by built-in decoder.")

    bpp = 3 if color_type == 2 else 4
    try:
        decompressed = zlib.decompress(b"".join(idat_chunks))
    except zlib.error as exc:
        raise ImageValidationError("Corrupt PNG IDAT stream.") from exc

    stride = width * bpp
    expected_len = height * (stride + 1)
    if len(decompressed) != expected_len:
        raise ImageValidationError("PNG pixel buffer length mismatch.")

    rgb = bytearray(width * height * 3)
    prev_row = bytearray(stride)
    out_idx = 0

    for y in range(height):
        row_start = y * (stride + 1)
        filter_type = decompressed[row_start]
        scanline = bytearray(decompressed[row_start + 1 : row_start + 1 + stride])

        if filter_type == 1:
            for i in range(bpp, stride):
                scanline[i] = (scanline[i] + scanline[i - bpp]) & 0xFF
        elif filter_type == 2:
            for i in range(stride):
                scanline[i] = (scanline[i] + prev_row[i]) & 0xFF
        elif filter_type == 3:
            for i in range(stride):
                left = scanline[i - bpp] if i >= bpp else 0
                scanline[i] = (scanline[i] + ((left + prev_row[i]) // 2)) & 0xFF
        elif filter_type == 4:
            for i in range(stride):
                left = scanline[i - bpp] if i >= bpp else 0
                up = prev_row[i]
                up_left = prev_row[i - bpp] if i >= bpp else 0
                scanline[i] = (scanline[i] + _paeth_predictor(left, up, up_left)) & 0xFF
        elif filter_type != 0:
            raise ImageValidationError(f"Unsupported PNG scanline filter {filter_type}.")

        prev_row = scanline
        if bpp == 3:
            rgb[out_idx : out_idx + width * 3] = scanline
            out_idx += width * 3
        else:
            for x in range(width):
                s = x * 4
                rgb[out_idx] = scanline[s]
                rgb[out_idx + 1] = scanline[s + 1]
                rgb[out_idx + 2] = scanline[s + 2]
                out_idx += 3

    return width, height, rgb


def _decode_image_rgb(raw_bytes: bytes, image_format: str) -> tuple[int, int, bytearray]:
    """Decode image bytes into RGB bytearray using Pillow if available, else stdlib PNG."""
    try:
        from io import BytesIO
        from PIL import Image  # type: ignore[import-not-found]

        with Image.open(BytesIO(raw_bytes)) as img:
            rgb_img = img.convert("RGB")
            w, h = rgb_img.size
            return w, h, bytearray(rgb_img.tobytes())
    except ImportError:
        if image_format == "png":
            return _decode_png_rgb_stdlib(raw_bytes)
        raise ImageValidationError(
            f"Pillow is required to decode '{image_format}' images in this environment."
        )
    except Exception as exc:
        raise ImageValidationError(f"Failed to decode {image_format} image: {exc}") from exc


def compute_aspect_preserving_size(
    orig_w: int,
    orig_h: int,
    target_max_w: int,
    target_max_h: int,
) -> tuple[int, int]:
    """Compute target dimensions fitting inside (target_max_w, target_max_h) preserving aspect ratio."""
    if orig_w <= 0 or orig_h <= 0 or target_max_w <= 0 or target_max_h <= 0:
        raise ImageValidationError("Image and target dimensions must be positive.")
    scale = min(target_max_w / orig_w, target_max_h / orig_h, 1.0)
    new_w = max(1, int(round(orig_w * scale)))
    new_h = max(1, int(round(orig_h * scale)))
    return new_w, new_h


def _resize_rgb_nearest(
    rgb: bytearray,
    orig_w: int,
    orig_h: int,
    new_w: int,
    new_h: int,
) -> bytearray:
    if orig_w == new_w and orig_h == new_h:
        return rgb
    out = bytearray(new_w * new_h * 3)
    for y in range(new_h):
        src_y = min(orig_h - 1, int(y * orig_h / new_h))
        for x in range(new_w):
            src_x = min(orig_w - 1, int(x * orig_w / new_w))
            src_i = (src_y * orig_w + src_x) * 3
            dst_i = (y * new_w + x) * 3
            out[dst_i : dst_i + 3] = rgb[src_i : src_i + 3]
    return out


def preprocess_image_bytes(
    raw_bytes: bytes,
    *,
    declared_extension: str | None = None,
    max_input_bytes: int = 104_857_600,
    max_input_width: int = 8192,
    max_input_height: int = 8192,
    target_width: int = 640,
    target_height: int = 640,
    normalize: bool = True,
) -> PreprocessedImage:
    """Validate, decode, aspect-resize, and optionally normalize image bytes non-destructively."""
    if not raw_bytes:
        raise ImageValidationError("Input image bytes cannot be empty.")
    if len(raw_bytes) > max_input_bytes:
        raise ImageValidationError(
            f"Input image ({len(raw_bytes)} bytes) exceeds max allowed {max_input_bytes} bytes."
        )

    image_format = detect_image_format(raw_bytes, declared_extension=declared_extension)
    source_sha256 = hashlib.sha256(raw_bytes).hexdigest()
    orig_w, orig_h, rgb = _decode_image_rgb(raw_bytes, image_format)

    if orig_w > max_input_width or orig_h > max_input_height:
        raise ImageValidationError(
            f"Image dimensions ({orig_w}x{orig_h}) exceed maximum ({max_input_width}x{max_input_height})."
        )

    proc_w, proc_h = compute_aspect_preserving_size(orig_w, orig_h, target_width, target_height)
    resized = _resize_rgb_nearest(rgb, orig_w, orig_h, proc_w, proc_h)
    data: list[float] | bytearray = (
        [b / 255.0 for b in resized] if normalize else resized
    )

    meta = TransformMetadata(
        image_format=image_format,
        source_sha256=source_sha256,
        source_size_bytes=len(raw_bytes),
        original_width=orig_w,
        original_height=orig_h,
        processed_width=proc_w,
        processed_height=proc_h,
        scale_x=proc_w / orig_w,
        scale_y=proc_h / orig_h,
        normalized=normalize,
    )
    return PreprocessedImage(
        width=proc_w,
        height=proc_h,
        channels=3,
        data=data,
        metadata=meta,
    )
