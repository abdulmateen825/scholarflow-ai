import base64
import io
from uuid import uuid4

import pymupdf
import httpx
import pytest
from docx import Document
from fastapi import HTTPException
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from app.api.routes import assignments as assignment_routes
from app.repositories.assignment_repository import assignment_repository
from app.schemas.assignment import AssignmentCreate, AssignmentDraft, DraftSection
from app.services.assignment_service import create_assignment
from app.services import classroom_service, drive_upload_service
from app.services.export_service import export_draft


@pytest.mark.asyncio
async def test_drive_upload_uses_related_multipart(monkeypatch):
    class Response:
        status_code = 200
        def __init__(self, payload): self.payload = payload
        def raise_for_status(self): return None
        def json(self): return self.payload

    class Client:
        last_headers = None
        last_body = None
        def __init__(self, **_kwargs): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *_args): return None
        async def get(self, _url, **_kwargs): return Response({"files": [{"id": "folder-1"}]})
        async def post(self, _url, **kwargs):
            Client.last_headers = kwargs["headers"]
            Client.last_body = kwargs["content"]
            return Response({"id": "drive-1", "name": "Draft.docx", "webViewLink": "https://drive.google.com/file/d/drive-1"})

    monkeypatch.setattr(drive_upload_service.httpx, "AsyncClient", Client)
    result = await drive_upload_service.upload_file_to_drive("token", "Draft.docx", b"docx-bytes", "application/docx")
    assert result["file_id"] == "drive-1"
    assert Client.last_headers["Content-Type"].startswith("multipart/related; boundary=")
    assert b"Draft.docx" in Client.last_body and b"docx-bytes" in Client.last_body


def _classroom_client(monkeypatch, handler):
    original = httpx.AsyncClient
    def factory(**kwargs):
        return original(transport=httpx.MockTransport(handler), **kwargs)
    monkeypatch.setattr(classroom_service.httpx, "AsyncClient", factory)


@pytest.mark.asyncio
async def test_classroom_submission_attaches_then_turns_in(monkeypatch):
    seen = []
    def handler(request):
        seen.append((request.method, request.url.path))
        if request.method == "GET":
            return httpx.Response(200, json={"studentSubmissions": [{"id": "submission-1", "associatedWithDeveloper": True}]})
        return httpx.Response(200, json={})
    _classroom_client(monkeypatch, handler)
    result = await classroom_service.submit_assignment_to_classroom(
        "token", "course-1", "work-1", "drive-1", "https://drive.google.com/file/d/drive-1", "https://classroom.google.com/work"
    )
    assert result["status"] == "submitted"
    assert any(path.endswith(":modifyAttachments") for _, path in seen)
    assert any(path.endswith(":turnIn") for _, path in seen)


@pytest.mark.asyncio
async def test_project_permission_denied_returns_manual_attach_fallback(monkeypatch):
    seen = []
    def handler(request):
        seen.append(request.url.path)
        if request.method == "GET":
            return httpx.Response(200, json={"studentSubmissions": [{"id": "submission-1", "associatedWithDeveloper": True}]})
        return httpx.Response(403, json={"error": {"message": "ProjectPermissionDenied: app cannot modify this submission"}})
    _classroom_client(monkeypatch, handler)
    result = await classroom_service.submit_assignment_to_classroom(
        "token", "course-1", "work-1", "drive-1", "https://drive.google.com/file/d/drive-1", "https://classroom.google.com/work"
    )
    assert result["status"] == "uploaded_to_drive_manual_attach_required"
    assert result["drive_web_link"].endswith("drive-1")
    assert result["classroom_link"].endswith("/work")
    assert not any(path.endswith(":turnIn") for path in seen)


async def test_coursework_from_a_teacher_is_never_changed_by_the_app(monkeypatch):
    seen = []
    def handler(request):
        seen.append(request.method)
        return httpx.Response(200, json={"studentSubmissions": [{"id": "s1", "state": "CREATED", "alternateLink": "https://classroom.google.com/s1"}]})
    _classroom_client(monkeypatch, handler)
    options = await classroom_service.hand_in_options("token", "course-1", "work-1")
    assert options == {"mode": "manual", "handed_in": False, "classroom_link": "https://classroom.google.com/s1"}
    result = await classroom_service.submit_assignment_to_classroom("token", "course-1", "work-1", "d1", "https://drive.google.com/d1", "")
    assert result["status"] == "uploaded_to_drive_manual_attach_required" and result["classroom_link"].endswith("/s1")
    assert set(seen) == {"GET"}


async def test_nothing_is_submitted_without_approval():
    item = create_assignment(AssignmentCreate(title="Essay"))
    with pytest.raises(HTTPException, match="Explicit approval"):
        await assignment_routes.assignments_approve_and_submit(item.id, assignment_routes.ApproveAndSubmitRequest(format="gdoc"))
    assert (await assignment_routes.assignments_hand_in(item.id))["mode"] == "none"


