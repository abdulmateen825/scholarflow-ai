import pytest
from fastapi import HTTPException

from app.api.routes import documents
from app.documents.build import citation, document, heading, paragraph, text
from app.documents.read import cited_ids, plain, sections
from app.repositories.source_repository import source_repository
from app.schemas.assignment import AssignmentCreate
from app.services import document_service
from app.services.assignment_service import create_assignment

LONG = "Heat speeds up reactions until the protein loses its shape, as the study shows in detail."
DIAGRAM = {"type": "mermaid", "attrs": {"code": "pie\n \"A\" : 1", "caption": "Mine"}}


def draft(assignment_id: str) -> dict:
    source_repository.save(assignment_id, [{"id": "S1", "title": "Study", "authors": ["Ada Khan"], "year": 2021, "url": "https://example.org", "doi": "", "container": "", "kind": "web", "snippet": "Heat.", "section_ids": ["sec-2"]}])
    content = document("Enzymes", [[heading(2, "One", "sec-1"), paragraph([text("My own first section.")])], [heading(2, "Two", "sec-2"), paragraph([text(LONG + " "), citation("S1")]), DIAGRAM], [heading(2, "Mine", None), paragraph([text("A section I added.")])]])
    return document_service.save(assignment_id, content, "Sam", "apa", None)


async def test_rewriting_one_section_returns_only_that_section(student):
    item = create_assignment(AssignmentCreate(title="Enzymes"))
    draft(item.id)
    document_service.set_review(item.id, "sec-2", [{"severity": "must_fix", "text": "Say which enzyme."}])
    prompts = []
    student.answers["text"] = lambda prompt: prompts.append(prompt) or "Amylase works best at 37 degrees [S1]. It fails above that [S9]."
    result = await documents.section_rewrite(item.id, documents.RewriteRequest(index=1, heading="Two", request="Be brief."))
    assert "Say which enzyme." in prompts[0] and "Be brief." in prompts[0] and "My own first section." in prompts[0]
    assert cited_ids({"content": result["nodes"]}) == ["S1"] and DIAGRAM in result["nodes"]
    # The stored draft is untouched until the editor saves, and the old text is in the history.
    assert LONG in str(document_service.load(item.id)["content"])
    assert document_service.versions(item.id)[0]["reason"] == "Before rewriting “Two”"
    assert "does not exist" in str(result["review"]["sec-2"]) and "Say which enzyme." not in str(result["review"])
    await documents.section_rewrite(item.id, documents.RewriteRequest(index=2, heading="Mine"))
    with pytest.raises(HTTPException, match="moved"):
        await documents.section_rewrite(item.id, documents.RewriteRequest(index=0, heading="Two"))


async def test_polish_changes_wording_in_place_and_keeps_the_old_text(student):
    item = create_assignment(AssignmentCreate(title="Enzymes"))
    before = draft(item.id)
    student.answers["Polished"] = lambda prompt: {"paragraphs": [{"id": 0, "text": "Reactions run faster with heat until the protein loses its shape, the study shows. ⟦0⟧"}]}
    result = await documents.document_polish(item.id, documents.PolishRequest())
    after = result["document"]
    assert result["changed"] == 1 and "Reactions run faster" in str(after["content"]) and cited_ids(after["content"]) == ["S1"]
    assert "My own first section." in str(after["content"]) and after["revision"] == before["revision"] + 1
    assert document_service.versions(item.id)[0]["reason"] == "Before polishing"


async def test_student_can_add_and_cite_a_source():
    item = create_assignment(AssignmentCreate(title="Enzymes"))
    draft(item.id)
    source = await documents.source_add(item.id, documents.NewSource(title="My book", authors=["Li Wei"], year=2019, container="Big Press", kind="article"))
    assert source["id"] == "S2"
    listed = await documents.references(item.id, documents.ReferenceRequest(ids=["S2", "S1", "S99"], style="mla"))
    assert [entry["id"] for entry in listed] == ["S1", "S2"] and "Wei, Li." in listed[1]["text"]


def test_pages_with_unsafe_pictures_are_refused():
    item = create_assignment(AssignmentCreate(title="Enzymes"))
    for src in ("http://localhost/x.png", "file:///c:/x.png", "/api/v1/assignments/../secret"):
        with pytest.raises(HTTPException):
            document_service.save(item.id, document("T", [[{"type": "figureImage", "attrs": {"src": src}}]]), "", "apa", None)


def test_sections_follow_main_headings():
    content = document("T", [[paragraph([text("Opening.")])], [heading(2, "One"), paragraph([text("Text.")])]])
    assert [(part["heading"], "".join(plain(node) for node in part["nodes"])) for part in sections(content)] == [("", "Opening."), ("One", "Text.")]
