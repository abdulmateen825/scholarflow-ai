"""Exports the student's document as Word or PDF. Pandoc writes both, and Typst typesets the PDF."""
import asyncio
import io
import json
import re
import tempfile
from pathlib import Path
from typing import Literal

import pypandoc
import typst
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from fastapi import HTTPException
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from PIL import Image

from app.documents.citations import style_path
from app.documents.legacy import draft_to_document
from app.documents.pandoc import Picture, tree
from app.documents.read import walk
from app.services import picture_service

Format = Literal["docx", "pdf"]
TEXT_WIDTH, TEXT_HEIGHT = 6.2, 7.2
FONT = "Times New Roman"
_TYPST_SETUP = """#set par(leading: 0.78em, spacing: 1.2em)
#set table(stroke: 0.5pt + luma(140), inset: 6pt)
#show table.cell.where(y: 0): set text(weight: "bold")
#show heading: set block(above: 1.5em, below: 0.9em)
#show figure: set block(breakable: false)
#show figure.caption: item => text(size: 0.9em, item.body)
#show link: set text(fill: rgb("#1f4fb2"))
"""


def render_chart(chart: dict) -> io.BytesIO:
    """Draws a chart from an earlier draft. New drafts use diagrams and pictures instead."""
    figure = Figure(figsize=(8, 4.5), dpi=180, facecolor="white")
    FigureCanvasAgg(figure)
    axis = figure.subplots()
    kind, labels, values = chart.get("type"), [str(label) for label in chart.get("labels") or []], chart.get("data") or []
    if not values or len(labels) != len(values) or kind not in {"bar", "line", "pie", "doughnut"}:
        return io.BytesIO()
    palette = ["#7065df", "#62b591", "#e5aa67", "#67a8c5", "#c47a9a", "#9b91df"]
    if kind == "bar":
        axis.bar(labels, values, color=palette[: len(values)])
    elif kind == "line":
        axis.plot(labels, values, marker="o", color="#7065df")
    else:
        axis.pie(values, labels=labels, autopct="%1.1f%%", colors=palette[: len(values)], **({"wedgeprops": {"width": 0.42}} if kind == "doughnut" else {}))
    axis.set_title(str(chart.get("title") or ""))
    if kind in {"bar", "line"}:
        axis.set_ylabel(str(chart.get("dataset_label") or ""))
    output = io.BytesIO()
    figure.savefig(output, format="png", dpi=180, bbox_inches="tight")
    output.seek(0)
    return output


def _sized(path: Path, name: str, max_width: float = TEXT_WIDTH) -> Picture:
    with Image.open(path) as opened:
        dpi = float((opened.info.get("dpi") or (96, 96))[0]) or 96
        width, height = opened.width / dpi, opened.height / dpi
    scale = min(max_width / width, TEXT_HEIGHT / height, 1)
    return Picture(name, width * scale, height * scale)


async def _gather(content: dict, folder: Path, target: str) -> dict[int, Picture]:
    """Writes every figure of the document into the working folder."""
    async def place(index: int, node: dict) -> tuple[int, Picture | None]:
        attrs = node["attrs"]
        if node["type"] == "mermaid":
            files = picture_service.diagram_files(attrs.get("code") or "")
            if not files:
                raise HTTPException(409, "A diagram has not been drawn for export yet. Open the draft in the editor and export from there.")
            png, svg = files
            (folder / f"{index}.png").write_bytes(png.read_bytes())
            size = _sized(folder / f"{index}.png", f"{index}.png")
            if svg and target == "typst":
                (folder / f"{index}.svg").write_bytes(svg.read_bytes())
                size.name = f"{index}.svg"
            return id(node), size
        if node["type"] == "chart":
            data, extension = (await asyncio.to_thread(render_chart, attrs.get("chart") or {})).getvalue(), "png"
        else:
            data, extension = await picture_service.read(attrs.get("src") or "") or (b"", "")
        if not data:
            return id(node), None
        path = folder / f"{index}.{extension}"
        path.write_bytes(data)
        return id(node), _sized(path, path.name, 5.6)

    nodes = [node for node in walk(content) if node.get("type") in {"mermaid", "chart", "figureImage"} and (node.get("attrs") or {}).get({"mermaid": "code", "chart": "chart"}.get(node["type"], "src"))]
    return dict(await asyncio.gather(*(place(index, node) for index, node in enumerate(nodes, 1))))


