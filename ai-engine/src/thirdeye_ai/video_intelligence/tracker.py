"""MIT-aligned ByteTrack multi-object visual tracker for temporary frame associations.

Based on the ByteTrack two-stage association algorithm (FoundationVision/ByteTrack,
MIT License): high-confidence detections are matched first to tracked/lost tracks,
followed by low-confidence detections matched to remaining active tracks.

IMPORTANT: Temporary tracking IDs represent visual bounding-box associations only.
They never represent real-world identities, facial recognition, or biometrics.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field

from thirdeye_ai.core.validation import BoundingBox, DetectionObservation

TrackStatus = Literal["ACTIVE", "LOST", "TERMINATED"]


class TrackPoint(BaseModel):
    """Single timestamped bounding-box observation along a temporary visual track."""

    model_config = ConfigDict(extra="forbid")

    frame_index: int = Field(..., ge=0)
    sampled_index: int = Field(..., ge=0)
    timestamp_seconds: float = Field(..., ge=0.0)
    detection_class: str = Field(..., min_length=1, max_length=120)
    confidence: float = Field(..., ge=0.0, le=1.0)
    bbox: BoundingBox


class TrackedObservation(BaseModel):
    """Frame-level detection linked to a temporary visual tracking ID."""

    model_config = ConfigDict(extra="forbid")

    track_id: int = Field(..., ge=1)
    detection_class: str = Field(..., min_length=1, max_length=120)
    confidence: float = Field(..., ge=0.0, le=1.0)
    bbox: BoundingBox
    track_note: str = (
        "Temporary visual track association only; not a real-world or biometric identity."
    )


class TrackSummary(BaseModel):
    """Summary and trajectory history of a single temporary visual track."""

    model_config = ConfigDict(extra="forbid")

    track_id: int = Field(..., ge=1)
    primary_class: str = Field(..., min_length=1, max_length=120)
    status: TrackStatus
    start_timestamp_seconds: float = Field(..., ge=0.0)
    end_timestamp_seconds: float = Field(..., ge=0.0)
    hit_count: int = Field(..., ge=1)
    max_confidence: float = Field(..., ge=0.0, le=1.0)
    mean_confidence: float = Field(..., ge=0.0, le=1.0)
    trajectory: list[TrackPoint] = Field(default_factory=list)


def compute_iou(a: BoundingBox, b: BoundingBox) -> float:
    """Compute Intersection-over-Union between two pixel-space bounding boxes."""
    ix1 = max(a.x1, b.x1)
    iy1 = max(a.y1, b.y1)
    ix2 = min(a.x2, b.x2)
    iy2 = min(a.y2, b.y2)
    inter_w = max(0.0, ix2 - ix1)
    inter_h = max(0.0, iy2 - iy1)
    inter_area = inter_w * inter_h
    if inter_area <= 0.0:
        return 0.0
    area_a = (a.x2 - a.x1) * (a.y2 - a.y1)
    area_b = (b.x2 - b.x1) * (b.y2 - b.y1)
    union = area_a + area_b - inter_area
    return inter_area / union if union > 0.0 else 0.0


def _linear_assignment_greedy_iou(
    tracks: list[_InternalTrack],
    detections: list[DetectionObservation],
    *,
    iou_threshold: float,
) -> tuple[list[tuple[int, int]], list[int], list[int]]:
    """Associate tracks and detections by descending IoU above iou_threshold."""
    if not tracks or not detections:
        return [], list(range(len(tracks))), list(range(len(detections)))

    candidates: list[tuple[float, int, int]] = []
    for t_idx, trk in enumerate(tracks):
        pred_box = trk.predicted_bbox()
        for d_idx, det in enumerate(detections):
            if trk.primary_class != det.detection_class:
                continue
            iou = compute_iou(pred_box, det.bbox)
            if iou >= iou_threshold:
                candidates.append((iou, t_idx, d_idx))

    candidates.sort(key=lambda item: item[0], reverse=True)
    matched_t: set[int] = set()
    matched_d: set[int] = set()
    matches: list[tuple[int, int]] = []

    for _, t_idx, d_idx in candidates:
        if t_idx in matched_t or d_idx in matched_d:
            continue
        matched_t.add(t_idx)
        matched_d.add(d_idx)
        matches.append((t_idx, d_idx))

    unmatched_tracks = [i for i in range(len(tracks)) if i not in matched_t]
    unmatched_dets = [i for i in range(len(detections)) if i not in matched_d]
    return matches, unmatched_tracks, unmatched_dets


@dataclass
class _InternalTrack:
    track_id: int
    primary_class: str
    start_timestamp: float
    end_timestamp: float
    last_bbox: BoundingBox
    velocity_xy: tuple[float, float] = (0.0, 0.0)
    lost_frames: int = 0
    status: TrackStatus = "ACTIVE"
    trajectory: list[TrackPoint] = field(default_factory=list)

    def predicted_bbox(self) -> BoundingBox:
        """Constant-velocity linear prediction for the next sampled frame."""
        vx, vy = self.velocity_xy
        # Damping during lost frames prevents runaway drift
        damping = 0.5 ** self.lost_frames if self.lost_frames > 0 else 1.0
        dx = vx * damping
        dy = vy * damping
        nx1 = max(0.0, self.last_bbox.x1 + dx)
        ny1 = max(0.0, self.last_bbox.y1 + dy)
        nx2 = max(nx1 + 1.0, self.last_bbox.x2 + dx)
        ny2 = max(ny1 + 1.0, self.last_bbox.y2 + dy)
        return BoundingBox(x1=nx1, y1=ny1, x2=nx2, y2=ny2)

    def update(
        self,
        det: DetectionObservation,
        *,
        frame_index: int,
        sampled_index: int,
        timestamp_seconds: float,
    ) -> None:
        prev_cx = (self.last_bbox.x1 + self.last_bbox.x2) / 2.0
        prev_cy = (self.last_bbox.y1 + self.last_bbox.y2) / 2.0
        new_cx = (det.bbox.x1 + det.bbox.x2) / 2.0
        new_cy = (det.bbox.y1 + det.bbox.y2) / 2.0

        self.velocity_xy = (
            0.7 * (new_cx - prev_cx) + 0.3 * self.velocity_xy[0],
            0.7 * (new_cy - prev_cy) + 0.3 * self.velocity_xy[1],
        )
        self.last_bbox = det.bbox
        self.end_timestamp = timestamp_seconds
        self.lost_frames = 0
        self.status = "ACTIVE"
        self.trajectory.append(
            TrackPoint(
                frame_index=frame_index,
                sampled_index=sampled_index,
                timestamp_seconds=timestamp_seconds,
                detection_class=det.detection_class,
                confidence=det.confidence,
                bbox=det.bbox,
            )
        )


class ByteTracker:
    """Two-stage ByteTrack multi-object visual tracker for sampled CCTV frames."""

    def __init__(
        self,
        *,
        track_high_thresh: float = 0.5,
        track_low_thresh: float = 0.2,
        new_track_thresh: float = 0.5,
        match_thresh: float = 0.3,
        low_match_thresh: float = 0.2,
        max_lost_frames: int = 3,
    ) -> None:
        if not (0.0 <= track_low_thresh <= track_high_thresh <= 1.0):
            raise ValueError("Invalid ByteTrack confidence thresholds.")
        if max_lost_frames < 0:
            raise ValueError("max_lost_frames must be >= 0.")

        self.track_high_thresh = track_high_thresh
        self.track_low_thresh = track_low_thresh
        self.new_track_thresh = new_track_thresh
        self.match_thresh = match_thresh
        self.low_match_thresh = low_match_thresh
        self.max_lost_frames = max_lost_frames

        self._next_id = 1
        self._active_or_lost: list[_InternalTrack] = []
        self._terminated: list[_InternalTrack] = []

    def update(
        self,
        detections: list[DetectionObservation],
        *,
        frame_index: int,
        sampled_index: int,
        timestamp_seconds: float,
    ) -> list[TrackedObservation]:
        """Associate current frame detections with existing or new temporary tracks."""
        high_dets = [d for d in detections if d.confidence >= self.track_high_thresh]
        low_dets = [
            d
            for d in detections
            if self.track_low_thresh <= d.confidence < self.track_high_thresh
        ]

        # Stage 1: Match high-confidence detections against active + lost tracks
        pool_stage1 = list(self._active_or_lost)
        matches1, unmatched_t1, unmatched_d1 = _linear_assignment_greedy_iou(
            pool_stage1, high_dets, iou_threshold=self.match_thresh
        )

        frame_outputs: list[TrackedObservation] = []
        updated_tracks: set[int] = set()

        for t_idx, d_idx in matches1:
            trk = pool_stage1[t_idx]
            det = high_dets[d_idx]
            trk.update(
                det,
                frame_index=frame_index,
                sampled_index=sampled_index,
                timestamp_seconds=timestamp_seconds,
            )
            updated_tracks.add(trk.track_id)
            frame_outputs.append(
                TrackedObservation(
                    track_id=trk.track_id,
                    detection_class=det.detection_class,
                    confidence=det.confidence,
                    bbox=det.bbox,
                )
            )

        # Stage 2: Match low-confidence detections against remaining ACTIVE tracks only
        remaining_active = [
            pool_stage1[i]
            for i in unmatched_t1
            if pool_stage1[i].status == "ACTIVE"
        ]
        matches2, _, _ = _linear_assignment_greedy_iou(
            remaining_active, low_dets, iou_threshold=self.low_match_thresh
        )
        for t_idx, d_idx in matches2:
            trk = remaining_active[t_idx]
            det = low_dets[d_idx]
            trk.update(
                det,
                frame_index=frame_index,
                sampled_index=sampled_index,
                timestamp_seconds=timestamp_seconds,
            )
            updated_tracks.add(trk.track_id)
            frame_outputs.append(
                TrackedObservation(
                    track_id=trk.track_id,
                    detection_class=det.detection_class,
                    confidence=det.confidence,
                    bbox=det.bbox,
                )
            )

        # Mark unmatched tracks as LOST or TERMINATED
        still_alive: list[_InternalTrack] = []
        for trk in self._active_or_lost:
            if trk.track_id in updated_tracks:
                still_alive.append(trk)
                continue
            trk.lost_frames += 1
            if trk.lost_frames > self.max_lost_frames:
                trk.status = "TERMINATED"
                self._terminated.append(trk)
            else:
                trk.status = "LOST"
                still_alive.append(trk)

        # Initialize new temporary tracks from remaining high-confidence detections
        for d_idx in unmatched_d1:
            det = high_dets[d_idx]
            if det.confidence < self.new_track_thresh:
                continue
            new_trk = _InternalTrack(
                track_id=self._next_id,
                primary_class=det.detection_class,
                start_timestamp=timestamp_seconds,
                end_timestamp=timestamp_seconds,
                last_bbox=det.bbox,
                trajectory=[
                    TrackPoint(
                        frame_index=frame_index,
                        sampled_index=sampled_index,
                        timestamp_seconds=timestamp_seconds,
                        detection_class=det.detection_class,
                        confidence=det.confidence,
                        bbox=det.bbox,
                    )
                ],
            )
            self._next_id += 1
            still_alive.append(new_trk)
            frame_outputs.append(
                TrackedObservation(
                    track_id=new_trk.track_id,
                    detection_class=det.detection_class,
                    confidence=det.confidence,
                    bbox=det.bbox,
                )
            )

        self._active_or_lost = still_alive
        return frame_outputs

    def get_track_summaries(self) -> list[TrackSummary]:
        """Return chronological summaries of all active, lost, and terminated tracks."""
        all_tracks = sorted(
            self._terminated + self._active_or_lost,
            key=lambda t: t.track_id,
        )
        summaries: list[TrackSummary] = []
        for trk in all_tracks:
            confs = [pt.confidence for pt in trk.trajectory]
            summaries.append(
                TrackSummary(
                    track_id=trk.track_id,
                    primary_class=trk.primary_class,
                    status=trk.status,
                    start_timestamp_seconds=trk.start_timestamp,
                    end_timestamp_seconds=trk.end_timestamp,
                    hit_count=len(trk.trajectory),
                    max_confidence=round(max(confs), 4),
                    mean_confidence=round(float(np.mean(confs)), 4),
                    trajectory=list(trk.trajectory),
                )
            )
        return summaries
