"""The editor's document: autosave, versions, sources, pictures, one-section rewrites and wording."""
from datetime import date
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, StringConstraints

from app.agents import llm
from app.api.routes.humanizer import polish_ready
from app.documents.citations import CitationStyle, format_sources
from app.humanizer.schemas import Tone
from app.repositories.source_repository import source_repository
from app.services import assignment_service, document_service, picture_service, section_service
from app.services.polish_service import polish_document

router = APIRouter()


class DocumentSave(BaseModel):
    content: dict
    author: str = Field(default="", max_length=160)
    citation_style: CitationStyle = "apa"
    revision: int | None = None


class ReferenceRequest(BaseModel):
    ids: list[str] = Field(max_length=200)
    style: CitationStyle = "apa"


class NewSource(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=400)]
    authors: list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]] = Field(default_factory=list, max_length=30)
    year: int | None = Field(default=None, ge=1000, le=2100)
    url: str = Field(default="", max_length=2000, pattern=r"^(https?://\S+)?$")
    container: str = Field(default="", max_length=300)
    kind: Literal["article", "web"] = "web"


class RewriteRequest(BaseModel):
    index: int = Field(ge=0, le=200)
    heading: str = Field(max_length=300)
    request: str = Field(default="", max_length=1000)


class PolishRequest(BaseModel):
    tone: Tone = "natural_student"
    style_sample: str | None = Field(default=None, max_length=1500)
    personal_notes: str | None = Field(default=None, max_length=3000)


class Diagram(BaseModel):
    code: str = Field(min_length=1, max_length=20_000)
    png: str = Field(max_length=14_000_000)
    svg: str = Field(default="", max_length=2_000_000)
    scale: float = Field(default=1, ge=0.1, le=8)


class DiagramBatch(BaseModel):
    items: list[Diagram] = Field(max_length=40)


@router.get("/{assignment_id}/document")
async def document_get(assignment_id: str):
    return document_service.load(assignment_id)


@router.put("/{assignment_id}/document")
async def document_put(assignment_id: str, request: DocumentSave):
    assignment_service.get_assignment(assignment_id)
    return document_service.save(assignment_id, request.content, request.author, request.citation_style, request.revision)


@router.get("/{assignment_id}/document/versions")
async def document_versions(assignment_id: str):
    return document_service.versions(assignment_id)


@router.get("/{assignment_id}/document/versions/{version_id}")
async def document_version(assignment_id: str, version_id: int):
    return document_service.version(assignment_id, version_id)


@router.post("/{assignment_id}/document/versions/{version_id}/restore")
async def document_restore(assignment_id: str, version_id: int):
    return document_service.restore(assignment_id, version_id)


@router.delete("/{assignment_id}/document/review/{section_id}")
async def review_dismiss(assignment_id: str, section_id: str):
    return document_service.set_review(assignment_id, section_id, [])


@router.delete("/{assignment_id}/document/notes", status_code=204)
async def notes_dismiss(assignment_id: str):
    document_service.clear_notes(assignment_id)


@router.post("/{assignment_id}/references")
async def references(assignment_id: str, request: ReferenceRequest):
    """The reference list for the cited sources, in the order the style asks for."""
    return format_sources([item for item in source_repository.list(assignment_id) if item["id"] in request.ids], request.style)


@router.post("/{assignment_id}/sources", status_code=201)
async def source_add(assignment_id: str, request: NewSource):
    assignment_service.get_assignment(assignment_id)
    source = {"id": f"S{source_repository.next_number(assignment_id)}", **request.model_dump(), "doi": "", "volume": "", "issue": "", "pages": "",
              "accessed": date.today().isoformat() if request.url else "", "snippet": "", "section_ids": []}
    source_repository.save(assignment_id, [source])
    return source


@router.post("/{assignment_id}/pictures", status_code=201)
async def picture_add(assignment_id: str, file: UploadFile = File(...)):
    assignment_service.get_assignment(assignment_id)
    return {"src": picture_service.save_upload(assignment_id, await file.read(picture_service.MAX_BYTES + 1))}


@router.get("/{assignment_id}/pictures/{name}")
async def picture_get(assignment_id: str, name: str):
    return FileResponse(picture_service.upload_path(assignment_id, name), headers={"Cache-Control": "private, max-age=31536000, immutable", "X-Content-Type-Options": "nosniff"})


@router.post("/{assignment_id}/diagrams", status_code=204)
async def diagrams_add(assignment_id: str, request: DiagramBatch):
    """Takes the drawings the browser made, so exports show exactly what the student saw."""
    assignment_service.get_assignment(assignment_id)
    for item in request.items:
        picture_service.save_diagram(item.code, item.png, item.svg, item.scale)


@router.post("/{assignment_id}/sections/rewrite")
async def section_rewrite(assignment_id: str, request: RewriteRequest):
    return await section_service.rewrite(assignment_id, request.index, request.heading, request.request)


@router.post("/{assignment_id}/document/polish")
async def document_polish(assignment_id: str, request: PolishRequest):
    if not polish_ready():
        raise HTTPException(409, "Polishing is not set up on this server.")
    current = document_service.load(assignment_id)
    if not current:
        raise HTTPException(409, "Save a draft before polishing it.")
    try:
        with llm.tracked(f"polish-{uuid4().hex}"):
            result = await polish_document(current["content"], request.tone, request.style_sample, request.personal_notes)
    except llm.LLMError as exc:
        raise HTTPException(409, str(exc)) from exc
    latest = document_service.load(assignment_id)
    if latest["revision"] != current["revision"]:
        raise HTTPException(409, "The draft changed while it was being polished, so nothing was replaced. Try again.")
    saved = document_service.polish_in_place(assignment_id, result.pop("content")) if result["changed"] else latest
    return {"document": saved, **{name: result[name] for name in ("changed", "paragraphs", "before", "after")}}
