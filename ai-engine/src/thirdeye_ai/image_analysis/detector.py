"""Crime scene general-purpose object detection interface and RT-DETR ONNX adapter."""

from __future__ import annotations

import math
import time
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from thirdeye_ai.core.config import AiEngineConfig
from thirdeye_ai.core.exceptions import AiEngineError, ModelLoadError
from thirdeye_ai.core.model_loader import ModelRegistry, ModelSpec
from thirdeye_ai.core.preprocessing import TransformMetadata, preprocess_image_bytes
from thirdeye_ai.core.validation import (
    AnalysisOutputPayload,
    BoundingBox,
    DetectionObservation,
)
from thirdeye_ai.image_analysis.coco_labels import COCO_ID2LABEL

DEFAULT_UNCERTAINTY_STATEMENT = (
    "Preliminary general-purpose object detections only. Confidence scores are raw "
    "uncalibrated detector scores, not calibrated probabilities or forensic evidence "
    "classifications; qualified human forensic review is required."
)


class ImageAnalysisResult(BaseModel):
    """Complete result returned by an image detector, wrapping AnalysisOutputPayload."""

    model_config = ConfigDict(extra="forbid")

    output: AnalysisOutputPayload
    image_width: int = Field(..., gt=0)
    image_height: int = Field(..., gt=0)
    inference_duration_ms: float = Field(..., ge=0.0)
    confidence_threshold: float = Field(..., ge=0.0, le=1.0)
    device: str = Field(..., min_length=1, max_length=32)


@dataclass(frozen=True)
class LoadedOnnxSession:
    """Wrapper holding an ONNX Runtime session and its validated ModelSpec."""

    spec: ModelSpec
    session: Any
    input_name: str
    output_names: list[str]
    device: str


def create_onnx_cpu_session_loader(config: AiEngineConfig):
    """Build a conservative CPU-only ONNX Runtime loader_fn for ModelRegistry."""

    def _load(spec: ModelSpec, model_path: Path) -> LoadedOnnxSession:
        if spec.runtime.lower() != "onnx":
            raise ModelLoadError(f"Unsupported runtime {spec.runtime!r} for ONNX loader.")
        try:
            import onnxruntime as ort  # type: ignore[import-not-found]
        except ImportError as exc:
            raise ModelLoadError(
                "onnxruntime is required to load ONNX models in the AI engine environment."
            ) from exc

        sess_options = ort.SessionOptions()
        # Conservative CPU settings for Intel Core i5-4590S / 8 GB RAM
        sess_options.intra_op_num_threads = 2
        sess_options.inter_op_num_threads = 1
        sess_options.enable_mem_pattern = True
        sess_options.enable_cpu_mem_arena = True
        sess_options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC

        resolved_device = config.resolve_device()
        providers = ["CPUExecutionProvider"]

        session = ort.InferenceSession(
            str(model_path),
            sess_options=sess_options,
            providers=providers,
        )
        inputs = session.get_inputs()
        outputs = session.get_outputs()
        if not inputs or len(outputs) < 2:
            raise ModelLoadError(
                f"Unexpected ONNX model signature for {spec.name} ({spec.version})."
            )
        return LoadedOnnxSession(
            spec=spec,
            session=session,
            input_name=inputs[0].name,
            output_names=[out.name for out in outputs],
            device=resolved_device,
        )

    return _load


def _sigmoid(x: float) -> float:
    if x >= 0:
        z = math.exp(-x)
        return 1.0 / (1.0 + z)
    z = math.exp(x)
    return z / (1.0 + z)


