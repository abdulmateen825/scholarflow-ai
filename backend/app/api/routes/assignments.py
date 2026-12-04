from fastapi import APIRouter, File, UploadFile, HTTPException, Response, Query
from pydantic import BaseModel
from app.schemas.assignment import Assignment, AssignmentCreate, DraftRequest
from app.services import assignment_service
from app.services.analysis_service import draft_assignment
from app.services.research_service import search_topic
from app.core.config import settings
from app.repositories.assignment_repository import assignment_repository
from app.services.export_service import build_docx, build_pdf
import re

router = APIRouter()

def _export_filename(title: str, extension: str) -> str:
    stem = re.sub(r"[^A-Za-z0-9_-]+", "-", title).strip("-")[:70] or "assignment"
    return f"{stem}.{extension}"

class StatusRequest(BaseModel):
    status: str


@router.get("/", response_model=list[Assignment])
async def assignments_list():
    return assignment_service.list_assignments()


@router.post("/", response_model=Assignment, status_code=201)
async def assignments_create(payload: AssignmentCreate):
    return assignment_service.create_assignment(payload)


@router.get("/{assignment_id}", response_model=Assignment)
async def assignments_get(assignment_id: str):
    return assignment_service.get_assignment(assignment_id)


@router.post("/{assignment_id}/draft")
async def assignments_draft(assignment_id: str, request: DraftRequest):
    item = assignment_service.get_assignment(assignment_id)
    context = "\n\n".join(filter(None, [item.title, item.course, item.description, item.extracted_text]))
    research = await search_topic(f"{item.title} {request.prompt}".strip()) if settings.tavily_api_key else {"configured":False,"results":[]}
    sources = (research.get("results", []) or [])[:5]
    result = await draft_assignment(context, request.prompt, sources)
    if not result.get("configured") or result.get("message"):
        return result
    draft = {key: result.get(key) for key in ("title", "sections", "references")}
    assignment_repository.save_draft(assignment_id, draft)
    return {"configured":True,"draft":draft,"message":"" if research.get("configured") else "Live web references are unconfigured; this draft contains no external references."}


@router.post("/{assignment_id}/upload", response_model=Assignment)
async def assignments_upload(assignment_id: str, files: list[UploadFile] = File(...)):
    return await assignment_service.upload_attachments(assignment_id, files)

@router.patch("/{assignment_id}/status")
async def assignments_status(assignment_id: str, request: StatusRequest):
    if request.status not in {"Not started", "In progress", "Completed"}:
        raise HTTPException(422, "Invalid assignment status")
    assignment_service.get_assignment(assignment_id)
    from app.repositories.assignment_repository import assignment_repository
    assignment_repository.set_status(assignment_id, request.status)
    return assignment_service.get_assignment(assignment_id)

@router.delete("/{assignment_id}", status_code=204)
async def assignments_delete(assignment_id: str):
    from app.repositories.assignment_repository import assignment_repository
    if not assignment_repository.delete(assignment_id):
        raise HTTPException(404, "Assignment not found")

@router.get("/{assignment_id}/export/docx")
async def assignments_export_docx(assignment_id: str, version: str = Query("original", pattern="^(original|polished)$")):
    item=assignment_service.get_assignment(assignment_id)
    selected_draft = item.humanized_draft_json if version == "polished" else item.draft_json
    if not selected_draft: raise HTTPException(409, "The selected draft version is not available")
    payload = item.model_dump(mode="json")
    payload["draft_json"] = selected_draft
    data=await build_docx(payload)
    return Response(data,media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",headers={"Content-Disposition":f'attachment; filename="{_export_filename(item.title,"docx")}"'})

@router.get("/{assignment_id}/export/pdf")
async def assignments_export_pdf(assignment_id: str, version: str = Query("original", pattern="^(original|polished)$")):
    item=assignment_service.get_assignment(assignment_id)
    selected_draft = item.humanized_draft_json if version == "polished" else item.draft_json
    if not selected_draft: raise HTTPException(409, "The selected draft version is not available")
    payload = item.model_dump(mode="json")
    payload["draft_json"] = selected_draft
    data=await build_pdf(payload)
    return Response(data,media_type="application/pdf",headers={"Content-Disposition":f'attachment; filename="{_export_filename(item.title,"pdf")}"'})
