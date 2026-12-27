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
from app.services.classroom_service import CLASSROOM_API
from app.services.ingest_service import material_rows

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
            records, skipped = await self._rest_classroom_records(bearer_token)
        except HTTPException as refused:
            if refused.status_code == 401:
                raise
            logger.info("Classroom REST API refused, trying the MCP server: %s", refused.detail)
            try:
                records, skipped = await self._mcp_classroom_records(bearer_token), 0
            except (_ClassroomMcpUnavailable, httpx.HTTPError):
                raise refused from None
        imported = updated = 0
        for course, work in records:
            item = self._assignment_from_classroom(course, work)
            if not item:
                continue
            if assignment_repository.upsert_classroom(item): imported += 1
            else: updated += 1
        return {"imported":imported,"updated":updated,"skipped_courses":skipped}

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

    @staticmethod
    async def _pages(client: httpx.AsyncClient, url: str, params: dict, name: str) -> list[dict]:
        rows, token = [], ""
        while True:
            response = await client.get(url, params={**params, "pageSize": 100, **({"pageToken": token} if token else {})})
            response.raise_for_status()
            data = response.json()
            rows += [row for row in data.get(name, []) if isinstance(row, dict)]
            token = data.get("nextPageToken") or ""
            if not token:
                return rows

    async def _rest_classroom_records(self, bearer_token: str) -> tuple[list[tuple[dict, dict]], int]:
        records, refused = [], 0
        try:
            async with google_client() as client:
                client.headers["Authorization"] = f"Bearer {bearer_token}"
                courses = [course for course in await self._pages(client, f"{CLASSROOM_API}/courses", {"courseStates":"ACTIVE"}, "courses") if course.get("id")]
                for course in courses:
                    url = f"{CLASSROOM_API}/courses/{quote(str(course['id']), safe='')}/courseWork"
                    try:
                        records.extend((course, work) for work in await self._pages(client, url, {"courseWorkStates":"PUBLISHED"}, "courseWork"))
                    except httpx.HTTPStatusError as exc:
                        if exc.response.status_code not in (403, 404):
                            raise
                        refused += 1
            if courses and refused == len(courses):
                raise HTTPException(403, "Google Classroom denied coursework access. Reconnect Google in Connections and allow every Classroom permission.")
            return records, refused
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code in (401, 403):
                raise HTTPException(exc.response.status_code, "Google Classroom refused access. Reconnect Google in Connections.") from exc
            raise HTTPException(502, f"Google Classroom returned HTTP {exc.response.status_code}.") from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise HTTPException(502, "Google Classroom did not answer.") from exc

    @staticmethod
    def _due_date(work: dict) -> str | None:
        value = work.get("dueDate", work.get("due_date"))
        if not value:
            return None
        if isinstance(value, str):
            try: return date.fromisoformat(value[:10]).isoformat()
            except ValueError: return None
        if isinstance(value, dict):
            try:
                day = date(int(value["year"]), int(value["month"]), int(value["day"]))
                clock = work.get("dueTime", work.get("due_time"))
                if not isinstance(clock, dict):
                    return day.isoformat()
                # Google gives both in UTC. Show the day it falls on where this app runs.
                return datetime(day.year, day.month, day.day, int(clock.get("hours", 0)), int(clock.get("minutes", 0)), tzinfo=timezone.utc).astimezone().date().isoformat()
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
        materials = material_rows(work)
        attachment_names = [f"{row['name']} ({row['url']})" if row["url"] else row["name"] for row in materials]
        return {
            "id":uuid4().hex, "external_id":external,
            "title":work.get("title") or "Classroom assignment",
            "description":work.get("description") or "", "course":course_name,
            "due_date":GoogleWorkflows._due_date(work), "status":"Not started",
            "created_at":datetime.now(timezone.utc).isoformat(),
            "classroom_course_id":str(course.get("id") or ""),
            "classroom_coursework_id":external,
            "classroom_link":str(work.get("alternateLink") or ""),
            "attachment_names":attachment_names, "extracted_text":"", "classroom_materials":materials,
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
