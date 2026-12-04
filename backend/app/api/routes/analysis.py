from fastapi import APIRouter, HTTPException
from app.core.config import settings
from app.schemas.assignment import AnalysisRequest
from app.services import assignment_service, analysis_service
from app.services.assignment_lock_service import assignment_lock

router = APIRouter()


@router.post("/analyze")
async def assignment_analyze(request: AnalysisRequest):
    item = assignment_service.get_assignment(request.assignment_id)
    content = "\n\n".join(filter(None, [item.title, item.description, item.extracted_text]))
    if not content.strip():
        raise HTTPException(400, "Add assignment instructions or upload a document before analysis")
    async with assignment_lock(item.id):
        result = await analysis_service.analyze_assignment_record(item)
    return {
        "configured": bool(result.get("configured", settings.groq_api_key)),
        "summary": result.get("summary", ""),
        "requirements": result.get("requirements", []),
        "outline": result.get("outline", []),
        "needs_external_research": result.get("needs_external_research", False),
        "needs_charts": result.get("needs_charts", False),
        "message": "" if result.get("configured", settings.groq_api_key) else "Groq analysis is unavailable; local requirement extraction was used.",
    }
