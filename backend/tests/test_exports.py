from datetime import datetime, timezone

from app.api.routes import assignments as assignment_routes
from app.schemas.assignment import Assignment


async def test_assignment_with_image_chart_validates_and_exports(monkeypatch):
    row = {
        "id": "chart-row", "title": "Diagram export", "description": "Brief", "course": "Systems",
        "due_date": None, "status": "In progress", "created_at": datetime.now(timezone.utc).isoformat(),
        "attachment_names": [], "draft_json": {"title": "Diagram export", "sections": [{
            "heading": "Architecture", "body": "A generated diagram illustrates the architecture.",
            "chart": {"caption": "Test diagram", "image_path": "exports/test.png"},
        }]}, "humanized_draft_json": {"title": "Diagram export", "sections": [{
            "heading": "Architecture", "body": "The polished diagram illustrates the architecture.",
            "chart": {"caption": "Test diagram", "image_url": "https://example.org/test.png"},
        }]},
    }
    assignment = Assignment.model_validate(row)
    chart = assignment.draft_json.sections[0].chart
    assert chart.type == "image" and chart.title == "Test diagram"
    assert chart.image_path == "exports/test.png"
    humanized_chart = assignment.humanized_draft_json.sections[0].chart
    assert humanized_chart.type == "image" and humanized_chart.image_url == "https://example.org/test.png"
    monkeypatch.setattr(assignment_routes.assignment_service, "get_assignment", lambda _id: assignment)
    monkeypatch.setattr(assignment_routes.google_token_repository, "get", lambda: {"profile_name": "SQLite Student"})
    docx_response = await assignment_routes.assignments_export_docx("chart-row", "original")
    pdf_response = await assignment_routes.assignments_export_pdf("chart-row", "original")
    assert docx_response.status_code == 200 and docx_response.body.startswith(b"PK")
    assert pdf_response.status_code == 200 and pdf_response.body.startswith(b"%PDF")
