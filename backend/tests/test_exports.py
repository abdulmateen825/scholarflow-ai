import base64
import io

import pymupdf
import pytest
from docx import Document
from fastapi import HTTPException
from PIL import Image

from app.api.routes import assignments as routes
from app.api.routes import documents
from app.documents.build import document, from_markdown, heading
from app.repositories.source_repository import source_repository
from app.schemas.assignment import Assignment, AssignmentCreate
from app.services import document_service, picture_service
from app.services.assignment_service import create_assignment

CODE = "flowchart TD\n A[Heat] --> B[Denatured]"
MARKDOWN = """Heat **speeds up** reactions by Δ ≥ 5 % [S1].

| Enzyme | Best |
|---|---|
| Amylase | 37 °C |

Inline $k = 2$ here.

$$\\frac{a}{b}$$"""


def png() -> str:
    output = io.BytesIO()
    Image.new("RGB", (600, 300), "#ccddee").save(output, "PNG")
    return "data:image/png;base64," + base64.b64encode(output.getvalue()).decode()


def full_document(assignment_id: str) -> None:
    source_repository.save(assignment_id, [{"id": "S1", "title": "Study of heat", "authors": ["Ada Khan"], "year": 2021, "url": "https://example.org/heat", "kind": "article", "container": "Journal of Heat", "section_ids": []}])
    nodes = [*from_markdown(MARKDOWN), {"type": "mermaid", "attrs": {"code": CODE, "caption": "What heat does."}},
             {"type": "figureImage", "attrs": {"src": png(), "caption": "A dairy.", "credit": "Photo by Jo Lee on Unsplash", "creditUrl": "https://unsplash.com/@jo", "license": ""}}]
    document_service.save(assignment_id, document("Enzymes and heat", [[heading(2, "Findings", "sec-1"), *nodes]]), "Sam Student", "apa", None)


async def test_everything_in_the_editor_reaches_word_and_pdf():
    item = create_assignment(AssignmentCreate(title="Enzymes and heat", course="Biology"))
    full_document(item.id)
    with pytest.raises(HTTPException, match="diagram has not been drawn"):
        await routes.assignments_export_docx(item.id, "original")
    await documents.diagrams_add(item.id, documents.DiagramBatch(items=[documents.Diagram(code=CODE, png=png(), scale=2)]))

    word = Document(io.BytesIO((await routes.assignments_export_docx(item.id, "original")).body))
    texts = [paragraph.text for paragraph in word.paragraphs]
    assert "Heat speeds up reactions by Δ ≥ 5 % (Khan, 2021)." in texts and "Findings" in texts and "References" in texts
    assert "Figure 1. What heat does." in texts and "Figure 2. A dairy. Photo by Jo Lee on Unsplash" in texts
    assert len(word.inline_shapes) == 2 and word.tables[0].cell(1, 1).text == "37 °C" and word.element.xml.count("<m:oMath>") == 2

    with pymupdf.open(stream=(await routes.assignments_export_pdf(item.id, "original")).body, filetype="pdf") as pdf:
        text = "".join(page.get_text() for page in pdf)
    assert "by Δ ≥ 5 % (Khan, 2021)." in text and "Khan, A. (2021). Study of heat" in text and "Figure 2. A dairy." in text


async def test_formula_that_cannot_be_typeset_is_shown_as_written():
    item = create_assignment(AssignmentCreate(title="Odd maths"))
    document_service.save(item.id, document("Odd maths", [[{"type": "blockMath", "attrs": {"latex": "\\notacommand{x}{"}}]]), "", "apa", None)
    for export in (routes.assignments_export_docx, routes.assignments_export_pdf):
        assert (await export(item.id, "original")).status_code == 200


async def test_google_doc_is_the_word_file_converted_by_drive(monkeypatch):
    item = create_assignment(AssignmentCreate(title="My essay: part 1"))
    document_service.save(item.id, document("My essay", [[*from_markdown("Text.")]]), "", "apa", None)
    monkeypatch.setattr(routes, "_require_submission_scopes", lambda: None)
    async def token(): return "access-token"
    monkeypatch.setattr(routes.google_mcp, "access_token", token)
    seen = {}
    async def upload(_token, filename, content, mime_type, convert_to=""):
        seen.update(name=filename, start=content[:2], convert_to=convert_to)
        return {"file_id": "f1", "name": filename, "web_view_link": "https://docs.google.com/document/d/f1"}
    monkeypatch.setattr(routes, "upload_file_to_drive", upload)
    result = await routes.assignments_save_to_drive(item.id, routes.SaveToDriveRequest(format="gdoc"))
    assert seen == {"name": "My essay: part 1", "start": b"PK", "convert_to": "application/vnd.google-apps.document"} and result["drive_web_link"].endswith("f1")


def test_first_version_drafts_with_picture_charts_still_validate():
    row = {"id": "chart-row", "title": "Diagram export", "description": "Brief", "status": "In progress", "created_at": "2026-01-01T00:00:00Z",
           "draft_json": {"title": "Diagram export", "sections": [{"heading": "Architecture", "body": "Text.", "chart": {"caption": "Test diagram", "image_path": "exports/test.png"}}]}}
    chart = Assignment.model_validate(row).draft_json.sections[0].chart
    assert chart.type == "image" and chart.title == "Test diagram" and chart.image_path == "exports/test.png"
