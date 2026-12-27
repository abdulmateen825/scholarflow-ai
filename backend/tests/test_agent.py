import re

import pytest

from app.agents.nodes import figures, research as research_step
from app.agents.nodes.plan import word_target
from app.agents.nodes.review import checked
from app.agents.nodes.write import keep_known_citations, tidy
from app.documents.read import cited_ids, walk
from app.repositories.assignment_repository import assignment_repository
from app.repositories.run_repository import run_repository
from app.repositories.source_repository import source_repository
from app.schemas.assignment import AssignmentCreate
from app.services import document_service, run_service
from app.services.assignment_service import create_assignment
from tests.conftest import reply


def section(heading, research=True, **extra):
    return {"id": "", "heading": heading, "goal": f"Explain {heading.lower()}", "target_words": 100, "needs_research": research, "research_query": heading if research else "",
            "needs_diagram": False, "diagram_brief": "", "needs_image": False, "image_query": "", "image_kind": "photo", **extra}


PLAN = {"work_type": "essay", "summary": "Explain enzymes.", "requirements": ["Use two sources"], "sections": [
    section("Introduction", False), section("Temperature and enzymes", needs_diagram=True, diagram_brief="Heat to denaturation"), section("Enzymes in industry", needs_image=True, image_query="cheese factory"), section("Conclusion", False)]}


def prose(prompt):
    allowed = re.search(r"Only these ids exist: (.*?)\. If", prompt)[1]
    cite = f" [{allowed}]" if allowed.startswith("S") else ""
    return "\n\n".join([f"Heat speeds up reactions until the protein loses its shape{cite}. " + "Each enzyme has a range that suits it best, and the rate falls beyond it. " * 6] * 1)


def accept(prompt):
    ids = re.findall(r"^## (sec-\d+)", prompt, re.M)
    return {"sections": [{"section_id": value, "rubric_score": 4, "evidence_score": 4, "consistency_score": 5, "verdict": "accept", "issues": []} for value in ids]}


@pytest.fixture
def lab(student, monkeypatch):
    student.answers = {"Plan": PLAN, "text": prose, "Review": accept, "DiagramOutput": {"code": "flowchart TD\n A[Heat] --> B[Denatured]", "caption": "Heat changes the enzyme."}}

    async def find(query):
        return [{"title": f"Study of {query}", "url": f"https://example.org/{query.replace(' ', '-')}", "authors": ["Ada Khan"], "year": 2021, "kind": "article", "snippet": "Heat matters."},
                {"title": "Shared handbook", "url": "https://example.org/handbook", "kind": "web", "snippet": "All about enzymes."}], []
    async def picture(_query, _kind): return {"url": "https://images.example/1.jpg", "caption": "A dairy", "credit": "Photo by J on Unsplash", "credit_url": "https://unsplash.com/@j", "license": "Unsplash License"}
    async def valid(_code): return ""
    monkeypatch.setattr(research_step, "find_sources", find)
    monkeypatch.setattr(figures, "find_image", picture)
    monkeypatch.setattr(figures.mermaid_service, "problem_with", valid)
    return student


def new_assignment():
    return create_assignment(AssignmentCreate(title="Enzymes and heat", description="Write 400 words about enzymes.", course="Biology")).id


async def run(assignment_id):
    return await run_service.wait(run_service.start(assignment_id, "", "apa")["id"])


async def test_whole_run_builds_a_cited_illustrated_draft(lab):
    assignment_id = new_assignment()
    result = await run(assignment_id)
    assert result["status"] == "done", result["error"]
    saved = document_service.load(assignment_id)
    kinds = [node["type"] for node in walk(saved["content"])]
    assert kinds.count("mermaid") == 1 and kinds.count("figureImage") == 1 and kinds[-1] == "references"
    stored = {item["id"] for item in source_repository.list(assignment_id)}
    assert set(cited_ids(saved["content"])) and set(cited_ids(saved["content"])) <= stored
    # The handbook was found twice but is stored once, for both sections.
    handbook = [item for item in saved["sources"] if item["title"] == "Shared handbook"]
    assert len(handbook) == 1 and handbook[0]["section_ids"] == ["sec-2", "sec-3"]
    assert run_repository.usage(result["id"])["calls"] == 7
    old_shape = assignment_repository.get(assignment_id)["draft_json"]
    assert len(old_shape["sections"]) == 4 and len(old_shape["references"]) == len(cited_ids(saved["content"])) and "[S" not in str(old_shape["sections"])


