from fastapi import APIRouter, HTTPException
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
        "configured": result["configured"],
        "summary": result.get("summary", ""),
        "requirements": result.get("requirements", []),
        "outline": result.get("outline", []),
        "needs_external_research": result.get("needs_external_research", False),
        "needs_charts": result.get("needs_charts", False),
        "notes": result.get("notes", []),
        "message": "" if result["configured"] else "The writing service is unavailable, so lines were copied from the brief.",
    }
