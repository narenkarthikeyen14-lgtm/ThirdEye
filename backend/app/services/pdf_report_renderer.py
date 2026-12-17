"""Professional ReportLab PDF renderer for ThirdEye forensic investigation reports."""

from __future__ import annotations

import re
from io import BytesIO
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape as xml_escape

from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import (
    HRFlowable,
    Image as RLImage,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

# Color palette: white background, dark navy headings, restrained electric-cyan accents
_NAVY = colors.HexColor("#0F172A")
_SLATE = colors.HexColor("#334155")
_MUTED = colors.HexColor("#64748B")
_CYAN = colors.HexColor("#0099CC")
_BORDER = colors.HexColor("#CBD5E1")
_ROW_ALT = colors.HexColor("#F8FAFC")
_NOTICE_BG = colors.HexColor("#F0F9FF")

_CTRL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_MAX_IMAGE_PIXEL_DIM = 1200


def _register_unicode_font() -> tuple[str, str]:
    """Register a system Unicode TTF font if available, else fall back to Helvetica."""
    candidates = (
        ("ThirdEyeSans", "ThirdEyeSansBold", Path("C:/Windows/Fonts/arial.ttf"), Path("C:/Windows/Fonts/arialbd.ttf")),
        ("ThirdEyeSans", "ThirdEyeSansBold", Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"), Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")),
    )
    for reg_name, bold_name, reg_path, bold_path in candidates:
        if reg_path.is_file() and bold_path.is_file():
            try:
                if reg_name not in pdfmetrics.getRegisteredFontNames():
                    pdfmetrics.registerFont(TTFont(reg_name, str(reg_path)))
                if bold_name not in pdfmetrics.getRegisteredFontNames():
                    pdfmetrics.registerFont(TTFont(bold_name, str(bold_path)))
                return reg_name, bold_name
            except Exception:
                pass
    return "Helvetica", "Helvetica-Bold"


def _safe_xml(value: Any, *, max_len: int = 8000) -> str:
    """Escape XML/HTML characters and strip control characters from untrusted text."""
    if value is None:
        return "—"
    raw = str(value)
    cleaned = _CTRL_CHARS_RE.sub("", raw).strip()
    if not cleaned:
        return "—"
    if len(cleaned) > max_len:
        cleaned = cleaned[:max_len] + "…"
    return xml_escape(cleaned, {'"': "&quot;", "'": "&apos;"})


class _NumberedCanvas(rl_canvas.Canvas):
    """Two-pass canvas rendering 'Page X of Y' and Report ID in footers."""

    def __init__(self, *args: Any, report_code: str = "", **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._saved_page_states: list[dict[str, Any]] = []
        self._report_code = report_code

    def showPage(self) -> None:
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self) -> None:
        total_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self._draw_chrome(total_pages)
            super().showPage()
        super().save()

    def _draw_chrome(self, total_pages: int) -> None:
        page_num = self._pageNumber
        width, height = LETTER
        self.saveState()
        # Header on pages after cover page
        if page_num > 1:
            self.setStrokeColor(_BORDER)
            self.setLineWidth(0.5)
            self.line(54, height - 44, width - 54, height - 44)
            self.setFont("Helvetica", 8)
            self.setFillColor(_MUTED)
            self.drawString(54, height - 38, f"ThirdEye Forensic Investigation Report — {self._report_code}")
            self.drawRightString(width - 54, height - 38, "CONFIDENTIAL / PRELIMINARY REVIEW")

        # Footer on all pages
        self.setStrokeColor(_BORDER)
        self.setLineWidth(0.5)
        self.line(54, 42, width - 54, 42)
        self.setFont("Helvetica", 8)
        self.setFillColor(_MUTED)
        self.drawString(54, 28, f"Report ID: {self._report_code}")
        self.drawRightString(width - 54, 28, f"Page {page_num} of {total_pages}")
        self.restoreState()


