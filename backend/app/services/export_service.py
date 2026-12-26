import asyncio
import base64
import binascii
import io
import re
from collections.abc import Mapping
from pathlib import Path
from urllib.parse import urlparse
from xml.sax.saxutils import escape

import httpx
from app.core.config import settings
from docx import Document
from docx.shared import Inches
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import (
    Image as PDFImage,
    ListFlowable,
    ListItem,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


_PUNCTUATION = str.maketrans(
    {
        "\u2010": "-",
        "\u2011": "-",
        "\u2012": "-",
        "\u2013": "-",
        "\u2014": "--",
        "\u2212": "-",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2026": "...",
    }
)


def _clean_text(text: str) -> str:
    """Normalize punctuation without losing Unicode in the DOCX output."""
    cleaned = str(text or "").translate(_PUNCTUATION)
    return re.sub(r"[*_`#]", "", cleaned).strip()


def _pdf_safe_text(text: str) -> str:
    """Keep text printable with ReportLab's built-in Helvetica fonts."""
    return _clean_text(text).encode("latin-1", errors="replace").decode("latin-1")


def _paragraph(text: str, style: ParagraphStyle) -> Paragraph:
    # Escape plain content before passing it into ReportLab's XML parser.
    return Paragraph(escape(_pdf_safe_text(text)), style)


def _as_dict(value):
    """Recursively convert Pydantic models and mappings to plain Python values."""
    model_dump = getattr(value, "model_dump", None)
    if callable(model_dump):
        return _as_dict(model_dump())
    legacy_dict = getattr(value, "dict", None)
    if callable(legacy_dict):
        return _as_dict(legacy_dict())
    if isinstance(value, Mapping):
        return {key: _as_dict(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_as_dict(item) for item in value]
    return value


def _draft_data(assignment: dict) -> dict:
    draft = assignment.get("draft_json")
    if isinstance(draft, dict):
        return draft
    return assignment if "sections" in assignment else {}


def _author_name(assignment: dict, draft: dict) -> str:
    author = str(draft.get("author") or assignment.get("author") or "").strip()
    if author:
        return author
    try:
        from app.repositories.google_token_repository import google_token_repository

        profile = google_token_repository.get() or {}
        return str(profile.get("profile_name") or "").strip()
    except Exception:
        return ""


def render_chart(chart: dict) -> io.BytesIO:
    chart = _as_dict(chart)
    figure = Figure(figsize=(8, 4.5), dpi=180, facecolor="white")
    FigureCanvasAgg(figure)
    axis = figure.subplots()
    kind = chart.get("type")
    labels, values = chart.get("labels", []), chart.get("data", [])
    if len(labels) != len(values) or kind not in {"bar", "line", "pie", "doughnut"}:
        return io.BytesIO()
    palette = ["#7065df", "#62b591", "#e5aa67", "#67a8c5", "#c47a9a", "#9b91df"]
    labels = [_clean_text(label) for label in labels]
    if kind == "bar":
        axis.bar(labels, values, color=palette[: len(values)])
    elif kind == "line":
        axis.plot(labels, values, marker="o", color="#7065df")
    elif kind == "pie":
        axis.pie(values, labels=labels, autopct="%1.1f%%", colors=palette[: len(values)])
    else:
        axis.pie(
            values,
            labels=labels,
            autopct="%1.1f%%",
            colors=palette[: len(values)],
            wedgeprops={"width": 0.42},
        )
    axis.set_title(_clean_text(chart.get("title", "")))
    if kind in {"bar", "line"}:
        axis.set_ylabel(_clean_text(chart.get("dataset_label", "")))
    output = io.BytesIO()
    figure.savefig(output, format="png", dpi=180, bbox_inches="tight")
    output.seek(0)
    return output


async def download_image(url: str, local_path: str = "") -> io.BytesIO | None:
    if local_path:
        try:
            candidate = Path(local_path).resolve()
            if candidate.is_file() and candidate.stat().st_size <= 10 * 1024 * 1024:
                return io.BytesIO(candidate.read_bytes())
        except (OSError, ValueError):
            pass
    if url.startswith("data:"):
        try:
            header, encoded = url.split(",", 1)
            mime_type = header[5:].split(";", 1)[0].lower()
            if mime_type not in {"image/png", "image/jpeg", "image/gif"} or ";base64" not in header:
                return None
            if len(encoded) > 4 * 1024 * 1024:
                return None
            content = base64.b64decode(encoded, validate=True)
            if content and len(content) <= 3 * 1024 * 1024:
                return io.BytesIO(content)
        except (ValueError, binascii.Error):
            return None
        return None
    if not url or urlparse(url).scheme != "https":
        return None
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(8), follow_redirects=True) as client:
            async with client.stream("GET", url) as response:
                response.raise_for_status()
                if not response.headers.get("content-type", "").startswith("image/"):
                    return None
                content = bytearray()
                async for chunk in response.aiter_bytes():
                    content.extend(chunk)
                    if len(content) > 10 * 1024 * 1024:
                        return None
        return io.BytesIO(content)
    except (httpx.HTTPError, ValueError):
        return None


def _metadata(assignment: dict) -> str:
    parts = [assignment.get("course", "")]
    if assignment.get("due_date"):
        parts.append(f"Due {assignment['due_date']}")
    return " | ".join(_clean_text(part) for part in parts if part)


def _docx_text(text: str) -> str:
    # Keep the former lightweight Markdown cleanup for ordinary body text.
    return _clean_text(text)


_LEAKED_METADATA_LINE = re.compile(r"^\s*(?:Course link|Classroom assignment|Google Drive material)\s*:.*$", re.I)


def _section_text(text: str) -> str:
    return "\n".join(line for line in str(text or "").splitlines() if not _LEAKED_METADATA_LINE.match(line)).strip()


async def _chart_buffer(chart: dict) -> tuple[io.BytesIO | None, bool]:
    chart = _as_dict(chart)
    image_path = str(chart.get("image_path") or chart.get("path") or "")
    image_url = str(chart.get("image_url") or chart.get("url") or "")
    if image_path or image_url:
        return await download_image(image_url, image_path), True
    if chart.get("type") in {"bar", "line", "pie", "doughnut"}:
        return await asyncio.to_thread(render_chart, chart), False
    return None, False


async def build_docx(assignment: dict) -> bytes:
    assignment = _as_dict(assignment)
    document = Document()
    draft = _draft_data(assignment)
    document.core_properties.author = _clean_text(_author_name(assignment, draft))
    document.add_heading(_docx_text(assignment.get("title", "Assignment")), 0)
    metadata = _metadata(assignment)
    if metadata:
        document.add_paragraph(metadata)
    for section in draft.get("sections", []):
        document.add_heading(_docx_text(section.get("heading", "Section")), level=1)
        document.add_paragraph(_docx_text(_section_text(section.get("body", ""))))
        chart = section.get("chart")
        if chart:
            buffer, image_chart = await _chart_buffer(chart)
            if buffer and buffer.getbuffer().nbytes:
                try:
                    document.add_picture(buffer, width=Inches(6))
                    caption = chart.get("caption") or chart.get("title")
                    if image_chart and caption:
                        document.add_paragraph(_docx_text(caption), style="Caption")
                except Exception:
                    pass
        image = section.get("image") or {}
        buffer = await download_image(image.get("url", ""), image.get("path", ""))
        if buffer:
            try:
                document.add_picture(buffer, width=Inches(5.8))
                if image.get("caption"):
                    document.add_paragraph(_docx_text(image["caption"]), style="Caption")
            except Exception:
                pass
        table_data = _table_data(section.get("table"))
        if table_data:
            table = document.add_table(rows=0, cols=len(table_data[0]))
            for row in table_data:
                cells = table.add_row().cells
                for cell, value in zip(cells, row):
                    cell.text = _docx_text(value)
    references = draft.get("references", [])
    if references:
        document.add_heading("References", level=1)
        for reference in references:
            citation = reference.get("citation") or reference.get("title", "")
            document.add_paragraph(_docx_text(citation), style="List Number")
    output = io.BytesIO()
    document.save(output)
    return output.getvalue()


def _table_data(data) -> list[list[str]]:
    if not data:
        return []
    if isinstance(data, dict):
        rows = ([data["headers"]] if data.get("headers") else []) + data.get("rows", [])
    elif isinstance(data, list):
        rows = data
    else:
        return []
    return [[_clean_text(cell) for cell in row] for row in rows if isinstance(row, (list, tuple))]


def _body_flowables(text: str, body_style: ParagraphStyle, bullet_style: ParagraphStyle) -> list:
    result = []
    lines = (text or "").splitlines()
    paragraph_lines = []
    bullet_items = []

    def flush_paragraph():
        if paragraph_lines:
            content = "<br/>".join(escape(_pdf_safe_text(line)) for line in paragraph_lines)
            result.append(Paragraph(content, body_style))
            result.append(Spacer(1, 6))
            paragraph_lines.clear()

    def flush_bullets():
        if bullet_items:
            items = [ListItem(_paragraph(item, bullet_style), leftIndent=12) for item in bullet_items]
            result.append(ListFlowable(items, bulletType="bullet", leftIndent=18, bulletFontName="Helvetica"))
            result.append(Spacer(1, 6))
            bullet_items.clear()

    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            flush_paragraph()
            flush_bullets()
            continue
        match = re.match(r"^(?:[-*+]\s+|\d+[.)]\s+)(.*)$", line)
        if match:
            flush_paragraph()
            bullet_items.append(match.group(1))
        else:
            flush_bullets()
            paragraph_lines.append(line)
    flush_paragraph()
    flush_bullets()
    return result


def _scaled_image(buffer: io.BytesIO, max_width: float, max_height: float) -> PDFImage:
    buffer.seek(0)
    image = PDFImage(buffer)
    scale = min(max_width / image.imageWidth, max_height / image.imageHeight, 1.0)
    image.drawWidth = image.imageWidth * scale
    image.drawHeight = image.imageHeight * scale
    image.hAlign = "CENTER"
    return image


def _invariant_canvasmaker(*args, **kwargs):
    # Platypus passes invariant=None explicitly, which would override a partial's default.
    from reportlab.pdfgen.canvas import Canvas

    kwargs["invariant"] = 1
    return Canvas(*args, **kwargs)


def _pdf_table(data: list[list[str]], width: float, styles: dict) -> Table | None:
    if not data:
        return None
    columns = max(len(row) for row in data)
    normalized = [row + [""] * (columns - len(row)) for row in data]
    cell_style = styles["TableCell"]
    cells = [[_paragraph(value, cell_style) for value in row] for row in normalized]
    table = Table(cells, colWidths=[width / columns] * columns, repeatRows=1, hAlign="LEFT")
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eeeeF5")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#25233a")),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#c9c7d6")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    return table


