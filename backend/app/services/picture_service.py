"""Keeps uploaded pictures and drawn diagrams on disk, and reads pictures safely for exports."""
import asyncio
import base64
import binascii
import hashlib
import io
import ipaddress
import re
import shutil
import socket
from pathlib import Path
from urllib.parse import urljoin, urlparse
from uuid import uuid4

import httpx
from fastapi import HTTPException
from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.config import settings

MAX_BYTES = 10 * 1024 * 1024
MAX_SIDE = 2000
_NAME = re.compile(r"[0-9a-f]{32}\.(?:png|jpg)")
_SRC = re.compile(r"/api/v1/assignments/([\w-]{1,64})/pictures/([0-9a-f]{32}\.(?:png|jpg))")
# An SVG drawn by Mermaid needs none of these. They could load other files or run code.
_UNSAFE_SVG = re.compile(r"<\s*(?:script|image|foreignObject|use|iframe|!ENTITY)|\bon\w+\s*=|@import|url\(\s*['\"]?(?!#)", re.I)


def clean(data: bytes, max_side: int = MAX_SIDE, dpi: float | None = None) -> tuple[bytes, str]:
    """Re-encodes a picture as PNG or JPEG, which every export can hold."""
    try:
        with Image.open(io.BytesIO(data)) as opened:
            if opened.width * opened.height > 60_000_000:
                raise ValueError("too large")
            jpeg = opened.format in {"JPEG", "MPO"}
            density = (dpi, dpi) if dpi else opened.info.get("dpi")
            picture = ImageOps.exif_transpose(opened)
            picture.thumbnail((max_side, max_side))
            output = io.BytesIO()
            if jpeg:
                picture.convert("RGB").save(output, "JPEG", quality=88)
            else:
                picture.convert("RGBA").save(output, "PNG", **({"dpi": density} if density else {}))
            return output.getvalue(), "jpg" if jpeg else "png"
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError("This file is not a picture that can be used.") from exc


def _folder(assignment_id: str) -> Path:
    if not re.fullmatch(r"[\w-]{1,64}", assignment_id):
        raise HTTPException(404, "Picture not found")
    return settings.export_assets_dir / "pictures" / assignment_id


def save_upload(assignment_id: str, data: bytes) -> str:
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "Pictures can be up to 10 MB. Choose a smaller one.")
    try:
        content, extension = clean(data)
    except ValueError as exc:
        raise HTTPException(422, "Choose a PNG, JPEG, GIF or WebP picture.") from exc
    folder = _folder(assignment_id)
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{uuid4().hex}.{extension}"
    (folder / name).write_bytes(content)
    return f"/api/v1/assignments/{assignment_id}/pictures/{name}"


def upload_path(assignment_id: str, name: str) -> Path:
    path = _folder(assignment_id) / name
    if not _NAME.fullmatch(name) or not path.is_file():
        raise HTTPException(404, "Picture not found")
    return path


def is_upload(src: str) -> bool:
    return bool(_SRC.fullmatch(src))


def delete_uploads(assignment_id: str) -> None:
    shutil.rmtree(_folder(assignment_id), ignore_errors=True)


def _diagram(code: str, extension: str) -> Path:
    return settings.export_assets_dir / "diagrams" / f"{hashlib.sha256(code.strip().encode()).hexdigest()}.{extension}"


def save_diagram(code: str, png: str, svg: str = "", scale: float = 1) -> None:
    """Stores a diagram the browser has drawn, under its code, so any later export finds it. Scale is pixels per CSS pixel."""
    try:
        data = base64.b64decode(png.removeprefix("data:image/png;base64,"), validate=True)
        if len(data) > MAX_BYTES:
            raise ValueError("too large")
        content, _ = clean(data, max_side=5000, dpi=96 * scale)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(422, "A diagram could not be read. Open it in the editor and try again.") from exc
    target = _diagram(code, "png")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content)
    vector = _diagram(code, "svg")
    if svg and len(svg) < 2_000_000 and not _UNSAFE_SVG.search(svg):
        vector.write_text(svg, encoding="utf-8")
    else:
        vector.unlink(missing_ok=True)


def diagram_files(code: str) -> tuple[Path, Path | None] | None:
    png, svg = _diagram(code, "png"), _diagram(code, "svg")
    return (png, svg if svg.is_file() else None) if png.is_file() else None


def local_data_url(path: str) -> str:
    """Earlier drafts could point at a picture on disk. Only the app's own folders may be read."""
    try:
        target = Path(path).resolve()
        allowed = [settings.export_assets_dir.resolve(), settings.upload_dir.resolve()]
        if not any(target.is_relative_to(folder) for folder in allowed) or not target.is_file() or target.stat().st_size > MAX_BYTES:
            return ""
        data, extension = clean(target.read_bytes())
    except (OSError, ValueError):
        return ""
    return f"data:image/{'jpeg' if extension == 'jpg' else 'png'};base64,{base64.b64encode(data).decode()}"


async def _is_public(url: str) -> bool:
    """True when an address is on the open internet, so a picture link cannot reach this computer or its network."""
    parts = urlparse(url)
    if parts.scheme != "https" or not parts.hostname:
        return False
    try:
        found = await asyncio.get_running_loop().getaddrinfo(parts.hostname, parts.port or 443, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        return False
    return bool(found) and all(ipaddress.ip_address(item[4][0].split("%")[0]).is_global for item in found)


async def _download(url: str) -> bytes | None:
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(12), headers={"User-Agent": "ScholarFlowAI/1.0 (student document export)"}) as client:
            for _ in range(5):
                if not await _is_public(url):
                    return None
                async with client.stream("GET", url) as response:
                    if response.is_redirect:
                        url = urljoin(url, response.headers.get("location", ""))
                        continue
                    response.raise_for_status()
                    content = bytearray()
                    async for chunk in response.aiter_bytes():
                        content.extend(chunk)
                        if len(content) > MAX_BYTES:
                            return None
                    return bytes(content)
    except (httpx.HTTPError, ValueError):
        pass
    return None


async def read(src: str) -> tuple[bytes, str] | None:
    """The picture behind an address in a document, ready for an export, or None."""
    if match := _SRC.fullmatch(src):
        path = _folder(match[1]) / match[2]
        data = path.read_bytes() if path.is_file() else None
    elif src.startswith("data:image/"):
        try:
            data = base64.b64decode(src.split(",", 1)[1], validate=True)
        except (IndexError, binascii.Error):
            data = None
    else:
        data = await _download(src)
    if not data:
        return None
    try:
        return await asyncio.to_thread(clean, data)
    except ValueError:
        return None
