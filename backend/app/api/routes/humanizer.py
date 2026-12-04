from fastapi import APIRouter, HTTPException
from app.core.config import settings
from app.humanizer.metrics import analyze_text
from app.humanizer.rewriter import rewriter
from app.humanizer.schemas import HumanizeRequest
from app.repositories.assignment_repository import assignment_repository
from app.services import assignment_service
from app.services.humanizer_service import humanize_draft_graph

router=APIRouter()

def _draft_text(draft: dict) -> str:
    return "\n\n".join(section.get("body", "") for section in draft.get("sections", []))

@router.get("/status")
async def humanizer_status():
    return {"enabled":settings.humanizer_enabled,"configured":rewriter.configured,"model":settings.humanizer_groq_model if rewriter.configured else None}

@router.post("/analyze")
async def humanizer_analyze(request: HumanizeRequest):
    if request.assignment_id:
        item=assignment_service.get_assignment(request.assignment_id)
        draft=item.draft_json or {}
        text=_draft_text(draft) or item.description or item.extracted_text
    else:
        text=request.text or ""
    return {"configured":rewriter.configured,"metrics":analyze_text(text),"message":"Local diagnostics only; no model tokens were used."}

@router.post("/refine")
async def humanizer_refine(request: HumanizeRequest):
    if request.assignment_id:
        item=assignment_service.get_assignment(request.assignment_id)
        original=item.draft_json.model_dump(mode="json") if item.draft_json else None
        source=item.description or item.extracted_text
        if not original and not source:
            raise HTTPException(409,"Add assignment instructions or generate a draft before polishing")
        original=original or {"title":item.title,"sections":[{"heading":"Polished text","body":source,"chart":None,"image":None}],"references":[]}
        result=await humanize_draft_graph(
            original, request.tone, request.style_sample, request.personal_notes,
            assignment_id=item.id, assignment_title=item.title,
        )
        if request.save_to_assignment and result.configured and result.refined_draft:
            assignment_repository.save_humanized_draft(item.id,result.refined_draft)
    else:
        draft={"title":"Polished text","sections":[{"heading":"Polished text","body":request.text or "","chart":None,"image":None}],"references":[]}
        result=await humanize_draft_graph(
            draft, request.tone, request.style_sample, request.personal_notes,
            include_refined_draft=False,
        )
    return result.model_dump(mode="json")
