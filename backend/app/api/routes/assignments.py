from fastapi import APIRouter, File, UploadFile, HTTPException
from pydantic import BaseModel
from app.schemas.assignment import Assignment, AssignmentCreate, DraftRequest
from app.services import assignment_service
from app.services.analysis_service import draft_assignment

router = APIRouter()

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
    return await draft_assignment(context, request.prompt)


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
