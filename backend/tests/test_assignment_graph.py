import json
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from langchain_core.messages import AIMessage, HumanMessage

from app.agents import graph, llm, nodes, tools
from app.agents.state import AssignmentAnalysis, AssignmentDraftOutput, HumanizedDraftOutput
from app.agents.tools import normalize_source_url
from app.api.routes import assignments as assignment_routes
from app.schemas.assignment import Assignment


def _sources():
    return [{"title": f"Academic source {i}", "url": f"https://arxiv.org/abs/{i}", "snippet": f"Evidence {i}", "year": "2025"} for i in range(1, 5)]


def _long_section(text="Reviewed system evidence supports this design."):
    return (f"{text} The approach evaluates system behavior, consistency, and recoverability. "
            "It compares relevant methods against operational constraints and measured outcomes. "
            "The findings are grounded in peer reviewed literature and stated requirements [1] [2] [3].") * 2


class FakeStructured:
    def __init__(self, schema): self.schema = schema
    async def ainvoke(self, prompt):
        if self.schema is AssignmentAnalysis:
            return AssignmentAnalysis(summary="Assignment analysis", requirements=["Compare consensus protocols"], outline=[{"heading": h, "target_word_count": 100} for h in ["Introduction and Scope", "Consensus Protocol Comparison", "Fault Tolerance and Recovery", "Operational Trade-offs", "Conclusion and Recommendations"]])
        if self.schema is AssignmentDraftOutput:
            body = _long_section()
            return {"sections": [{"heading": f"section {i}", "body": body, "chart": None} for i in range(5)]}
        if self.schema is HumanizedDraftOutput:
            return {"sections": [{"heading": f"section {i}", "body": row["body"] if isinstance(row, dict) else row.body} for i, row in enumerate(json.loads(prompt[1].content.split("Sections: ", 1)[1]))]}
        raise AssertionError(self.schema)


class FakeLLM:
    def with_structured_output(self, schema): return FakeStructured(schema)
    def bind_tools(self, _tools): return self
    async def ainvoke(self, _messages): return AIMessage(content="No tool calls")


async def _safe(operation, **_kwargs): return await operation(FakeLLM())


def _mock_tools(monkeypatch):
    async def search(_input): return json.dumps({"configured": True, "sources": _sources()})
    async def diagram(_input): return json.dumps({"kind": "diagram", "path": "C:/assets/diagram.png", "url": "http://localhost:8000/diagram.png", "caption": "Architecture"})
    class Tool:
        def __init__(self, fn): self.fn = fn
        async def ainvoke(self, value): return await self.fn(value)
    monkeypatch.setattr(nodes, "tavily_academic_search", Tool(search))
    monkeypatch.setattr(nodes, "generate_architecture_diagram", Tool(diagram))


def _state(**updates):
    state = {"assignment_id": "test", "assignment_title": "Distributed Consensus", "course_name": "Systems", "instructions": "Compare consensus protocols", "attachments_text": "", "author_name": "", "messages": [HumanMessage(content="Draft")], "sources": [], "charts": [], "tool_iterations": 0, "tavily_search_count": 0, "draft_sections": [], "humanized_sections": [], "references": [], "validation_passed": False, "critique_notes": [], "revision_count": 0, "stage_logs": []}
    state.update(updates)
    return state


@pytest.mark.asyncio
async def test_graph_uses_one_batch_draft_and_visuals(monkeypatch):
    _mock_tools(monkeypatch)
    monkeypatch.setattr(nodes, "invoke_groq_safe", _safe)
    monkeypatch.setattr(nodes, "_google_author_name", lambda: None)
    async def no_profile(): return ""
    monkeypatch.setattr(nodes, "_google_author_name", no_profile)
    monkeypatch.setattr(nodes.settings, "humanizer_enabled", True)
    result = await graph.assignment_graph.ainvoke(_state(), {"recursion_limit": 30})
    assert len(result["draft_sections"]) == 5
    assert len(result["references"]) == 4
    assert len(result["charts"]) == 1
    assert result["validation_passed"]
    assert result["tavily_search_count"] == 1
    assert result["draft_sections"][0]["image"]["path"].endswith("diagram.png")
    forbidden_placeholder = "test" + "-flow"
    assert forbidden_placeholder not in str(result)
    assert all("Distributed Consensus" not in section["heading"] for section in result["draft_sections"])


def test_arxiv_url_variants_normalize_to_one_reference():
    variants = [
        "http://arxiv.org/html/2510.16850v1",
        "https://arxiv.org/html/2510.16850v1/",
        "https://arxiv.org/pdf/2510.16850v1.pdf",
        "http://arxiv.org/abs/2510.16850v1",
    ]
    assert {normalize_source_url(url) for url in variants} == {"https://arxiv.org/abs/2510.16850"}


@pytest.mark.asyncio
async def test_sanitizer_removes_leaked_metadata_lines_and_keeps_author():
    result = await nodes.output_sanitizer_node({
        "author_name": "Student Name",
        "draft_sections": [{"heading": "Introduction", "body": "Course link: https://classroom.google.com\nA drafted paragraph."}],
        "humanized_sections": [], "references": [],
    })
    assert result["author_name"] == "Student Name"
    assert result["draft_sections"][0]["body"] == "A drafted paragraph."


