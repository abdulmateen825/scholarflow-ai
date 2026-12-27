"""Formats sources with Pandoc's citation processor and the open CSL styles in app/csl."""
import json
from functools import lru_cache
from pathlib import Path
from typing import Literal

import pypandoc

CitationStyle = Literal["apa", "mla", "harvard"]
STYLES = Path(__file__).resolve().parents[1] / "csl"


def style_path(style: str) -> Path:
    return STYLES / f"{style if style in {'apa', 'mla', 'harvard'} else 'apa'}.csl"


def language(style: str) -> dict:
    """Harvard is a British style, so its dates and quotation marks are too."""
    return {"lang": to_meta("en-GB" if style == "harvard" else "en-US")}


def _name(value: str) -> dict:
    parts = value.replace(".", ". ").split()
    if "," in value:
        family, given = value.split(",", 1)
        return {"family": family.strip(), "given": given.strip()}
    return {"family": parts[-1], "given": " ".join(parts[:-1])} if len(parts) > 1 else {"literal": value}


def csl_items(sources: list[dict]) -> list[dict]:
    items = []
    for source in sources:
        item = {"id": source["id"], "type": "article-journal" if source.get("kind") == "article" else "webpage", "title": source.get("title") or "Untitled source"}
        if source.get("authors"):
            item["author"] = [_name(name) for name in source["authors"]]
        if source.get("year"):
            item["issued"] = {"date-parts": [[int(source["year"])]]}
        if source.get("container") and source.get("kind") == "article":
            item["container-title"] = source["container"]
        item |= {csl: source[name] for name, csl in (("volume", "volume"), ("issue", "issue"), ("pages", "page")) if source.get(name)}
        if source.get("accessed") and source.get("kind") != "article":
            item["accessed"] = {"date-parts": [[int(part) for part in source["accessed"].split("-")]]}
        if source.get("doi"):
            item["DOI"] = source["doi"]
        if source.get("url") and not source.get("doi"):
            item["URL"] = source["url"]
        items.append(item)
    return items


@lru_cache(maxsize=128)
def _format(items_json: str, style: str) -> str:
    items = json.loads(items_json)
    ast = {"pandoc-api-version": api_version(), "meta": {"references": to_meta(items), **language(style)}, "blocks": [
        {"t": "Para", "c": [{"t": "Cite", "c": [[{"citationId": item["id"], "citationPrefix": [], "citationSuffix": [], "citationMode": {"t": "NormalCitation"}, "citationNoteNum": index, "citationHash": 0}], []]}]}
        for index, item in enumerate(items, 1)]}
    output = json.loads(pypandoc.convert_text(json.dumps(ast), "json", format="json", extra_args=["--citeproc", f"--csl={style_path(style)}"]))
    return json.dumps(output["blocks"])


def format_sources(sources: list[dict], style: str) -> list[dict]:
    """One entry per source, in the order the style lists them: id, in-text form, and reference as text and runs."""
    if not sources:
        return []
    blocks = json.loads(_format(json.dumps(csl_items(sources), ensure_ascii=False, sort_keys=True), style))
    in_text = {source["id"]: "".join(run["text"] for run in runs(block["c"])) for source, block in zip(sources, blocks)}
    entries = []
    for entry in next((block["c"][1] for block in blocks if block["t"] == "Div"), []):
        parts = runs([item for block in entry["c"][1] for item in block.get("c", [])])
        source_id = entry["c"][0][0].removeprefix("ref-")
        entries.append({"id": source_id, "in_text": in_text.get(source_id, ""), "text": "".join(part["text"] for part in parts), "runs": parts})
    return entries


def runs(items: list, italic: bool = False, url: str = "") -> list[dict]:
    result = []
    for item in items:
        kind, value = item["t"], item.get("c")
        if kind == "Str":
            result.append({"text": value, "italic": italic, "url": url})
        elif kind in {"Space", "SoftBreak", "LineBreak"}:
            result.append({"text": " ", "italic": italic, "url": url})
        elif kind == "Emph":
            result += runs(value, not italic, url)
        elif kind == "Link":
            result += runs(value[1], italic, value[2][0])
        elif kind == "Quoted":
            sign = ("‘", "’") if value[0]["t"] == "SingleQuote" else ("“", "”")
            result += [{"text": sign[0], "italic": italic, "url": url}, *runs(value[1], italic, url), {"text": sign[1], "italic": italic, "url": url}]
        elif isinstance(value, list) and value and isinstance(value[-1], list):
            result += runs([part for part in value[-1] if isinstance(part, dict)], italic, url)
    merged: list[dict] = []
    for run in result:
        if merged and (merged[-1]["italic"], merged[-1]["url"]) == (run["italic"], run["url"]):
            merged[-1]["text"] += run["text"]
        else:
            merged.append(run)
    return merged


@lru_cache
def api_version() -> list[int]:
    return json.loads(pypandoc.convert_text("", "json", format="markdown"))["pandoc-api-version"]


def to_meta(value) -> dict:
    """Pandoc metadata form of plain data."""
    if isinstance(value, dict):
        return {"t": "MetaMap", "c": {key: to_meta(item) for key, item in value.items()}}
    if isinstance(value, list):
        return {"t": "MetaList", "c": [to_meta(item) for item in value]}
    return {"t": "MetaString", "c": str(value)}
