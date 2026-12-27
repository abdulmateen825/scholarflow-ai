import httpx
import pytest
from fastapi.testclient import TestClient

from app.api.routes import workspace_google
from app.api.routes.workspace_google import GoogleWorkflows
from app.main import app
from app.repositories.assignment_repository import assignment_repository
from app.schemas.assignment import Assignment
from app.services import ingest_service

WORK = {"id": "w1", "title": "Essay", "description": "Discuss.", "alternateLink": "https://classroom.example/w1", "dueDate": {"year": 2026, "month": 5, "day": 4},
        "materials": [{"driveFile": {"driveFile": {"id": "f1", "title": "Brief.pdf", "alternateLink": "https://drive.example/f1"}}}, {"link": {"url": "https://example.org", "title": "Reading"}}]}


def google(monkeypatch, module, handler):
    monkeypatch.setattr(module, "google_client", lambda: httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    async def token(): return "token"
    monkeypatch.setattr(module.google_mcp, "access_token", token)


async def test_sync_reads_every_page_and_skips_a_refused_course(monkeypatch):
    def handler(request):
        path, page = request.url.path, request.url.params.get("pageToken")
        if path.endswith("/courses"):
            return httpx.Response(200, json={"courses": [{"id": "a", "name": "Art"}], "nextPageToken": "2"} if not page else {"courses": [{"id": "b", "name": "Biology"}]})
        if "/a/" in path:
            return httpx.Response(403)
        return httpx.Response(200, json={"courseWork": [WORK], "nextPageToken": "2"} if not page else {"courseWork": [{**WORK, "id": "w2"}]})
    google(monkeypatch, workspace_google, handler)
    assert await GoogleWorkflows().sync() == {"imported": 2, "updated": 0, "skipped_courses": 1}


def test_repeated_sync_keeps_uploads_and_adds_nothing():
    def sync(): assignment_repository.upsert_classroom(GoogleWorkflows._assignment_from_classroom({"id": "c", "name": "History"}, WORK))
    sync()
    row = assignment_repository.list()[0]
    assignment_repository.update_documents(row["id"], row["attachment_names"], "Uploaded brief")
    sync()
    sync()
    row = assignment_repository.list()[0]
    assert row["extracted_text"] == "Uploaded brief" and len(row["attachment_names"]) == 2 and row["classroom_materials"][0]["id"] == "f1"


async def test_attached_files_and_rubric_are_read_and_failures_are_noted(monkeypatch):
    work = {**WORK, "materials": [*WORK["materials"], {"driveFile": {"driveFile": {"id": "f2", "title": "Private.docx"}}}, {"driveFile": {"driveFile": {"id": "f3", "title": "Photo.png"}}}]}
    def handler(request):
        path = request.url.path
        if path.endswith("/rubrics"):
            return httpx.Response(200, json={"rubrics": [{"criteria": [{"title": "Argument", "description": "Clear thesis", "levels": [{"title": "Strong", "points": 10}]}]}]})
        if "courseWork" in path:
            return httpx.Response(200, json=work)
        if path.endswith("f1/export"):
            return httpx.Response(200, content="Write 900 words.".encode())
        if path.endswith("f1"):
            return httpx.Response(200, json={"mimeType": "application/vnd.google-apps.document"})
        return httpx.Response(200, json={"mimeType": "image/png"}) if path.endswith("f3") else httpx.Response(404)
    google(monkeypatch, ingest_service, handler)
    assignment_repository.upsert_classroom(GoogleWorkflows._assignment_from_classroom({"id": "c", "name": "History"}, WORK))
    materials, rubric, notes = await ingest_service.collect(Assignment.model_validate(assignment_repository.list()[0]))
    assert materials[0]["text"] == "Write 900 words." and "Clear thesis" in rubric
    assert any("Private.docx" in note and "did not allow" in note for note in notes) and any("Photo.png" in note for note in notes)


def test_link_lines_from_earlier_versions_are_ignored():
    assert ingest_service.without_links("Course link: x\nDue time: 02:00\nReal text") == "Real text"


@pytest.mark.parametrize("path", ["/api/v1/auth/google/callback?error=access_denied&state=x"])
def test_declining_google_returns_to_the_app(path):
    response = TestClient(app).get(path, follow_redirects=False)
    assert response.status_code == 307 and response.headers["location"].endswith("/?google=cancelled")
