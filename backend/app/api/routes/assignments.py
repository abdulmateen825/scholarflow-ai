from fastapi import APIRouter, File, UploadFile, HTTPException, Response, Query
from pydantic import BaseModel, Field
from typing import Literal
from app.schemas.assignment import Assignment, AssignmentCreate, AssignmentDraft, DraftRequest
from app.services import assignment_service
from app.services.draft_service import draft_assignment_record
from app.repositories.assignment_repository import assignment_repository
from app.services.export_service import export_document, export_draft
from app.services.drive_upload_service import upload_file_to_drive
from app.services.classroom_service import hand_in_options, submit_assignment_to_classroom
from app.integrations.google_mcp import google_mcp
from app.repositories.google_token_repository import google_token_repository
from app.documents.legacy import draft_to_document
from app.documents.read import walk
from app.repositories.source_repository import source_repository
from app.services import document_service, picture_service
from app.services.profile_service import google_author_name
import re

router = APIRouter()

def _export_filename(title: str, extension: str) -> str:
    stem = re.sub(r"[^A-Za-z0-9_-]+", "-", title).strip("-")[:70] or "assignment"
    return f"{stem}.{extension}"

class StatusRequest(BaseModel):
    status: str


class SaveToDriveRequest(BaseModel):
    format: Literal["docx", "pdf", "gdoc"] = "docx"
    version: Literal["humanized", "original"] = "original"


class ApproveAndSubmitRequest(SaveToDriveRequest):
    approved: bool = False


def _require_submission_scopes() -> None:
    token = google_token_repository.get()
    scopes = set((token or {}).get("scopes", "").split())
    required = {
        "https://www.googleapis.com/auth/drive.file",
        "https://www.googleapis.com/auth/classroom.coursework.me",
    }
    if not token or not required.issubset(scopes):
        raise HTTPException(403, "Reconnect Google in Integrations and authorize both drive.file and classroom.coursework.me scopes before saving or submitting.")


DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
GOOGLE_DOC_MIME = "application/vnd.google-apps.document"


async def _export_assignment(item, request: SaveToDriveRequest) -> tuple[bytes, str, str]:
    """The last saved text. A Google Doc starts as the Word file, which Drive converts."""
    profile_name = str((google_token_repository.get() or {}).get("profile_name") or "").strip()
    details = " | ".join(filter(None, [item.course, f"Due {item.due_date:%d %B %Y}" if item.due_date else ""]))
    target = "pdf" if request.format == "pdf" else "docx"
    if request.version == "humanized":
        if not item.humanized_draft_json:
            raise HTTPException(409, "The selected draft version is not available")
        draft = item.humanized_draft_json.model_dump(mode="json")
        draft["title"] = draft.get("title") or item.title
        data = await export_draft(draft, target, author=draft.get("author") or profile_name or await google_author_name(), details=details)
    else:
        saved = document_service.load(item.id)
        if not saved:
            raise HTTPException(409, "The selected draft version is not available")
        data = await export_document(saved["content"], saved["sources"], saved["citation_style"], target, author=saved["author"] or profile_name or await google_author_name(), details=details)
    return (data, "application/pdf", "pdf") if target == "pdf" else (data, DOCX_MIME, "docx")


async def _save_to_drive(item, request: SaveToDriveRequest) -> dict:
    content, mime_type, extension = await _export_assignment(item, request)
    access_token = await google_mcp.access_token()
    if request.format == "gdoc":
        return await upload_file_to_drive(access_token, item.title, content, mime_type, convert_to=GOOGLE_DOC_MIME)
    return await upload_file_to_drive(access_token, _export_filename(item.title, extension), content, mime_type)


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
    return await draft_assignment_record(assignment_service.get_assignment(assignment_id), request.prompt)