async def build_pdf(assignment: dict) -> bytes:
    assignment = _as_dict(assignment)
    output = io.BytesIO()
    doc = SimpleDocTemplate(
        output,
        pagesize=letter,
        leftMargin=72,
        rightMargin=72,
        topMargin=72,
        bottomMargin=72,
        title=_pdf_safe_text(assignment.get("title", "Assignment")),
        author=_pdf_safe_text(_author_name(assignment, _draft_data(assignment))),
    )
    base = getSampleStyleSheet()
    styles = {
        "Title": ParagraphStyle("ExportTitle", parent=base["Title"], alignment=TA_CENTER, spaceAfter=12),
        "Metadata": ParagraphStyle("ExportMetadata", parent=base["Normal"], textColor=colors.HexColor("#666666"), spaceAfter=14),
        "Heading": ParagraphStyle("ExportHeading", parent=base["Heading2"], spaceBefore=10, spaceAfter=6, keepWithNext=True),
        "Body": ParagraphStyle("ExportBody", parent=base["BodyText"], leading=15, spaceAfter=3, splitLongWords=1),
        "Bullet": ParagraphStyle("ExportBullet", parent=base["BodyText"], leading=14, splitLongWords=1),
        "Caption": ParagraphStyle("ExportCaption", parent=base["Italic"], fontSize=9, textColor=colors.HexColor("#666666"), alignment=TA_CENTER, spaceAfter=8),
        "TableCell": ParagraphStyle("ExportTableCell", parent=base["BodyText"], fontSize=8, leading=10, splitLongWords=1),
    }
    story = [_paragraph(assignment.get("title", "Assignment"), styles["Title"])]
    metadata = _metadata(assignment)
    if metadata:
        story.append(_paragraph(metadata, styles["Metadata"]))

    draft = _draft_data(assignment)
    for section in draft.get("sections", []):
        story.append(_paragraph(section.get("heading", "Section"), styles["Heading"]))
        story.extend(_body_flowables(_section_text(section.get("body", "")), styles["Body"], styles["Bullet"]))

        table = _pdf_table(_table_data(section.get("table")), doc.width, styles)
        if table:
            story.extend([table, Spacer(1, 10)])

        chart = section.get("chart")
        if chart:
            buffer, image_chart = await _chart_buffer(chart)
            if buffer and buffer.getbuffer().nbytes:
                try:
                    story.extend([_scaled_image(buffer, doc.width, doc.height * 0.65), Spacer(1, 10)])
                    caption = chart.get("caption") or chart.get("title")
                    if image_chart and caption:
                        story.extend([_paragraph(caption, styles["Caption"]), Spacer(1, 5)])
                except Exception:
                    pass

        image_data = section.get("image") or {}
        buffer = await download_image(image_data.get("url", ""), image_data.get("path", ""))
        if buffer:
            try:
                story.append(_scaled_image(buffer, doc.width, doc.height * 0.65))
                if image_data.get("caption"):
                    story.append(_paragraph(image_data["caption"], styles["Caption"]))
            except Exception:
                pass

    references = draft.get("references", [])
    if references:
        story.append(_paragraph("References", styles["Heading"]))
        for index, reference in enumerate(references, 1):
            citation = reference.get("citation") or reference.get("title", "")
            story.append(_paragraph(f"{index}. {_pdf_safe_text(citation)}", styles["Body"]))
            story.append(Spacer(1, 3))

    doc.build(story, canvasmaker=_invariant_canvasmaker)
    return output.getvalue()
