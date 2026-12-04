from langchain_core.messages import HumanMessage

from app.agents import assignment_graph
from app.repositories.assignment_repository import assignment_repository
from app.repositories.google_token_repository import google_token_repository


async def draft_assignment_record(item, prompt: str = "") -> dict:
    context = "\n\n".join(filter(None, [item.title, item.course, item.description, item.extracted_text]))
    google_profile = google_token_repository.get() or {}
    cached_summary = getattr(item, "analysis_summary", None)
    cached_requirements = getattr(item, "analysis_requirements", None) or []
    cached_outline = getattr(item, "analysis_outline", None) or []
    analysis_cached = bool(cached_summary and cached_outline)
    initial = {
        "assignment_id": item.id,
        "assignment_title": item.title,
        "course_name": item.course,
        "instructions": "\n\n".join(filter(None, [item.description, prompt])),
        "attachments_text": item.extracted_text,
        "author_name": str(google_profile.get("profile_name") or "").strip(),
        "load_author_profile": True,
        "messages": [HumanMessage(content=context + (f"\n\nStudent request: {prompt}" if prompt else ""))],
        "sources": [], "charts": [], "tool_iterations": 0,
        "summary": cached_summary or "", "requirements": cached_requirements,
        "outline": cached_outline, "analysis_cached": analysis_cached,
        "tavily_search_count": 0,
        "draft_sections": [], "humanized_sections": [], "references": [],
        "validation_passed": False, "critique_notes": [], "revision_count": 0, "stage_logs": [],
    }
    if analysis_cached:
        from app.agents.nodes import _research_exemptions
        no_research, pure_reflection = _research_exemptions(initial["instructions"])
        initial["needs_external_research"] = not no_research
        initial["needs_charts"] = not pure_reflection
    state = await assignment_graph.ainvoke(initial, {"recursion_limit": 32})
    draft = {
        "title": state.get("draft_title") or item.title,
        "author": state.get("author_name") or "",
        "sections": state.get("draft_sections", []),
        "references": state.get("references", []),
    }
    for section in draft["sections"]:
        chart = section.get("chart")
        try:
            valid_chart = (
                isinstance(chart, dict)
                and chart.get("type") in {"bar", "line", "pie", "doughnut"}
                and len(chart.get("labels", [])) == len(chart.get("data", []))
            )
            if not valid_chart:
                section["chart"] = None
                continue
            chart["title"] = chart.get("title") or section.get("heading", "Assignment chart")
            chart["dataset_label"] = chart.get("dataset_label") or ""
            chart["labels"] = [str(value) for value in chart["labels"]]
            chart["data"] = [float(value) for value in chart["data"]]
        except (TypeError, ValueError):
            section["chart"] = None
    for index, reference in enumerate(draft["references"], 1):
        reference.setdefault("id", index)
        reference.setdefault("title", "Untitled source")
        reference.setdefault("url", "")
        reference.setdefault("citation", reference.get("title", "Untitled source"))
    assignment_repository.save_draft(item.id, draft)
    humanized_draft = {**draft, "sections": state.get("humanized_sections", draft["sections"]), "author": state.get("author_name") or ""}
    assignment_repository.save_humanized_draft(item.id, humanized_draft)
    return {
        "configured": bool(state.get("configured")),
        "draft": draft,
        "humanized_draft": humanized_draft,
        "message": state.get("generation_message", ""),
        "validation_passed": bool(state.get("validation_passed")),
        "stage_logs": state.get("stage_logs", []),
    }
