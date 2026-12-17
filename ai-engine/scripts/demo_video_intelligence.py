"""Local demonstration script for ThirdEye CCTV Video Intelligence (RT-DETR + ByteTrack).

Use public or synthetic test videos only. Never run on private case evidence in public environments.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from thirdeye_ai.core.config import AiEngineConfig
from thirdeye_ai.core.model_loader import ModelRegistry
from thirdeye_ai.image_analysis import RTDETROnnxDetector, create_onnx_cpu_session_loader
from thirdeye_ai.video_intelligence import (
    CCTVVideoAnalyzer,
    VideoConfig,
    export_sampled_frame_derivative,
    iter_sampled_frames,
)

_AI_ENGINE_ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run ThirdEye RT-DETR + ByteTrack preliminary video intelligence on a test video."
    )
    parser.add_argument("--video", type=Path, required=True, help="Path to public/synthetic test video.")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=_AI_ENGINE_ROOT / "scratch" / "video_demo_out",
        help="Directory for JSON output and extracted frame derivatives.",
    )
    parser.add_argument("--sampling-fps", type=float, default=1.0, help="Frames per second to sample.")
    parser.add_argument("--max-frames", type=int, default=15, help="Maximum sampled frames.")
    parser.add_argument("--confidence", type=float, default=0.5, help="High-confidence detection threshold.")
    args = parser.parse_args()

    config = AiEngineConfig.from_env()
    manifest = _AI_ENGINE_ROOT / "config" / "models.yaml"
    registry = ModelRegistry.from_yaml(
        manifest,
        model_dir=config.model_dir,
        loader_fn=create_onnx_cpu_session_loader(config),
    )
    detector = RTDETROnnxDetector(registry=registry, config=config)
    video_cfg = VideoConfig(sampling_fps=args.sampling_fps, max_sampled_frames=args.max_frames)
    analyzer = CCTVVideoAnalyzer(detector=detector, video_config=video_cfg)

    try:
        result = analyzer.analyze(args.video, confidence_threshold=args.confidence)

        args.output_dir.mkdir(parents=True, exist_ok=True)
        frames_dir = args.output_dir / "frames"
        frames_dir.mkdir(parents=True, exist_ok=True)

        json_path = args.output_dir / "video_analysis_result.json"
        json_path.write_text(result.model_dump_json(indent=2), encoding="utf-8")

        frame_lookup = {fr.sampled_index: fr.detections for fr in result.frame_results}
        exported_count = 0
        for frame in iter_sampled_frames(args.video, result.video_metadata, video_cfg):
            deriv = export_sampled_frame_derivative(
                frame,
                frame_lookup.get(frame.sampled_index, []),
                draw_annotations=True,
                output_format="PNG",
            )
            (frames_dir / f"frame_{frame.frame_index:04d}.png").write_bytes(deriv.image_bytes)
            exported_count += 1

        print(f"Model: {result.model_name} v{result.model_version}")
        print(f"Sampled frames: {result.sampled_frame_count}, Exported derivatives: {exported_count}")
        print(f"Temporary tracks: {len(result.tracks)}")
        print(f"Processing duration: {result.processing_duration_ms} ms")
        print(f"JSON output: {json_path}")
        print(f"Annotated frames: {frames_dir}")
        return 0
    finally:
        registry.release_all()


if __name__ == "__main__":
    raise SystemExit(main())