def cxcywh_normalized_to_xyxy_pixels(
    cx: float,
    cy: float,
    bw: float,
    bh: float,
    *,
    canvas_width: int,
    canvas_height: int,
    scale_x: float,
    scale_y: float,
    orig_width: int,
    orig_height: int,
) -> BoundingBox | None:
    """Convert normalized [cx, cy, w, h] on the padded canvas to original pixel [x1, y1, x2, y2]."""
    if scale_x <= 0.0 or scale_y <= 0.0:
        raise AiEngineError("Transform scale factors must be positive.")

    cx_px = (cx * canvas_width) / scale_x
    cy_px = (cy * canvas_height) / scale_y
    w_px = (bw * canvas_width) / scale_x
    h_px = (bh * canvas_height) / scale_y

    x1 = max(0.0, min(float(orig_width), cx_px - (w_px / 2.0)))
    y1 = max(0.0, min(float(orig_height), cy_px - (h_px / 2.0)))
    x2 = max(0.0, min(float(orig_width), cx_px + (w_px / 2.0)))
    y2 = max(0.0, min(float(orig_height), cy_px + (h_px / 2.0)))

    if x2 <= x1 or y2 <= y1:
        return None
    return BoundingBox(x1=round(x1, 2), y1=round(y1, 2), x2=round(x2, 2), y2=round(y2, 2))


def build_rtdetr_input_tensor(
    preprocessed_data: list[float] | bytearray,
    *,
    proc_width: int,
    proc_height: int,
    target_width: int,
    target_height: int,
):
    """Convert normalized HWC RGB buffer into zero-padded NCHW float32 tensor [1, 3, H, W]."""
    try:
        import numpy as np  # type: ignore[import-not-found]
    except ImportError as exc:
        raise AiEngineError("numpy is required to build RT-DETR inference tensors.") from exc

    expected_len = proc_width * proc_height * 3
    if len(preprocessed_data) != expected_len:
        raise AiEngineError(
            f"Preprocessed buffer length {len(preprocessed_data)} != expected {expected_len}."
        )

    hwc = np.asarray(preprocessed_data, dtype=np.float32).reshape((proc_height, proc_width, 3))
    canvas = np.zeros((1, 3, target_height, target_width), dtype=np.float32)
    canvas[0, :, :proc_height, :proc_width] = np.transpose(hwc, (2, 0, 1))
    return canvas


class ObjectDetector(ABC):
    """Abstract interface for preliminary general-purpose object detectors."""

    @abstractmethod
    def detect(
        self,
        raw_bytes: bytes,
        *,
        declared_extension: str | None = None,
        analysis_id: uuid.UUID | None = None,
        confidence_threshold: float = 0.5,
    ) -> ImageAnalysisResult:
        """Run object detection on raw image bytes without mutating the source payload."""


