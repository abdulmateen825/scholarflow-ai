import json

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.schemas.assignment import RunRequest
from app.repositories.run_repository import run_repository
from app.services import assignment_service, run_service

router = APIRouter()


@router.post("/assignments/{assignment_id}/runs", status_code=202)
async def runs_start(assignment_id: str, request: RunRequest):
    assignment_service.get_assignment(assignment_id)
    return run_service.public(run_service.start(assignment_id, request.prompt, request.citation_style))


@router.get("/assignments/{assignment_id}/runs/latest")
async def runs_latest(assignment_id: str):
    return run_service.public(run_repository.latest(assignment_id))


@router.post("/runs/{run_id}/resume", status_code=202)
async def runs_resume(run_id: str):
    return run_service.public(run_service.resume(run_id))


@router.get("/runs/{run_id}/events")
async def runs_events(run_id: str):
    run_service.get(run_id)

    async def events():
        async for run in run_service.follow(run_id):
            yield f"data: {json.dumps(run, ensure_ascii=False)}\n\n" if run else ": still working\n\n"

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
