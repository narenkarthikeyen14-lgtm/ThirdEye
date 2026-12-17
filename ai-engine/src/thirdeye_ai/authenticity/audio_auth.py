"""Safe audio validation, Log-Mel spectrogram preprocessing, and spoofing-model interface."""

from __future__ import annotations

import hashlib
import time
import uuid
import wave
from abc import ABC, abstractmethod
from io import BytesIO
from typing import Any

import numpy as np
from PIL import Image
from pydantic import BaseModel, ConfigDict, Field

from thirdeye_ai.authenticity.schemas import (
    AnomalyIndicator,
    AuthenticityAnalysisResult,
    AuthenticityDerivative,
)
from thirdeye_ai.core.exceptions import AiEngineError

SUPPORTED_AUDIO_FORMATS = frozenset({"wav"})

AUDIO_AUTH_UNCERTAINTY = (
    "No verified audio deepfake/spoofing model checkpoint is configured in this "
    "environment; only deterministic audio validation and Log-Mel spectrogram "
    "preprocessing were executed. These outputs are INCONCLUSIVE regarding synthetic "
    "speech or tampering and require a validated model and human forensic review."
)


class AudioValidationError(AiEngineError):
    """Raised when an audio payload fails signature, size, duration, or PCM checks."""


class AudioConfig(BaseModel):
    """Conservative audio preprocessing limits for 8 GB RAM / CPU execution."""

    model_config = ConfigDict(extra="forbid")

    max_file_bytes: int = Field(default=52_428_800, gt=0)  # 50 MiB
    max_duration_seconds: float = Field(default=120.0, gt=0.0)
    min_sample_rate_hz: int = Field(default=8000, gt=0)
    max_sample_rate_hz: int = Field(default=192000, gt=0)
    n_fft: int = Field(default=512, gt=0)
    hop_length: int = Field(default=160, gt=0)
    n_mels: int = Field(default=64, gt=0)


class AudioMetadata(BaseModel):
    """Validated PCM audio metadata preserving original bytes."""

    model_config = ConfigDict(extra="forbid")

    audio_format: str
    source_sha256: str = Field(..., min_length=64, max_length=64)
    file_size_bytes: int = Field(..., gt=0)
    sample_rate_hz: int = Field(..., gt=0)
    channels: int = Field(..., gt=0)
    sample_width_bytes: int = Field(..., gt=0)
    frame_count: int = Field(..., gt=0)
    duration_seconds: float = Field(..., gt=0.0)


class AudioSpoofingModel(ABC):
    """Extension point for future verified audio spoofing models (e.g. AASIST / LCNN)."""

    @property
    @abstractmethod
    def model_name(self) -> str: ...

    @property
    @abstractmethod
    def model_version(self) -> str: ...

    @abstractmethod
    def evaluate(
        self,
        waveform_mono: np.ndarray,
        sample_rate_hz: int,
        log_mel_spec: np.ndarray,
    ) -> AnomalyIndicator:
        """Run learned audio spoofing detection on validated mono waveform/spectrogram."""


def detect_audio_format(raw_bytes: bytes, *, declared_extension: str | None = None) -> str:
    """Validate audio container signature from magic bytes."""
    if len(raw_bytes) < 12:
        raise AudioValidationError("Audio payload is empty or too small to inspect.")

    detected: str | None = None
    if raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WAVE":
        detected = "wav"
    elif raw_bytes.startswith(b"fLaC"):
        raise AudioValidationError("FLAC audio is not supported by the built-in deterministic PCM decoder; convert to WAV.")
    elif raw_bytes.startswith(b"ID3") or raw_bytes[:2] == b"\xff\xfb":
        raise AudioValidationError("MP3 audio is not supported by the built-in deterministic PCM decoder; convert to WAV.")
    elif raw_bytes.startswith(b"OggS"):
        raise AudioValidationError("OGG audio is not supported by the built-in deterministic PCM decoder; convert to WAV.")

    if detected is None:
        raise AudioValidationError("Unsupported or unrecognized audio signature.")

    if declared_extension is not None:
        ext = declared_extension.strip().lower().lstrip(".")
        if ext not in SUPPORTED_AUDIO_FORMATS:
            raise AudioValidationError(f"Unsupported audio extension '.{ext}'.")
        if ext != detected:
            raise AudioValidationError(
                f"Audio signature ({detected}) does not match declared extension (.{ext})."
            )
    return detected


