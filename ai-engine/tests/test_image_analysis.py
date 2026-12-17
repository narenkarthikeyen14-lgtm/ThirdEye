"""Isolated unit tests for image_analysis (detector, coordinate math, validation, annotator)."""

from __future__ import annotations

import hashlib
import tempfile
import unittest
import uuid
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image

from thirdeye_ai.core.config import AiEngineConfig
from thirdeye_ai.core.exceptions import (
    AiEngineError,
    ImageValidationError,
    ModelChecksumError,
    ModelNotFoundError,
)
from thirdeye_ai.core.model_loader import ModelRegistry, ModelSpec, compute_file_sha256
from thirdeye_ai.core.validation import BoundingBox, DetectionObservation
from thirdeye_ai.image_analysis import (
    LoadedOnnxSession,
    RTDETROnnxDetector,
    annotate_image_detections,
    cxcywh_normalized_to_xyxy_pixels,
)


def _make_png_bytes(width: int = 80, height: int = 60, color: tuple[int, int, int] = (20, 40, 80)) -> bytes:
    img = Image.new("RGB", (width, height), color=color)
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


class _FakeSession:
    def __init__(self, outputs):
        self._outputs = outputs

    def run(self, output_names, feed_dict):
        return self._outputs


class TestImageAnalysisUnit(unittest.TestCase):
    def test_cxcywh_normalized_to_xyxy_pixels_with_aspect_padding(self) -> None:
        # Original 800x400 -> resized to 640x320 inside 640x640 canvas (scale_x=0.8, scale_y=0.8)
        # Box at canvas center (320, 160) with size (160, 80) -> normalized (0.5, 0.25, 0.25, 0.125)
        bbox = cxcywh_normalized_to_xyxy_pixels(
            0.5,
            0.25,
            0.25,
            0.125,
            canvas_width=640,
            canvas_height=640,
            scale_x=0.8,
            scale_y=0.8,
            orig_width=800,
            orig_height=400,
        )
        self.assertIsNotNone(bbox)
        assert bbox is not None
        self.assertAlmostEqual(bbox.x1, 300.0, places=1)
        self.assertAlmostEqual(bbox.y1, 150.0, places=1)
        self.assertAlmostEqual(bbox.x2, 500.0, places=1)
        self.assertAlmostEqual(bbox.y2, 250.0, places=1)

    def test_detector_mocked_session_and_threshold_filtering(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            model_dir = Path(tmp)
            weights = model_dir / "dummy.onnx"
            weights.write_bytes(b"mock-onnx-bytes")
            sha = compute_file_sha256(weights)

            logits = np.full((1, 2, 80), -10.0, dtype=np.float32)
            logits[0, 0, 0] = 2.5   # person, sigmoid ~ 0.9241
            logits[0, 1, 2] = -1.0  # car, sigmoid ~ 0.2689 (filtered at 0.5)
            boxes = np.array(
                [[[0.08, 0.08, 0.05, 0.05], [0.04, 0.04, 0.02, 0.02]]],
                dtype=np.float32,
            )

            def fake_loader(spec: ModelSpec, path: Path) -> LoadedOnnxSession:
                return LoadedOnnxSession(
                    spec=spec,
                    session=_FakeSession([logits, boxes]),
                    input_name="pixel_values",
                    output_names=["logits", "pred_boxes"],
                    device="cpu",
                )

            registry = ModelRegistry(model_dir=model_dir, loader_fn=fake_loader)
            registry.register(
                ModelSpec(
                    name="rtdetr_r18vd",
                    version="1.0.0",
                    file_path="dummy.onnx",
                    expected_sha256=sha,
                    runtime="onnx",
                    task="IMAGE_OBJECT_DETECTION",
                    input_width=640,
                    input_height=640,
                )
            )
            config = AiEngineConfig(device_preference="cpu", model_dir=model_dir)
            detector = RTDETROnnxDetector(registry=registry, config=config)

            raw_png = _make_png_bytes(100, 100)
            analysis_id = uuid.uuid4()
            result = detector.detect(raw_png, analysis_id=analysis_id, confidence_threshold=0.5)

            self.assertEqual(result.output.analysis_id, analysis_id)
            self.assertEqual(result.output.inference_mode, "AI_ENGINE_PRELIMINARY")
            self.assertTrue(result.output.human_review_required)
            self.assertEqual(len(result.output.observations), 1)
            self.assertEqual(result.output.observations[0].detection_class, "person")
            self.assertGreater(result.output.observations[0].confidence, 0.9)
            self.assertEqual(result.output.processing_metadata["calibration_status"], "uncalibrated_raw_sigmoid")

    def test_missing_weights_and_checksum_mismatch_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            model_dir = Path(tmp)
            registry = ModelRegistry(model_dir=model_dir, loader_fn=lambda s, p: None)
            registry.register(
                ModelSpec(
                    name="rtdetr_r18vd",
                    version="1.0.0",
                    file_path="missing.onnx",
                    expected_sha256="a" * 64,
                    runtime="onnx",
                    task="IMAGE_OBJECT_DETECTION",
                    input_width=640,
                    input_height=640,
                )
            )
            detector = RTDETROnnxDetector(
                registry=registry,
                config=AiEngineConfig(device_preference="cpu", model_dir=model_dir),
            )
            with self.assertRaises(ModelNotFoundError):
                detector.detect(_make_png_bytes())

            actual = model_dir / "missing.onnx"
            actual.write_bytes(b"corrupted")
            with self.assertRaises(ModelChecksumError):
                detector.detect(_make_png_bytes())

    def test_unsupported_format_and_invalid_model_output_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            model_dir = Path(tmp)
            weights = model_dir / "dummy.onnx"
            weights.write_bytes(b"mock-onnx-bytes")
            sha = compute_file_sha256(weights)

            bad_logits = np.zeros((1, 2), dtype=np.float32)  # wrong rank
            bad_boxes = np.zeros((1, 2, 4), dtype=np.float32)

            registry = ModelRegistry(
                model_dir=model_dir,
                loader_fn=lambda s, p: LoadedOnnxSession(
                    spec=s,
                    session=_FakeSession([bad_logits, bad_boxes]),
                    input_name="pixel_values",
                    output_names=["logits", "pred_boxes"],
                    device="cpu",
                ),
            )
            registry.register(
                ModelSpec(
                    name="rtdetr_r18vd",
                    version="1.0.0",
                    file_path="dummy.onnx",
                    expected_sha256=sha,
                    runtime="onnx",
                    task="IMAGE_OBJECT_DETECTION",
                    input_width=640,
                    input_height=640,
                )
            )
            detector = RTDETROnnxDetector(
                registry=registry,
                config=AiEngineConfig(device_preference="cpu", model_dir=model_dir),
            )

            with self.assertRaises(ImageValidationError):
                detector.detect(b"not-an-image-at-all")

            with self.assertRaises(AiEngineError):
                detector.detect(_make_png_bytes())

    def test_annotated_image_generation_preserves_original_bytes(self) -> None:
        raw_png = _make_png_bytes(160, 120)
        original_sha = hashlib.sha256(raw_png).hexdigest()
        original_copy = bytes(raw_png)

        obs = [
            DetectionObservation(
                detection_class="person",
                confidence=0.88,
                bbox=BoundingBox(x1=15.0, y1=20.0, x2=95.0, y2=100.0),
            )
        ]
        annotated = annotate_image_detections(raw_png, obs, output_format="PNG")

        self.assertEqual(raw_png, original_copy)
        self.assertEqual(annotated.source_sha256, original_sha)
        self.assertNotEqual(annotated.sha256_hash, original_sha)
        self.assertEqual(annotated.width, 160)
        self.assertEqual(annotated.height, 120)
        self.assertEqual(annotated.image_format, "PNG")
        self.assertEqual(annotated.mime_type, "image/png")
        self.assertEqual(annotated.observation_count, 1)
        self.assertEqual(annotated.derivative_metadata["derivative_type"], "ENHANCED_IMAGE")
        self.assertEqual(annotated.derivative_metadata["source_origin"], "SYSTEM_GENERATED")
        self.assertTrue(annotated.derivative_metadata["human_review_required"])
        with Image.open(BytesIO(annotated.annotated_bytes)) as img:
            self.assertEqual(img.size, (160, 120))


if __name__ == "__main__":
    unittest.main()
