"""Environment-based configuration for the ThirdEye AI Engine."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Literal

from thirdeye_ai.core.exceptions import ConfigurationError

DevicePreference = Literal["cpu", "cuda", "auto"]
ResolvedDevice = Literal["cpu", "cuda"]

_ALLOWED_DEVICES = frozenset({"cpu", "cuda", "auto"})
_ALLOWED_LOG_LEVELS = frozenset({"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"})
_AI_ENGINE_ROOT = Path(__file__).resolve().parents[3]


def _parse_positive_int(env_name: str, default: int) -> int:
    raw = os.getenv(env_name)
    if raw is None or not raw.strip():
        return default
    try:
        val = int(raw.strip())
    except ValueError as exc:
        raise ConfigurationError(f"{env_name} must be an integer, got {raw!r}.") from exc
    if val <= 0:
        raise ConfigurationError(f"{env_name} must be > 0, got {val}.")
    return val


@dataclass(frozen=True)
class AiEngineConfig:
    """Validated runtime configuration for AI preprocessing and model loading."""

    device_preference: DevicePreference = "auto"
    model_dir: Path = _AI_ENGINE_ROOT / "models"
    max_image_width: int = 8192
    max_image_height: int = 8192
    max_image_bytes: int = 104_857_600  # 100 MiB
    max_memory_mb: int = 2048
    log_level: str = "INFO"

    def __post_init__(self) -> None:
        if self.device_preference not in _ALLOWED_DEVICES:
            raise ConfigurationError(
                f"Invalid device_preference {self.device_preference!r}; expected cpu, cuda, or auto."
            )
        if self.max_image_width <= 0 or self.max_image_height <= 0:
            raise ConfigurationError("max_image_width and max_image_height must be positive.")
        if self.max_image_bytes <= 0:
            raise ConfigurationError("max_image_bytes must be positive.")
        if self.max_memory_mb <= 0:
            raise ConfigurationError("max_memory_mb must be positive.")
        if self.log_level not in _ALLOWED_LOG_LEVELS:
            raise ConfigurationError(
                f"Invalid log_level {self.log_level!r}; expected one of {sorted(_ALLOWED_LOG_LEVELS)}."
            )

    @classmethod
    def from_env(cls) -> AiEngineConfig:
        """Load AI engine configuration exclusively from THIRDEYE_AI_* environment variables."""
        raw_device = (os.getenv("THIRDEYE_AI_DEVICE") or "auto").strip().lower()
        if raw_device not in _ALLOWED_DEVICES:
            raise ConfigurationError(
                f"THIRDEYE_AI_DEVICE={raw_device!r} is invalid; expected cpu, cuda, or auto."
            )

        raw_model_dir = (os.getenv("THIRDEYE_AI_MODEL_DIR") or "").strip()
        model_dir = (
            Path(raw_model_dir).expanduser().resolve()
            if raw_model_dir
            else (_AI_ENGINE_ROOT / "models").resolve()
        )

        raw_log = (os.getenv("THIRDEYE_AI_LOG_LEVEL") or "INFO").strip().upper()
        if raw_log not in _ALLOWED_LOG_LEVELS:
            raise ConfigurationError(f"THIRDEYE_AI_LOG_LEVEL={raw_log!r} is invalid.")

        return cls(
            device_preference=raw_device,  # type: ignore[arg-type]
            model_dir=model_dir,
            max_image_width=_parse_positive_int("THIRDEYE_AI_MAX_IMAGE_WIDTH", 8192),
            max_image_height=_parse_positive_int("THIRDEYE_AI_MAX_IMAGE_HEIGHT", 8192),
            max_image_bytes=_parse_positive_int("THIRDEYE_AI_MAX_IMAGE_BYTES", 104_857_600),
            max_memory_mb=_parse_positive_int("THIRDEYE_AI_MAX_MEMORY_MB", 2048),
            log_level=raw_log,
        )

    def resolve_device(
        self,
        *,
        cuda_probe: Callable[[], bool] | None = None,
    ) -> ResolvedDevice:
        """Resolve execution device, safely defaulting to CPU when compatible CUDA is absent."""
        if self.device_preference == "cpu":
            return "cpu"

        has_compatible_cuda = cuda_probe() if cuda_probe is not None else False
        if has_compatible_cuda:
            return "cuda"

        if self.device_preference == "cuda":
            logging.getLogger(__name__).warning(
                "CUDA requested but no compatible modern CUDA device is available; falling back to CPU."
            )
        return "cpu"
