import asyncio
import io
import re
from collections.abc import Mapping
from urllib.parse import urlparse

import httpx
from docx import Document
from docx.shared import Inches
from fpdf import FPDF
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure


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
    # Also accept AssignmentDraft itself as the complete export input.
    return assignment if "sections" in assignment else {}


def render_chart(chart: dict) -> io.BytesIO:
    chart = _as_dict(chart)
    figure = Figure(figsize=(8, 4.5), dpi=180, facecolor="white")
    FigureCanvasAgg(figure)
    axis = figure.subplots()
    kind = chart.get("type")
    labels, values = chart.get("labels", []), chart.get("data", [])
    if len(labels) != len(values) or kind not in {"bar", "line", "pie", "doughnut"}:
        return io.BytesIO()
    colors = ["#7065df", "#62b591", "#e5aa67", "#67a8c5", "#c47a9a", "#9b91df"]
    if kind == "bar": axis.bar(labels, values, color=colors[:len(values)])
    elif kind == "line": axis.plot(labels, values, marker="o", color="#7065df")
    elif kind == "pie": axis.pie(values, labels=labels, autopct="%1.1f%%", colors=colors[:len(values)])
    else: axis.pie(values, labels=labels, autopct="%1.1f%%", colors=colors[:len(values)], wedgeprops={"width":.42})
    axis.set_title(chart.get("title", ""))
    if kind in {"bar", "line"}: axis.set_ylabel(chart.get("dataset_label", ""))
    output = io.BytesIO()
    figure.savefig(output, format="png", dpi=180, bbox_inches="tight")
    output.seek(0)
    return output


async def download_image(url: str) -> io.BytesIO | None:
    if not url or urlparse(url).scheme != "https": return None
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(8), follow_redirects=True) as client:
            async with client.stream("GET", url) as response:
                response.raise_for_status()
                if not response.headers.get("content-type", "").startswith("image/"): return None
                content = bytearray()
                async for chunk in response.aiter_bytes():
                    content.extend(chunk)
                    if len(content) > 10 * 1024 * 1024: return None
        return io.BytesIO(content)
    except (httpx.HTTPError, ValueError):
        return None


def _clean(text: str) -> str:
    cleaned = re.sub(r"[*_`#]", "", text or "").strip()
    return cleaned.encode("latin-1", errors="replace").decode("latin-1")


async def build_docx(assignment: dict) -> bytes:
    assignment = _as_dict(assignment)
    document = Document()
    document.add_heading(assignment["title"], 0)
    metadata = " · ".join(x for x in [assignment.get("course", ""), f"Due {assignment['due_date']}" if assignment.get("due_date") else ""] if x)
    if metadata: document.add_paragraph(metadata)
    draft = _draft_data(assignment)
    for section in draft.get("sections", []):
        document.add_heading(section.get("heading", "Section"), level=1)
        document.add_paragraph(_clean(section.get("body", "")))
        chart = section.get("chart")
        if chart:
            buffer = await asyncio.to_thread(render_chart, chart)
            if buffer.getbuffer().nbytes: document.add_picture(buffer, width=Inches(6))
        image = section.get("image") or {}
        buffer = await download_image(image.get("url", ""))
        if buffer:
            try:
                document.add_picture(buffer, width=Inches(5.8))
                if image.get("caption"): document.add_paragraph(image["caption"], style="Caption")
            except Exception: pass
    references = draft.get("references", [])
    if references:
        document.add_heading("References", level=1)
        for reference in references: document.add_paragraph(reference.get("citation") or reference.get("title", ""), style="List Number")
    output = io.BytesIO()
    document.save(output)
    return output.getvalue()


class _PDF(FPDF):
    def header(self):
        if self.page_no() > 1:
            self.set_font("Helvetica", "I", 8)
            self.cell(0, 7, "ScholarFlow AI", align="R", new_x="LMARGIN", new_y="NEXT")


async def build_pdf(assignment: dict) -> bytes:
    assignment = _as_dict(assignment)
    pdf = _PDF()
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 20)
    pdf.multi_cell(pdf.epw, 11, _clean(assignment["title"]))
    metadata = " · ".join(x for x in [assignment.get("course", ""), f"Due {assignment['due_date']}" if assignment.get("due_date") else ""] if x)
    if metadata:
        pdf.set_font("Helvetica", "I", 10); pdf.multi_cell(pdf.epw, 7, _clean(metadata)); pdf.ln(4)
    draft = _draft_data(assignment)
    for section in draft.get("sections", []):
        pdf.set_font("Helvetica", "B", 14); pdf.multi_cell(pdf.epw, 8, _clean(section.get("heading", "Section")))
        pdf.set_font("Helvetica", "", 11); pdf.multi_cell(pdf.epw, 6, _clean(section.get("body", ""))); pdf.ln(3)
        chart = section.get("chart")
        if chart:
            buffer = await asyncio.to_thread(render_chart, chart)
            if buffer.getbuffer().nbytes:
                pdf.image(buffer, w=170); pdf.ln(5)
        image = section.get("image") or {}
        buffer = await download_image(image.get("url", ""))
        if buffer:
            try:
                pdf.image(buffer, w=165)
                if image.get("caption"):
                    pdf.set_font("Helvetica", "I", 9); pdf.multi_cell(pdf.epw, 5, _clean(image["caption"])); pdf.ln(3)
            except Exception: pass
    references = draft.get("references", [])
    if references:
        pdf.set_font("Helvetica", "B", 14); pdf.multi_cell(pdf.epw, 8, "References")
        pdf.set_font("Helvetica", "", 10)
        for reference in references: pdf.multi_cell(pdf.epw, 6, f"{reference.get('id', '')}. {_clean(reference.get('citation') or reference.get('title', ''))}")
    return bytes(pdf.output())
