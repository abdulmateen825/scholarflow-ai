from fastapi import APIRouter, HTTPException
from app.agents import llm
from app.core.config import settings
from app.humanizer.metrics import analyze_text
from app.humanizer.schemas import HumanizeRequest
from app.repositories.assignment_repository import assignment_repository
from app.services import assignment_service
from app.services.humanizer_service import polish_draft

router = APIRouter()


def polish_ready() -> bool:
    return settings.humanizer_enabled and llm.configured()


@router.get("/status")
async def humanizer_status():
    return {"enabled": settings.humanizer_enabled, "configured": polish_ready(), "model": settings.humanizer_groq_model if polish_ready() else None}


@router.post("/analyze")
async def humanizer_analyze(request: HumanizeRequest):
    text = request.text or ""
    if request.assignment_id:
        item = assignment_service.get_assignment(request.assignment_id)
        text = "\n\n".join(section.body for section in item.draft_json.sections) if item.draft_json else item.description or item.extracted_text
    return {"configured": polish_ready(), "metrics": analyze_text(text), "message": "Local diagnostics only; no model tokens were used."}


@router.post("/refine")
async def humanizer_refine(request: HumanizeRequest):
    if not polish_ready():
        raise HTTPException(409, "Polishing is not set up on this server.")
    if not request.assignment_id:
        draft = {"title": "Polished text", "sections": [{"heading": "Polished text", "body": request.text or ""}], "references": []}
        result = await polish_draft(draft, request.tone, request.style_sample, request.personal_notes)
        result.refined_draft = None
        return result.model_dump(mode="json")
    item = assignment_service.get_assignment(request.assignment_id)
    if not item.draft_json:
        raise HTTPException(409, "Save a draft before polishing it.")
    result = await polish_draft(item.draft_json.model_dump(mode="json"), request.tone, request.style_sample, request.personal_notes)
    if request.save_to_assignment and result.configured:
        assignment_repository.save_humanized_draft(item.id, result.refined_draft)
    return result.model_dump(mode="json")
