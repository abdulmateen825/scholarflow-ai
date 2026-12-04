from app.agents import humanize_only_graph
from app.humanizer.metrics import analyze_text
from app.humanizer.schemas import HumanizeMetrics, HumanizeResponse, Tone


async def humanize_draft_graph(
    draft: dict,
    tone: Tone = "natural_student",
    style_sample: str | None = None,
    personal_notes: str | None = None,
    assignment_id: str = "",
    assignment_title: str = "",
    include_refined_draft: bool = True,
) -> HumanizeResponse:
    state = await humanize_only_graph.ainvoke({
        "assignment_id": assignment_id,
        "assignment_title": assignment_title or draft.get("title", "Assignment"),
        "draft_title": draft.get("title", assignment_title or "Assignment"),
        "draft_sections": draft.get("sections", []),
        "references": draft.get("references", []),
        "tone": tone,
        "style_sample": style_sample or "",
        "personal_notes": personal_notes or "",
        "author_name": str(draft.get("author") or "").strip(),
        "load_author_profile": not bool(draft.get("author")),
    })
    response = state.get("humanize_result", {})
    if not response:
        original_text = "\n\n".join(section.get("body", "") for section in draft.get("sections", []))
        metric_data = analyze_text(original_text)
        metric_data.pop("paragraphs", None)
        response = {
            "configured": False,
            "refined_text": original_text,
            "before_metrics": HumanizeMetrics(**metric_data).model_dump(mode="json"),
            "after_metrics": HumanizeMetrics(**metric_data).model_dump(mode="json"),
            "paragraph_diagnostics": [],
            "message": "Humanization failed safely; the original text was kept.",
        }
    response["refined_draft"] = None
    if include_refined_draft:
        response["refined_draft"] = {
            "title": state.get("draft_title", draft.get("title", "Assignment")),
            "author": state.get("author_name") or draft.get("author", ""),
            "sections": state.get("humanized_sections", draft.get("sections", [])),
            "references": state.get("references", draft.get("references", [])),
        }
    return HumanizeResponse.model_validate(response)
