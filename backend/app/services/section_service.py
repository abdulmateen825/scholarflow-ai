"""Rewrites one section of the student's document and leaves everything else alone."""
from uuid import uuid4

from fastapi import HTTPException

from app.agents import llm
from app.agents.nodes.write import write_section
from app.documents.build import from_markdown
from app.documents.read import cited_ids, sections, to_markdown, word_count
from app.repositories.source_repository import source_repository
from app.services import assignment_service, document_service

FIGURES = {"mermaid", "figureImage", "chart"}


async def rewrite(assignment_id: str, index: int, heading: str, request: str) -> dict:
    """Returns new content for the section. The editor swaps it in, so text edited meanwhile elsewhere is never lost."""
    row = document_service.snapshot(assignment_id, f"Before rewriting “{heading[:80]}”")
    found = sections(row["content"])
    if index >= len(found) or found[index]["heading"] != heading.strip():
        raise HTTPException(409, "This section has moved. Wait for the draft to save, then try again.")
    item, specs = assignment_service.get_assignment(assignment_id), {spec["id"]: spec for spec in row["outline"]}
    outline, contents = [], []
    for position, section in enumerate(found):
        section_id = f"part-{position}"
        spec = specs.get(section["id"]) or {}
        outline.append({"goal": f"Cover \"{section['heading'] or 'the opening'}\" as the assignment asks.", "target_words": max(80, min(600, word_count(section["nodes"]) or 200)), **spec, "id": section_id, "heading": section["heading"] or "Opening"})
        contents.append({"id": section_id, "content": to_markdown(section["nodes"]), "notes": [], "source_ids": [], "status": "written", "rounds": 0})
    target = found[index]
    used = set(cited_ids({"content": target["nodes"]}))
    everything = source_repository.list(assignment_id)
    chosen = [source for source in everything if source["id"] in used or target["id"] and target["id"] in source["section_ids"]] or everything[:6]
    review = row["review"].get(target["id"] or "", {})
    contents[index]["notes"] = [*([request.strip()] if request.strip() else []), *(issue["text"] for issue in review.get("issues", []))] or ["Make the argument clearer and better supported."]
    state = {"work_type": "assignment", "assignment": {"title": item.title}, "outline": outline, "sections": contents,
             "sources": [{**source, "section_ids": [f"part-{index}"]} for source in chosen], "requirements": item.analysis_requirements}
    try:
        with llm.tracked(f"section-{uuid4().hex}"):
            result = await write_section(state, contents[index])
    except llm.LLMError as exc:
        raise HTTPException(409, str(exc)) from exc
    nodes = from_markdown(result["content"])
    # Diagrams and pictures belong to the student now, so they stay, after the paragraph that introduces them.
    first = next((place for place, node in enumerate(nodes, 1) if node["type"] == "paragraph"), 0)
    nodes[first:first] = [node for node in target["nodes"] if node["type"] in FIGURES]
    if target["id"]:
        document_service.set_review(assignment_id, target["id"], [{"severity": "must_fix", "text": note} for note in result["notes"]])
    return {"nodes": nodes, "review": document_service.load(assignment_id)["review"]}
