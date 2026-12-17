"""Independent image authenticity examination (ELA, noise, compression, FFT, learned hook)."""

from __future__ import annotations

import hashlib
import time
import uuid
from abc import ABC, abstractmethod
from io import BytesIO
from typing import Any

import numpy as np
from PIL import Image, ImageChops, ImageEnhance, ImageFilter

from thirdeye_ai.authenticity.schemas import (
    AnomalyIndicator,
    AuthenticityAnalysisResult,
    AuthenticityDerivative,
    AuthenticityStatus,
)
from thirdeye_ai.core.exceptions import AiEngineError, ImageValidationError
from thirdeye_ai.core.preprocessing import detect_image_format

IMAGE_AUTH_UNCERTAINTY = (
    "Technical manipulation indicators only; these measurements cannot establish "
    "conclusively whether an image is authentic or tampered. Legitimate camera ISP, "
    "re-saving, messaging-app recompression, or resizing can produce similar patterns. "
    "Qualified human forensic examination is required."
)


class LearnedImageForensicsModel(ABC):
    """Extension point for future verified learned image-manipulation models (e.g. CAT-Net)."""

    @property
    @abstractmethod
    def model_name(self) -> str: ...

    @property
    @abstractmethod
    def model_version(self) -> str: ...

    @abstractmethod
    def evaluate(self, rgb_array: np.ndarray) -> AnomalyIndicator:
        """Run learned forensics inference on a decoded RGB array."""


def _encode_png_derivative(
    img: Image.Image,
    kind: str,
) -> AuthenticityDerivative:
    buf = BytesIO()
    img.convert("RGB").save(buf, format="PNG")
    raw = buf.getvalue()
    return AuthenticityDerivative(
        derivative_kind=kind,  # type: ignore[arg-type]
        image_format="PNG",
        mime_type="image/png",
        width=img.width,
        height=img.height,
        file_size_bytes=len(raw),
        sha256_hash=hashlib.sha256(raw).hexdigest(),
        image_bytes=raw,
    )


def compute_ela(
    rgb_img: Image.Image,
    *,
    jpeg_quality: int = 90,
    scale_factor: float = 15.0,
) -> tuple[AnomalyIndicator, AuthenticityDerivative]:
    """Compute Error Level Analysis (ELA) on a working RGB copy without mutating source."""
    recompressed_buf = BytesIO()
    rgb_img.save(recompressed_buf, format="JPEG", quality=jpeg_quality)
    recompressed_buf.seek(0)
    with Image.open(recompressed_buf) as recomp_img:
        diff_img = ImageChops.difference(rgb_img, recomp_img.convert("RGB"))

    diff_arr = np.asarray(diff_img, dtype=np.float32)
    mean_err = float(np.mean(diff_arr))
    std_err = float(np.std(diff_arr))
    p99_err = float(np.percentile(diff_arr, 99))
    max_err = float(np.max(diff_arr))

    # Block-level dispersion (64x64) to detect localized error variance
    h, w = diff_arr.shape[:2]
    gray_diff = np.mean(diff_arr, axis=2)
    block_means: list[float] = []
    for y in range(0, h, 64):
        for x in range(0, w, 64):
            patch = gray_diff[y : min(h, y + 64), x : min(w, x + 64)]
            if patch.size > 0:
                block_means.append(float(np.mean(patch)))
    block_cv = (
        float(np.std(block_means) / (np.mean(block_means) + 1e-6))
        if len(block_means) > 1
        else 0.0
    )

    is_elevated = block_cv > 0.85 and p99_err > 18.0
    status: AuthenticityStatus = (
        "POTENTIAL_ANOMALY_INDICATOR" if is_elevated else "NO_ANOMALY_DETECTED"
    )

    vis_img = ImageEnhance.Brightness(diff_img).enhance(scale_factor)
    derivative = _encode_png_derivative(vis_img, "ELA_COMPARISON")

    indicator = AnomalyIndicator(
        technique="error_level_analysis",
        status=status,
        summary=(
            "Elevated spatial ELA variance observed across 64x64 blocks."
            if is_elevated
            else "No pronounced localized ELA error dispersion detected."
        ),
        measurements={
            "jpeg_quality": jpeg_quality,
            "mean_abs_diff": round(mean_err, 4),
            "std_abs_diff": round(std_err, 4),
            "p99_abs_diff": round(p99_err, 4),
            "max_abs_diff": round(max_err, 4),
            "block_cv": round(block_cv, 4),
        },
        legitimate_explanations=[
            "Repeated JPEG recompression or social-media platform resizing",
            "High-contrast edges, text overlays, or camera sharpening",
            "Original image stored in lossless PNG/WebP format",
        ],
        limitations=(
            "ELA is NOT proof of tampering. Different textures naturally yield different "
            "quantization residuals, and uniform recompression erases earlier ELA differences."
        ),
    )
    return indicator, derivative