def _prepare_embedded_image(
    raw_bytes: bytes,
    *,
    max_width_pt: float = 440.0,
    max_height_pt: float = 260.0,
) -> RLImage | None:
    """Validate and bound-resize an authorized image buffer without touching disk."""
    if not raw_bytes or len(raw_bytes) > 25 * 1024 * 1024:
        return None
    try:
        with PILImage.open(BytesIO(raw_bytes)) as img:
            rgb = img.convert("RGB")
            w, h = rgb.size
            if w <= 0 or h <= 0:
                return None
            if w > _MAX_IMAGE_PIXEL_DIM or h > _MAX_IMAGE_PIXEL_DIM:
                rgb.thumbnail((_MAX_IMAGE_PIXEL_DIM, _MAX_IMAGE_PIXEL_DIM), PILImage.Resampling.LANCZOS)
                w, h = rgb.size
            out = BytesIO()
            rgb.save(out, format="PNG")
            out.seek(0)
            scale = min(max_width_pt / float(w), max_height_pt / float(h), 1.0)
            return RLImage(out, width=w * scale, height=h * scale)
    except Exception:
        return None


def _build_table(
    headers: list[str],
    rows: list[list[Any]],
    *,
    col_widths: list[float] | None = None,
    cell_style: ParagraphStyle,
    header_style: ParagraphStyle,
) -> Table:
    table_data: list[list[Any]] = [
        [Paragraph(_safe_xml(h), header_style) for h in headers]
    ]
    for row in rows:
        table_data.append([Paragraph(_safe_xml(cell), cell_style) for cell in row])

    tbl = Table(table_data, colWidths=col_widths, repeatRows=1)
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), _NAVY),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.4, _BORDER),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, _ROW_ALT]),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return tbl


