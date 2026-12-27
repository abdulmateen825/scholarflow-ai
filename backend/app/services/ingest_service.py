"""Collects everything the agent should read: the brief, uploads, Classroom attachments and the rubric."""
import logging
import re

import httpx
from fastapi import HTTPException

from app.db.database import connection
from app.integrations.google_http import google_client
from app.integrations.google_mcp import google_mcp
from app.repositories.assignment_repository import assignment_repository
from app.services.extract_service import MAX_TEXT, UnreadableFile, extract_text

logger = logging.getLogger("scholarflow.ingest")
DRIVE = "https://www.googleapis.com/drive/v3/files"
CLASSROOM = "https://classroom.googleapis.com/v1/courses"
MAX_BYTES = 20 * 1024 * 1024
LINK_LINE = re.compile(r"^\s*(?:Course link|Classroom assignment|Google Drive material|Due time)\s*:.*$", re.I | re.M)
_EXPORT = {"application/vnd.google-apps.document": "text/plain", "application/vnd.google-apps.presentation": "text/plain", "application/vnd.google-apps.spreadsheet": "text/csv"}
_SUFFIX = {"application/pdf": ".pdf", "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx"}


def without_links(text: str) -> str:
    """Earlier versions stored Classroom links in the extracted text. They are not part of the brief."""
    return re.sub(r"\n{3,}", "\n\n", LINK_LINE.sub("", text or "")).strip()


def saved_materials(assignment_id: str) -> list[dict]:
    with connection() as db:
        return [dict(row) for row in db.execute("SELECT id,name,status,text,note FROM materials WHERE assignment_id=? ORDER BY rowid", (assignment_id,))]


def _save(assignment_id: str, item: dict) -> None:
    with connection() as db:
        db.execute("INSERT OR REPLACE INTO materials(assignment_id,id,name,status,text,note) VALUES(?,?,?,?,?,?)",
                   (assignment_id, item["id"], item["name"], item["status"], item["text"], item["note"]))


async def _read_drive_file(client: httpx.AsyncClient, file_id: str) -> str:
    meta = await client.get(f"{DRIVE}/{file_id}", params={"fields": "mimeType,size", "supportsAllDrives": "true"})
    if meta.status_code in (403, 404):
        raise UnreadableFile("Google did not allow ScholarFlow to open it.")
    meta.raise_for_status()
    kind, size = meta.json().get("mimeType", ""), int(meta.json().get("size") or 0)
    if size > MAX_BYTES:
        raise UnreadableFile("It is larger than 20 MB.")
    if kind in _EXPORT:
        response = await client.get(f"{DRIVE}/{file_id}/export", params={"mimeType": _EXPORT[kind]})
    elif kind in _SUFFIX or kind.startswith("text/"):
        response = await client.get(f"{DRIVE}/{file_id}", params={"alt": "media", "supportsAllDrives": "true"})
    else:
        raise UnreadableFile("This file type cannot be read.")
    if response.status_code in (403, 404):
        raise UnreadableFile("Google did not allow ScholarFlow to open it.")
    response.raise_for_status()
    text = extract_text(response.content, _SUFFIX[kind]) if kind in _SUFFIX else response.content.decode("utf-8-sig", errors="replace").strip()[:MAX_TEXT]
    if not text:
        raise UnreadableFile("It has no text. It may be a scan.")
    return text


def material_rows(work: dict) -> list[dict]:
    """The attachments of a Classroom coursework item, in one simple shape."""
    rows = []
    for material in work.get("materials") or []:
        drive = (material.get("driveFile") or {})
        drive = drive.get("driveFile", drive)
        if drive.get("id"):
            rows.append({"type": "drive", "id": drive["id"], "name": drive.get("title") or "Drive file", "url": drive.get("alternateLink") or ""})
        for kind, link in (("link", "url"), ("youtubeVideo", "alternateLink"), ("form", "formUrl")):
            if (material.get(kind) or {}).get(link):
                rows.append({"type": "link", "id": material[kind][link], "name": material[kind].get("title") or material[kind][link], "url": material[kind][link]})
    return rows


async def _coursework(client: httpx.AsyncClient, item) -> tuple[list[dict], str]:
    base = f"{CLASSROOM}/{item.classroom_course_id}/courseWork/{item.classroom_coursework_id}"
    response = await client.get(base)
    response.raise_for_status()
    rows = material_rows(response.json())
    assignment_repository.save_materials_list(item.id, rows)
    rubric = ""
    try:
        answer = await client.get(f"{base}/rubrics")
        for entry in answer.json().get("rubrics", []) if answer.is_success else []:
            for criterion in entry.get("criteria", []):
                levels = "; ".join(f"{level.get('title', '')} ({level.get('points', 0)} points): {level.get('description', '')}" for level in criterion.get("levels", []))
                rubric += f"{criterion.get('title', '')}: {criterion.get('description', '')} {levels}\n"
    except (httpx.HTTPError, ValueError):
        pass
    return rows, rubric.strip()


async def collect(item, refresh: bool = False) -> tuple[list[dict], str, list[str]]:
    """Returns the materials with their text, the rubric, and notes about anything that could not be read."""
    kept = {row["id"]: row for row in saved_materials(item.id)}
    rows, rubric, notes = list(item.classroom_materials), "", []
    if item.classroom_course_id and item.classroom_coursework_id:
        try:
            token = await google_mcp.access_token()
            async with google_client() as client:
                client.headers["Authorization"] = f"Bearer {token}"
                try:
                    rows, rubric = await _coursework(client, item)
                except httpx.HTTPError as exc:
                    logger.info("Coursework details unavailable: %s", exc.__class__.__name__)
                for row in rows:
                    old = kept.get(row["id"])
                    if old and old["status"] == "read" and not refresh:
                        continue
                    record = {"id": row["id"], "name": row["name"], "status": "unreadable", "text": "", "note": "Links and videos are not read."}
                    if row["type"] == "drive":
                        try:
                            record |= {"status": "read", "text": await _read_drive_file(client, row["id"]), "note": ""}
                        except UnreadableFile as exc:
                            record["note"] = str(exc)
                        except httpx.HTTPError:
                            record["note"] = "Google Drive did not answer."
                    _save(item.id, record)
                    kept[row["id"]] = record
        except HTTPException:
            notes.append("Google is not connected, so files attached in Classroom could not be opened.")
    materials = [kept[row["id"]] for row in rows if row["id"] in kept] or list(kept.values())
    notes += [f"\"{row['name']}\" was not read. {row['note']}" for row in materials if row["status"] == "unreadable"]
    uploaded = without_links(item.extracted_text)
    if uploaded:
        materials.insert(0, {"id": "uploads", "name": "Uploaded files", "status": "read", "text": uploaded, "note": ""})
    return materials, rubric, notes
