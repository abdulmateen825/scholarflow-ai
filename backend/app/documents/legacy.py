"""Moves drafts between the first version's format (sections of Markdown) and editor JSON."""
import re

from app.documents.build import document, from_markdown, heading
from app.documents.read import cited_ids, inline_markdown, sections, title_of, to_markdown

from app.services.picture_service import local_data_url

# Classroom link lines leaked into some early drafts.
_LEAKED = re.compile(r"^[ \t]*(?:Course link|Classroom assignment|Google Drive material)[ \t]*:.*$", re.I | re.M)


def _old_sources(references: list[dict]) -> list[dict]:
    return [{"id": f"S{item['id']}", "title": item.get("title") or "Untitled source", "authors": [], "year": None, "url": item.get("url") or "",
             "doi": "", "container": "", "kind": "web", "snippet": "", "section_ids": []} for item in references]


def draft_to_document(draft: dict) -> tuple[dict, list[dict]]:
    """Returns the editor document and its sources. Numbers without a source stay as plain text."""
    sources = _old_sources(draft.get("references") or [])
    known = {item["id"] for item in sources}
    parts = []
    for index, section in enumerate(draft.get("sections") or [], 1):
        body = re.sub(r"\[(\d+)\](?!\()", lambda match: f"[S{match[1]}]" if f"S{match[1]}" in known else match[0], _LEAKED.sub("", section.get("body") or ""))
        nodes = [heading(2, section["heading"], f"sec-{index}")] if section.get("heading") else []
        nodes += from_markdown(body)
        chart, image = section.get("chart") or {}, section.get("image") or {}
        chart_image = chart.get("image_url") or chart.get("url") or local_data_url(chart.get("image_path") or chart.get("path") or "")
        if chart_image:
            nodes.append(_image(chart_image, chart.get("caption") or chart.get("title") or ""))
        elif chart.get("labels") and len(chart["labels"]) == len(chart.get("data") or []):
            nodes.append({"type": "chart", "attrs": {"chart": {key: chart.get(key) for key in ("type", "title", "labels", "dataset_label", "data")}, "caption": chart.get("caption") or chart.get("title") or ""}})
        picture = image.get("url") or local_data_url(image.get("path") or "")
        if picture:
            nodes.append(_image(picture, image.get("caption") or ""))
        parts.append(nodes)
    return document(draft.get("title") or "", parts), sources


def _image(url: str, caption: str) -> dict:
    return {"type": "figureImage", "attrs": {"src": url, "caption": caption, "credit": "", "creditUrl": "", "license": ""}}


def document_to_draft(doc: dict, sources: list[dict], author: str, citations: dict[str, str]) -> dict:
    """The shape older API clients read. Citations are renumbered in order of appearance."""
    order = cited_ids(doc)
    by_id = {item["id"]: item for item in sources}
    order = [source_id for source_id in order if source_id in by_id]
    number = {source_id: index for index, source_id in enumerate(order, 1)}
    rows = []
    for section in sections(doc):
        body = re.sub(r"\[(S\d+)\]", lambda match: f"[{number[match[1]]}]" if match[1] in number else "", to_markdown(section["nodes"]))
        image = next((node["attrs"] for node in section["nodes"] if node.get("type") == "figureImage"), None)
        chart = next((node["attrs"].get("chart") for node in section["nodes"] if node.get("type") == "chart"), None)
        rows.append({"heading": section["heading"], "body": body, "chart": chart,
                     "image": {"query": "", "url": image.get("src") or "", "caption": " ".join(filter(None, [image.get("caption"), image.get("credit")]))} if image else None})
    return {"title": title_of(doc), "author": author, "sections": rows, "references": [
        {"id": number[source_id], "title": by_id[source_id]["title"], "url": by_id[source_id].get("url") or "", "citation": citations.get(source_id) or by_id[source_id]["title"]} for source_id in order]}


__all__ = ["draft_to_document", "document_to_draft", "inline_markdown"]
