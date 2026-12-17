"""Lightweight model registry with SHA-256 verification, lazy loading, and resource cleanup."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any, Callable

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator

from thirdeye_ai.core.exceptions import (
    ModelChecksumError,
    ModelLoadError,
    ModelNotFoundError,
    ModelRegistryError,
)

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class ModelSpec(BaseModel):
    """Manifest specification for a registered AI model artifact."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1, max_length=120)
    version: str = Field(..., min_length=1, max_length=64)
    file_path: str = Field(..., min_length=1, max_length=512)
    expected_sha256: str = Field(..., min_length=64, max_length=64)
    runtime: str = Field(..., min_length=1, max_length=64)
    task: str = Field(..., min_length=1, max_length=64)
    input_width: int = Field(..., gt=0)
    input_height: int = Field(..., gt=0)
    output_metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("expected_sha256")
    @classmethod
    def _validate_sha256(cls, value: str) -> str:
        normalized = value.strip().lower()
        if not _SHA256_RE.match(normalized):
            raise ValueError("expected_sha256 must be a 64-character lowercase hex digest.")
        return normalized


def compute_file_sha256(path: Path) -> str:
    """Compute SHA-256 hex digest of a file using 1 MiB streaming chunks."""
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(1024 * 1024)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest()


class ModelRegistry:
    """Manages model manifests, checksum verification, lazy loading, and resource release."""

    def __init__(
        self,
        *,
        model_dir: Path,
        loader_fn: Callable[[ModelSpec, Path], Any] | None = None,
    ) -> None:
        self.model_dir = Path(model_dir).resolve()
        self._loader_fn = loader_fn
        self._specs: dict[tuple[str, str], ModelSpec] = {}
        self._loaded: dict[tuple[str, str], Any] = {}

    @classmethod
    def from_yaml(
        cls,
        manifest_path: Path,
        *,
        model_dir: Path,
        loader_fn: Callable[[ModelSpec, Path], Any] | None = None,
    ) -> ModelRegistry:
        """Load model specifications from a YAML manifest file."""
        if not manifest_path.is_file():
            raise ModelNotFoundError(f"Model manifest not found: {manifest_path}")
        raw = yaml.safe_load(manifest_path.read_text(encoding="utf-8")) or {}
        if not isinstance(raw, dict) or not isinstance(raw.get("models", []), list):
            raise ModelRegistryError("Model manifest must define a 'models' list.")

        registry = cls(model_dir=model_dir, loader_fn=loader_fn)
        for item in raw.get("models", []):
            spec = ModelSpec.model_validate(item)
            registry.register(spec)
        return registry

    def register(self, spec: ModelSpec) -> None:
        key = (spec.name, spec.version)
        self._specs[key] = spec

    def list_specs(self) -> list[ModelSpec]:
        return list(self._specs.values())

    def get_spec(self, name: str, version: str) -> ModelSpec:
        key = (name, version)
        if key not in self._specs:
            raise ModelNotFoundError(f"Model {name!r} version {version!r} is not registered.")
        return self._specs[key]

    def _resolve_model_path(self, spec: ModelSpec) -> Path:
        raw_path = Path(spec.file_path)
        if raw_path.is_absolute():
            raise ModelRegistryError("Registered model file_path must be relative to model_dir.")
        candidate = (self.model_dir / raw_path).resolve()
        try:
            candidate.relative_to(self.model_dir)
        except ValueError as exc:
            raise ModelRegistryError("Model file_path escapes configured model_dir.") from exc
        if not candidate.is_file():
            raise ModelNotFoundError(
                f"Model artifact for {spec.name} ({spec.version}) not found at {candidate.name}."
            )
        return candidate

    def verify_checksum(self, name: str, version: str) -> Path:
        """Verify model artifact exists and matches expected SHA-256 before loading."""
        spec = self.get_spec(name, version)
        path = self._resolve_model_path(spec)
        actual_sha = compute_file_sha256(path)
        if actual_sha != spec.expected_sha256:
            raise ModelChecksumError(
                f"Checksum mismatch for model {name} ({version}): expected {spec.expected_sha256}, got {actual_sha}."
            )
        return path

    def load(self, name: str, version: str) -> Any:
        """Lazily verify and load a model once, returning the cached runtime object."""
        key = (name, version)
        if key in self._loaded:
            return self._loaded[key]

        spec = self.get_spec(name, version)
        path = self.verify_checksum(name, version)
        if self._loader_fn is None:
            raise ModelLoadError(
                f"No runtime loader configured for {spec.runtime} ({spec.name} {spec.version})."
            )
        try:
            instance = self._loader_fn(spec, path)
        except Exception as exc:
            raise ModelLoadError(f"Failed to load model {name} ({version}): {exc}") from exc

        self._loaded[key] = instance
        return instance

    def is_loaded(self, name: str, version: str) -> bool:
        return (name, version) in self._loaded

    def release(self, name: str, version: str) -> bool:
        """Release a cached model instance safely (calling .close() if provided)."""
        key = (name, version)
        instance = self._loaded.pop(key, None)
        if instance is None:
            return False
        close_fn = getattr(instance, "close", None)
        if callable(close_fn):
            close_fn()
        return True

    def release_all(self) -> int:
        """Release all cached model instances."""
        keys = list(self._loaded.keys())
        count = 0
        for name, version in keys:
            if self.release(name, version):
                count += 1
        return count
