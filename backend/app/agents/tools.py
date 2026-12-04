import json
import textwrap
import asyncio
import time
import re
from urllib.parse import urlsplit, urlunsplit
from pathlib import Path

import httpx
from langchain_core.tools import tool
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from app.core.config import settings


ACADEMIC_DOMAINS = [
    "arxiv.org", "ieee.org", "acm.org", "edu", "gov", "nature.com", "sciencedirect.com",
    "springer.com", "doi.org", "cloud.google.com", "learn.microsoft.com", "aws.amazon.com",
]

_TAVILY_CACHE: dict[tuple[str, int], tuple[float, str]] = {}
_TAVILY_LOCK = asyncio.Lock()


def normalize_source_url(url: str) -> str:
    raw = str(url or "").strip()
    if not raw:
        return ""
    parsed = urlsplit(raw)
    scheme = "https" if parsed.scheme.lower() in {"http", "https"} else parsed.scheme.lower()
    host = parsed.netloc.lower()
    path = re.sub(r"/+", "/", parsed.path).rstrip("/")
    if host in {"arxiv.org", "www.arxiv.org"}:
        match = re.search(r"/(?:abs|pdf|html)/(\d{4}\.\d{4,5})(?:v\d+)?(?:\.pdf)?(?:/|$)", path, re.I)
        if match:
            return f"https://arxiv.org/abs/{match.group(1)}"
    if path.lower().endswith(".pdf"):
        path = path[:-4]
    return urlunsplit((scheme, host, path, parsed.query, ""))


def deduplicate_sources(sources: list[dict]) -> list[dict]:
    unique: dict[str, dict] = {}
    for source in sources:
        if not isinstance(source, dict) or not source.get("url"):
            continue
        canonical = normalize_source_url(source["url"])
        if canonical and canonical not in unique:
            unique[canonical] = {**source, "url": canonical}
    return list(unique.values())


@tool
async def tavily_academic_search(query: str, max_results: int = 5) -> str:
    """Search academic papers, peer-reviewed publications, and official documentation."""
    if not settings.tavily_api_key:
        return json.dumps({"configured": False, "sources": [], "message": "TAVILY_API_KEY is not configured."})
    limit = max(1, min(int(max_results), 4))
    normalized = " ".join(query.lower().split())
    cache_key = (normalized, limit)
    async with _TAVILY_LOCK:
        cached = _TAVILY_CACHE.get(cache_key)
        if cached and cached[0] > time.monotonic():
            return cached[1]
    payload = {
        "api_key": settings.tavily_api_key,
        "query": query[:1000],
        "max_results": limit,
        "search_depth": "basic",
        "include_domains": ACADEMIC_DOMAINS,
        "include_answer": False,
        "chunks_per_source": 1,
        "include_raw_content": False,
        "include_images": False,
        "auto_parameters": False,
    }
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(connect=5, read=10, write=10, pool=5)) as client:
            response = await client.post("https://api.tavily.com/search", json=payload)
            response.raise_for_status()
        rows = response.json().get("results", [])
        sources = [
            {
                "title": str(row.get("title", "Untitled")),
                "url": str(row.get("url", "")),
                "snippet": str(row.get("content", ""))[:220],
                "year": str(row.get("published_date", ""))[:4],
            }
            for row in rows
            if row.get("url")
        ]
        sources = deduplicate_sources(sources)
        result = json.dumps({"configured": True, "sources": sources}, ensure_ascii=False)
        async with _TAVILY_LOCK:
            _TAVILY_CACHE[cache_key] = (time.monotonic() + 1800, result)
        return result
    except (httpx.HTTPError, ValueError) as exc:
        return json.dumps({"configured": True, "sources": [], "message": f"Academic search unavailable: {exc.__class__.__name__}."})


def _asset_path(filename: str) -> Path:
    folder = settings.export_assets_dir
    folder.mkdir(parents=True, exist_ok=True)
    return folder / filename


