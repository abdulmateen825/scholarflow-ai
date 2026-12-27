import io

from docx import Document

from app.documents.build import from_markdown
from app.documents.citations import format_sources
from app.documents.legacy import draft_to_document
from app.documents.read import cited_ids, to_markdown
from app.repositories.assignment_repository import assignment_repository
from app.schemas.assignment import AssignmentCreate, AssignmentDraft
from app.services import document_service
from app.services.assignment_service import create_assignment
from app.services.extract_service import extract_text

MARKDOWN = """Light *limits* growth [S1, S3], and **heat** denatures enzymes [S2]. It costs $5 and $6. Rate is $v = k[S]$.

$$
E = mc^2
$$

1. one
2. two

| a | b |
| --- | --- |
| 1 | x [S1] |

> quote

[Add your values here] C# snake_case a*b"""


def test_markdown_survives_a_round_trip():
    nodes = from_markdown(MARKDOWN)
    assert from_markdown(to_markdown(nodes)) == nodes
    assert cited_ids({"content": nodes}) == ["S1", "S3", "S2"]
    assert "C# snake_case a*b" in str(nodes)


def test_reference_styles():
    source = {"id": "S1", "title": "Light and growth", "authors": ["Ada B. Khan", "Jo Li"], "year": 2021, "doi": "10.1234/x", "container": "Plant Journal", "volume": "4", "kind": "article"}
    entries = {style: format_sources([source], style)[0] for style in ("apa", "mla", "harvard")}
    assert entries["apa"]["in_text"] == "(Khan & Li, 2021)" and entries["apa"]["text"].startswith("Khan, A. B., & Li, J. (2021). Light and growth.")
    assert entries["mla"]["in_text"] == "(Khan and Li)" and entries["harvard"]["in_text"] == "(Khan and Li, 2021)"


def test_old_draft_opens_with_its_sources_and_polished_version():
    item = create_assignment(AssignmentCreate(title="Old"))
    old = {"title": "Old", "sections": [{"heading": "One", "body": "Claim [1], and [7]."}], "references": [{"id": 1, "title": "Book", "url": "https://example.org", "citation": "Book"}]}
    assignment_repository.save_draft(item.id, old)
    assignment_repository.save_humanized_draft(item.id, {**old, "references": []})
    opened = document_service.load(item.id)
    assert cited_ids(opened["content"]) == ["S1"] and "and [7]." in str(opened["content"])
    assert document_service.versions(item.id)[0]["reason"].startswith("Polished version")


def test_saving_rejects_a_stale_copy_and_restores_versions():
    item = create_assignment(AssignmentCreate(title="Mine"))
    def text(value): return {"type": "doc", "content": [{"type": "paragraph", "content": [{"type": "text", "text": value}]}]}
    first = document_service.save(item.id, text("First"), "", "apa", None)
    second = document_service.save(item.id, text("Second"), "", "apa", first["revision"])
    try:
        document_service.save(item.id, text("Stale"), "", "apa", first["revision"])
        raise AssertionError("a stale save must be refused")
    except document_service.HTTPException as exc:
        assert exc.status_code == 409
    restored = document_service.restore(item.id, document_service.versions(item.id)[0]["id"])
    assert "First" in str(restored["content"]) and restored["revision"] > second["revision"]


def test_legacy_chart_and_image_become_blocks():
    draft = AssignmentDraft.model_validate({"title": "T", "sections": [{"heading": "H", "body": "B", "chart": {"type": "bar", "title": "C", "labels": ["a"], "data": [1]}, "image": {"query": "", "url": "https://example.org/i.png", "caption": "I"}}]})
    content, _ = draft_to_document(draft.model_dump(mode="json"))
    assert [node["type"] for node in content["content"]] == ["heading", "heading", "paragraph", "chart", "figureImage", "references"]


def test_rubric_table_in_word_is_read():
    document = Document()
    document.add_paragraph("Brief")
    table = document.add_table(1, 2)
    table.rows[0].cells[0].text, table.rows[0].cells[1].text = "Analysis", "40 marks"
    buffer = io.BytesIO()
    document.save(buffer)
    assert extract_text(buffer.getvalue(), ".docx") == "Brief\nAnalysis | 40 marks"