@pytest.mark.asyncio
async def test_assignment_with_image_chart_validates_and_exports(monkeypatch):
    row = {
        "id": "chart-row", "title": "Diagram export", "description": "Brief", "course": "Systems",
        "due_date": None, "status": "In progress", "created_at": datetime.now(timezone.utc).isoformat(),
        "attachment_names": [], "draft_json": {"title": "Diagram export", "sections": [{
            "heading": "Architecture", "body": "A generated diagram illustrates the architecture.",
            "chart": {"caption": "Test diagram", "image_path": "exports/test.png"},
        }]}, "humanized_draft_json": {"title": "Diagram export", "sections": [{
            "heading": "Architecture", "body": "The polished diagram illustrates the architecture.",
            "chart": {"caption": "Test diagram", "image_url": "https://example.org/test.png"},
        }]},
    }
    assignment = Assignment.model_validate(row)
    chart = assignment.draft_json.sections[0].chart
    assert chart.type == "image" and chart.title == "Test diagram"
    assert chart.image_path == "exports/test.png"
    humanized_chart = assignment.humanized_draft_json.sections[0].chart
    assert humanized_chart.type == "image" and humanized_chart.image_url == "https://example.org/test.png"
    monkeypatch.setattr(assignment_routes.assignment_service, "get_assignment", lambda _id: assignment)
    monkeypatch.setattr(assignment_routes.google_token_repository, "get", lambda: {"profile_name": "SQLite Student"})
    docx_response = await assignment_routes.assignments_export_docx("chart-row", "original")
    pdf_response = await assignment_routes.assignments_export_pdf("chart-row", "original")
    assert docx_response.status_code == 200 and docx_response.body.startswith(b"PK")
    assert pdf_response.status_code == 200 and pdf_response.body.startswith(b"%PDF")


@pytest.mark.asyncio
async def test_truncated_text_validator_requests_single_revision():
    state = {"draft_sections": [{"heading": "Conclusion", "body": "The synergy between algorithmic"}], "references": [], "sources": [], "outline": [], "instructions": ""}
    flagged = await nodes.rubric_and_citation_validator_node(state)
    assert "Section 'Conclusion' appears truncated mid-sentence; complete it cleanly." in flagged["critique_notes"]
    assert graph._after_validation({"validation_passed": False, "revision_count": 1}) == "term_locked_humanizer"


class RateLimit(Exception):
    status_code = 429
    def __init__(self, retry_after): self.response = SimpleNamespace(status_code=429, headers={"retry-after": str(retry_after)})


@pytest.mark.asyncio
async def test_groq_120b_rate_limit_fails_over_without_sleep(monkeypatch):
    calls = []
    def client(model, _tokens):
        calls.append(model)
        async def invoke():
            if model == "large": raise RateLimit(30)
            return "ok"
        return invoke
    monkeypatch.setattr(llm, "_client", lambda model, tokens: SimpleNamespace(model=model))
    monkeypatch.setattr(llm.settings, "groq_model", "large")
    monkeypatch.setattr(llm.settings, "humanizer_groq_model", "small")
    monkeypatch.setattr(llm, "_client", lambda model, tokens: (calls.append(model) or SimpleNamespace(model=model)))
    async def operation(client):
        if client.model == "large": raise RateLimit(30)
        return "ok"
    async def fail_sleep(_): raise AssertionError("must not sleep before fallback")
    monkeypatch.setattr(llm.asyncio, "sleep", fail_sleep)
    assert await llm.invoke_groq_safe(operation) == "ok"
    assert calls == ["large", "small"]


@pytest.mark.asyncio
async def test_groq_long_retry_after_returns_429_without_wait(monkeypatch):
    monkeypatch.setattr(llm.settings, "groq_model", "small")
    monkeypatch.setattr(llm.settings, "humanizer_groq_model", "small")
    monkeypatch.setattr(llm, "_client", lambda model, tokens: SimpleNamespace(model=model))
    async def operation(_): raise RateLimit(15)
    async def fail_sleep(_): raise AssertionError("long retry-after must fail fast")
    monkeypatch.setattr(llm.asyncio, "sleep", fail_sleep)
    with pytest.raises(llm.GroqRateLimitError, match="retry in 15s"):
        await llm.invoke_groq_safe(operation)