async def test_failed_run_keeps_the_draft_and_resumes_where_it_stopped(lab):
    assignment_id = new_assignment()
    document_service.save(assignment_id, {"type": "doc", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "My own words."}]}]}, "", "apa", None)
    lab.fail = lambda _provider, kind, count: reply("", 500) if kind == "text" and count > 2 else None
    failed = await run(assignment_id)
    assert failed["status"] == "failed" and "not answering" in failed["error"]
    assert "My own words." in str(document_service.load(assignment_id)["content"])
    before = len([call for call in lab.calls if call[1] == "Plan"])
    lab.fail = lambda *_: None
    lab.calls.clear()
    run_service.resume(failed["id"])
    done = await run_service.wait(failed["id"])
    assert done["status"] == "done", done["error"]
    # Planning and the first two sections were not paid for again.
    assert before == 1 and not any(kind == "Plan" for _, kind in lab.calls) and sum(kind == "text" for _, kind in lab.calls) == 2
    assert "My own words." in str(document_service.version(assignment_id, document_service.versions(assignment_id)[0]["id"])["content"])


async def test_weak_section_is_rewritten_at_most_twice(lab):
    def reject(prompt):
        answer = accept(prompt)
        for item in answer["sections"]:
            if item["section_id"] == "sec-1":
                item |= {"verdict": "rewrite", "issues": [{"severity": "must_fix", "text": "State the argument."}]}
        return answer
    lab.answers["Review"] = reject
    assignment_id = new_assignment()
    result = await run(assignment_id)
    assert result["status"] == "done"
    assert sum(kind == "text" for _, kind in lab.calls) == 4 + 2
    assert result["result"]["open_issues"] == 1
    assert "State the argument." in str(document_service.load(assignment_id)["review"]["sec-1"])


async def test_run_stays_inside_its_call_budget(lab, monkeypatch):
    monkeypatch.setattr(run_service.settings, "llm_max_calls_per_run", 8)
    lab.answers["Review"] = lambda prompt: {"sections": [item | {"verdict": "rewrite"} for item in accept(prompt)["sections"]]}
    result = await run(new_assignment())
    assert result["status"] == "done" and run_repository.usage(result["id"])["calls"] <= 8


async def test_broken_diagram_is_retried_with_the_error_then_dropped(lab, monkeypatch):
    async def broken(_code): return "Parse error on line 2"
    monkeypatch.setattr(figures.mermaid_service, "problem_with", broken)
    prompts = []
    lab.answers["DiagramOutput"] = lambda prompt: prompts.append(prompt) or {"code": "flowchart TD\n A[", "caption": "Broken"}
    assignment_id = new_assignment()
    result = await run(assignment_id)
    saved = document_service.load(assignment_id)
    assert result["status"] == "done" and len(prompts) == 3 and "Parse error on line 2" in prompts[1]
    assert not any(node["type"] == "mermaid" for node in walk(saved["content"]))
    assert any("diagram" in note and "left out" in note for note in saved["notes"])


async def test_missing_keys_stop_before_anything_changes(lab, monkeypatch):
    for name in ("groq_api_key", "gemini_api_key"):
        monkeypatch.setattr(run_service.settings, name, "")
    with pytest.raises(run_service.HTTPException, match="No writing service"):
        run_service.start(new_assignment(), "", "apa")


def test_unknown_citations_never_survive():
    text, used, removed = keep_known_citations("Known [S1], mixed [S1, S9], unknown [S7]. Numbered [3].", {"S1"})
    assert text == "Known [S1], mixed [S1], unknown. Numbered." and used == ["S1"] and "S9" in removed and "S7" in removed


def test_written_text_is_tidied():
    assert tidy("## Method\n\nWe used \\(x\\).\n\n## Detail\nMore 【S2】\n\n## References\n1. Fake", "Method") == "We used $x$.\n\n### Detail\nMore [S2]"


def test_figure_placeholders_and_odd_signs_are_removed():
    text = "The T\u2011cell acts.\n\n*Diagram placeholder: \\[Insert clear flow\u2011chart\\]*\n\n[Insert diagram here]\n\nAdd [your measured values here] below."
    assert tidy(text, "Cells") == "The T-cell acts.\n\nAdd [your measured values here] below."
    assert keep_known_citations("A claim[S1]. Two (see [S1]).", {"S1"})[0] == "A claim [S1]. Two (see [S1])."


@pytest.mark.parametrize(("brief", "expected"), [("Write 1,500 words", 1500), ("between 800 and 1200 words", 1000), ("no more than 1000 words", 920), ("a 750-word essay", 750), ("Discuss.", 900)])
def test_length_is_read_from_the_brief(brief, expected):
    assert word_target(brief) == expected


def test_a_list_at_the_end_is_not_called_unfinished():
    state = {"outline": [{**section("A", False), "id": "sec-1", "target_words": 4}], "sources": []}
    assert checked(state, {"id": "sec-1", "content": "Two parts:\n\n- first\n- second", "notes": [], "source_ids": []}) == []
