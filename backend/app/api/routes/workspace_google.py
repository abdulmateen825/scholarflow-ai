from datetime import datetime, timezone
from uuid import uuid4
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from app.core.config import settings
from app.integrations.google_mcp import google_mcp
from app.repositories.assignment_repository import assignment_repository
from app.services.assignment_service import get_assignment

class DriveAttach(BaseModel):
    file_id: str = Field(min_length=1)

class DriveSearch(BaseModel):
    query: str = Field(default="", max_length=300)

class GoogleWorkflows:
    def __init__(self): self.router=APIRouter()

    async def sync(self):
        courses=await google_mcp.call_tool("list_courses",{"courseStates":["ACTIVE"]})
        if isinstance(courses, dict) and courses.get("error"):
            raise HTTPException(502, f"Classroom sync failed: {courses['error']}")
        course_rows=courses.get("courses",[]) if isinstance(courses,dict) else []
        imported=updated=0
        for course in course_rows:
            works=await google_mcp.call_tool("list_course_work_summaries",{"courseId":course.get("id")})
            if isinstance(works, dict) and works.get("error"):
                raise HTTPException(502, f"Could not load coursework for {course.get('name', 'course')}: {works['error']}")
            rows=works.get("courseWork",works.get("courseWorkSummaries",[])) if isinstance(works,dict) else []
            for work in rows:
                external=str(work.get("id", ""))
                if not external: continue
                item={"id":uuid4().hex,"external_id":external,"title":work.get("title","Classroom assignment"),"description":work.get("description", ""),"course":course.get("name",""),"due_date":None,"status":"Not started","created_at":datetime.now(timezone.utc).isoformat()}
                if assignment_repository.upsert_classroom(item): imported+=1
                else: updated+=1
        return {"imported":imported,"updated":updated}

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
