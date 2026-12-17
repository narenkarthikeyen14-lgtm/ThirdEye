"""Isolated unit tests for video validation, sampling, ByteTrack tracking, and derivatives."""

from __future__ import annotations

import hashlib
import tempfile
import unittest
import uuid
from pathlib import Path

import cv2
import numpy as np

from thirdeye_ai.core.validation import (
    AnalysisOutputPayload,
    BoundingBox,
    DetectionObservation,
)
from thirdeye_ai.image_analysis.detector import ImageAnalysisResult, ObjectDetector
from thirdeye_ai.video_intelligence import (
    ByteTracker,
    CCTVVideoAnalyzer,
    VideoConfig,
    VideoValidationError,
    detect_video_format,
    export_sampled_frame_derivative,
    iter_sampled_frames,
    validate_video_file,
)


def _create_synthetic_avi(
    path: Path,
    *,
    width: int = 160,
    height: int = 120,
    fps: float = 10.0,
    num_frames: int = 20,
) -> Path:
    fourcc = cv2.VideoWriter_fourcc(*"MJPG")
    writer = cv2.VideoWriter(str(path), fourcc, fps, (width, height))
    if not writer.isOpened():
        raise RuntimeError("Failed to open VideoWriter for synthetic AVI.")
    try:
        for idx in range(num_frames):
            frame = np.zeros((height, width, 3), dtype=np.uint8)
            x = 10 + (idx * 4) % (width - 40)
            cv2.rectangle(frame, (x, 30), (x + 30, 70), (200, 220, 255), -1)
            writer.write(frame)
    finally:
        writer.release()
    return path


class _MockSequenceDetector(ObjectDetector):
    def __init__(self, per_call_observations: list[list[DetectionObservation]]) -> None:
        self._calls = per_call_observations
        self._idx = 0

    def detect(
        self,
        raw_bytes: bytes,
        *,
        declared_extension: str | None = None,
        analysis_id: uuid.UUID | None = None,
        confidence_threshold: float = 0.5,
    ) -> ImageAnalysisResult:
        obs = self._calls[self._idx] if self._idx < len(self._calls) else []
        self._idx += 1
        filtered = [o for o in obs if o.confidence >= confidence_threshold]
        return ImageAnalysisResult(
            output=AnalysisOutputPayload(
                analysis_id=analysis_id or uuid.uuid4(),
                model_name="mock-detector",
                model_version="0.0.1",
                inference_mode="AI_ENGINE_PRELIMINARY",
                task_type="IMAGE_OBJECT_DETECTION",
                observations=filtered,
                uncertainty_statement="Mocked unit test output requiring human review.",
            ),
            image_width=160,
            image_height=120,
            inference_duration_ms=1.5,
            confidence_threshold=confidence_threshold,
            device="cpu",
        )