def _save_chart(title: str, chart_type: str, labels: list[str], values: list[float], y_label: str, filename: str) -> Path:
    if len(labels) != len(values) or not labels:
        raise ValueError("Chart labels and values must be non-empty and have matching lengths")
    fig = Figure(figsize=(9, 5), dpi=300, facecolor="white")
    FigureCanvasAgg(fig)
    ax = fig.subplots()
    if chart_type == "bar":
        ax.bar(labels, values, color="#7065df")
    elif chart_type == "line":
        ax.plot(labels, values, marker="o", color="#7065df")
    elif chart_type == "pie":
        ax.pie(values, labels=labels, autopct="%1.1f%%")
    elif chart_type == "doughnut":
        ax.pie(values, labels=labels, autopct="%1.1f%%", wedgeprops={"width": 0.42})
    else:
        raise ValueError("chart_type must be bar, line, pie, or doughnut")
    ax.set_title(title)
    if chart_type in {"bar", "line"}:
        ax.set_ylabel(y_label)
    fig.tight_layout()
    destination = _asset_path(filename)
    fig.savefig(destination, format="png", dpi=300, bbox_inches="tight")
    return destination


@tool
def generate_matplotlib_chart(
    title: str,
    chart_type: str,
    labels: list[str],
    values: list[float],
    y_label: str = "",
) -> str:
    """Create a 300 dpi chart when assignment evidence includes quantitative data."""
    try:
        path = _save_chart(title, chart_type, labels, values, y_label, f"chart-{__import__('uuid').uuid4().hex}.png")
        return json.dumps({
            "kind": "chart", "path": str(path),
            "url": f"{settings.backend_url.rstrip('/')}/api/v1/assets/{path.name}", "caption": title,
            "chart": {"type": chart_type, "title": title, "labels": labels, "dataset_label": y_label, "data": values},
        }, ensure_ascii=False)
    except (OSError, ValueError) as exc:
        return json.dumps({"kind": "chart", "error": str(exc)})


@tool
def generate_architecture_diagram(title: str, nodes: list[str], edges: list[list[str]]) -> str:
    """Draw a local vector-style architecture diagram from named nodes and directed edges."""
    if not nodes:
        return json.dumps({"kind": "diagram", "error": "At least one node is required."})
    try:
        from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

        fig = Figure(figsize=(10, max(3, len(nodes) * 1.25)), dpi=300, facecolor="white")
        FigureCanvasAgg(fig)
        ax = fig.subplots()
        ax.set_xlim(0, 10)
        ax.set_ylim(0, max(3, len(nodes) * 1.25))
        ax.axis("off")
        positions = {node: (5, len(nodes) - index - 0.5) for index, node in enumerate(nodes)}
        for node, (x, y) in positions.items():
            box = FancyBboxPatch((x - 2.0, y - 0.32), 4.0, 0.64, boxstyle="round,pad=0.12", fc="#f2f0ff", ec="#7065df", lw=1.5)
            ax.add_patch(box)
            ax.text(x, y, textwrap.fill(node, 32), ha="center", va="center", fontsize=9)
        for edge in edges:
            if len(edge) < 2 or edge[0] not in positions or edge[1] not in positions:
                continue
            x1, y1 = positions[edge[0]]
            x2, y2 = positions[edge[1]]
            ax.add_patch(FancyArrowPatch((x1, y1 - 0.38), (x2, y2 + 0.38), arrowstyle="-|>", mutation_scale=14, color="#6e6a85", connectionstyle="arc3,rad=0.0"))
        ax.set_title(title)
        fig.tight_layout()
        path = _asset_path(f"diagram-{__import__('uuid').uuid4().hex}.png")
        fig.savefig(path, format="png", dpi=300, bbox_inches="tight")
        return json.dumps({
            "kind": "diagram", "path": str(path),
            "url": f"{settings.backend_url.rstrip('/')}/api/v1/assets/{path.name}",
            "caption": title, "nodes": nodes, "edges": edges,
        })
    except (OSError, ValueError) as exc:
        return json.dumps({"kind": "diagram", "error": str(exc)})


TOOLS = [tavily_academic_search, generate_matplotlib_chart, generate_architecture_diagram]
