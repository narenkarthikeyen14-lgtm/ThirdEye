"""Shared core infrastructure for the ThirdEye AI Engine."""

from thirdeye_ai.core.config import AiEngineConfig
from thirdeye_ai.core.exceptions import (
    AiEngineError,
    ConfigurationError,
    ImageValidationError,
    ModelChecksumError,
    ModelLoadError,
    ModelNotFoundError,
    ModelRegistryError,
    OutputValidationError,
)
from thirdeye_ai.core.model_loader import ModelRegistry, ModelSpec, compute_file_sha256
from thirdeye_ai.core.preprocessing import (
    PreprocessedImage,
    TransformMetadata,
    compute_aspect_preserving_size,
    detect_image_format,
    preprocess_image_bytes,
)
from thirdeye_ai.core.validation import (
    AnalysisOutputPayload,
    BoundingBox,
    DetectionObservation,
)

__all__ = [
    "AiEngineConfig",
    "AiEngineError",
    "AnalysisOutputPayload",
    "BoundingBox",
    "ConfigurationError",
    "DetectionObservation",
    "ImageValidationError",
    "ModelChecksumError",
    "ModelLoadError",
    "ModelNotFoundError",
    "ModelRegistry",
    "ModelRegistryError",
    "ModelSpec",
    "OutputValidationError",
    "PreprocessedImage",
    "TransformMetadata",
    "compute_aspect_preserving_size",
    "compute_file_sha256",
    "detect_image_format",
    "preprocess_image_bytes",
]
