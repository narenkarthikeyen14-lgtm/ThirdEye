"""Independent digital evidence authenticity examination module."""

from thirdeye_ai.authenticity.audio_auth import (
    SUPPORTED_AUDIO_FORMATS,
    AudioAuthenticityAnalyzer,
    AudioConfig,
    AudioMetadata,
    AudioSpoofingModel,
    AudioValidationError,
    compute_log_mel_spectrogram,
    decode_wav_mono,
    detect_audio_format,
)
from thirdeye_ai.authenticity.image_auth import (
    ImageAuthenticityAnalyzer,
    LearnedImageForensicsModel,
    compute_compression_blockiness,
    compute_ela,
    compute_frequency_domain_features,
    compute_noise_residual,
)
from thirdeye_ai.authenticity.schemas import (
    AnomalyIndicator,
    AuthenticityAnalysisResult,
    AuthenticityDerivative,
    AuthenticityStatus,
    MediaType,
)
from thirdeye_ai.authenticity.video_auth import VideoAuthenticityAnalyzer

__all__ = [
    "AnomalyIndicator",
    "AudioAuthenticityAnalyzer",
    "AudioConfig",
    "AudioMetadata",
    "AudioSpoofingModel",
    "AudioValidationError",
    "AuthenticityAnalysisResult",
    "AuthenticityDerivative",
    "AuthenticityStatus",
    "ImageAuthenticityAnalyzer",
    "LearnedImageForensicsModel",
    "MediaType",
    "SUPPORTED_AUDIO_FORMATS",
    "VideoAuthenticityAnalyzer",
    "compute_compression_blockiness",
    "compute_ela",
    "compute_frequency_domain_features",
    "compute_log_mel_spectrogram",
    "compute_noise_residual",
    "decode_wav_mono",
    "detect_audio_format",
]