class TestVideoIntelligenceUnit(unittest.TestCase):
    def test_video_magic_byte_validation_and_corrupt_rejection(self) -> None:
        self.assertEqual(detect_video_format(b"\x00\x00\x00\x18ftypisom\x00\x00"), "mp4")
        self.assertEqual(detect_video_format(b"RIFF\x00\x00\x00\x00AVI \x00\x00"), "avi")
        self.assertEqual(detect_video_format(b"\x1a\x45\xdf\xa3" + b"webm" * 4), "webm")

        with self.assertRaises(VideoValidationError):
            detect_video_format(b"not-a-video-file")
        with self.assertRaises(VideoValidationError):
            detect_video_format(b"RIFF\x00\x00\x00\x00AVI \x00\x00", declared_extension="mp4")

        with tempfile.TemporaryDirectory() as tmp:
            bad_path = Path(tmp) / "corrupt.avi"
            bad_path.write_bytes(b"RIFF\x10\x00\x00\x00AVI corrupted-payload")
            with self.assertRaises(VideoValidationError):
                validate_video_file(bad_path)

    def test_oversized_and_overduration_video_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            vid = _create_synthetic_avi(Path(tmp) / "sample.avi", fps=10.0, num_frames=20)
            with self.assertRaises(VideoValidationError):
                validate_video_file(vid, config=VideoConfig(max_file_bytes=100))
            with self.assertRaises(VideoValidationError):
                validate_video_file(vid, config=VideoConfig(max_duration_seconds=0.5))

    def test_bounded_frame_sampling_timestamps_and_max_limit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            vid = _create_synthetic_avi(Path(tmp) / "sample.avi", fps=10.0, num_frames=30)
            cfg = VideoConfig(sampling_fps=2.0, max_sampled_frames=4)
            meta = validate_video_file(vid, config=cfg)
            frames = list(iter_sampled_frames(vid, meta, cfg))

            self.assertEqual(len(frames), 4)
            self.assertEqual([f.frame_index for f in frames], [0, 5, 10, 15])
            self.assertEqual([f.timestamp_seconds for f in frames], [0.0, 0.5, 1.0, 1.5])
            self.assertEqual(frames[2].timestamp_formatted, "00:00:01.000")

    def test_bytetrack_continuity_missing_frames_and_termination(self) -> None:
        tracker = ByteTracker(
            track_high_thresh=0.5,
            track_low_thresh=0.2,
            new_track_thresh=0.5,
            match_thresh=0.3,
            max_lost_frames=1,
        )
        # Frame 0: high-confidence detection creates track #1
        out0 = tracker.update(
            [DetectionObservation(detection_class="person", confidence=0.85, bbox=BoundingBox(x1=10, y1=10, x2=50, y2=50))],
            frame_index=0,
            sampled_index=0,
            timestamp_seconds=0.0,
        )
        self.assertEqual(len(out0), 1)
        self.assertEqual(out0[0].track_id, 1)

        # Frame 1: low-confidence detection (0.35) should still associate to track #1 via Stage 2
        out1 = tracker.update(
            [DetectionObservation(detection_class="person", confidence=0.35, bbox=BoundingBox(x1=12, y1=10, x2=52, y2=50))],
            frame_index=5,
            sampled_index=1,
            timestamp_seconds=0.5,
        )
        self.assertEqual(len(out1), 1)
        self.assertEqual(out1[0].track_id, 1)

        # Frame 2 & Frame 3: missing detections -> LOST then TERMINATED (max_lost_frames=1)
        tracker.update([], frame_index=10, sampled_index=2, timestamp_seconds=1.0)
        tracker.update([], frame_index=15, sampled_index=3, timestamp_seconds=1.5)

        summaries = tracker.get_track_summaries()
        self.assertEqual(len(summaries), 1)
        self.assertEqual(summaries[0].status, "TERMINATED")
        self.assertEqual(summaries[0].hit_count, 2)
        self.assertEqual(summaries[0].start_timestamp_seconds, 0.0)
        self.assertEqual(summaries[0].end_timestamp_seconds, 0.5)

    def test_pipeline_preserves_video_bytes_and_exports_derivative(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            vid = _create_synthetic_avi(Path(tmp) / "cctv.avi", fps=10.0, num_frames=20)
            before_sha = hashlib.sha256(vid.read_bytes()).hexdigest()

            obs_f0 = [DetectionObservation(detection_class="car", confidence=0.91, bbox=BoundingBox(x1=20, y1=20, x2=80, y2=70))]
            obs_f1 = [DetectionObservation(detection_class="car", confidence=0.89, bbox=BoundingBox(x1=24, y1=20, x2=84, y2=70))]
            detector = _MockSequenceDetector([obs_f0, obs_f1])
            cfg = VideoConfig(sampling_fps=1.0, max_sampled_frames=2)
            analyzer = CCTVVideoAnalyzer(detector=detector, video_config=cfg)

            analysis_id = uuid.uuid4()
            result = analyzer.analyze(vid, analysis_id=analysis_id)
            after_sha = hashlib.sha256(vid.read_bytes()).hexdigest()

            self.assertEqual(before_sha, after_sha)
            self.assertEqual(result.analysis_id, analysis_id)
            self.assertEqual(result.inference_mode, "AI_ENGINE_PRELIMINARY")
            self.assertTrue(result.human_review_required)
            self.assertEqual(result.sampled_frame_count, 2)
            self.assertEqual(len(result.tracks), 1)
            self.assertEqual(result.tracks[0].track_id, 1)

            frames = list(iter_sampled_frames(vid, result.video_metadata, cfg))
            deriv = export_sampled_frame_derivative(frames[0], result.frame_results[0].detections)
            self.assertEqual(deriv.derivative_metadata["derivative_type"], "EXTRACTED_FRAME")
            self.assertEqual(deriv.derivative_metadata["source_origin"], "SYSTEM_GENERATED")
            self.assertEqual(deriv.mime_type, "image/png")
            self.assertEqual(deriv.width, 160)
            self.assertEqual(deriv.height, 120)


if __name__ == "__main__":
    unittest.main()
