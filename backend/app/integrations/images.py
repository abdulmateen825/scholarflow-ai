"""Finds freely usable pictures and keeps their credit and licence."""
import re

import httpx

from app.core.config import settings

_TIMEOUT = httpx.Timeout(connect=6, read=15, write=10, pool=6)
_OPEN = re.compile(r"^(cc0|cc[ -]by(-sa)?\b|public domain|pd\b)", re.I)


def _caption(photo: dict, query: str) -> str:
    """Photographers sometimes use the description to advertise, so the plain alt text comes first."""
    texts = [str(photo.get(name) or "").strip() for name in ("alt_description", "description")]
    text = next((item for item in texts if item and not re.search(r"https?:|www\.|@|\.(?:com|me)\b|follow|instagram", item, re.I)), query)
    return " ".join(text.split()).capitalize()[:180]


async def search_unsplash(query: str) -> dict | None:
    if not settings.unsplash_access_key:
        return None
    headers = {"Authorization": f"Client-ID {settings.unsplash_access_key}"}
    link = "?utm_source=scholarflow&utm_medium=referral"
    async with httpx.AsyncClient(timeout=_TIMEOUT, headers=headers) as client:
        response = await client.get("https://api.unsplash.com/search/photos", params={"query": query, "per_page": 1, "content_filter": "high"})
        response.raise_for_status()
        photo = next(iter(response.json().get("results", [])), None)
        if not photo:
            return None
        # Unsplash asks for this call whenever a photo is placed in a document.
        if (photo.get("links") or {}).get("download_location"):
            await client.get(photo["links"]["download_location"])
    return {"url": photo["urls"]["regular"], "caption": _caption(photo, query),
            "credit": f"Photo by {photo['user']['name']} on Unsplash", "credit_url": photo["user"]["links"]["html"] + link, "license": "Unsplash License"}


async def search_commons(query: str) -> dict | None:
    params = {"action": "query", "generator": "search", "gsrsearch": f"filetype:bitmap {query}", "gsrnamespace": 6, "gsrlimit": 6, "prop": "imageinfo",
              "iiprop": "url|extmetadata|mime|size", "iiurlwidth": 1200, "format": "json"}
    async with httpx.AsyncClient(timeout=_TIMEOUT, headers={"User-Agent": "ScholarFlowAI/1.0 (academic assignment references)"}) as client:
        response = await client.get("https://commons.wikimedia.org/w/api.php", params=params)
        response.raise_for_status()
    pages = sorted(response.json().get("query", {}).get("pages", {}).values(), key=lambda page: page.get("index", 99))
    for page in pages:
        info = (page.get("imageinfo") or [{}])[0]
        meta = {key: re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", str(value.get("value", "")))).strip() for key, value in (info.get("extmetadata") or {}).items()}
        license_name = meta.get("LicenseShortName", "")
        if info.get("mime") not in {"image/jpeg", "image/png"} or not _OPEN.match(license_name) or int(info.get("width") or 0) < 400:
            continue
        title = re.sub(r"\.\w+$", "", page["title"].removeprefix("File:")).replace("_", " ")
        return {"url": info.get("thumburl") or info["url"], "caption": (meta.get("ObjectName") or title)[:180],
                "credit": f"{(meta.get('Artist') or 'Unknown author')[:120]}, Wikimedia Commons, {license_name}", "credit_url": info.get("descriptionurl", ""), "license": license_name}
    return None


async def find_image(query: str, kind: str) -> dict | None:
    """Photographs come from Unsplash first; maps, artworks and specimens from Wikimedia Commons first."""
    searches = [search_commons, search_unsplash] if kind == "academic" else [search_unsplash, search_commons]
    failed = None
    for search in searches:
        try:
            if found := await search(query):
                return found
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            failed = exc
    if failed:
        raise RuntimeError("Image search did not answer") from failed
    return None
