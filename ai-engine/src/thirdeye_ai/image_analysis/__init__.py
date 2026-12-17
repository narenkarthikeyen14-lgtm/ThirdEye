"""Crime scene image analysis module for the ThirdEye AI Engine."""

from thirdeye_ai.image_analysis.annotator import (
    AnnotatedImageResult,
    annotate_image_detections,
)
from thirdeye_ai.image_analysis.coco_labels import COCO_ID2LABEL
from thirdeye_ai.image_analysis.detector import (
    ImageAnalysisResult,
    LoadedOnnxSession,
    ObjectDetector,
    RTDETROnnxDetector,
    build_rtdetr_input_tensor,
    create_onnx_cpu_session_loader,
    cxcywh_normalized_to_xyxy_pixels,
)

__all__ = [
    "AnnotatedImageResult",
    "COCO_ID2LABEL",
    "ImageAnalysisResult",
    "LoadedOnnxSession",
    "ObjectDetector",
    "RTDETROnnxDetector",
    "annotate_image_detections",
    "build_rtdetr_input_tensor",
    "create_onnx_cpu_session_loader",
    "cxcywh_normalized_to_xyxy_pixels",
]
