"""Unit tests for ModelRegistry checksum verification, lazy loading, and release."""

from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path

from thirdeye_ai.core.exceptions import (
    ModelChecksumError,
    ModelNotFoundError,
    ModelRegistryError,
)
from thirdeye_ai.core.model_loader import ModelRegistry, ModelSpec


class _MockModelHandle:
    def __init__(self, spec: ModelSpec) -> None:
        self.spec = spec
        self.closed = False

    def close(self) -> None:
        self.closed = True


class TestModelLoader(unittest.TestCase):
    def test_checksum_verification_lazy_loading_caching_and_release(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            model_dir = Path(tmp)
            artifact = model_dir / "mock_model.onnx"
            data = b"MOCK_ONNX_MODEL_BYTES_V1"
            artifact.write_bytes(data)
            digest = hashlib.sha256(data).hexdigest()

            load_calls = 0

            def fake_loader(spec: ModelSpec, path: Path) -> _MockModelHandle:
                nonlocal load_calls
                load_calls += 1
                return _MockModelHandle(spec)

            registry = ModelRegistry(model_dir=model_dir, loader_fn=fake_loader)
            registry.register(
                ModelSpec(
                    name="mock-detector",
                    version="1.0.0",
                    file_path="mock_model.onnx",
                    expected_sha256=digest,
                    runtime="onnxruntime",
                    task="IMAGE_OBJECT_DETECTION",
                    input_width=640,
                    input_height=640,
                )
            )

            self.assertFalse(registry.is_loaded("mock-detector", "1.0.0"))
            handle1 = registry.load("mock-detector", "1.0.0")
            handle2 = registry.load("mock-detector", "1.0.0")
            self.assertIs(handle1, handle2)
            self.assertEqual(load_calls, 1)
            self.assertTrue(registry.is_loaded("mock-detector", "1.0.0"))

            self.assertTrue(registry.release("mock-detector", "1.0.0"))
            self.assertTrue(handle1.closed)
            self.assertFalse(registry.is_loaded("mock-detector", "1.0.0"))

    def test_missing_file_checksum_mismatch_and_traversal_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            model_dir = Path(tmp)
            artifact = model_dir / "corrupt.onnx"
            artifact.write_bytes(b"ACTUAL_BYTES")

            registry = ModelRegistry(model_dir=model_dir, loader_fn=lambda s, p: object())
            registry.register(
                ModelSpec(
                    name="corrupt",
                    version="1.0.0",
                    file_path="corrupt.onnx",
                    expected_sha256="0" * 64,
                    runtime="onnxruntime",
                    task="IMAGE_OBJECT_DETECTION",
                    input_width=640,
                    input_height=640,
                )
            )
            with self.assertRaises(ModelChecksumError):
                registry.load("corrupt", "1.0.0")

            registry.register(
                ModelSpec(
                    name="missing",
                    version="1.0.0",
                    file_path="does_not_exist.onnx",
                    expected_sha256="a" * 64,
                    runtime="onnxruntime",
                    task="IMAGE_OBJECT_DETECTION",
                    input_width=640,
                    input_height=640,
                )
            )
            with self.assertRaises(ModelNotFoundError):
                registry.load("missing", "1.0.0")

            registry.register(
                ModelSpec(
                    name="escape",
                    version="1.0.0",
                    file_path="../escape.onnx",
                    expected_sha256="a" * 64,
                    runtime="onnxruntime",
                    task="IMAGE_OBJECT_DETECTION",
                    input_width=640,
                    input_height=640,
                )
            )
            with self.assertRaises(ModelRegistryError):
                registry.load("escape", "1.0.0")


if __name__ == "__main__":
    unittest.main()