@router.put("/{assignment_id}/draft", response_model=Assignment)
async def assignments_save_draft(assignment_id: str, request: AssignmentDraft):
    assignment_service.get_assignment(assignment_id)
    content, sources = draft_to_document(request.model_dump(mode="json"))
    known = {item["url"]: item["id"] for item in source_repository.list(assignment_id) if item["url"]}
    if any(known.get(item["url"]) != item["id"] for item in sources):
        # The older format numbers sources from 1, so match them to the stored ids by address.
        number = source_repository.next_number(assignment_id)
        renamed = {}
        for item in sources:
            renamed[item["id"]] = known.get(item["url"]) or f"S{number}"
            number += item["url"] not in known
        source_repository.save(assignment_id, [{**item, "id": renamed[item["id"]]} for item in sources if item["url"] not in known])
        for node in walk(content):
            if node.get("type") == "citation":
                node["attrs"]["sourceId"] = renamed[node["attrs"]["sourceId"]]
    document_service.replace(assignment_id, content, "Before an edit in the older format", author=request.author)
    return assignment_service.get_assignment(assignment_id)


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
    picture_service.delete_uploads(assignment_id)

@router.get("/{assignment_id}/export/docx")
async def assignments_export_docx(assignment_id: str, version: str = Query("original", pattern="^(original|polished)$")):
    item=assignment_service.get_assignment(assignment_id)
    data, media_type, _ = await _export_assignment(item, SaveToDriveRequest(format="docx", version="humanized" if version == "polished" else "original"))
    return Response(data,media_type=media_type,headers={"Content-Disposition":f'attachment; filename="{_export_filename(item.title,"docx")}"'})

@router.get("/{assignment_id}/export/pdf")
async def assignments_export_pdf(assignment_id: str, version: str = Query("original", pattern="^(original|polished)$")):
    item=assignment_service.get_assignment(assignment_id)
    data, media_type, _ = await _export_assignment(item, SaveToDriveRequest(format="pdf", version="humanized" if version == "polished" else "original"))
    return Response(data,media_type=media_type,headers={"Content-Disposition":f'attachment; filename="{_export_filename(item.title,"pdf")}"'})


@router.post("/{assignment_id}/save-to-drive")
async def assignments_save_to_drive(assignment_id: str, request: SaveToDriveRequest):
    _require_submission_scopes()
    item = assignment_service.get_assignment(assignment_id)
    result = await _save_to_drive(item, request)
    return {"status": "saved_to_drive", **result, "drive_web_link": result.get("web_view_link", ""), "format": request.format, "version": request.version}


@router.get("/{assignment_id}/hand-in")
async def assignments_hand_in(assignment_id: str):
    """Whether Classroom lets this app hand the work in, or the student has to attach it there."""
    item = assignment_service.get_assignment(assignment_id)
    if not item.classroom_course_id or not item.classroom_coursework_id:
        return {"mode": "none", "handed_in": False, "classroom_link": ""}
    options = await hand_in_options(await google_mcp.access_token(), item.classroom_course_id, item.classroom_coursework_id)
    return {**options, "classroom_link": options["classroom_link"] or item.classroom_link or ""}


@router.post("/{assignment_id}/approve-and-submit")
async def assignments_approve_and_submit(assignment_id: str, request: ApproveAndSubmitRequest):
    if request.approved is not True:
        raise HTTPException(400, "Explicit approval is required before submitting to Google Classroom.")
    _require_submission_scopes()
    item = assignment_service.get_assignment(assignment_id)
    if not item.classroom_course_id or not item.classroom_coursework_id:
        raise HTTPException(409, "This assignment is not linked to Google Classroom coursework and cannot be submitted automatically.")
    uploaded = await _save_to_drive(item, request)
    access_token = await google_mcp.access_token()
    result = await submit_assignment_to_classroom(
        access_token,
        item.classroom_course_id,
        item.classroom_coursework_id,
        uploaded["file_id"],
        uploaded.get("web_view_link", ""),
        item.classroom_link or "",
    )
    return {**result, "drive_file_id": uploaded["file_id"], "drive_web_link": uploaded.get("web_view_link", ""), "format": request.format, "version": request.version}
