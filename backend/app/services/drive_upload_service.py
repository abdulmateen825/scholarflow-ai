import json
import uuid
import hashlib
import time
import asyncio

import httpx
from fastapi import HTTPException
from app.integrations.google_http import google_client


DRIVE_API = "https://www.googleapis.com/drive/v3"
DRIVE_UPLOAD_API = "https://www.googleapis.com/upload/drive/v3/files"
FOLDER_MIME = "application/vnd.google-apps.folder"
_FOLDER_CACHE: dict[tuple[str, str], tuple[float, str]] = {}
_FOLDER_LOCK = asyncio.Lock()


async def _folder_id(client: httpx.AsyncClient, headers: dict[str, str], folder_name: str) -> str:
    key = (hashlib.sha256(headers.get("Authorization", "").encode()).hexdigest(), folder_name)
    async with _FOLDER_LOCK:
        cached = _FOLDER_CACHE.get(key)
        if cached and cached[0] > time.monotonic():
            return cached[1]
    response = await client.get(
        f"{DRIVE_API}/files",
        params={"q": f"name = '{folder_name}' and mimeType = '{FOLDER_MIME}' and trashed = false", "fields": "files(id,name)", "pageSize": 10},
        headers=headers,
    )
    response.raise_for_status()
    folders = response.json().get("files", [])
    if folders:
        folder_id = str(folders[0]["id"])
        _FOLDER_CACHE[key] = (time.monotonic() + 900, folder_id)
        return folder_id
    created = await client.post(
        f"{DRIVE_API}/files",
        headers={**headers, "Content-Type": "application/json"},
        json={"name": folder_name, "mimeType": FOLDER_MIME},
    )
    created.raise_for_status()
    folder_id = str(created.json()["id"])
    _FOLDER_CACHE[key] = (time.monotonic() + 900, folder_id)
    return folder_id


async def upload_file_to_drive(
    access_token: str,
    filename: str,
    content: bytes,
    mime_type: str,
    folder_name: str = "ScholarFlow AI",
    convert_to: str = "",
) -> dict:
    """Uploads a file. With convert_to, Drive turns it into one of Google's own formats."""
    headers = {"Authorization": f"Bearer {access_token}"}
    try:
        async with google_client() as client:
            folder_id = await _folder_id(client, headers, folder_name)
            metadata = json.dumps({"name": filename, "parents": [folder_id], **({"mimeType": convert_to} if convert_to else {})}, ensure_ascii=False)
            boundary = f"scholarflow-{uuid.uuid4().hex}"
            body = (
                f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{metadata}\r\n"
                f"--{boundary}\r\nContent-Type: {mime_type}\r\n\r\n"
            ).encode("utf-8") + content + f"\r\n--{boundary}--\r\n".encode("ascii")
            uploaded = await client.post(
                DRIVE_UPLOAD_API,
                params={"uploadType": "multipart", "fields": "id,name,webViewLink"},
                headers={**headers, "Content-Type": f"multipart/related; boundary={boundary}"},
                content=body,
            )
            uploaded.raise_for_status()
            result = uploaded.json()
            return {"file_id": result["id"], "name": result.get("name", filename), "web_view_link": result.get("webViewLink", "")}
    except httpx.HTTPStatusError as exc:
        code = exc.response.status_code
        if code in (401, 403):
            raise HTTPException(code, "Google Drive denied upload. Reconnect Google in Integrations and confirm the drive.file scope is authorized.") from exc
        raise HTTPException(502, f"Google Drive upload failed with HTTP {code}.") from exc
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        raise HTTPException(502, "Google Drive upload failed or returned an invalid response.") from exc
