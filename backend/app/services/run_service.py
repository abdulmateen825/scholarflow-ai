"""Runs the agent in the background, keeps its progress, and puts a finished draft in place."""
import asyncio
import logging
from collections.abc import AsyncIterator

from fastapi import HTTPException
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from app.agents import llm
from app.agents.graph import builder
from app.agents.nodes.common import progress
from app.core.config import settings
from app.repositories.assignment_repository import assignment_repository
from app.repositories.google_token_repository import google_token_repository
from app.repositories.run_repository import run_repository
from app.services import document_service

logger = logging.getLogger("scholarflow.runs")
_tasks: dict[str, asyncio.Task] = {}
_changed: dict[str, asyncio.Condition] = {}
RECURSION_LIMIT = 120


def public(run: dict | None) -> dict | None:
    if not run:
        return None
    return {name: run[name] for name in ("id", "assignment_id", "status", "progress", "error", "created_at", "updated_at")} | {"usage": run_repository.usage(run["id"])}


async def _tell(run_id: str) -> None:
    condition = _changed.setdefault(run_id, asyncio.Condition())
    async with condition:
        condition.notify_all()


async def _drive(run_id: str, start: dict | None) -> None:
    config = {"configurable": {"thread_id": run_id}, "recursion_limit": RECURSION_LIMIT}
    try:
        settings.checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
        async with AsyncSqliteSaver.from_conn_string(str(settings.checkpoint_path)) as saver:
            graph = builder.compile(checkpointer=saver)
            with llm.tracked(run_id):
                async for update in graph.astream(start, config, stream_mode="updates"):
                    for change in update.values():
                        if change and change.get("progress"):
                            run_repository.update(run_id, progress=change["progress"])
                            await _tell(run_id)
            state = (await graph.aget_state(config)).values
            await asyncio.to_thread(_finish, run_id, state)
            # The draft is saved, so its checkpoints are no longer needed.
            await saver.adelete_thread(run_id)
    except Exception as exc:
        known = isinstance(exc, (llm.LLMError, HTTPException))
        if not known:
            logger.exception("Run %s failed", run_id)
        text = str(getattr(exc, "detail", "") or exc) if known else "Something went wrong while writing. The steps that finished are kept, so you can continue."
        run_repository.update(run_id, status="failed", error=text)
    finally:
        _tasks.pop(run_id, None)
        await _tell(run_id)


def _finish(run_id: str, state: dict) -> None:
    run = run_repository.get(run_id)
    assignment_id = run["assignment_id"]
    if not assignment_repository.get(assignment_id):
        raise HTTPException(404, "The assignment was deleted while its draft was being written.")
    profile = google_token_repository.get() or {}
    document_service.replace(assignment_id, state["document"], "Before the new draft", author=str(profile.get("profile_name") or "").strip(), citation_style=run["citation_style"],
                             review=state["review"], notes=state["errors"], outline=state["outline"])
    item = assignment_repository.get(assignment_id)
    if not item["analysis_requirements"]:
        assignment_repository.save_analysis(assignment_id, state["summary"], state["requirements"], state["outline"])
    open_issues = sum(issue["severity"] == "must_fix" for section in state["review"].values() for issue in section["issues"])
    run_repository.update(run_id, status="done", error="", result={"open_issues": open_issues, "notes": state["errors"]}, progress=progress(8, "Draft ready"))


def start(assignment_id: str, prompt: str, citation_style: str) -> dict:
    latest = run_repository.latest(assignment_id)
    if latest and latest["id"] in _tasks:
        return latest
    if not llm.configured():
        raise HTTPException(409, str(llm.LLMNotConfigured()))
    run = run_repository.create(assignment_id, prompt, citation_style)
    run_repository.update(run["id"], progress=progress(0, "Reading the brief"))
    first = {"run_id": run["id"], "citation_style": citation_style, "assignment": {"id": assignment_id, "student_request": prompt}, "attempts": {}, "errors": []}
    _tasks[run["id"]] = asyncio.create_task(_drive(run["id"], first))
    return run_repository.get(run["id"])


def resume(run_id: str) -> dict:
    run = get(run_id)
    if run_id in _tasks:
        return run
    if run["status"] != "failed":
        raise HTTPException(409, "This run has already finished.")
    if run_repository.latest(run["assignment_id"])["id"] != run_id:
        raise HTTPException(409, "A newer draft was started after this one.")
    run_repository.update(run_id, status="running", error="")
    _tasks[run_id] = asyncio.create_task(_resume(run_id))
    return run_repository.get(run_id)


async def _resume(run_id: str) -> None:
    async with AsyncSqliteSaver.from_conn_string(str(settings.checkpoint_path)) as saver:
        started = await saver.aget({"configurable": {"thread_id": run_id}})
    run = run_repository.get(run_id)
    # A run that stopped before its first checkpoint has nothing to continue from.
    fresh = {"run_id": run_id, "citation_style": run["citation_style"], "assignment": {"id": run["assignment_id"], "student_request": run["prompt"]}, "attempts": {}, "errors": []}
    await _drive(run_id, None if started else fresh)


def get(run_id: str) -> dict:
    run = run_repository.get(run_id)
    if not run:
        raise HTTPException(404, "This run no longer exists.")
    return run


async def wait(run_id: str) -> dict:
    task = _tasks.get(run_id)
    if task:
        await asyncio.shield(task)
    return get(run_id)


async def follow(run_id: str) -> AsyncIterator[dict | None]:
    """Yields the run each time it moves on, and None as a heartbeat while nothing changes."""
    condition = _changed.setdefault(run_id, asyncio.Condition())
    last = None
    while True:
        run = run_repository.get(run_id)
        if not run:
            return
        if run["updated_at"] != last:
            last = run["updated_at"]
            yield public(run)
        if run["status"] != "running":
            return
        try:
            async with condition:
                await asyncio.wait_for(condition.wait(), 10)
        except TimeoutError:
            yield None
