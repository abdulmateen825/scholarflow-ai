import logging

from app.agents import llm
from app.agents.nodes.common import counted, progress
from app.agents.prompts import render
from app.agents.schemas import DiagramOutput, Figure
from app.integrations.images import find_image
from app.services import mermaid_service

logger = logging.getLogger("scholarflow.agent")
DIAGRAM_ATTEMPTS = 3
# Leave enough calls for the review and one rewrite.
RESERVED_CALLS = 3


def next_wanting(state: dict, need: str, step: str) -> dict | None:
    done = state.get("attempts") or {}
    return next((item for item in state["outline"] if item[need] and f"{step}:{item['id']}" not in done), None)


async def make_diagram(heading: str, brief: str, content: str) -> DiagramOutput | str:
    """A checked diagram, or the reason there is none."""
    problem = ""
    for _ in range(DIAGRAM_ATTEMPTS):
        if llm.calls_left() <= RESERVED_CALLS:
            return "the run was close to its limit of writing-service calls"
        error = f"\nYour last attempt was rejected by the Mermaid parser:\n{problem}\nReturn corrected code." if problem else ""
        result = await llm.structured("diagram", render("diagram", heading=heading, diagram_brief=brief or heading, content=content[:3500], error=error), DiagramOutput, max_tokens=1300, attempts=1)
        result.code = mermaid_service.clean(result.code)
        problem = await mermaid_service.problem_with(result.code)
        if not problem:
            return result
        logger.info("Diagram rejected: %s", problem[:200])
    return f"no valid version came back after {DIAGRAM_ATTEMPTS} attempts"


async def diagram_node(state: dict) -> dict:
    spec = next_wanting(state, "needs_diagram", "diagram")
    figures, errors = list(state["figures"]), list(state["errors"])
    content = next(item["content"] for item in state["sections"] if item["id"] == spec["id"])
    try:
        result = await make_diagram(spec["heading"], spec["diagram_brief"], content)
    except (llm.LLMInvalidOutput, mermaid_service.MermaidUnavailable) as exc:
        result = str(exc)
    if isinstance(result, str):
        errors.append(f"The diagram for \"{spec['heading']}\" was left out: {result}")
    else:
        figures.append(Figure(id=f"fig-{len(figures) + 1}", type="mermaid", section_id=spec["id"], caption=result.caption, code=result.code).model_dump())
    return {"figures": figures, "errors": errors, "attempts": counted(state, f"diagram:{spec['id']}"), "progress": progress(4, f"Diagram for \"{spec['heading']}\"")}


async def image_node(state: dict) -> dict:
    spec = next_wanting(state, "needs_image", "image")
    figures, errors = list(state["figures"]), list(state["errors"])
    try:
        found = await find_image(spec["image_query"], spec["image_kind"])
        if found:
            figures.append(Figure(id=f"fig-{len(figures) + 1}", type="image", section_id=spec["id"], **found).model_dump())
        else:
            errors.append(f"No suitable picture was found for \"{spec['heading']}\".")
    except RuntimeError:
        errors.append(f"Picture search did not answer for \"{spec['heading']}\".")
    return {"figures": figures, "errors": errors, "attempts": counted(state, f"image:{spec['id']}"), "progress": progress(5, f"Picture for \"{spec['heading']}\"")}


def has_diagram_left(state: dict) -> bool:
    return next_wanting(state, "needs_diagram", "diagram") is not None


def has_image_left(state: dict) -> bool:
    return next_wanting(state, "needs_image", "image") is not None