@pytest.mark.asyncio
async def test_drive_and_local_exports_share_latest_draft_bytes(monkeypatch):
    saved = create_assignment(AssignmentCreate(title="Consensus study", description="Instructions only", course="CS-412"))
    assignment_repository.save_draft(saved.id, {"title": "Consensus study", "sections": [{"heading": "Original analysis", "body": "Original drafted paragraph.\nCourse link: https://classroom.invalid"}], "references": []})
    assignment_repository.save_humanized_draft(saved.id, {"title": "Consensus study", "sections": [{"heading": "Polished analysis", "body": "Humanized drafted paragraph.\nGoogle Drive material: metadata leak"}], "references": []})
    monkeypatch.setattr(assignment_routes, "_require_submission_scopes", lambda: None)
    monkeypatch.setattr(assignment_routes.google_token_repository, "get", lambda: {"profile_name": "SQLite Student"})
    async def token(): return "access-token"
    monkeypatch.setattr(assignment_routes.google_mcp, "access_token", token)
    uploads = []
    async def upload(_token, filename, content, mime_type, convert_to=""):
        uploads.append(content)
        return {"file_id": "f1", "name": filename, "web_view_link": "https://drive.invalid/f1"}
    monkeypatch.setattr(assignment_routes, "upload_file_to_drive", upload)

    for format_name, local_export in (("docx", assignment_routes.assignments_export_docx), ("pdf", assignment_routes.assignments_export_pdf)):
        for version, local_version, expected in (("original", "original", "Original drafted paragraph."), ("humanized", "polished", "Humanized drafted paragraph.")):
            local = await local_export(saved.id, local_version)
            await assignment_routes.assignments_save_to_drive(saved.id, assignment_routes.SaveToDriveRequest(format=format_name, version=version))
            # Files carry their time of writing, so the copies are compared by what a reader sees.
            for data in (uploads.pop(), local.body):
                if format_name == "docx":
                    document = Document(io.BytesIO(data))
                    text = "\n".join(paragraph.text for paragraph in document.paragraphs)
                    assert document.core_properties.author == "SQLite Student"
                else:
                    with pymupdf.open(stream=data, filetype="pdf") as pdf:
                        text = "\n".join(page.get_text() for page in pdf)
                        assert pdf.metadata["author"] == "SQLite Student"
                assert expected in text
                assert "Course link:" not in text and "Google Drive material:" not in text
async def test_student_edits_are_saved_as_the_assignment_draft():
    item = create_assignment(AssignmentCreate(title="Field notes", course="Biology"))
    payload = AssignmentDraft(title="Field notes", sections=[DraftSection(heading="Observations", body="The leaves have serrated edges.", image={"query": "leaf", "url": "data:image/png;base64,YQ==", "caption": "Leaf sample"})])

    result = await assignment_routes.assignments_save_draft(item.id, payload)

    assert result.draft_json.sections[0].body == "The leaves have serrated edges."
    assert result.draft_json.sections[0].image.url == "data:image/png;base64,YQ=="


@pytest.mark.asyncio
async def test_image_chart_path_is_embedded_with_caption():
    from app.core.config import settings
    path = settings.export_assets_dir / f"test-diagram-{uuid4().hex}.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    figure = Figure(figsize=(2, 1), dpi=72)
    FigureCanvasAgg(figure)
    figure.subplots().plot([0, 1], [0, 1])
    figure.savefig(path, format="png")
    data_url = "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode("ascii")
    draft = {"title": "Image chart", "author": "Student", "sections": [{
            "heading": "Architecture", "body": "The diagram shows the service flow.",
            "chart": {"caption": "Architecture diagram", "image_path": str(path)},
        }, {
            "heading": "Field image", "body": "A student-added image.",
            "image": {"query": "field-image.png", "url": data_url, "caption": "Student field image"},
        }]}
    try:
        docx_bytes = await export_draft(draft, "docx")
        document = Document(io.BytesIO(docx_bytes))
        assert len(document.inline_shapes) == 2
        assert any(paragraph.text == "Figure 1. Architecture diagram" for paragraph in document.paragraphs)
        assert any(paragraph.text == "Figure 2. Student field image" for paragraph in document.paragraphs)

        pdf_bytes = await export_draft(draft, "pdf")
        with pymupdf.open(stream=pdf_bytes, filetype="pdf") as pdf:
            assert any(page.get_images(full=True) for page in pdf)
            assert "Architecture diagram" in "\n".join(page.get_text() for page in pdf)
            assert "Student field image" in "\n".join(page.get_text() for page in pdf)
    finally:
        path.unlink(missing_ok=True)