class RTDETROnnxDetector(ObjectDetector):
    """RT-DETR ONNX Runtime CPU detector backed by ModelRegistry and shared preprocessing."""

    def __init__(
        self,
        *,
        registry: ModelRegistry,
        config: AiEngineConfig,
        model_name: str = "rtdetr_r18vd",
        model_version: str = "1.0.0",
        id2label: dict[int, str] | None = None,
    ) -> None:
        self._registry = registry
        self._config = config
        self._model_name = model_name
        self._model_version = model_version
        self._id2label = id2label or COCO_ID2LABEL

    def _parse_outputs(
        self,
        outputs: list[Any],
        *,
        meta: TransformMetadata,
        target_width: int,
        target_height: int,
        confidence_threshold: float,
    ) -> list[DetectionObservation]:
        if len(outputs) < 2:
            raise AiEngineError("RT-DETR model returned fewer than 2 output tensors.")

        logits = outputs[0]
        pred_boxes = outputs[1]

        try:
            logits_shape = tuple(getattr(logits, "shape", ()))
            boxes_shape = tuple(getattr(pred_boxes, "shape", ()))
        except Exception as exc:
            raise AiEngineError(f"Invalid RT-DETR output tensor structure: {exc}") from exc

        if (
            len(logits_shape) != 3
            or len(boxes_shape) != 3
            or logits_shape[0] != 1
            or boxes_shape[0] != 1
            or logits_shape[1] != boxes_shape[1]
            or boxes_shape[2] != 4
        ):
            raise AiEngineError(
                f"Unexpected RT-DETR output tensor shapes: logits={logits_shape}, boxes={boxes_shape}."
            )

        num_queries = logits_shape[1]
        num_classes = logits_shape[2]
        observations: list[DetectionObservation] = []

        for q in range(num_queries):
            query_logits = logits[0][q]
            best_cls_idx = 0
            best_logit = float(query_logits[0])
            for c in range(1, num_classes):
                val = float(query_logits[c])
                if val > best_logit:
                    best_logit = val
                    best_cls_idx = c

            confidence = _sigmoid(best_logit)
            if confidence < confidence_threshold:
                continue

            raw_box = pred_boxes[0][q]
            cx = float(raw_box[0])
            cy = float(raw_box[1])
            bw = float(raw_box[2])
            bh = float(raw_box[3])
            if not all(math.isfinite(v) for v in (cx, cy, bw, bh, confidence)):
                raise AiEngineError("RT-DETR produced non-finite bounding box or confidence values.")

            bbox = cxcywh_normalized_to_xyxy_pixels(
                cx,
                cy,
                bw,
                bh,
                canvas_width=target_width,
                canvas_height=target_height,
                scale_x=meta.scale_x,
                scale_y=meta.scale_y,
                orig_width=meta.original_width,
                orig_height=meta.original_height,
            )
            if bbox is None:
                continue

            label = self._id2label.get(best_cls_idx, f"class_{best_cls_idx}")
            observations.append(
                DetectionObservation(
                    detection_class=label,
                    confidence=round(confidence, 4),
                    bbox=bbox,
                    notes="General-purpose COCO class detection; not a forensic classification.",
                )
            )

        observations.sort(key=lambda obs: obs.confidence, reverse=True)
        return observations

    def detect(
        self,
        raw_bytes: bytes,
        *,
        declared_extension: str | None = None,
        analysis_id: uuid.UUID | None = None,
        confidence_threshold: float = 0.5,
    ) -> ImageAnalysisResult:
        if not (0.0 <= confidence_threshold <= 1.0):
            raise AiEngineError("confidence_threshold must be between 0.0 and 1.0.")

        loaded: LoadedOnnxSession = self._registry.load(self._model_name, self._model_version)
        spec = loaded.spec

        preprocessed = preprocess_image_bytes(
            raw_bytes,
            declared_extension=declared_extension,
            max_input_bytes=self._config.max_image_bytes,
            max_input_width=self._config.max_image_width,
            max_input_height=self._config.max_image_height,
            target_width=spec.input_width,
            target_height=spec.input_height,
            normalize=True,
        )
        meta = preprocessed.metadata

        input_tensor = build_rtdetr_input_tensor(
            preprocessed.data,
            proc_width=preprocessed.width,
            proc_height=preprocessed.height,
            target_width=spec.input_width,
            target_height=spec.input_height,
        )

        start = time.perf_counter()
        raw_outputs = loaded.session.run(
            loaded.output_names[:2],
            {loaded.input_name: input_tensor},
        )
        duration_ms = round((time.perf_counter() - start) * 1000.0, 2)

        observations = self._parse_outputs(
            raw_outputs,
            meta=meta,
            target_width=spec.input_width,
            target_height=spec.input_height,
            confidence_threshold=confidence_threshold,
        )

        payload = AnalysisOutputPayload(
            analysis_id=analysis_id or uuid.uuid4(),
            model_name=spec.name,
            model_version=spec.version,
            inference_mode="AI_ENGINE_PRELIMINARY",
            task_type="IMAGE_OBJECT_DETECTION",
            observations=observations,
            processing_metadata={
                "source_sha256": meta.source_sha256,
                "source_size_bytes": meta.source_size_bytes,
                "image_format": meta.image_format,
                "original_width": meta.original_width,
                "original_height": meta.original_height,
                "model_input_width": spec.input_width,
                "model_input_height": spec.input_height,
                "processed_width": meta.processed_width,
                "processed_height": meta.processed_height,
                "scale_x": meta.scale_x,
                "scale_y": meta.scale_y,
                "confidence_threshold": confidence_threshold,
                "inference_duration_ms": duration_ms,
                "device": loaded.device,
                "runtime": spec.runtime,
                "calibration_status": "uncalibrated_raw_sigmoid",
            },
            uncertainty_statement=DEFAULT_UNCERTAINTY_STATEMENT,
            human_review_required=True,
        )

        return ImageAnalysisResult(
            output=payload,
            image_width=meta.original_width,
            image_height=meta.original_height,
            inference_duration_ms=duration_ms,
            confidence_threshold=confidence_threshold,
            device=loaded.device,
        )