def _borders(table) -> None:
    properties = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        line = OxmlElement(f"w:{side}")
        for name, value in (("val", "single"), ("sz", "4"), ("space", "0"), ("color", "8C8C8C")):
            line.set(qn(f"w:{name}"), value)
        borders.append(line)
    properties.append(borders)


def _finish_word(path: Path, author: str) -> bytes:
    """Gives Pandoc's file plain coursework styling: one serif face, black headings, A4 pages, ruled tables."""
    document = Document(str(path))
    document.core_properties.author = author
    for section in document.sections:
        section.page_width, section.page_height = Cm(21), Cm(29.7)
        section.left_margin = section.right_margin = section.top_margin = section.bottom_margin = Cm(2.54)
    sizes = {"Title": 20, "Heading 1": 15, "Heading 2": 13, "Heading 3": 12, "Image Caption": 10, "Caption": 10}
    for style in document.styles:
        if style.type != 1 or style.name in {"Source Code"}:
            continue
        fonts = style.element.get_or_add_rPr().get_or_add_rFonts()
        for name in list(fonts.attrib):
            del fonts.attrib[name]
        for name in ("ascii", "hAnsi", "cs", "eastAsia"):
            fonts.set(qn(f"w:{name}"), FONT)
        if style.name in {"Title", "Subtitle", "Author", "Date", "Bibliography"} or style.name.startswith("Heading"):
            style.font.color.rgb = RGBColor(0, 0, 0)
        if style.name.startswith("Heading"):
            style.font.bold = True
        if style.name in {"Captioned Figure", "Image Caption"}:
            style.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
            style.font.italic = False
        if style.name in sizes:
            style.font.size = Pt(sizes[style.name])
    document.styles["Normal"].font.size = Pt(12)
    for table in document.tables:
        _borders(table)
        for cell in table.rows[0].cells:
            for paragraph in cell.paragraphs:
                for run in paragraph.runs:
                    run.bold = True
    output = io.BytesIO()
    document.save(output)
    return output.getvalue()


def _write(ast: dict, target: Format, folder: Path, style: str, author: str) -> bytes:
    source, extra = json.dumps(ast), [f"--resource-path={folder}"]
    if "references" in ast["meta"]:
        extra += ["--citeproc", f"--csl={style_path(style)}"]
    if target == "docx":
        path = folder / "document.docx"
        pypandoc.convert_text(source, "docx", format="json", outputfile=str(path), extra_args=extra)
        return _finish_word(path, author)
    setup = folder / "setup.typ"
    setup.write_bytes(_TYPST_SETUP.encode())
    markup = pypandoc.convert_text(source, "typst", format="json", extra_args=[*extra, "--standalone", "--wrap=none", f"--include-in-header={setup}", "--variable=papersize:a4", "--variable=fontsize:11.5pt", "--variable=section-numbering:"])
    path = folder / "document.typ"
    # Doubled Windows line endings would read as blank lines, which split paragraphs.
    path.write_bytes(re.sub(r"\r+\n", "\n", markup).encode())
    return typst.compile(str(path), root=str(folder), format="pdf")


async def export_document(content: dict, sources: list[dict], style: str, target: Format, *, author: str = "", details: str = "") -> bytes:
    with tempfile.TemporaryDirectory(prefix="scholarflow-export-", ignore_cleanup_errors=True) as name:
        folder = Path(name)
        writer = "typst" if target == "pdf" else "docx"
        pictures = await _gather(content, folder, writer)

        def build(plain_maths: bool) -> bytes:
            ast = tree(content, sources, style, author=author, details=details, picture=lambda node: pictures.get(id(node)), target=writer, plain_maths=plain_maths)
            return _write(ast, target, folder, style, author)
        try:
            return await asyncio.to_thread(build, False)
        except (RuntimeError, typst.TypstError):
            # Unusual LaTeX is the likely cause, so show formulas as written instead of failing.
            return await asyncio.to_thread(build, True)


async def export_draft(draft: dict, target: Format, *, author: str = "", details: str = "") -> bytes:
    """Exports a draft kept in the first version's format."""
    content, sources = draft_to_document(draft)
    return await export_document(content, sources, "apa", target, author=author or draft.get("author") or "", details=details)
