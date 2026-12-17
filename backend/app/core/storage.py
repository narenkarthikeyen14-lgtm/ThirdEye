"""Storage backend abstraction and local forensic evidence vault."""

from __future__ import annotations

import hashlib
import logging
import os
import shutil
import tempfile
import uuid
from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

logger = logging.getLogger(__name__)

CHUNK_SIZE_BYTES = 1024 * 1024  # 1 MiB streaming chunks
HEADER_SAMPLE_BYTES = 8192


class StorageError(Exception):
    """Base exception for storage backend failures."""


class StoragePayloadTooLargeError(StorageError):
    """Raised when streamed upload exceeds configured maximum size."""


class StorageEmptyFileError(StorageError):
    """Raised when an uploaded file has 0 bytes."""


class StorageObjectExistsError(StorageError):
    """Raised if finalizing would overwrite an existing evidence object."""


class StorageObjectNotFoundError(StorageError):
    """Raised when a requested evidence object is missing from storage."""


class StoragePathError(StorageError):
    """Raised on invalid or traversal-attempt object keys."""


@dataclass(frozen=True)
class StagedUpload:
    """Result of streaming an upload to a temporary staging file."""

    temp_path: Path
    sha256_hash: str
    file_size_bytes: int
    header_sample: bytes


class StorageBackend(ABC):
    """Abstract storage interface for immutable forensic evidence objects."""

    backend_name: str

    @abstractmethod
    def stage_upload(
        self,
        stream: BinaryIO,
        *,
        max_bytes: int,
    ) -> StagedUpload:
        """Stream bytes into a temporary staging file while hashing and sizing."""

    @abstractmethod
    def finalize_staged(self, staged: StagedUpload, object_key: str) -> None:
        """Atomically move staged file to immutable object_key without overwriting."""

    @abstractmethod
    def cleanup_staged(self, staged: StagedUpload | None) -> None:
        """Safely remove temporary staging file if it still exists."""

    @abstractmethod
    def delete_uncommitted_object(self, object_key: str) -> bool:
        """Compensating cleanup ONLY for newly finalized objects after DB rollback."""

    @abstractmethod
    def exists(self, object_key: str) -> bool:
        """Return True if the object exists in storage."""

    @abstractmethod
    def open_stream(
        self,
        object_key: str,
        *,
        chunk_size: int = CHUNK_SIZE_BYTES,
    ) -> Iterator[bytes]:
        """Yield file bytes in chunks without loading the full object into memory."""

    @abstractmethod
    def compute_sha256_and_size(self, object_key: str) -> tuple[str, int]:
        """Stream stored object to recompute SHA-256 hex digest and byte length."""


