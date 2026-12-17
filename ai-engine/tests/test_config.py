"""Unit tests for AiEngineConfig environment loading and device resolution."""

from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from thirdeye_ai.core.config import AiEngineConfig
from thirdeye_ai.core.exceptions import ConfigurationError


class TestAiEngineConfig(unittest.TestCase):
    def test_defaults_and_cpu_fallback(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            cfg = AiEngineConfig.from_env()
        self.assertEqual(cfg.device_preference, "auto")
        self.assertEqual(cfg.max_image_width, 8192)
        self.assertEqual(cfg.max_image_height, 8192)
        self.assertEqual(cfg.max_memory_mb, 2048)
        self.assertEqual(cfg.log_level, "INFO")
        self.assertEqual(cfg.resolve_device(), "cpu")
        self.assertEqual(cfg.resolve_device(cuda_probe=lambda: False), "cpu")
        self.assertEqual(cfg.resolve_device(cuda_probe=lambda: True), "cuda")

    def test_cuda_preference_falls_back_safely_when_incompatible(self) -> None:
        with patch.dict(os.environ, {"THIRDEYE_AI_DEVICE": "cuda"}, clear=True):
            cfg = AiEngineConfig.from_env()
        self.assertEqual(cfg.resolve_device(cuda_probe=lambda: False), "cpu")

    def test_invalid_configuration_rejected(self) -> None:
        with patch.dict(os.environ, {"THIRDEYE_AI_DEVICE": "tpu"}, clear=True):
            with self.assertRaises(ConfigurationError):
                AiEngineConfig.from_env()

        with patch.dict(os.environ, {"THIRDEYE_AI_MAX_IMAGE_WIDTH": "-10"}, clear=True):
            with self.assertRaises(ConfigurationError):
                AiEngineConfig.from_env()

        with patch.dict(os.environ, {"THIRDEYE_AI_LOG_LEVEL": "VERBOSE"}, clear=True):
            with self.assertRaises(ConfigurationError):
                AiEngineConfig.from_env()


if __name__ == "__main__":
    unittest.main()
