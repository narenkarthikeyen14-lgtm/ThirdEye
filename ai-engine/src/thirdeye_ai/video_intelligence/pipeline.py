"""Sequential CCTV video intelligence pipeline combining RT-DETR and ByteTrack."""

from __future__ import annotations

import threading
import time
import uuid
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from thirdeye_ai.core.exceptions import AiEngineError
from thirdeye_ai.image_analysis.detector import ObjectDetector
from thirdeye_ai.video_intelligence.sampler import (
    iter_sampled_frames,
    rgb_frame_to_png_bytes,
)
from thirdeye_ai.video_intelligence.tracker import (
    ByteTracker,
    TrackedObservation,
    TrackSummary,
)
from thirdeye_ai.video_intelligence.validation import (
    VideoConfig,
    VideoMetadata,
    validate_video_file,
)

DEFAULT_VIDEO_UNCERTAINTY_STATEMENT = (
    "Preliminary general-purpose object detections and temporary visual tracks only. "
    "Tracking IDs represent frame-to-frame bounding-box associations and never "
    "real-world or biometric identities. Qualified human forensic review is required."
)


class FrameDetectionSummary(BaseModel):
    """Per-sampled-frame detection and temporary tracking output."""

    model_config = ConfigDict(extra="forbid")

    frame_index: int = Field(..., ge=0)
    sampled_index: int = Field(..., ge=0)
    timestamp_seconds: float = Field(..., ge=0.0)
    timestamp_formatted: str = Field(..., min_length=1, max_length=32)
    inference_duration_ms: float = Field(..., ge=0.0)
    detections: list[TrackedObservation] = Field(default_factory=list)


class VideoAnalysisResult(BaseModel):
    """Structured CCTV video intelligence output contract requiring human review."""

    model_config = ConfigDict(extra="forbid")

    analysis_id: uuid.UUID
    model_name: str = Field(..., min_length=1, max_length=120)
    model_version: str = Field(..., min_length=1, max_length=64)
    inference_mode: Literal["AI_ENGINE_PRELIMINARY"] = "AI_ENGINE_PRELIMINARY"
    task_type: Literal["CCTV_VIDEO_INTELLIGENCE"] = "CCTV_VIDEO_INTELLIGENCE"
    video_metadata: VideoMetadata
    sampling_config: dict[str, Any] = Field(default_factory=dict)
    sampled_frame_count: int = Field(..., ge=0)
    frame_results: list[FrameDetectionSummary] = Field(default_factory=list)
    tracks: list[TrackSummary] = Field(default_factory=list)
    processing_duration_ms: float = Field(..., ge=0.0)
    uncertainty_statement: str = Field(
        default=DEFAULT_VIDEO_UNCERTAINTY_STATEMENT,
        min_length=10,
        max_length=1000,
    )
    human_review_required: Literal[True] = True


class CCTVVideoAnalyzer:
    """Single-job sequential video analyzer reusing an ObjectDetector and ByteTracker."""

    _job_lock = threading.Lock()

    def __init__(
        self,
        *,
        detector: ObjectDetector,
        video_config: VideoConfig | None = None,
        tracker_factory: type[ByteTracker] = ByteTracker,
    ) -> None:
        self._detector = detector
        self._video_config = video_config or VideoConfig()
        self._tracker_factory = tracker_factory

    def analyze(
        self,
        video_path: Path,
        *,
        declared_extension: str | None = None,
        analysis_id: uuid.UUID | None = None,
        confidence_threshold: float = 0.5,
        low_confidence_threshold: float = 0.2,
    ) -> VideoAnalysisResult:
        """Validate video, sample frames sequentially, detect objects, and track across frames."""
        if not self._job_lock.acquire(blocking=False):
            raise AiEngineError(
                "Another video analysis job is currently active; concurrent video jobs are disabled."
            )

        t_start = time.perf_counter()
        try:
            metadata = validate_video_file(
                video_path,
                declared_extension=declared_extension,
                config=self._video_config,
            )
            tracker = self._tracker_factory(
                track_high_thresh=confidence_threshold,
                track_low_thresh=low_confidence_threshold,
                new_track_thresh=confidence_threshold,
            )
            run_id = analysis_id or uuid.uuid4()
            frame_results: list[FrameDetectionSummary] = []
            model_name = "unknown"
            model_version = "unknown"

            for frame in iter_sampled_frames(video_path, metadata, self._video_config):
                frame_png = rgb_frame_to_png_bytes(frame.rgb_frame)
                img_res = self._detector.detect(
                    frame_png,
                    declared_extension="png",
                    analysis_id=run_id,
                    confidence_threshold=low_confidence_threshold,
                )
                model_name = img_res.output.model_name
                model_version = img_res.output.model_version

                tracked = tracker.update(
                    img_res.output.observations,
                    frame_index=frame.frame_index,
                    sampled_index=frame.sampled_index,
                    timestamp_seconds=frame.timestamp_seconds,
                )
                frame_results.append(
                    FrameDetectionSummary(
                        frame_index=frame.frame_index,
                        sampled_index=frame.sampled_index,
                        timestamp_seconds=frame.timestamp_seconds,
                        timestamp_formatted=frame.timestamp_formatted,
                        inference_duration_ms=img_res.inference_duration_ms,
                        detections=tracked,
                    )
                )

            total_ms = round((time.perf_counter() - t_start) * 1000.0, 2)
            return VideoAnalysisResult(
                analysis_id=run_id,
                model_name=model_name,
                model_version=model_version,
                video_metadata=metadata,
                sampling_config=self._video_config.model_dump(),
                sampled_frame_count=len(frame_results),
                frame_results=frame_results,
                tracks=tracker.get_track_summaries(),
                processing_duration_ms=total_ms,
                uncertainty_statement=DEFAULT_VIDEO_UNCERTAINTY_STATEMENT,
                human_review_required=True,
            )
        finally:
            self._job_lock.release()