def decode_wav_mono(
    raw_bytes: bytes,
    *,
    declared_extension: str | None = None,
    config: AudioConfig | None = None,
) -> tuple[np.ndarray, AudioMetadata]:
    """Validate and decode uncompressed PCM WAV bytes into mono float32 [-1, 1]."""
    cfg = config or AudioConfig()
    if not raw_bytes:
        raise AudioValidationError("Audio payload cannot be empty.")
    if len(raw_bytes) > cfg.max_file_bytes:
        raise AudioValidationError(
            f"Audio size ({len(raw_bytes)} bytes) exceeds max allowed {cfg.max_file_bytes} bytes."
        )

    fmt = detect_audio_format(raw_bytes, declared_extension=declared_extension)
    source_sha256 = hashlib.sha256(raw_bytes).hexdigest()

    try:
        with wave.open(BytesIO(raw_bytes), "rb") as wf:
            channels = wf.getnchannels()
            sample_width = wf.getsampwidth()
            sample_rate = wf.getframerate()
            frame_count = wf.getnframes()
            comp_type = wf.getcomptype()
            pcm_bytes = wf.readframes(frame_count)
    except wave.Error as exc:
        raise AudioValidationError(f"Corrupt or unsupported WAV stream: {exc}") from exc

    if comp_type != "NONE":
        raise AudioValidationError(f"Compressed WAV ({comp_type}) is not supported; use PCM.")
    if channels <= 0 or sample_width not in (1, 2, 4):
        raise AudioValidationError(f"Unsupported WAV channels={channels}, sample_width={sample_width}.")
    if sample_rate < cfg.min_sample_rate_hz or sample_rate > cfg.max_sample_rate_hz:
        raise AudioValidationError(f"Sample rate {sample_rate} Hz is outside allowed bounds.")
    if frame_count <= 0 or not pcm_bytes:
        raise AudioValidationError("WAV file contains zero audio frames.")

    duration = frame_count / float(sample_rate)
    if duration > cfg.max_duration_seconds:
        raise AudioValidationError(
            f"Audio duration ({duration:.2f}s) exceeds max allowed {cfg.max_duration_seconds:.2f}s."
        )

    if sample_width == 1:
        samples = (np.frombuffer(pcm_bytes, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    elif sample_width == 2:
        samples = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32) / 32768.0
    else:
        samples = np.frombuffer(pcm_bytes, dtype=np.int32).astype(np.float32) / 2147483648.0

    if channels > 1:
        samples = samples.reshape(-1, channels).mean(axis=1)

    meta = AudioMetadata(
        audio_format=fmt,
        source_sha256=source_sha256,
        file_size_bytes=len(raw_bytes),
        sample_rate_hz=sample_rate,
        channels=channels,
        sample_width_bytes=sample_width,
        frame_count=frame_count,
        duration_seconds=round(duration, 4),
    )
    return samples, meta


def compute_log_mel_spectrogram(
    waveform: np.ndarray,
    sample_rate_hz: int,
    *,
    n_fft: int = 512,
    hop_length: int = 160,
    n_mels: int = 64,
) -> np.ndarray:
    """Compute Log-Mel spectrogram [n_mels, n_frames] using pure NumPy STFT."""
    if len(waveform) < n_fft:
        padded = np.zeros(n_fft, dtype=np.float32)
        padded[: len(waveform)] = waveform
        waveform = padded

    window = np.hanning(n_fft).astype(np.float32)
    frames = []
    for start in range(0, max(1, len(waveform) - n_fft + 1), hop_length):
        seg = waveform[start : start + n_fft]
        if len(seg) < n_fft:
            break
        spec = np.abs(np.fft.rfft(seg * window)) ** 2
        frames.append(spec)

    if not frames:
        frames.append(np.abs(np.fft.rfft(waveform[:n_fft] * window)) ** 2)
    power_spec = np.stack(frames, axis=1)  # [freq_bins, time_frames]

    # Build triangular Mel filterbank
    def hz_to_mel(hz: float) -> float:
        return 2595.0 * np.log10(1.0 + hz / 700.0)

    def mel_to_hz(mel: float) -> float:
        return 700.0 * (10.0 ** (mel / 2595.0) - 1.0)

    mel_points = np.linspace(hz_to_mel(0.0), hz_to_mel(sample_rate_hz / 2.0), n_mels + 2)
    hz_points = np.array([mel_to_hz(float(m)) for m in mel_points])
    bins = np.floor((n_fft + 1) * hz_points / sample_rate_hz).astype(int)

    n_freq = power_spec.shape[0]
    fb = np.zeros((n_mels, n_freq), dtype=np.float32)
    for m in range(1, n_mels + 1):
        left, center, right = int(bins[m - 1]), int(bins[m]), int(bins[m + 1])
        if center > left:
            for k in range(max(0, left), min(n_freq, center)):
                fb[m - 1, k] = (k - left) / float(center - left)
        if right > center:
            for k in range(max(0, center), min(n_freq, right)):
                fb[m - 1, k] = (right - k) / float(right - center)

    mel_spec = fb @ power_spec
    return np.log10(np.maximum(mel_spec, 1e-8)).astype(np.float32)


def _render_spectrogram_png(log_mel: np.ndarray, duration_seconds: float) -> AuthenticityDerivative:
    flipped = np.flipud(log_mel)
    lo, hi = float(np.min(flipped)), float(np.max(flipped))
    norm = (flipped - lo) / max(1e-6, hi - lo)
    u8 = np.clip(norm * 255.0, 0, 255).astype(np.uint8)

    # Cyan-teal forensic colormap
    rgb = np.stack(
        [
            (u8 * 0.15).astype(np.uint8),
            (u8 * 0.85).astype(np.uint8),
            u8,
        ],
        axis=2,
    )
    img = Image.fromarray(rgb, mode="RGB").resize(
        (max(256, min(1024, u8.shape[1] * 2)), 192),
        Image.Resampling.BILINEAR,
    )
    buf = BytesIO()
    img.save(buf, format="PNG")
    raw = buf.getvalue()
    return AuthenticityDerivative(
        derivative_kind="AUDIO_SPECTROGRAM",
        image_format="PNG",
        mime_type="image/png",
        width=img.width,
        height=img.height,
        duration_seconds=duration_seconds,
        file_size_bytes=len(raw),
        sha256_hash=hashlib.sha256(raw).hexdigest(),
        image_bytes=raw,
    )


class AudioAuthenticityAnalyzer:
    """Safe audio validation, Log-Mel spectrogram, and optional spoofing model interface."""

    def __init__(
        self,
        *,
        config: AudioConfig | None = None,
        spoofing_model: AudioSpoofingModel | None = None,
    ) -> None:
        self._config = config or AudioConfig()
        self._spoofing_model = spoofing_model

    def examine(
        self,
        raw_bytes: bytes,
        *,
        declared_extension: str | None = None,
        analysis_id: uuid.UUID | None = None,
    ) -> AuthenticityAnalysisResult:
        t0 = time.perf_counter()
        waveform, meta = decode_wav_mono(
            raw_bytes,
            declared_extension=declared_extension,
            config=self._config,
        )
        log_mel = compute_log_mel_spectrogram(
            waveform,
            meta.sample_rate_hz,
            n_fft=self._config.n_fft,
            hop_length=self._config.hop_length,
            n_mels=self._config.n_mels,
        )
        spec_deriv = _render_spectrogram_png(log_mel, meta.duration_seconds)

        rms = float(np.sqrt(np.mean(waveform ** 2)))
        peak = float(np.max(np.abs(waveform)))
        indicators = [
            AnomalyIndicator(
                technique="log_mel_spectrogram_preprocessing",
                status="INCONCLUSIVE",
                summary="Audio validated and Log-Mel spectrogram extracted; no spoofing classifier executed.",
                measurements={
                    "sample_rate_hz": meta.sample_rate_hz,
                    "duration_seconds": meta.duration_seconds,
                    "rms_amplitude": round(rms, 6),
                    "peak_amplitude": round(peak, 6),
                    "mel_shape": list(log_mel.shape),
                },
                legitimate_explanations=["Normal speech or environmental recording"],
                limitations=(
                    "Spectrogram feature extraction alone cannot detect synthetic speech or "
                    "cloning without a validated spoofing model (e.g. AASIST)."
                ),
            )
        ]

        techniques = ["log_mel_spectrogram_preprocessing"]
        model_name: str | None = None
        model_version: str | None = None
        overall_status: Any = "INCONCLUSIVE"
        uncertainty = AUDIO_AUTH_UNCERTAINTY

        if self._spoofing_model is not None:
            model_ind = self._spoofing_model.evaluate(waveform, meta.sample_rate_hz, log_mel)
            indicators.append(model_ind)
            techniques.append("learned_audio_spoofing_model")
            model_name = self._spoofing_model.model_name
            model_version = self._spoofing_model.model_version
            overall_status = model_ind.status
            uncertainty = (
                "Preliminary audio spoofing indicator only; domain shift across microphones, "
                "codecs, and background noise can cause false positives. Qualified human "
                "forensic examination is required."
            )

        duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return AuthenticityAnalysisResult(
            analysis_id=analysis_id or uuid.uuid4(),
            media_type="AUDIO",
            techniques_used=techniques,
            model_name=model_name,
            model_version=model_version,
            overall_status=overall_status,
            indicators=indicators,
            supporting_measurements=meta.model_dump(),
            processing_metadata={
                "duration_ms": duration_ms,
                "spoofing_model_configured": self._spoofing_model is not None,
            },
            derivatives=[spec_deriv],
            uncertainty_statement=uncertainty,
            human_review_required=True,
        )
