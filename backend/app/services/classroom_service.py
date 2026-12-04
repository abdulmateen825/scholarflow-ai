import httpx
from fastapi import HTTPException
from app.integrations.google_http import google_client


CLASSROOM_API = "https://classroom.googleapis.com/v1"


def _project_permission_denied(response: httpx.Response) -> bool:
    try:
        error = response.json().get("error", {})
    except ValueError:
        return False
    message = str(error.get("message", ""))
    details = str(error.get("details", ""))
    return "ProjectPermissionDenied" in message or "ProjectPermissionDenied" in details


async def submit_assignment_to_classroom(
    access_token: str,
    course_id: str,
    coursework_id: str,
    drive_file_id: str,
    drive_web_link: str,
    classroom_link: str = "",
) -> dict:
    headers = {"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"}
    base = f"{CLASSROOM_API}/courses/{course_id}/courseWork/{coursework_id}/studentSubmissions"
    try:
        async with google_client() as client:
            response = await client.get(base, params={"userId": "me", "pageSize": 100}, headers=headers)
            response.raise_for_status()
            submissions = response.json().get("studentSubmissions", [])
            if not submissions:
                raise HTTPException(404, "No Google Classroom student submission was found for this coursework.")
            submission_id = submissions[0].get("id")
            if not submission_id:
                raise HTTPException(502, "Google Classroom returned a submission without an id.")
            submission_url = f"{base}/{submission_id}"
            attached = await client.post(
                f"{submission_url}:modifyAttachments",
                headers=headers,
                json={"addAttachments": [{"driveFile": {"id": drive_file_id}}]},
            )
            if attached.status_code == 403 and _project_permission_denied(attached):
                return {
                    "status": "uploaded_to_drive_manual_attach_required",
                    "drive_web_link": drive_web_link,
                    "classroom_link": classroom_link,
                    "message": "Google Classroom does not allow this OAuth project to attach files to externally created coursework. Attach the saved Drive file manually.",
                }
            if attached.status_code in (401, 403):
                raise HTTPException(attached.status_code, "Google Classroom denied attachment. Reconnect Google in Integrations and confirm classroom.coursework.me scope.")
            attached.raise_for_status()
            turned_in = await client.post(f"{submission_url}:turnIn", headers=headers, json={})
            turned_in.raise_for_status()
            return {
                "status": "submitted",
                "submission_id": submission_id,
                "drive_web_link": drive_web_link,
                "classroom_link": classroom_link,
            }
    except HTTPException:
        raise
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 401:
            raise HTTPException(401, "Google authorization expired. Reconnect Google in Integrations.") from exc
        raise HTTPException(502, f"Google Classroom submission failed with HTTP {exc.response.status_code}.") from exc
    except httpx.HTTPError as exc:
        raise HTTPException(502, "Google Classroom could not be reached to submit this assignment.") from exc
