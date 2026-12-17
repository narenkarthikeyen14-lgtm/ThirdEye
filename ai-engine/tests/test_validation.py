"""Unit tests for structured AI output Pydantic validation."""

from __future__ import annotations

import unittest
import uuid

from pydantic import ValidationError

from thirdeye_ai.core.validation import (
    AnalysisOutputPayload,
    BoundingBox,
    DetectionObservation,
)


class TestValidationSchemas(unittest.TestCase):
    def test_valid_preliminary_output_accepted(self) -> None:
        payload = AnalysisOutputPayload(
            analysis_id=uuid.uuid4(),
            model_name="mock-detector",
            model_version="0.1.0",
            inference_mode="SIMULATED_DEMO",
            task_type="IMAGE_OBJECT_DETECTION",
            observations=[
                DetectionObservation(
                    detection_class="bag",
                    confidence=0.82,
                    bbox=BoundingBox(x1=10.0, y1=20.0, x2=110.0, y2=140.0),
                )
            ],
            processing_metadata={"device": "cpu"},
            uncertainty_statement="Uncalibrated preliminary score; requires human verification.",
        )
        self.assertTrue(payload.human_review_required)
        self.assertEqual(payload.observations[0].bbox.width, 100.0)

    def test_invalid_confidence_and_bbox_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            BoundingBox(x1=50.0, y1=10.0, x2=50.0, y2=40.0)

        with self.assertRaises(ValidationError):
            DetectionObservation(
                detection_class="object",
                confidence=1.5,
                bbox=BoundingBox(x1=0.0, y1=0.0, x2=10.0, y2=10.0),
            )

        with self.assertRaises(ValidationError):
            DetectionObservation(
                detection_class="object",
                confidence=-0.1,
                bbox=BoundingBox(x1=0.0, y1=0.0, x2=10.0, y2=10.0),
            )

    def test_missing_or_conclusive_uncertainty_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            AnalysisOutputPayload(
                analysis_id=uuid.uuid4(),
                model_name="mock",
                model_version="0.1.0",
                inference_mode="SIMULATED_DEMO",
                task_type="IMAGE_OBJECT_DETECTION",
                uncertainty_statement="short",
            )

        with self.assertRaises(ValidationError):
            AnalysisOutputPayload(
                analysis_id=uuid.uuid4(),
                model_name="mock",
                model_version="0.1.0",
                inference_mode="SIMULATED_DEMO",
                task_type="IMAGE_OBJECT_DETECTION",
                uncertainty_statement="This proves the suspect is guilty beyond doubt.",
            )


if __name__ == "__main__":
    unittest.main()
