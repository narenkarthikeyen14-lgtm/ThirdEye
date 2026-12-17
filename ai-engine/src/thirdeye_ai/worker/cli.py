"""Isolated JSON CLI bridge for executing AI engine pipelines from the backend worker."""

from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path
from typing import Any

from thirdeye_ai.authenticity import (
    ImageAuthenticityAnalyzer,
    VideoAuthenticityAnalyzer,
)
from thirdeye_ai.core.config import AiEngineConfig
from thirdeye_ai.core.model_loader import ModelRegistry
from thirdeye_ai.image_analysis import (
    RTDETROnnxDetector,
    annotate_image_detections,
    create_onnx_cpu_session_loader,
)
from thirdeye_ai.video_intelligence import (
    CCTVVideoAnalyzer,
    VideoConfig,
    export_sampled_frame_derivative,
    iter_sampled_frames,
)

_AI_ENGINE_ROOT = Path(__file__).resolve().parents[3]


def run_pipeline_request(req: dict[str, Any]) -> dict[str, Any]:
    """Execute Image or Video AI pipeline on a temporary read-only working file."""
    analysis_id = uuid.UUID(str(req["analysis_id"]))
    modality = str(req["modality"])
    source_path = Path(str(req["source_path"]))
    declared_ext = req.get("declared_extension")
    output_dir = Path(str(req["output_dir"]))
    output_dir.mkdir(parents=True, exist_ok=True)
    run_authenticity = bool(req.get("run_authenticity", True))
    confidence_threshold = float(req.get("confidence_threshold", 0.5))

    config = AiEngineConfig.from_env()
    manifest_path = Path(str(req.get("manifest_path") or (_AI_ENGINE_ROOT / "config" / "models.yaml")))
    model_dir = Path(str(req.get("model_dir") or config.model_dir))

    registry = ModelRegistry.from_yaml(
        manifest_path,
        model_dir=model_dir,
        loader_fn=create_onnx_cpu_session_loader(config),
    )
    detector = RTDETROnnxDetector(registry=registry, config=config)
    spec = registry.get_spec("rtdetr_r18vd", "1.0.0")

    derivatives: list[dict[str, Any]] = []
    techniques_used: list[str] = []

    try:
        if modality == "Image":
            raw_bytes = source_path.read_bytes()
            det_result = detector.detect(
                raw_bytes,
                declared_extension=declared_ext,
                analysis_id=analysis_id,
                confidence_threshold=confidence_threshold,
            )
            techniques_used.append("rtdetr_r18vd_object_detection")

            annotated = annotate_image_detections(
                raw_bytes,
                det_result.output.observations,
                declared_extension=declared_ext,
                output_format="PNG",
            )
            ann_path = output_dir / "annotated_detections.png"
            ann_path.write_bytes(annotated.annotated_bytes)
            derivatives.append(
                {
                    "file_path": str(ann_path),
                    "filename": "annotated_detections.png",
                    "derivative_type": "ENHANCED_IMAGE",
                    "frame_code": None,
                    "timestamp_seconds": None,
                    "timestamp_formatted": None,
                    "event_category": "AI_OBJECT_DETECTION",
                    "note": "Preliminary RT-DETR object detection overlay for human review.",
                }
            )

            auth_payload: dict[str, Any] | None = None
            if run_authenticity:
                auth_res = ImageAuthenticityAnalyzer().examine(
                    raw_bytes,
                    declared_extension=declared_ext,
                    analysis_id=analysis_id,
                )
                techniques_used.extend(auth_res.techniques_used)
                auth_payload = auth_res.model_dump(mode="json", exclude={"derivatives"})
                for idx, d in enumerate(auth_res.derivatives):
                    fname = f"auth_{d.derivative_kind.lower()}_{idx}.png"
                    fpath = output_dir / fname
                    fpath.write_bytes(d.image_bytes)
                    derivatives.append(
                        {
                            "file_path": str(fpath),
                            "filename": fname,
                            "derivative_type": "ENHANCED_IMAGE",
                            "frame_code": None,
                            "timestamp_seconds": None,
                            "timestamp_formatted": None,
                            "event_category": d.derivative_kind,
                            "note": f"Preliminary authenticity indicator visualization ({d.derivative_kind}).",
                        }
                    )

            preliminary_results = {
                "analysis_id": str(analysis_id),
                "inference_mode": "AI_ENGINE_PRELIMINARY",
                "task_type": "IMAGE_OBJECT_DETECTION",
                "model_name": spec.name,
                "model_version": spec.version,
                "model_checkpoint_sha256": spec.expected_sha256,
                "techniques_used": techniques_used,
                "observations": [o.model_dump(mode="json") for o in det_result.output.observations],
                "processing_metadata": det_result.output.processing_metadata,
                "authenticity": auth_payload,
                "uncertainty_statement": det_result.output.uncertainty_statement,
                "human_review_required": True,
            }
            return {
                "model_name": spec.name,
                "model_version": spec.version,
                "model_checkpoint_sha256": spec.expected_sha256,
                "preliminary_results_json": preliminary_results,
                "derivatives": derivatives,
            }

        if modality == "Video":
            video_cfg = VideoConfig(
                sampling_fps=float(req.get("sampling_fps", 1.0)),
                max_sampled_frames=int(req.get("max_sampled_frames", 15)),
            )
            analyzer = CCTVVideoAnalyzer(detector=detector, video_config=video_cfg)
            vid_res = analyzer.analyze(
                source_path,
                declared_extension=declared_ext,
                analysis_id=analysis_id,
                confidence_threshold=confidence_threshold,
            )
            techniques_used.extend(["rtdetr_r18vd_object_detection", "bytetrack_visual_tracking"])

            frame_lookup = {fr.sampled_index: fr.detections for fr in vid_res.frame_results}
            max_export = int(req.get("max_exported_frames", 5))
            exported = 0
            for frame in iter_sampled_frames(source_path, vid_res.video_metadata, video_cfg):
                if exported >= max_export:
                    break
                frame_deriv = export_sampled_frame_derivative(
                    frame,
                    frame_lookup.get(frame.sampled_index, []),
                    draw_annotations=True,
                    output_format="PNG",
                )
                fname = f"frame_{frame.frame_index:04d}.png"
                fpath = output_dir / fname
                fpath.write_bytes(frame_deriv.image_bytes)
                derivatives.append(
                    {
                        "file_path": str(fpath),
                        "filename": fname,
                        "derivative_type": "EXTRACTED_FRAME",
                        "frame_code": f"F-{frame.frame_index:04d}",
                        "timestamp_seconds": frame.timestamp_seconds,
                        "timestamp_formatted": frame.timestamp_formatted[:16],
                        "event_category": "AI_TRACKED_FRAME",
                        "note": "Sampled CCTV frame with preliminary RT-DETR & temporary ByteTrack boxes.",
                    }
                )
                exported += 1

            auth_payload = None
            if run_authenticity:
                auth_res = VideoAuthenticityAnalyzer(video_config=video_cfg).examine(
                    source_path,
                    declared_extension=declared_ext,
                    analysis_id=analysis_id,
                )
                techniques_used.extend(auth_res.techniques_used)
                auth_payload = auth_res.model_dump(mode="json", exclude={"derivatives"})
                for idx, d in enumerate(auth_res.derivatives):
                    fname = f"auth_{d.derivative_kind.lower()}_{idx}.png"
                    fpath = output_dir / fname
                    fpath.write_bytes(d.image_bytes)
                    derivatives.append(
                        {
                            "file_path": str(fpath),
                            "filename": fname,
                            "derivative_type": "ENHANCED_IMAGE",
                            "frame_code": None,
                            "timestamp_seconds": None,
                            "timestamp_formatted": None,
                            "event_category": d.derivative_kind,
                            "note": "Preliminary video temporal anomaly indicator timeline.",
                        }
                    )

            preliminary_results = {
                "analysis_id": str(analysis_id),
                "inference_mode": "AI_ENGINE_PRELIMINARY",
                "task_type": "CCTV_VIDEO_INTELLIGENCE",
                "model_name": spec.name,
                "model_version": spec.version,
                "model_checkpoint_sha256": spec.expected_sha256,
                "techniques_used": techniques_used,
                "video_metadata": vid_res.video_metadata.model_dump(mode="json"),
                "sampling_config": vid_res.sampling_config,
                "sampled_frame_count": vid_res.sampled_frame_count,
                "frame_results": [fr.model_dump(mode="json") for fr in vid_res.frame_results],
                "tracks": [tr.model_dump(mode="json") for tr in vid_res.tracks],
                "processing_duration_ms": vid_res.processing_duration_ms,
                "authenticity": auth_payload,
                "uncertainty_statement": vid_res.uncertainty_statement,
                "human_review_required": True,
            }
            return {
                "model_name": spec.name,
                "model_version": spec.version,
                "model_checkpoint_sha256": spec.expected_sha256,
                "preliminary_results_json": preliminary_results,
                "derivatives": derivatives,
            }

        raise ValueError(f"Unsupported modality: {modality!r}")
    finally:
        registry.release_all()


def main() -> int:
    raw = sys.stdin.read()
    req = json.loads(raw)
    result = run_pipeline_request(req)
    sys.stdout.write(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