@pytest.mark.asyncio
async def test_tavily_basic_search_clamps_results_and_caches(monkeypatch):
    monkeypatch.setattr(tools.settings, "tavily_api_key", "test")
    tools._TAVILY_CACHE.clear()
    calls = []
    class Response:
        def raise_for_status(self): pass
        def json(self): return {"results": [
            {"title": "Paper", "url": "http://arxiv.org/html/2510.16850v1", "content": "x" * 400},
            {"title": "Paper PDF", "url": "https://arxiv.org/pdf/2510.16850v1.pdf", "content": "Duplicate."},
        ]}
    class Client:
        def __init__(self, **kwargs):
            assert kwargs["timeout"].read == 10
        async def __aenter__(self): return self
        async def __aexit__(self, *_args): pass
        async def post(self, _url, json):
            calls.append(json)
            assert json["search_depth"] == "basic" and json["max_results"] == 4
            assert json["chunks_per_source"] == 1 and not json["include_raw_content"] and not json["include_images"]
            return Response()
    monkeypatch.setattr(tools.httpx, "AsyncClient", Client)
    first = await tools.tavily_academic_search.ainvoke({"query": "Consensus   protocols", "max_results": 8})
    second = await tools.tavily_academic_search.ainvoke({"query": "consensus protocols", "max_results": 8})
    assert first == second and len(calls) == 1
    sources = json.loads(first)["sources"]
    assert len(sources) == 1
    assert sources[0]["url"] == "https://arxiv.org/abs/2510.16850"
    assert len(sources[0]["snippet"]) == 220


@pytest.mark.asyncio
async def test_saved_analysis_skips_analyze_node(monkeypatch):
    _mock_tools(monkeypatch)
    monkeypatch.setattr(nodes, "invoke_groq_safe", _safe)
    monkeypatch.setattr(nodes.settings, "humanizer_enabled", True)
    async def no_profile(): return ""
    monkeypatch.setattr(nodes, "_google_author_name", no_profile)
    monkeypatch.setattr(nodes, "analyze_assignment_node", lambda _state: pytest.fail("cached analysis should skip analyzer"))
    state = _state(analysis_cached=True, summary="Saved summary", requirements=["Compare"], outline=[{"heading": h, "target_word_count": 100} for h in ["Introduction and Scope", "Consensus Protocol Comparison", "Fault Tolerance and Recovery", "Operational Trade-offs", "Conclusion and Recommendations"]], needs_external_research=False, needs_charts=False)
    result = await graph.assignment_graph.ainvoke(state, {"recursion_limit": 20})
    assert result["summary"] == "Saved summary"
import asyncio
from types import SimpleNamespace

import pytest

from app.services import draft_service


@pytest.mark.asyncio
async def test_draft_service_passes_saved_analysis_to_graph(monkeypatch):
    captured = {}

    class Graph:
        async def ainvoke(self, state, _config):
            captured.update(state)
            return {**state, "draft_title": "Topic", "draft_sections": [], "humanized_sections": [], "references": [], "configured": True, "validation_passed": True, "stage_logs": []}

    monkeypatch.setattr(draft_service, "assignment_graph", Graph())
    monkeypatch.setattr(draft_service.assignment_repository, "save_draft", lambda *_: True)
    monkeypatch.setattr(draft_service.assignment_repository, "save_humanized_draft", lambda *_: True)
    monkeypatch.setattr(draft_service.google_token_repository, "get", lambda: {"profile_name": "SQLite Student"})
    item = SimpleNamespace(id="a1", title="Topic", course="Systems", description="Prompt", extracted_text="", analysis_summary="Saved summary", analysis_requirements=["Compare"], analysis_outline=[{"heading": "Intro", "target_word_count": 100}])
    result = await draft_service.draft_assignment_record(item)
    assert captured["analysis_cached"] is True
    assert captured["summary"] == "Saved summary"
    assert captured["outline"] == item.analysis_outline
    assert captured["author_name"] == "SQLite Student"
    assert result["draft"]["author"] == "SQLite Student"


@pytest.mark.asyncio
async def test_draft_service_normalizes_image_chart_for_both_versions(monkeypatch):
    from app.services import draft_service
    raw_chart = {"caption": "Lecture diagram", "image_path": "exports/lecture.png"}
    section = {"heading": "Architecture", "body": "A diagram summarizes the system.", "chart": raw_chart}

    class Graph:
        async def ainvoke(self, _state, _config):
            return {"draft_title": "Systems", "draft_sections": [dict(section)], "humanized_sections": [dict(section)], "references": [], "configured": True, "validation_passed": True, "stage_logs": [], "author_name": ""}

    stored = {}
    monkeypatch.setattr(draft_service, "assignment_graph", Graph())
    monkeypatch.setattr(draft_service.google_token_repository, "get", lambda: {})
    monkeypatch.setattr(draft_service.assignment_repository, "save_draft", lambda _id, value: stored.setdefault("original", value))
    monkeypatch.setattr(draft_service.assignment_repository, "save_humanized_draft", lambda _id, value: stored.setdefault("humanized", value))
    item = SimpleNamespace(id="chart-service", title="Systems", course="", description="", extracted_text="", analysis_summary=None, analysis_requirements=[], analysis_outline=[])
    await draft_service.draft_assignment_record(item)
    for version in ("original", "humanized"):
        chart = stored[version]["sections"][0]["chart"]
        assert chart["type"] == "image"
        assert chart["title"] == chart["caption"] == "Lecture diagram"
        assert chart["image_path"] == "exports/lecture.png"
        assert chart["labels"] == [] and chart["dataset_label"] == "" and chart["data"] == []
