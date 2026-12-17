"""Unit tests for non-destructive image preprocessing utilities."""

from __future__ import annotations

import hashlib
import struct
import unittest
import zlib

from thirdeye_ai.core.exceptions import ImageValidationError
from thirdeye_ai.core.preprocessing import (
    compute_aspect_preserving_size,
    detect_image_format,
    preprocess_image_bytes,
)


def _make_synthetic_png(width: int, height: int) -> bytes:
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        for x in range(width):
            raw.extend(((x * 13) & 0xFF, (y * 17) & 0xFF, 128))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack("!I", len(data))
            + tag
            + data
            + struct.pack("!I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    ihdr = struct.pack("!IIBBBBB", width, height, 8, 2, 0, 0, 0)
    idat = zlib.compress(bytes(raw))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


class TestPreprocessing(unittest.TestCase):
    def test_format_detection_and_mismatch_rejection(self) -> None:
        png = _make_synthetic_png(16, 8)
        self.assertEqual(detect_image_format(png, declared_extension="png"), "png")

        with self.assertRaises(ImageValidationError):
            detect_image_format(png, declared_extension="jpg")

        with self.assertRaises(ImageValidationError):
            detect_image_format(b"NOT_AN_IMAGE_PAYLOAD", declared_extension="png")

    def test_aspect_preserving_resize_and_metadata(self) -> None:
        png = _make_synthetic_png(200, 100)
        orig_hash = hashlib.sha256(png).hexdigest()

        res = preprocess_image_bytes(
            png,
            declared_extension="png",
            target_width=100,
            target_height=100,
            normalize=True,
        )
        self.assertEqual(res.width, 100)
        self.assertEqual(res.height, 50)
        self.assertEqual(res.channels, 3)
        self.assertEqual(len(res.data), 100 * 50 * 3)
        self.assertTrue(all(0.0 <= v <= 1.0 for v in res.data))
        self.assertEqual(res.metadata.original_width, 200)
        self.assertEqual(res.metadata.original_height, 100)
        self.assertEqual(res.metadata.processed_width, 100)
        self.assertEqual(res.metadata.processed_height, 50)
        self.assertAlmostEqual(res.metadata.scale_x, 0.5)
        self.assertAlmostEqual(res.metadata.scale_y, 0.5)
        self.assertEqual(res.metadata.source_sha256, orig_hash)

    def test_oversized_image_and_dimensions_rejected(self) -> None:
        png = _make_synthetic_png(32, 32)
        with self.assertRaises(ImageValidationError):
            preprocess_image_bytes(png, max_input_bytes=10)

        with self.assertRaises(ImageValidationError):
            preprocess_image_bytes(png, max_input_width=16, max_input_height=16)

        self.assertEqual(compute_aspect_preserving_size(400, 200, 100, 100), (100, 50))


if __name__ == "__main__":
    unittest.main()