def compute_noise_residual(
    rgb_img: Image.Image,
) -> tuple[AnomalyIndicator, AuthenticityDerivative]:
    """Compute spatial high-pass noise residual dispersion across 64x64 blocks."""
    blurred = rgb_img.filter(ImageFilter.GaussianBlur(radius=1.5))
    orig_arr = np.asarray(rgb_img, dtype=np.float32)
    blur_arr = np.asarray(blurred, dtype=np.float32)
    residual = orig_arr - blur_arr

    gray_res = np.mean(residual, axis=2)
    h, w = gray_res.shape
    block_stds: list[float] = []
    for y in range(0, h, 64):
        for x in range(0, w, 64):
            patch = gray_res[y : min(h, y + 64), x : min(w, x + 64)]
            if patch.size >= 16:
                block_stds.append(float(np.std(patch)))

    mean_std = float(np.mean(block_stds)) if block_stds else 0.0
    cv_std = (
        float(np.std(block_stds) / (mean_std + 1e-6))
        if len(block_stds) > 1
        else 0.0
    )

    is_elevated = cv_std > 1.1 and mean_std > 2.0
    status: AuthenticityStatus = (
        "POTENTIAL_ANOMALY_INDICATOR" if is_elevated else "NO_ANOMALY_DETECTED"
    )

    vis_arr = np.clip((residual * 8.0) + 128.0, 0, 255).astype(np.uint8)
    vis_img = Image.fromarray(vis_arr, mode="RGB")
    derivative = _encode_png_derivative(vis_img, "NOISE_RESIDUAL")

    indicator = AnomalyIndicator(
        technique="noise_residual_analysis",
        status=status,
        summary=(
            "Non-uniform block noise residual dispersion observed."
            if is_elevated
            else "No strong spatial noise-residual dispersion anomaly detected."
        ),
        measurements={
            "mean_block_noise_std": round(mean_std, 4),
            "block_noise_cv": round(cv_std, 4),
            "block_count": len(block_stds),
        },
        legitimate_explanations=[
            "Flat sky/wall regions naturally have lower texture residual than foliage/fabric",
            "Depth-of-field blur or camera portrait-mode bokeh",
            "In-camera multi-frame denoising or HDR blending",
        ],
        limitations=(
            "Simple Gaussian high-pass residuals cannot separate scene texture from "
            "sensor PRNU noise; smooth backgrounds increase dispersion."
        ),
    )
    return indicator, derivative


def compute_compression_blockiness(rgb_arr: np.ndarray) -> AnomalyIndicator:
    """Measure 8x8 JPEG block-boundary gradient ratio vs interior pixel gradients."""
    gray = np.mean(rgb_arr.astype(np.float32), axis=2)
    h, w = gray.shape
    if h < 24 or w < 24:
        return AnomalyIndicator(
            technique="compression_inconsistency",
            status="INCONCLUSIVE",
            summary="Image too small for 8x8 block-boundary gradient inspection.",
            measurements={"width": w, "height": h},
            legitimate_explanations=["Small thumbnail or cropped region"],
            limitations="Requires at least 24x24 pixels to compare grid boundaries.",
        )

    dx = np.abs(np.diff(gray, axis=1))
    boundary_cols = dx[:, 7::8]
    interior_mask = np.ones(dx.shape[1], dtype=bool)
    interior_mask[7::8] = False
    interior_cols = dx[:, interior_mask]

    b_mean = float(np.mean(boundary_cols)) if boundary_cols.size else 0.0
    i_mean = float(np.mean(interior_cols)) if interior_cols.size else 0.0
    ratio = b_mean / (i_mean + 1e-6)

    is_elevated = ratio > 1.35 and b_mean > 1.0
    return AnomalyIndicator(
        technique="compression_inconsistency",
        status="POTENTIAL_ANOMALY_INDICATOR" if is_elevated else "NO_ANOMALY_DETECTED",
        summary=(
            "Elevated 8x8 block-boundary gradient ratio observed."
            if is_elevated
            else "No unusual 8x8 block-boundary discontinuity ratio detected."
        ),
        measurements={
            "boundary_gradient_mean": round(b_mean, 4),
            "interior_gradient_mean": round(i_mean, 4),
            "blockiness_ratio": round(ratio, 4),
        },
        legitimate_explanations=[
            "Standard low-quality JPEG compression",
            "Multiple re-saves at differing JPEG quality factors",
        ],
        limitations=(
            "Global blockiness does not localize splicing and can be caused by normal "
            "low-bitrate JPEG encoding."
        ),
    )