class LocalVaultStorageBackend(StorageBackend):
    """Local filesystem vault storing immutable evidence objects under a dedicated root."""

    backend_name = "LOCAL_VAULT"

    def __init__(self, root_dir: Path) -> None:
        self.root_dir = Path(root_dir).resolve()
        self.staging_dir = self.root_dir / ".staging"

    def _ensure_dirs(self) -> None:
        self.root_dir.mkdir(parents=True, exist_ok=True)
        self.staging_dir.mkdir(parents=True, exist_ok=True)

    def resolve_safe_path(self, object_key: str) -> Path:
        """Validate object_key and ensure resolved path stays strictly inside root_dir."""
        if not object_key or not isinstance(object_key, str):
            raise StoragePathError("Invalid storage object key.")
        if (
            "\x00" in object_key
            or "\\" in object_key
            or ":" in object_key
            or object_key.startswith("/")
        ):
            raise StoragePathError("Unsafe characters in storage object key.")

        parts = [p for p in object_key.split("/") if p]
        if not parts or any(p in (".", "..") for p in parts):
            raise StoragePathError("Path traversal is not permitted in object keys.")
        if parts[0].startswith("."):
            raise StoragePathError("Hidden staging directories are reserved.")

        candidate = (self.root_dir / Path(*parts)).resolve()
        try:
            candidate.relative_to(self.root_dir)
        except ValueError as exc:
            raise StoragePathError("Resolved path escapes vault root.") from exc
        return candidate

    def stage_upload(
        self,
        stream: BinaryIO,
        *,
        max_bytes: int,
    ) -> StagedUpload:
        self._ensure_dirs()
        fd, raw_temp = tempfile.mkstemp(
            prefix=f"stage_{uuid.uuid4().hex}_",
            suffix=".tmp",
            dir=str(self.staging_dir),
        )
        temp_path = Path(raw_temp)
        hasher = hashlib.sha256()
        total_bytes = 0
        header_chunks: list[bytes] = []
        header_len = 0

        try:
            with os.fdopen(fd, "wb") as out_file:
                while True:
                    chunk = stream.read(CHUNK_SIZE_BYTES)
                    if not chunk:
                        break
                    total_bytes += len(chunk)
                    if total_bytes > max_bytes:
                        raise StoragePayloadTooLargeError(
                            f"Uploaded file exceeds maximum allowed size of {max_bytes} bytes."
                        )
                    hasher.update(chunk)
                    if header_len < HEADER_SAMPLE_BYTES:
                        take = min(len(chunk), HEADER_SAMPLE_BYTES - header_len)
                        header_chunks.append(chunk[:take])
                        header_len += take
                    out_file.write(chunk)
                out_file.flush()
                os.fsync(out_file.fileno())

            if total_bytes <= 0:
                raise StorageEmptyFileError("Uploaded evidence file is empty.")

            return StagedUpload(
                temp_path=temp_path,
                sha256_hash=hasher.hexdigest(),
                file_size_bytes=total_bytes,
                header_sample=b"".join(header_chunks),
            )
        except Exception:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                logger.warning("Failed to remove aborted staging file %s", temp_path.name)
            raise

    def finalize_staged(self, staged: StagedUpload, object_key: str) -> None:
        dest_path = self.resolve_safe_path(object_key)
        dest_path.parent.mkdir(parents=True, exist_ok=True)

        if dest_path.exists():
            raise StorageObjectExistsError(
                "Target evidence object already exists; overwriting is forbidden."
            )

        try:
            # Hard-link fails atomically with FileExistsError if target already exists
            os.link(staged.temp_path, dest_path)
            staged.temp_path.unlink(missing_ok=True)
        except FileExistsError as exc:
            raise StorageObjectExistsError(
                "Target evidence object already exists; overwriting is forbidden."
            ) from exc
        except OSError:
            # Fallback if hard-links are unsupported on filesystem: exclusive 'xb' creation
            try:
                with open(staged.temp_path, "rb") as src, open(dest_path, "xb") as dst:
                    shutil.copyfileobj(src, dst, length=CHUNK_SIZE_BYTES)
                    dst.flush()
                    os.fsync(dst.fileno())
                staged.temp_path.unlink(missing_ok=True)
            except FileExistsError as exc:
                raise StorageObjectExistsError(
                    "Target evidence object already exists; overwriting is forbidden."
                ) from exc

    def cleanup_staged(self, staged: StagedUpload | None) -> None:
        if staged is None:
            return
        try:
            staged.temp_path.unlink(missing_ok=True)
        except OSError:
            logger.warning("Unable to clean up staging file %s", staged.temp_path.name)

    def delete_uncommitted_object(self, object_key: str) -> bool:
        try:
            dest_path = self.resolve_safe_path(object_key)
            if dest_path.exists():
                dest_path.unlink()
                return True
            return False
        except OSError:
            logger.error(
                "Compensating cleanup failed for uncommitted object key %s",
                object_key,
            )
            return False

    def exists(self, object_key: str) -> bool:
        dest_path = self.resolve_safe_path(object_key)
        return dest_path.is_file()

    def open_stream(
        self,
        object_key: str,
        *,
        chunk_size: int = CHUNK_SIZE_BYTES,
    ) -> Iterator[bytes]:
        dest_path = self.resolve_safe_path(object_key)
        if not dest_path.is_file():
            raise StorageObjectNotFoundError("Evidence file is missing from storage.")

        def _iter() -> Iterator[bytes]:
            with open(dest_path, "rb") as f:
                while True:
                    chunk = f.read(chunk_size)
                    if not chunk:
                        break
                    yield chunk

        return _iter()

    def compute_sha256_and_size(self, object_key: str) -> tuple[str, int]:
        hasher = hashlib.sha256()
        total = 0
        for chunk in self.open_stream(object_key):
            hasher.update(chunk)
            total += len(chunk)
        return hasher.hexdigest(), total
