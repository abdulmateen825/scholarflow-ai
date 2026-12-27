from app.agents.nodes.common import counted, progress
from app.repositories.assignment_repository import assignment_repository
from app.repositories.source_repository import source_repository
from app.schemas.assignment import Assignment
from app.services import ingest_service


async def ingest_node(state: dict) -> dict:
    item = Assignment.model_validate(assignment_repository.get(state["assignment"]["id"]))
    materials, rubric, notes = await ingest_service.collect(item)
    assignment = {
        "id": item.id, "title": item.title, "instructions": item.description, "due_date": item.due_date.isoformat() if item.due_date else None,
        "course": item.course, "materials": materials, "rubric": rubric, "student_request": state["assignment"].get("student_request", ""),
    }
    return {
        "assignment": assignment, "requirements": item.analysis_requirements, "errors": [*(state.get("errors") or []), *notes], "figures": [], "review": {},
        "sources": [], "next_source": source_repository.next_number(item.id), "attempts": counted(state, "ingest"), "progress": progress(1, "Brief read"),
    }
