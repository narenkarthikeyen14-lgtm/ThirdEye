"""Unit tests for ReportTemplateRegistry and InvestigatorSectionsInput."""

from __future__ import annotations

import unittest

from pydantic import ValidationError

from app.schemas.insights_reports import InvestigatorSectionsInput
from app.services.report_templates import (
    ReportTemplateRegistry,
    ReportTemplateValidationError,
)

EXPECTED_TEMPLATE_IDS = (
    "COMPREHENSIVE_FORENSIC",
    "CRIME_SCENE_IMAGE",
    "CCTV_VIDEO_INTELLIGENCE",
    "EVIDENCE_AUTHENTICITY",
    "FINGERPRINT_EXAMINATION",
    "DNA_LAB_SUMMARY",
    "CORRELATION_INVESTIGATION_SUMMARY",
)


class TestReportTemplatesUnit(unittest.TestCase):
    def test_all_seven_templates_registered_and_ordered(self) -> None:
        reg = ReportTemplateRegistry()
        specs = reg.list_templates()
        self.assertEqual(len(specs), 7)
        self.assertEqual([s.template_id for s in specs], list(EXPECTED_TEMPLATE_IDS))

        comp = reg.validate("COMPREHENSIVE_FORENSIC")
        self.assertEqual(len(comp.sections), 22)
        nums = [s.section_number for s in comp.sections]
        self.assertEqual(nums, list(range(1, 23)))

        for tid in EXPECTED_TEMPLATE_IDS:
            spec = reg.validate(tid)
            sec_nums = [s.section_number for s in spec.sections]
            self.assertEqual(sec_nums, sorted(sec_nums))
            keys = {s.key for s in spec.sections}
            self.assertIn("cover_page", keys)
            self.assertIn("limitations_and_uncertainty", keys)

    def test_invalid_template_rejected(self) -> None:
        reg = ReportTemplateRegistry()
        with self.assertRaises(ReportTemplateValidationError):
            reg.validate("NONEXISTENT_TEMPLATE")

    def test_investigator_sections_rejects_guilt_claims(self) -> None:
        valid = InvestigatorSectionsInput(
            executive_summary="Preliminary summary of collected digital items.",
            investigator_observations="Observed timestamp offset of +2 seconds.",
        )
        self.assertEqual(valid.executive_summary, "Preliminary summary of collected digital items.")

        with self.assertRaises(ValidationError):
            InvestigatorSectionsInput(
                conclusion_and_recommendations="Suspect is proven guilty."
            )


if __name__ == "__main__":
    unittest.main()
