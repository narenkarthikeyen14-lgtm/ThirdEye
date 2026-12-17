"""Real CPU ONNX Runtime inference tests for RTDETROnnxDetector (separated from mocked unit tests)."""

from __future__ import annotations

import os
import unittest
import urllib.request
import uuid
from pathlib import Path

from thirdeye_ai.core.config import AiEngineConfig
from thirdeye_ai.core.model_loader import ModelRegistry
from thirdeye_ai.image_analysis import (
    RTDETROnnxDetector,
    annotate_image_detections,
    create_onnx_cpu_session_loader,
)

_AI_ENGINE_ROOT = Path(__file__).resolve().parents[1]
_MANIFEST_PATH = _AI_ENGINE_ROOT / "config" / "models.yaml"
_MODEL_DIR = _AI_ENGINE_ROOT / "models"
_MODEL_FILE = _MODEL_DIR / "rtdetr_r18vd.onnx"
_SAMPLE_URL = "https://huggingface.co/datasets/mishig/sample_images/resolve/main/airport.jpg"


class TestRTDETRRealInference(unittest.TestCase):
    @unittest.skipUnless(
        _MODEL_FILE.is_file() and _MANIFEST_PATH.is_file(),
        "Verified rtdetr_r18vd.onnx checkpoint not present locally.",
    )
    def test_real_cpu_onnx_inference_and_annotation(self) -> None:
        config = AiEngineConfig(device_preference="cpu", model_dir=_MODEL_DIR)
        registry = ModelRegistry.from_yaml(
            _MANIFEST_PATH,
            model_dir=_MODEL_DIR,
            loader_fn=create_onnx_cpu_session_loader(config),
        )
        detector = RTDETROnnxDetector(
            registry=registry,
            config=config,
            model_name="rtdetr_r18vd",
            model_version="1.0.0",
        )

        try:
            with urllib.request.urlopen(_SAMPLE_URL, timeout=15) as resp:
                raw_image = resp.read()
        except Exception as exc:
            self.skipTest(f"Public sample image unavailable offline: {exc}")
            return

        analysis_id = uuid.uuid4()
        result = detector.detect(
            raw_image,
            declared_extension="jpg",
            analysis_id=analysis_id,
            confidence_threshold=0.5,
        )

        self.assertEqual(result.device, "cpu")
        self.assertEqual(result.output.analysis_id, analysis_id)
        self.assertEqual(result.output.inference_mode, "AI_ENGINE_PRELIMINARY")
        self.assertTrue(result.output.human_review_required)
        self.assertGreater(result.inference_duration_ms, 0.0)
        self.assertGreater(len(result.output.observations), 0)

        annotated = annotate_image_detections(
            raw_image,
            result.output.observations,
            declared_extension="jpg",
            output_format="PNG",
        )
        self.assertEqual(annotated.width, result.image_width)
        self.assertEqual(annotated.height, result.image_height)
        self.assertGreater(annotated.file_size_bytes, 0)
        self.assertNotEqual(annotated.sha256_hash, annotated.source_sha256)

        if os.getenv("THIRDEYE_PRINT_REAL_METRICS") == "1":
            top_classes = [
                f"{obs.detection_class}:{obs.confidence:.3f}"
                for obs in result.output.observations[:5]
            ]
            print(
                f"\n[REAL ONNX CPU] image={result.image_width}x{result.image_height} "
                f"duration_ms={result.inference_duration_ms} "
                f"detections={len(result.output.observations)} "
                f"top5={top_classes}"
            )

        registry.release_all()


if __name__ == "__main__":
    unittest.main()
