"""Deterministic and mocked tests for the independent authenticity module."""

from __future__ import annotations

import hashlib
import tempfile
import unittest
import uuid
import wave
from io import BytesIO
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from pydantic import ValidationError

from thirdeye_ai.authenticity import (
    AnomalyIndicator,
    AudioAuthenticityAnalyzer,
    AudioConfig,
    AudioSpoofingModel,
    AudioValidationError,
    AuthenticityAnalysisResult,
    ImageAuthenticityAnalyzer,
    LearnedImageForensicsModel,
    VideoAuthenticityAnalyzer,
)
from thirdeye_ai.core.exceptions import ImageValidationError, ModelNotFoundError
from thirdeye_ai.core.model_loader import ModelRegistry
from thirdeye_ai.video_intelligence.validation import VideoConfig, VideoValidationError


def _make_sample_jpeg(width: int = 128, height: int = 128) -> bytes:
    arr = np.random.default_rng(42).integers(0, 255, (height, width, 3), dtype=np.uint8)
    buf = BytesIO()
    Image.fromarray(arr, mode="RGB").save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def _make_sample_wav(duration_sec: float = 0.5, sample_rate: int = 16000) -> bytes:
    t = np.linspace(0.0, duration_sec, int(sample_rate * duration_sec), endpoint=False)
    tone = (0.4 * np.sin(2.0 * np.pi * 440.0 * t) * 32767.0).astype(np.int16)
    buf = BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(tone.tobytes())
    return buf.getvalue()


def _make_sample_avi(path: Path, *, num_frames: int = 12, fps: float = 10.0) -> Path:
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), fps, (128, 96))
    try:
        for i in range(num_frames):
            frame = np.full((96, 128, 3), (i * 15) % 255, dtype=np.uint8)
            cv2.rectangle(frame, (10 + i * 3, 20), (40 + i * 3, 60), (200, 180, 90), -1)
            writer.write(frame)
    finally:
        writer.release()
    return path


class _MockLearnedImageModel(LearnedImageForensicsModel):
    @property
    def model_name(self) -> str:
        return "mock-catnet"

    @property
    def model_version(self) -> str:
        return "0.1.0-test"

    def evaluate(self, rgb_array: np.ndarray) -> AnomalyIndicator:
        return AnomalyIndicator(
            technique="learned_image_forensics",
            status="POTENTIAL_ANOMALY_INDICATOR",
            summary="Mocked learned model flagged potential indicator.",
            measurements={"raw_score": 0.72},
            legitimate_explanations=["Mock test explanation"],
            limitations="Mocked unit test output only.",
        )


class _MockAudioSpoofingModel(AudioSpoofingModel):
    @property
    def model_name(self) -> str:
        return "mock-aasist"

    @property
    def model_version(self) -> str:
        return "0.1.0-test"

    def evaluate(
        self,
        waveform_mono: np.ndarray,
        sample_rate_hz: int,
        log_mel_spec: np.ndarray,
    ) -> AnomalyIndicator:
        return AnomalyIndicator(
            technique="learned_audio_spoofing_model",
            status="POTENTIAL_ANOMALY_INDICATOR",
            summary="Mocked audio spoofing indicator.",
            measurements={"raw_score": 0.65},
            legitimate_explanations=["Codec compression"],
            limitations="Mocked unit test output only.",
        )


