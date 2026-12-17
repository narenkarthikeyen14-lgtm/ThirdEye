"""Real CPU RT-DETR + ByteTrack video intelligence test (separate from mocked unit tests)."""

from __future__ import annotations

import os
import tempfile
import unittest
import urllib.request
import uuid
from pathlib import Path

import cv2
import numpy as np

from thirdeye_ai.core.config import AiEngineConfig
from thirdeye_ai.core.model_loader import ModelRegistry
from thirdeye_ai.image_analysis import RTDETROnnxDetector, create_onnx_cpu_session_loader
from thirdeye_ai.video_intelligence import (
    CCTVVideoAnalyzer,
    VideoConfig,
    export_sampled_frame_derivative,
    iter_sampled_frames,
)

_AI_ENGINE_ROOT = Path(__file__).resolve().parents[1]
_MANIFEST_PATH = _AI_ENGINE_ROOT / "config" / "models.yaml"
_MODEL_DIR = _AI_ENGINE_ROOT / "models"
_MODEL_FILE = _MODEL_DIR / "rtdetr_r18vd.onnx"
_SAMPLE_URL = "https://huggingface.co/datasets/mishig/sample_images/resolve/main/airport.jpg"


class TestVideoRealInference(unittest.TestCase):
    @unittest.skipUnless(
        _MODEL_FILE.is_file() and _MANIFEST_PATH.is_file(),
        "Verified rtdetr_r18vd.onnx checkpoint not present locally.",
    )
    def test_real_rtdetr_video_pipeline_and_tracking(self) -> None:
        try:
            with urllib.request.urlopen(_SAMPLE_URL, timeout=15) as resp:
                jpg_bytes = resp.read()
        except Exception as exc:
            self.skipTest(f"Public sample image unavailable offline: {exc}")
            return

        arr = np.frombuffer(jpg_bytes, dtype=np.uint8)
        base_bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        self.assertIsNotNone(base_bgr)
        assert base_bgr is not None
        h, w = base_bgr.shape[:2]

        config = AiEngineConfig(device_preference="cpu", model_dir=_MODEL_DIR)
        registry = ModelRegistry.from_yaml(
            _MANIFEST_PATH,
            model_dir=_MODEL_DIR,
            loader_fn=create_onnx_cpu_session_loader(config),
        )
        detector = RTDETROnnxDetector(registry=registry, config=config)
        video_cfg = VideoConfig(sampling_fps=1.0, max_sampled_frames=3)
        analyzer = CCTVVideoAnalyzer(detector=detector, video_config=video_cfg)

        try:
            with tempfile.TemporaryDirectory() as tmp:
                vid_path = Path(tmp) / "synthetic_airport_cctv.avi"
                writer = cv2.VideoWriter(str(vid_path), cv2.VideoWriter_fourcc(*"MJPG"), 3.0, (w, h))
                try:
                    for idx in range(9):
                        # Slight horizontal shift simulates camera/scene motion across 3 seconds
                        M = np.float32([[1, 0, idx * 2], [0, 1, 0]])
                        shifted = cv2.warpAffine(base_bgr, M, (w, h))
                        writer.write(shifted)
                finally:
                    writer.release()

                analysis_id = uuid.uuid4()
                result = analyzer.analyze(vid_path, analysis_id=analysis_id, confidence_threshold=0.5)

                self.assertEqual(result.analysis_id, analysis_id)
                self.assertEqual(result.sampled_frame_count, 3)
                self.assertGreater(len(result.tracks), 0)
                self.assertTrue(result.human_review_required)
                self.assertEqual(result.inference_mode, "AI_ENGINE_PRELIMINARY")

                frames = list(iter_sampled_frames(vid_path, result.video_metadata, video_cfg))
                deriv = export_sampled_frame_derivative(frames[0], result.frame_results[0].detections)
                self.assertEqual(deriv.derivative_metadata["derivative_type"], "EXTRACTED_FRAME")
                self.assertGreater(deriv.file_size_bytes, 0)

                if os.getenv("THIRDEYE_PRINT_REAL_METRICS") == "1":
                    print(
                        f"\n[REAL VIDEO CPU] frames={result.sampled_frame_count} "
                        f"tracks={len(result.tracks)} "
                        f"total_ms={result.processing_duration_ms} "
                        f"model={result.model_name}@{result.model_version}"
                    )
        finally:
            registry.release_all()


if __name__ == "__main__":
    unittest.main()
