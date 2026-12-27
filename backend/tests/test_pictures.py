import base64
import io

import pytest
from fastapi import HTTPException
from PIL import Image

from app.core.config import settings
from app.services import mermaid_service, picture_service


def png(size=(300, 150)) -> bytes:
    output = io.BytesIO()
    Image.new("RGB", size, "#ccddee").save(output, "PNG")
    return output.getvalue()


def data_url() -> str:
    return "data:image/png;base64," + base64.b64encode(png()).decode()


async def test_upload_is_cleaned_and_read_back():
    src = picture_service.save_upload("abc", png((4000, 2000)))
    assert picture_service.is_upload(src)
    data, extension = await picture_service.read(src)
    assert extension == "png" and Image.open(io.BytesIO(data)).size == (2000, 1000)
    with pytest.raises(HTTPException, match="Choose a PNG"):
        picture_service.save_upload("abc", b"<svg onload=alert(1)>")
    with pytest.raises(HTTPException):
        picture_service.upload_path("abc", "../../secret.png")


def test_diagram_is_kept_with_its_size_and_unsafe_svg_is_not():
    picture_service.save_diagram("pie\n \"A\" : 1", data_url(), "<svg><path d='M0 0'/></svg>", 3)
    stored, vector = picture_service.diagram_files("pie\n \"A\" : 1\n")
    assert vector and round(Image.open(stored).info["dpi"][0]) == 288
    picture_service.save_diagram("pie\n \"A\" : 1", data_url(), "<svg><image href='file:///c:/secret.png'/></svg>", 3)
    assert picture_service.diagram_files("pie\n \"A\" : 1")[1] is None


@pytest.mark.parametrize("url", ["https://127.0.0.1/x.png", "https://192.168.1.1/x.png", "https://localhost/x.png", "http://example.org/x.png", "file:///c:/x.png"])
async def test_exports_never_fetch_private_addresses(url):
    assert await picture_service.read(url) is None


def test_only_the_apps_own_folders_are_read(isolated):
    outside = isolated / "private.png"
    outside.write_bytes(png())
    settings.export_assets_dir.mkdir(parents=True, exist_ok=True)
    inside = settings.export_assets_dir / "old.png"
    inside.write_bytes(png())
    assert picture_service.local_data_url(str(outside)) == ""
    assert picture_service.local_data_url(str(inside)).startswith("data:image/png")


async def test_mermaid_checker_accepts_good_code_and_explains_bad_code():
    assert await mermaid_service.problem_with("flowchart TD\n A[Heat] --> B[Denatured]") == ""
    assert "line 2" in await mermaid_service.problem_with("flowchart TD\n A[Heat")
    assert "first word" in await mermaid_service.problem_with("gantt\n title Plan")
