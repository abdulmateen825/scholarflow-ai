import httpx
from app.core.config import settings
from app.services.research_service import search_topic


async def resolve_image(query: str) -> str:
    if settings.tavily_api_key and query.strip():
        result = await search_topic(query, include_images=True)
        for candidate in result.get("images", []):
            url = candidate if isinstance(candidate, str) else candidate.get("url", "")
            if url.startswith("https://"):
                return url
    if settings.unsplash_access_key and query.strip():
        try:
            async with httpx.AsyncClient(timeout=8) as client:
                response = await client.get("https://api.unsplash.com/search/photos", params={"query": query, "per_page": 1}, headers={"Authorization": f"Client-ID {settings.unsplash_access_key}"})
                response.raise_for_status()
                photos = response.json().get("results", [])
                if photos:
                    return photos[0].get("urls", {}).get("regular", "")
        except (httpx.HTTPError, ValueError):
            pass
    if query.strip():
        try:
            async with httpx.AsyncClient(timeout=8) as client:
                response = await client.get("https://commons.wikimedia.org/w/api.php", params={"action":"query","generator":"search","gsrsearch":f"filetype:bitmap {query}","gsrnamespace":6,"gsrlimit":1,"prop":"imageinfo","iiprop":"url","format":"json"}, headers={"User-Agent":"ScholarFlowAI/1.0 (academic assignment references)"})
                response.raise_for_status()
                pages = response.json().get("query", {}).get("pages", {}).values()
                for page in pages:
                    info = page.get("imageinfo", [])
                    if info and info[0].get("url", "").startswith("https://"):
                        return info[0]["url"]
        except (httpx.HTTPError, ValueError):
            pass
    return ""
