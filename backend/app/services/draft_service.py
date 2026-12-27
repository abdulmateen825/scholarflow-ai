"""The original one-request draft call, kept for older clients. It now runs the agent and waits for it."""
from fastapi import HTTPException

from app.repositories.assignment_repository import assignment_repository
from app.services import run_service


async def draft_assignment_record(item, prompt: str = "") -> dict:
    run = await run_service.wait(run_service.start(item.id, prompt, "apa")["id"])
    if run["status"] != "done":
        raise HTTPException(503, run["error"] or "The draft could not be finished. Your saved draft was not changed.")
    draft = assignment_repository.get(item.id)["draft_json"]
    return {"configured": True, "draft": draft, "humanized_draft": None, "message": "", "validation_passed": not run["result"]["open_issues"], "stage_logs": run["result"]["notes"]}
