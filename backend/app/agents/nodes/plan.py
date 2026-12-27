import re

from app.agents import llm
from app.agents.nodes.common import counted, progress
from app.agents.prompts import render
from app.agents.schemas import Plan, SectionDraft
from app.services.ingest_service import without_links

BRIEF_LIMIT = 14_000
DEFAULT_WORDS = 900


def word_target(text: str) -> int:
    """The length the brief asks for. A range gives its middle, and a limit leaves a little room."""
    text = text.replace(",", "")
    if found := re.search(r"(\d{3,5})\s*(?:-|–|to|and)\s*(\d{3,5})\s*words?", text, re.I):
        return min(8000, (int(found[1]) + int(found[2])) // 2)
    if found := re.search(r"(?:no more than|maximum(?: of)?|max\.?|up to|under)\s+(\d{3,5})\s*words?", text, re.I):
        return min(8000, int(int(found[1]) * 0.92))
    if found := re.search(r"(\d{3,5})[\s-]*words?", text, re.I):
        return min(8000, int(found[1]))
    return DEFAULT_WORDS


def brief_text(assignment: dict, limit: int = BRIEF_LIMIT) -> str:
    """The brief and rubric in full, then as much of the attachments as fits, shared evenly between them."""
    parts = [f"Title: {assignment['title']}", f"Course: {assignment.get('course') or 'not given'}", f"Instructions:\n{assignment.get('instructions') or 'none written'}"]
    if assignment.get("student_request"):
        parts.append(f"What the student wants to focus on:\n{assignment['student_request']}")
    if assignment.get("rubric"):
        parts.append(f"Rubric:\n{assignment['rubric']}")
    text = "\n\n".join(parts)[:limit]
    files = [item for item in assignment.get("materials") or [] if item["status"] == "read"]
    share = (limit - len(text)) // max(1, len(files))
    if share > 200:
        text += "".join(f"\n\nAttached file \"{item['name']}\":\n{item['text'][:share]}" for item in files)
    return text


async def make_plan(assignment: dict, step: str = "plan") -> Plan:
    text = brief_text(assignment)
    target = word_target("\n".join([assignment.get("student_request") or "", without_links(assignment.get("instructions") or ""), text]))
    plan = await llm.structured(step, render("plan", brief=text, word_target=target), Plan, max_tokens=2600)
    total = sum(section.target_words for section in plan.sections)
    diagrams = images = 0
    for index, section in enumerate(plan.sections, 1):
        section.id = f"sec-{index}"
        # Keep the shares the model chose, but make them add up to what the brief asks for.
        section.target_words = max(60, min(1200, round(section.target_words * target / total)))
        section.needs_research = section.needs_research and bool(section.research_query.strip())
        section.needs_diagram = section.needs_diagram and diagrams < 2
        section.needs_image = section.needs_image and bool(section.image_query.strip()) and images < 2
        diagrams, images = diagrams + section.needs_diagram, images + section.needs_image
    return plan


async def plan_node(state: dict) -> dict:
    plan = await make_plan(state["assignment"])
    outline = [section.model_dump() for section in plan.sections]
    return {
        "work_type": plan.work_type, "summary": plan.summary, "requirements": state.get("requirements") or plan.requirements, "outline": outline,
        "sections": [SectionDraft(id=item["id"], status="needs_research" if item["needs_research"] else "pending").model_dump() for item in outline],
        "attempts": counted(state, "plan"), "progress": progress(2, "Outline ready"),
    }
