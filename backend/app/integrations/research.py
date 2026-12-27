"""Finds sources: Tavily for the web, OpenAlex for academic work."""
import asyncio
import logging
import re
from datetime import date
from urllib.parse import urlsplit, urlunsplit

import httpx

from app.core.config import settings

logger = logging.getLogger("scholarflow.research")
SNIPPET = 900
MAX_PER_SECTION = 6
# Forums, essay mills and social sites are not sources a student can cite.
EXCLUDED = ["reddit.com", "quora.com", "pinterest.com", "youtube.com", "facebook.com", "x.com", "tiktok.com", "instagram.com",
            "chegg.com", "coursehero.com", "studocu.com", "brainly.com", "scribd.com", "gradesfixer.com", "ipl.org", "bartleby.com", "medium.com", "slideshare.net", "seminarsonly.com", "prezi.com", "quizlet.com", "ukessays.com", "blogspot.com", "wordpress.com", "substack.com", "linkedin.com"]
# Official and university sites are worth more to a marker than other web pages.
_OFFICIAL = re.compile(r"(?:\.|^)(?:edu|gov|int|ac\.\w+|edu\.\w+|gov\.\w+|nhs\.uk|nature\.com|britannica\.com)$")
_TIMEOUT = httpx.Timeout(connect=6, read=20, write=10, pool=6)


def normalize_url(url: str) -> str:
    parsed = urlsplit(str(url or "").strip())
    if not parsed.netloc:
        return ""
    host = parsed.netloc.lower()
    path = re.sub(r"/+", "/", parsed.path).rstrip("/")
    paper = re.search(r"/(?:abs|pdf|html)/(\d{4}\.\d{4,5})(?:v\d+)?(?:\.pdf)?(?:/|$)", path, re.I) if host in {"arxiv.org", "www.arxiv.org"} else None
    if paper:
        return f"https://arxiv.org/abs/{paper[1]}"
    query = "&".join(part for part in parsed.query.split("&") if part and not re.match(r"(utm_\w+|gclid|fbclid)=", part))
    return urlunsplit(("https" if parsed.scheme in {"http", "https"} else parsed.scheme, host, path, query, ""))


def normalize_doi(value: str) -> str:
    found = re.search(r"10\.\d{4,9}/\S+", str(value or ""))
    return found[0].rstrip(".,;)").lower() if found else ""


def merge_sources(known: list[dict], found: list[dict], section_id: str, next_number: int) -> tuple[list[dict], int]:
    """Adds new sources, or links ones already known (same DOI or address) to this section."""
    merged = [dict(item) for item in known]
    for item in found:
        doi = normalize_doi(item.get("doi") or item.get("url"))
        url = normalize_url(item.get("url", ""))
        if not doi and not url:
            continue
        title = re.sub(r"\W+", "", item.get("title", "")).casefold()
        same = next((old for old in merged if (doi and old["doi"] == doi) or (url and normalize_url(old["url"]) == url)
                     or (len(title) > 24 and re.sub(r"\W+", "", old["title"]).casefold() == title)), None)
        if same:
            same["section_ids"] = list(dict.fromkeys([*same["section_ids"], section_id]))
            continue
        merged.append({"authors": [], "year": None, "container": "", "kind": "web", "snippet": "", "volume": "", "issue": "", "pages": "", "accessed": "",
                       **item, "id": f"S{next_number}", "doi": doi, "url": url, "section_ids": [section_id]})
        next_number += 1
    return merged, next_number


async def search_tavily(query: str, limit: int = 5) -> list[dict]:
    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        response = await client.post("https://api.tavily.com/search", headers={"Authorization": f"Bearer {settings.tavily_api_key}"},
                                     json={"query": query[:400], "max_results": limit, "search_depth": "basic", "exclude_domains": EXCLUDED})
        response.raise_for_status()
    return [{"title": str(row.get("title") or "Untitled source")[:300], "url": str(row["url"]), "snippet": " ".join(str(row.get("content") or "").split())[:SNIPPET],
             "year": int(str(row["published_date"])[:4]) if re.match(r"\d{4}", str(row.get("published_date") or "")) else None,
             "container": urlsplit(str(row["url"])).netloc.removeprefix("www."), "kind": "web", "accessed": date.today().isoformat()}
            for row in response.json().get("results", []) if row.get("url")]


def _abstract(index: dict | None) -> str:
    places = sorted((position, word) for word, positions in (index or {}).items() for position in positions)
    return " ".join(word for _, word in places)


async def search_openalex(query: str, limit: int = 4) -> list[dict]:
    params = {"search": query, "filter": "has_abstract:true,is_retracted:false,has_doi:true", "per-page": limit,
              "select": "title,doi,publication_year,authorships,abstract_inverted_index,primary_location,biblio"}
    if settings.openalex_api_key:
        params["api_key"] = settings.openalex_api_key
    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        response = await client.get("https://api.openalex.org/works", params=params)
        response.raise_for_status()
    found = []
    for work in response.json().get("results", []):
        biblio, venue = work.get("biblio") or {}, ((work.get("primary_location") or {}).get("source") or {})
        pages = "-".join(dict.fromkeys(filter(None, [biblio.get("first_page"), biblio.get("last_page")])))
        found.append({"title": re.sub(r"<[^>]+>", "", work.get("title") or "Untitled source")[:300], "doi": normalize_doi(work.get("doi")), "url": work.get("doi") or "",
                      "authors": [row["author"]["display_name"] for row in work.get("authorships", [])[:20] if (row.get("author") or {}).get("display_name")],
                      "year": work.get("publication_year"), "container": venue.get("display_name") or "", "kind": "article",
                      "volume": biblio.get("volume") or "", "issue": biblio.get("issue") or "", "pages": pages, "snippet": _abstract(work.get("abstract_inverted_index"))[:SNIPPET]})
    return found


async def find_sources(query: str) -> tuple[list[dict], list[str]]:
    """Up to six sources, academic work first, plus a note for each search that failed."""
    searches = [("Academic search", search_openalex(query))]
    if settings.tavily_api_key:
        searches.append(("Web search", search_tavily(query)))
    results, notes = [], []
    for (name, _), result in zip(searches, await asyncio.gather(*(search for _, search in searches), return_exceptions=True)):
        if isinstance(result, BaseException):
            logger.warning("%s failed: %s", name, result.__class__.__name__)
            notes.append(f"{name} did not answer for \"{query}\".")
            results.append([])
        else:
            results.append(result)
    academic, web = results[0], sorted(results[1], key=lambda item: not _OFFICIAL.search(item.get("container", ""))) if len(results) > 1 else []
    # At least two places go to the web, where basic facts are explained more plainly than in papers.
    return [*academic[:MAX_PER_SECTION - min(2, len(web))], *web][:MAX_PER_SECTION], notes
