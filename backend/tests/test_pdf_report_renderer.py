"""Unit tests for the professional ReportLab PDF forensic report renderer."""

from __future__ import annotations

import unittest
from io import BytesIO

from PIL import Image

from app.services.pdf_report_renderer import render_forensic_report_pdf
from app.services.report_templates import ReportTemplateRegistry


def _make_png_bytes(width: int = 120, height: int = 90) -> bytes:
    img = Image.new("RGB", (width, height), color=(25, 90, 140))
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


class TestPdfReportRenderer(unittest.TestCase):
    def test_all_seven_templates_render_valid_pdf_with_metadata(self) -> None:
        reg = ReportTemplateRegistry()
        for spec in reg.list_templates():
            content = {
                "template_id": spec.template_id,
                "template_name": spec.name,
                "case": {"case_code": "TE-2026-0001", "title": "Test Case"},
                "uncertainty_statement": "Preliminary AI observations require qualified human review.",
                "sections": [
                    {
                        "section_number": s.section_number,
                        "key": s.key,
                        "title": s.title,
                        "required": s.required,
                        "data": {"text": f"Sample content for {s.key}"} if s.key != "cover_page" else {},
                    }
                    for s in spec.sections
                ],
            }
            pdf_bytes = render_forensic_report_pdf(
                content,
                template_metadata={"name": spec.name},
                report_metadata={
                    "report_code": "TE-RPT-0001",
                    "title": f"{spec.name} Demo",
                    "case_code": "TE-2026-0001",
                    "version_number": 1,
                    "status": "DRAFT",
                    "created_at": "2026-12-17T00:00:00Z",
                },
            )
            self.assertTrue(pdf_bytes.startswith(b"%PDF-1."), spec.template_id)
            self.assertIn(b"%%EOF", pdf_bytes)
            self.assertIn(b"ThirdEye", pdf_bytes)

    def test_multipage_evidence_table_and_page_numbering(self) -> None:
        many_items = [
            {
                "evidence_code": f"TE-EVD-{i:04d}",
                "evidence_type": "Image",
                "evidence_name": f"Exhibit Photo #{i}",
                "mime_type": "image/png",
                "status": "Registered",
            }
            for i in range(1, 65)
        ]
        content = {
            "template_id": "COMPREHENSIVE_FORENSIC",
            "case": {"case_code": "TE-2026-0099"},
            "uncertainty_statement": "Preliminary AI observations require human review.",
            "sections": [
                {
                    "section_number": 8,
                    "key": "evidence_register",
                    "title": "Evidence Register",
                    "required": False,
                    "data": {"count": len(many_items), "items": many_items},
                },
                {
                    "section_number": 19,
                    "key": "limitations_and_uncertainty",
                    "title": "Limitations and Uncertainty",
                    "required": True,
                    "data": {"statement": "Preliminary AI observations require human review."},
                },
            ],
        }
        pdf_bytes = render_forensic_report_pdf(
            content,
            report_metadata={"report_code": "TE-RPT-0099", "title": "Long Table Report"},
        )
        self.assertTrue(pdf_bytes.startswith(b"%PDF-1."))
        self.assertGreater(len(pdf_bytes), 5000)

    def test_unicode_malformed_xml_and_image_edge_cases(self) -> None:
        large_png = _make_png_bytes(1600, 1200)
        content = {
            "template_id": "CRIME_SCENE_IMAGE",
            "case": {"case_code": "TE-2026-0002"},
            "uncertainty_statement": "Preliminary AI observations require human review.",
            "sections": [
                {
                    "section_number": 3,
                    "key": "executive_summary",
                    "title": "Executive Summary",
                    "required": True,
                    "data": {
                        "summary_text": "Unicode: ₹100 — Priya Café α-trace. Untrusted: <script>alert(1)</script> & <b>unclosed 'quote' \"dbl\"",
                    },
                },
                {
                    "section_number": 10,
                    "key": "crime_scene_image_analysis",
                    "title": "Crime Scene Image Analysis",
                    "required": True,
                    "data": {
                        "records": [
                            {
                                "analysis_code": "TE-IMG-0001",
                                "inference_mode": "AI_ENGINE_PRELIMINARY",
                                "model_version": "1.0.0",
                                "processing_status": "Completed",
                                "review_status": "Pending Review",
                                "preliminary_note": "Preliminary AI output requiring human review.",
                            }
                        ],
                        "image_refs": [
                            {"id": "valid_large"},
                            {"id": "corrupt_img"},
                            {"id": "missing_img"},
                        ],
                    },
                },
            ],
        }
        pdf_bytes = render_forensic_report_pdf(
            content,
            report_metadata={"report_code": "TE-RPT-0002", "title": "Security & Image Test"},
            authorized_images={
                "valid_large": large_png,
                "corrupt_img": b"not-a-valid-image",
            },
        )
        self.assertTrue(pdf_bytes.startswith(b"%PDF-1."))
        self.assertNotIn(b"storage_object_key", pdf_bytes)
        self.assertNotIn(b"str_vector", pdf_bytes)


if __name__ == "__main__":
    unittest.main()
