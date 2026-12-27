import re

from app.agents import llm
from app.agents.nodes.plan import make_plan
from app.repositories.assignment_repository import assignment_repository
from app.services import ingest_service


async def analyze_assignment_record(item) -> dict:
    """Finds the summary, requirements and outline. Without a writing service it copies the brief's own lines."""
    materials, rubric, notes = await ingest_service.collect(item, refresh=True)
    brief = {"id": item.id, "title": item.title, "instructions": item.description, "course": item.course, "materials": materials, "rubric": rubric, "student_request": ""}
    try:
        plan = await make_plan(brief, "analyze")
    except llm.LLMError:
        text = "\n".join([item.description, *(material["text"] for material in materials)])
        lines = [line.strip(" -*\t") for line in text.splitlines() if re.search(r"\w", line)][:20]
        if not item.analysis_requirements:
            assignment_repository.save_analysis(item.id, (item.description or item.title)[:500], lines, [])
        return {"configured": False, "summary": (item.description or item.title)[:500], "requirements": lines, "outline": [], "notes": notes}
    outline = [section.model_dump() for section in plan.sections]
    assignment_repository.save_analysis(item.id, plan.summary, plan.requirements, outline)
    return {"configured": True, "summary": plan.summary, "requirements": plan.requirements, "outline": outline, "notes": notes,
            "needs_external_research": any(section.needs_research for section in plan.sections), "needs_charts": any(section.needs_diagram for section in plan.sections)}