def render_forensic_report_pdf(
    report_content: dict[str, Any],
    template_metadata: dict[str, Any] | None = None,
    report_metadata: dict[str, Any] | None = None,
    *,
    authorized_images: dict[str, bytes] | None = None,
) -> bytes:
    """Render sanitized, already-authorized report_content into professional PDF bytes."""
    font_reg, font_bold = _register_unicode_font()
    styles = getSampleStyleSheet()

    h1_style = ParagraphStyle(
        "TE_H1",
        parent=styles["Heading1"],
        fontName=font_bold,
        fontSize=14,
        leading=18,
        textColor=_NAVY,
        spaceBefore=12,
        spaceAfter=6,
    )
    cover_title_style = ParagraphStyle(
        "TE_CoverTitle",
        parent=styles["Title"],
        fontName=font_bold,
        fontSize=22,
        leading=28,
        textColor=_NAVY,
        spaceAfter=10,
    )
    body_style = ParagraphStyle(
        "TE_Body",
        parent=styles["Normal"],
        fontName=font_reg,
        fontSize=9.5,
        leading=13.5,
        textColor=_SLATE,
        spaceAfter=6,
    )
    notice_style = ParagraphStyle(
        "TE_Notice",
        parent=body_style,
        fontName=font_reg,
        fontSize=9,
        leading=12.5,
        textColor=_NAVY,
    )
    tbl_header_style = ParagraphStyle(
        "TE_TblHeader",
        parent=body_style,
        fontName=font_bold,
        fontSize=8.5,
        leading=11,
        textColor=colors.white,
    )
    tbl_cell_style = ParagraphStyle(
        "TE_TblCell",
        parent=body_style,
        fontName=font_reg,
        fontSize=8.2,
        leading=11,
        textColor=_SLATE,
    )

    rpt_meta = dict(report_metadata or {})
    tmpl_meta = dict(template_metadata or {})
    case_block = report_content.get("case") or {}

    report_code = str(rpt_meta.get("report_code") or "TE-RPT-0000")
    report_title = str(rpt_meta.get("title") or "Forensic Investigation Report")
    case_code = str(rpt_meta.get("case_code") or case_block.get("case_code") or "—")
    version_num = str(rpt_meta.get("version_number") or 1)
    status_str = str(rpt_meta.get("status") or "DRAFT")
    classification = str(rpt_meta.get("classification") or "Internal Forensic Review")
    generated_at = str(rpt_meta.get("created_at") or "—")
    template_name = str(
        tmpl_meta.get("name") or report_content.get("template_name") or report_content.get("template_id") or "Comprehensive Forensic Report"
    )

    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=LETTER,
        leftMargin=54,
        rightMargin=54,
        topMargin=58,
        bottomMargin=54,
        title=f"{report_title} ({report_code})",
        author="ThirdEye",
        subject=f"Forensic Investigation Report — {case_code} — {template_name}",
    )

    story: list[Any] = []

    # Cover Page
    story.append(Spacer(1, 0.4 * inch))
    story.append(Paragraph("THIRDEYE FORENSIC INTELLIGENCE", ParagraphStyle("TE_Brand", fontName=font_bold, fontSize=10, textColor=_CYAN, spaceAfter=6)))
    story.append(Paragraph(_safe_xml(report_title), cover_title_style))
    story.append(HRFlowable(width="100%", thickness=2, color=_CYAN, spaceBefore=4, spaceAfter=16))

    cover_rows = [
        ["Report ID", report_code],
        ["Case Reference", case_code],
        ["Template", template_name],
        ["Version", f"v{version_num}"],
        ["Approval Status", status_str],
        ["Classification", classification],
        ["Generated At", generated_at],
    ]
    story.append(
        _build_table(
            ["Metadata Field", "Value"],
            cover_rows,
            col_widths=[160, 344],
            cell_style=tbl_cell_style,
            header_style=tbl_header_style,
        )
    )
    story.append(Spacer(1, 0.3 * inch))

    uncertainty = str(
        report_content.get("uncertainty_statement")
        or "Preliminary forensic report. AI-generated observations require qualified human forensic review."
    )
    notice_tbl = Table(
        [[Paragraph(f"<b>Forensic &amp; Uncertainty Notice:</b> {_safe_xml(uncertainty)}", notice_style)]],
        colWidths=[504],
    )
    notice_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), _NOTICE_BG),
                ("BOX", (0, 0), (-1, -1), 0.75, _CYAN),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
            ]
        )
    )
    story.append(notice_tbl)
    story.append(PageBreak())

    # Render ordered sections
    sections = report_content.get("sections") or []
    for sec in sections:
        if not isinstance(sec, dict):
            continue
        sec_key = str(sec.get("key") or "")
        if sec_key == "cover_page":
            continue
        sec_num = sec.get("section_number", "")
        sec_title = str(sec.get("title") or sec_key)
        data = sec.get("data") or {}

        heading = Paragraph(f"{_safe_xml(sec_num)}. {_safe_xml(sec_title)}", h1_style)
        flowables: list[Any] = [heading, HRFlowable(width="100%", thickness=0.6, color=_BORDER, spaceAfter=6)]

        if sec_key == "evidence_register" and isinstance(data.get("items"), list):
            rows = [
                [i.get("evidence_code"), i.get("evidence_type"), i.get("evidence_name"), i.get("mime_type"), i.get("status")]
                for i in data["items"]
            ]
            flowables.append(_build_table(["Code", "Type", "Name", "MIME", "Status"], rows, col_widths=[78, 56, 160, 120, 90], cell_style=tbl_cell_style, header_style=tbl_header_style))
        elif sec_key == "chain_of_custody" and isinstance(data.get("events"), list):
            rows = [
                [e.get("evidence_code"), e.get("event_type"), e.get("description"), e.get("occurred_at")]
                for e in data["events"]
            ]
            flowables.append(_build_table(["Evidence", "Event", "Description", "Timestamp"], rows, col_widths=[80, 100, 204, 120], cell_style=tbl_cell_style, header_style=tbl_header_style))
        elif sec_key in ("crime_scene_image_analysis", "cctv_video_intelligence") and isinstance(data.get("records"), list):
            rows = [
                [r.get("analysis_code"), r.get("inference_mode"), r.get("model_version"), r.get("processing_status"), r.get("review_status")]
                for r in data["records"]
            ]
            flowables.append(Paragraph(f"<i>{_safe_xml(data.get('records')[0].get('preliminary_note', 'Preliminary AI output requiring human review.'))}</i>", body_style))
            flowables.append(_build_table(["Code", "Mode", "Model", "Status", "Review"], rows, col_widths=[84, 130, 70, 100, 120], cell_style=tbl_cell_style, header_style=tbl_header_style))
        elif sec_key == "evidence_correlations" and isinstance(data.get("items"), list):
            rows = [
                [c.get("correlation_code"), c.get("correlation_type"), c.get("source_origin"), c.get("confidence_score"), c.get("rationale")]
                for c in data["items"]
            ]
            flowables.append(Paragraph(f"<i>{_safe_xml(data.get('note', 'Investigative leads only.'))}</i>", body_style))
            flowables.append(_build_table(["Code", "Type", "Origin", "Score", "Rationale"], rows, col_widths=[76, 94, 106, 48, 180], cell_style=tbl_cell_style, header_style=tbl_header_style))
        elif sec_key == "investigation_timeline" and isinstance(data.get("events"), list):
            rows = [
                [e.get("event_timestamp"), e.get("source_type"), e.get("event_type"), e.get("display_summary")]
                for e in data["events"]
            ]
            flowables.append(_build_table(["Timestamp", "Source", "Event", "Summary"], rows, col_widths=[120, 104, 100, 180], cell_style=tbl_cell_style, header_style=tbl_header_style))
        elif sec_key == "fingerprint_examination" and isinstance(data.get("records"), list):
            rows = [
                [fp.get("record_code"), fp.get("category"), fp.get("collection_location"), fp.get("status")]
                for fp in data["records"]
            ]
            flowables.append(_build_table(["Code", "Category", "Location", "Status"], rows, col_widths=[90, 90, 184, 140], cell_style=tbl_cell_style, header_style=tbl_header_style))
        elif sec_key == "dna_records_and_lab_reports" and isinstance(data.get("records"), list):
            rows = [
                [d.get("record_code"), d.get("sample_type"), d.get("laboratory_name"), d.get("report_status")]
                for d in data["records"]
            ]
            flowables.append(_build_table(["Code", "Sample", "Laboratory", "Status"], rows, col_widths=[90, 80, 174, 160], cell_style=tbl_cell_style, header_style=tbl_header_style))
        elif sec_key == "case_insights_and_tasks":
            if isinstance(data.get("tasks"), list) and data["tasks"]:
                rows = [[t.get("task_code"), t.get("title"), t.get("priority"), t.get("status")] for t in data["tasks"]]
                flowables.append(_build_table(["Task", "Title", "Priority", "Status"], rows, col_widths=[84, 230, 90, 100], cell_style=tbl_cell_style, header_style=tbl_header_style))
            if isinstance(data.get("insights"), list) and data["insights"]:
                flowables.append(Spacer(1, 6))
                for ins in data["insights"]:
                    flowables.append(Paragraph(f"• [{_safe_xml(ins.get('source_origin'))}] {_safe_xml(ins.get('category'))}: {_safe_xml(ins.get('uncertainty_statement'))}", body_style))
        elif sec_key == "reviewer_comments_and_approval" and isinstance(data.get("reviews"), list):
            rows = [
                [r.get("review_decision"), r.get("reviewer_id"), r.get("reviewed_at"), r.get("rationale")]
                for r in data["reviews"]
            ]
            flowables.append(_build_table(["Decision", "Reviewer", "Reviewed At", "Rationale"], rows, col_widths=[100, 120, 114, 170], cell_style=tbl_cell_style, header_style=tbl_header_style))
        elif isinstance(data, dict):
            # Narrative or key-value section
            if "text" in data:
                flowables.append(Paragraph(_safe_xml(data["text"]), body_style))
            elif "summary_text" in data:
                flowables.append(Paragraph(_safe_xml(data["summary_text"]), body_style))
            elif "statement" in data:
                flowables.append(Paragraph(_safe_xml(data["statement"]), body_style))
            else:
                kv_rows = [[k.replace("_", " ").title(), str(v)] for k, v in data.items() if k != "image_refs"]
                if kv_rows:
                    flowables.append(_build_table(["Field", "Details"], kv_rows, col_widths=[160, 344], cell_style=tbl_cell_style, header_style=tbl_header_style))

        # Optional explicitly authorized image derivative embedding (never arbitrary paths)
        if authorized_images and isinstance(data, dict) and isinstance(data.get("image_refs"), list):
            for ref in data["image_refs"]:
                ref_id = str(ref.get("id") or "") if isinstance(ref, dict) else str(ref)
                if ref_id in authorized_images:
                    rl_img = _prepare_embedded_image(authorized_images[ref_id])
                    if rl_img is not None:
                        flowables.append(Spacer(1, 6))
                        flowables.append(rl_img)
                    else:
                        flowables.append(Paragraph("<i>[Authorized derivative image unavailable or invalid]</i>", body_style))

        flowables.append(Spacer(1, 10))
        if len(flowables) <= 4:
            story.append(KeepTogether(flowables))
        else:
            story.extend(flowables)

    doc.build(
        story,
        canvasmaker=lambda *args, **kwargs: _NumberedCanvas(*args, report_code=report_code, **kwargs),
    )
    return buf.getvalue()