def compute_frequency_domain_features(rgb_arr: np.ndarray) -> AnomalyIndicator:
    """Inspect 2D FFT high-frequency vs low-frequency spectral energy ratio."""
    gray = np.mean(rgb_arr.astype(np.float32), axis=2)
    f_shift = np.fft.fftshift(np.fft.fft2(gray))
    mag = np.abs(f_shift)
    h, w = mag.shape
    cy, cx = h // 2, w // 2
    yy, xx = np.ogrid[:h, :w]
    radius = np.sqrt((yy - cy) ** 2 + (xx - cx) ** 2)
    max_r = max(1.0, float(min(cy, cx)))

    low_energy = float(np.mean(mag[radius <= max_r * 0.2]))
    high_energy = float(np.mean(mag[radius >= max_r * 0.6]))
    hf_ratio = high_energy / (low_energy + 1e-6)

    return AnomalyIndicator(
        technique="frequency_domain_fft",
        status="NO_ANOMALY_DETECTED",
        summary="2D FFT spectral energy distribution recorded for reference.",
        measurements={
            "low_freq_mean_mag": round(low_energy, 4),
            "high_freq_mean_mag": round(high_energy, 4),
            "high_to_low_ratio": round(hf_ratio, 6),
        },
        legitimate_explanations=[
            "Sharp architectural/text scenes naturally have higher high-frequency energy",
            "Upscaling or heavy blur lowers high-frequency energy",
        ],
        limitations=(
            "Global 2D FFT statistics vary widely by scene content and cannot diagnose "
            "manipulation without domain-calibrated baselines."
        ),
    )


class ImageAuthenticityAnalyzer:
    """Independent image authenticity pipeline (deterministic + optional learned model)."""

    def __init__(
        self,
        *,
        learned_model: LearnedImageForensicsModel | None = None,
        max_input_bytes: int = 104_857_600,
    ) -> None:
        self._learned_model = learned_model
        self._max_input_bytes = max_input_bytes

    def examine(
        self,
        raw_bytes: bytes,
        *,
        declared_extension: str | None = None,
        analysis_id: uuid.UUID | None = None,
        jpeg_quality: int = 90,
    ) -> AuthenticityAnalysisResult:
        if not raw_bytes:
            raise ImageValidationError("Input image bytes cannot be empty.")
        if len(raw_bytes) > self._max_input_bytes:
            raise ImageValidationError(
                f"Input image ({len(raw_bytes)} bytes) exceeds max allowed {self._max_input_bytes} bytes."
            )

        t0 = time.perf_counter()
        image_format = detect_image_format(raw_bytes, declared_extension=declared_extension)
        source_sha256 = hashlib.sha256(raw_bytes).hexdigest()

        try:
            with Image.open(BytesIO(raw_bytes)) as src:
                working = src.convert("RGB").copy()
        except Exception as exc:
            raise ImageValidationError(f"Failed to decode {image_format} image: {exc}") from exc

        rgb_arr = np.asarray(working, dtype=np.uint8)
        ela_ind, ela_deriv = compute_ela(working, jpeg_quality=jpeg_quality)
        noise_ind, noise_deriv = compute_noise_residual(working)
        comp_ind = compute_compression_blockiness(rgb_arr)
        fft_ind = compute_frequency_domain_features(rgb_arr)

        indicators = [ela_ind, noise_ind, comp_ind, fft_ind]
        techniques = [
            "error_level_analysis",
            "noise_residual_analysis",
            "compression_inconsistency",
            "frequency_domain_fft",
        ]
        model_name: str | None = None
        model_version: str | None = None

        if self._learned_model is not None:
            learned_ind = self._learned_model.evaluate(rgb_arr)
            indicators.append(learned_ind)
            techniques.append("learned_image_forensics")
            model_name = self._learned_model.model_name
            model_version = self._learned_model.model_version

        any_potential = any(ind.status == "POTENTIAL_ANOMALY_INDICATOR" for ind in indicators)
        overall_status: AuthenticityStatus = (
            "POTENTIAL_ANOMALY_INDICATOR" if any_potential else "NO_ANOMALY_DETECTED"
        )
        duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        return AuthenticityAnalysisResult(
            analysis_id=analysis_id or uuid.uuid4(),
            media_type="IMAGE",
            techniques_used=techniques,
            model_name=model_name,
            model_version=model_version,
            overall_status=overall_status,
            indicators=indicators,
            supporting_measurements={
                "source_sha256": source_sha256,
                "source_size_bytes": len(raw_bytes),
                "image_format": image_format,
                "width": working.width,
                "height": working.height,
            },
            processing_metadata={
                "duration_ms": duration_ms,
                "learned_model_configured": self._learned_model is not None,
                "calibration_status": "deterministic_uncalibrated_heuristics",
            },
            derivatives=[ela_deriv, noise_deriv],
            uncertainty_statement=IMAGE_AUTH_UNCERTAINTY,
            human_review_required=True,
        )
