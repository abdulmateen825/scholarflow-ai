import logging
from datetime import date, datetime, timezone
from urllib.parse import quote
from uuid import uuid4
import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from app.core.config import settings
from app.integrations.google_mcp import google_mcp
from app.integrations.google_http import google_client
from app.repositories.assignment_repository import assignment_repository
from app.services.assignment_service import get_assignment

logger = logging.getLogger(__name__)

class _ClassroomMcpUnavailable(Exception):
    pass

class DriveAttach(BaseModel):
    file_id: str = Field(min_length=1)

class DriveSearch(BaseModel):
    query: str = Field(default="", max_length=300)

class GoogleWorkflows:
    def __init__(self): self.router=APIRouter()

    async def sync(self):
        bearer_token = await google_mcp.access_token()
        try:
            records = await self._mcp_classroom_records(bearer_token)
        except (_ClassroomMcpUnavailable, httpx.HTTPError) as exc:
            logger.info("Falling back to Google Classroom REST API v1: %s", exc)
            records = await self._rest_classroom_records(bearer_token)
        imported = updated = 0
        for course, work in records:
            item = self._assignment_from_classroom(course, work)
            if not item:
                continue
            if assignment_repository.upsert_classroom(item): imported += 1
            else: updated += 1
        return {"imported":imported,"updated":updated}

    @staticmethod
    def _mcp_error(payload) -> str | None:
        if not isinstance(payload, dict):
            return None
        if payload.get("isError"):
            return "MCP tool returned isError=true"
        error = payload.get("error")
        if error:
            if isinstance(error, dict):
                return str(error.get("message") or error)
            return str(error)
        return None

    async def _mcp_classroom_records(self, bearer_token: str) -> list[tuple[dict, dict]]:
        courses = await google_mcp.call_tool("list_courses", {"courseStates":["ACTIVE"]}, bearer_token=bearer_token)
        error = self._mcp_error(courses)
        if error:
            raise _ClassroomMcpUnavailable(error)
        course_rows = courses.get("courses", []) if isinstance(courses, dict) else []
        records = []
        for course in course_rows:
            if not course.get("id"):
                continue
            works = await google_mcp.call_tool("list_course_work_summaries", {"courseId":course["id"]}, bearer_token=bearer_token)
            error = self._mcp_error(works)
            if error:
                raise _ClassroomMcpUnavailable(error)
            work_rows = works.get("courseWork", works.get("courseWorkSummaries", [])) if isinstance(works, dict) else []
            records.extend((course, work) for work in work_rows if isinstance(work, dict))
        return records

    async def _rest_classroom_records(self, bearer_token: str) -> list[tuple[dict, dict]]:
        headers = {"Authorization": f"Bearer {bearer_token}"}
        try:
            async with google_client() as client:
                courses_response = await client.get(
                    "https://classroom.googleapis.com/v1/courses",
                    params={"courseStates":"ACTIVE", "pageSize":50}, headers=headers,
                )
                courses_response.raise_for_status()
                course_rows = courses_response.json().get("courses", [])
                records = []
                for course in course_rows:
                    course_id = course.get("id")
                    if not course_id:
                        continue
                    works_response = await client.get(
                        f"https://classroom.googleapis.com/v1/courses/{quote(str(course_id), safe='')}/courseWork",
                        params={"courseWorkStates":"PUBLISHED", "pageSize":50}, headers=headers,
                    )
                    if works_response.status_code == 403:
                        raise HTTPException(403, "Google Classroom denied coursework access. Enable classroom.coursework.students.readonly for teacher-created classes, then reconnect Google in Integrations.")
                    works_response.raise_for_status()
                    work_rows = works_response.json().get("courseWork", [])
                    records.extend((course, work) for work in work_rows if isinstance(work, dict))
                return records
        except HTTPException:
            raise
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 401:
                raise HTTPException(401, "Google authorization was rejected. Reconnect Google in Integrations.") from exc
            if exc.response.status_code == 403:
                raise HTTPException(403, "Google Classroom course access was denied. Enable classroom.courses.readonly, then reconnect Google in Integrations.") from exc
            raise HTTPException(502, f"Google Classroom REST API returned HTTP {exc.response.status_code}.") from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise HTTPException(502, "Google Classroom REST API request failed or returned invalid JSON.") from exc

    @staticmethod
    def _due_date(work: dict) -> str | None:
        value = work.get("dueDate", work.get("due_date"))
        if not value:
            return None
        if isinstance(value, str):
            try: return date.fromisoformat(value[:10]).isoformat()
            except ValueError: return None
        if isinstance(value, dict):
            try: return date(int(value["year"]), int(value["month"]), int(value["day"])).isoformat()
            except (KeyError, TypeError, ValueError): return None
        return None

    @staticmethod
    def _assignment_from_classroom(course: dict, work: dict) -> dict | None:
        external = str(work.get("id", ""))
        if not external:
            return None
        course_name = str(course.get("name", ""))
        section = str(course.get("section", "")).strip()
        if section:
            course_name = f"{course_name} - {section}" if course_name else section
        attachment_names, metadata = [], []
        if course.get("alternateLink"):
            metadata.append(f"Course link: {course['alternateLink']}")
        if work.get("alternateLink"):
            metadata.append(f"Classroom assignment: {work['alternateLink']}")
        due_time = work.get("dueTime", work.get("due_time"))
        if isinstance(due_time, dict) and ("hours" in due_time or "minutes" in due_time):
            metadata.append(f"Due time: {int(due_time.get('hours', 0)):02d}:{int(due_time.get('minutes', 0)):02d}")
        for material in work.get("materials", []) or []:
            drive_wrapper = material.get("driveFile") if isinstance(material, dict) else None
            drive_file = drive_wrapper.get("driveFile", drive_wrapper) if isinstance(drive_wrapper, dict) else None
            if not isinstance(drive_file, dict):
                continue
            title = str(drive_file.get("title") or drive_file.get("id") or "Google Drive file")
            link = str(drive_file.get("alternateLink") or "")
            attachment_names.append(f"{title} ({link})" if link else title)
            metadata.append(f"Google Drive material: {title}" + (f" ({link})" if link else ""))
        return {
            "id":uuid4().hex, "external_id":external,
            "title":work.get("title") or "Classroom assignment",
            "description":work.get("description") or "", "course":course_name,
            "due_date":GoogleWorkflows._due_date(work), "status":"Not started",
            "created_at":datetime.now(timezone.utc).isoformat(),
            "classroom_course_id":str(course.get("id") or ""),
            "classroom_coursework_id":external,
            "classroom_link":str(work.get("alternateLink") or ""),
            "attachment_names":attachment_names, "extracted_text":"\n".join(metadata),
        }

    async def files(self, query:str=""):
        result=await google_mcp.call_tool("search_files",{"query":query})
        if isinstance(result, dict) and result.get("error"):
            raise HTTPException(502, f"Drive search failed: {result['error']}")
        return result

    async def attach(self, assignment_id:str, file_id:str):
        item=get_assignment(assignment_id)
        content=await google_mcp.call_tool("read_file_content",{"fileId":file_id})
        if isinstance(content,dict) and content.get("error"): raise HTTPException(502,content["error"])
        text=str(content.get("text",content)) if isinstance(content,dict) else str(content)
        names=item.attachment_names+[f"Google Drive: {file_id}"]
        assignment_repository.update_documents(assignment_id,names,(item.extracted_text+"\n\n"+text)[:100000])
        return {"assignment_id":assignment_id,"file_id":file_id,"attached":True}

workflows=GoogleWorkflows()
router=workflows.router
@router.post("/classroom/sync")
async def sync_classroom(): return await workflows.sync()
@router.get("/drive/files")
async def drive_files(query:str=""): return await workflows.files(query)
@router.post("/assignments/{assignment_id}/attach-drive")
async def attach_drive(assignment_id:str, request:DriveAttach): return await workflows.attach(assignment_id,request.file_id)