class TestAuthenticityDeterministic(unittest.TestCase):
    def test_image_authenticity_ela_noise_and_byte_preservation(self) -> None:
        raw_jpg = _make_sample_jpeg()
        orig_sha = hashlib.sha256(raw_jpg).hexdigest()
        analyzer = ImageAuthenticityAnalyzer()

        result = analyzer.examine(raw_jpg, declared_extension="jpg")
        self.assertEqual(hashlib.sha256(raw_jpg).hexdigest(), orig_sha)
        self.assertEqual(result.media_type, "IMAGE")
        self.assertTrue(result.human_review_required)
        self.assertIn("error_level_analysis", result.techniques_used)
        self.assertIn("noise_residual_analysis", result.techniques_used)
        self.assertEqual(len(result.derivatives), 2)
        kinds = {d.derivative_kind for d in result.derivatives}
        self.assertEqual(kinds, {"ELA_COMPARISON", "NOISE_RESIDUAL"})
        for d in result.derivatives:
            self.assertEqual(d.mime_type, "image/png")
            self.assertEqual(d.width, 128)
            self.assertEqual(d.height, 128)
            self.assertEqual(d.sha256_hash, hashlib.sha256(d.image_bytes).hexdigest())

    def test_invalid_and_corrupt_media_rejected(self) -> None:
        img_analyzer = ImageAuthenticityAnalyzer()
        with self.assertRaises(ImageValidationError):
            img_analyzer.examine(b"")
        with self.assertRaises(ImageValidationError):
            img_analyzer.examine(b"\xff\xd8\xff\xe0corrupt-jpeg-payload")

        vid_analyzer = VideoAuthenticityAnalyzer()
        with tempfile.TemporaryDirectory() as tmp:
            bad_vid = Path(tmp) / "bad.avi"
            bad_vid.write_bytes(b"RIFF\x10\x00\x00\x00AVI bad")
            with self.assertRaises(VideoValidationError):
                vid_analyzer.examine(bad_vid)

        aud_analyzer = AudioAuthenticityAnalyzer()
        with self.assertRaises(AudioValidationError):
            aud_analyzer.examine(b"fLaC\x00\x00\x00\x22dummy")
        with self.assertRaises(AudioValidationError):
            aud_analyzer.examine(b"RIFF\x10\x00\x00\x00WAVEcorrupt")

    def test_video_authenticity_timestamps_timeline_and_byte_preservation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            vid = _make_sample_avi(Path(tmp) / "auth_test.avi", num_frames=12, fps=10.0)
            before_sha = hashlib.sha256(vid.read_bytes()).hexdigest()

            analyzer = VideoAuthenticityAnalyzer(
                video_config=VideoConfig(sampling_fps=2.0, max_sampled_frames=5)
            )
            result = analyzer.examine(vid)
            after_sha = hashlib.sha256(vid.read_bytes()).hexdigest()

            self.assertEqual(before_sha, after_sha)
            self.assertEqual(result.media_type, "VIDEO")
            self.assertEqual(result.supporting_measurements["sampled_frame_count"], 3)
            self.assertEqual(len(result.derivatives), 1)
            self.assertEqual(result.derivatives[0].derivative_kind, "VIDEO_ANOMALY_TIMELINE")
            self.assertGreater(result.derivatives[0].file_size_bytes, 0)

    def test_audio_validation_spectrogram_and_inconclusive_default(self) -> None:
        wav_bytes = _make_sample_wav(duration_sec=0.5, sample_rate=16000)
        orig_sha = hashlib.sha256(wav_bytes).hexdigest()

        analyzer = AudioAuthenticityAnalyzer()
        result = analyzer.examine(wav_bytes, declared_extension="wav")

        self.assertEqual(hashlib.sha256(wav_bytes).hexdigest(), orig_sha)
        self.assertEqual(result.media_type, "AUDIO")
        self.assertEqual(result.overall_status, "INCONCLUSIVE")
        self.assertIsNone(result.model_name)
        self.assertEqual(len(result.derivatives), 1)
        spec = result.derivatives[0]
        self.assertEqual(spec.derivative_kind, "AUDIO_SPECTROGRAM")
        self.assertEqual(spec.duration_seconds, 0.5)
        self.assertEqual(spec.sha256_hash, hashlib.sha256(spec.image_bytes).hexdigest())

        with self.assertRaises(AudioValidationError):
            AudioAuthenticityAnalyzer(config=AudioConfig(max_duration_seconds=0.1)).examine(wav_bytes)

    def test_structured_output_rejects_definitive_verdicts_and_missing_weights(self) -> None:
        with self.assertRaises(ValidationError):
            AuthenticityAnalysisResult(
                analysis_id=uuid.uuid4(),
                media_type="IMAGE",
                techniques_used=["error_level_analysis"],
                overall_status="POTENTIAL_ANOMALY_INDICATOR",
                uncertainty_statement="This image is definitely fake and tampered.",
            )

        with tempfile.TemporaryDirectory() as tmp:
            registry = ModelRegistry(model_dir=Path(tmp))
            with self.assertRaises(ModelNotFoundError):
                registry.load("unregistered_forensics_model", "1.0.0")
            registry.release_all()


class TestAuthenticityMockedModels(unittest.TestCase):
    def test_mocked_learned_image_and_audio_models(self) -> None:
        img_analyzer = ImageAuthenticityAnalyzer(learned_model=_MockLearnedImageModel())
        img_res = img_analyzer.examine(_make_sample_jpeg())
        self.assertEqual(img_res.model_name, "mock-catnet")
        self.assertEqual(img_res.overall_status, "POTENTIAL_ANOMALY_INDICATOR")
        self.assertIn("learned_image_forensics", img_res.techniques_used)

        aud_analyzer = AudioAuthenticityAnalyzer(spoofing_model=_MockAudioSpoofingModel())
        aud_res = aud_analyzer.examine(_make_sample_wav())
        self.assertEqual(aud_res.model_name, "mock-aasist")
        self.assertEqual(aud_res.overall_status, "POTENTIAL_ANOMALY_INDICATOR")
        self.assertIn("learned_audio_spoofing_model", aud_res.techniques_used)


if __name__ == "__main__":
    unittest.main()
