"""Builds editor (Tiptap) JSON. Pandoc reads the Markdown, so tables, lists and maths follow one set of rules."""
import json
import re

import pypandoc

CITED = re.compile(r"\[\s*(S\d+(?:\s*[,;]\s*S\d+)*)\s*\]")
_READ = "markdown_strict+pipe_tables+tex_math_dollars+strikeout+fenced_code_blocks+backtick_code_blocks+escaped_line_breaks+intraword_underscores+lists_without_preceding_blankline+startnum+fancy_lists+all_symbols_escapable-raw_html"
_MARKS = {"Strong": "bold", "Emph": "italic", "Underline": "underline", "Strikeout": "strike"}


def text(value: str, marks: list | None = None) -> dict:
    return {"type": "text", "text": value, **({"marks": marks} if marks else {})}


def heading(level: int, value: str, section_id: str | None = None) -> dict:
    node = {"type": "heading", "attrs": {"level": level, "sectionId": section_id}}
    return node | ({"content": [text(value)]} if value else {})


def paragraph(content: list | None = None) -> dict:
    return {"type": "paragraph", **({"content": content} if content else {})}


def citation(source_id: str) -> dict:
    return {"type": "citation", "attrs": {"sourceId": source_id}}


def _with_citations(node: dict) -> list[dict]:
    result, end = [], 0
    for match in CITED.finditer(node["text"]):
        if match.start() > end:
            result.append({**node, "text": node["text"][end:match.start()]})
        result += [citation(source_id) for source_id in re.findall(r"S\d+", match[1])]
        end = match.end()
    if end < len(node["text"]):
        result.append({**node, "text": node["text"][end:]})
    return result


def _inline(items: list, marks: list) -> list[dict]:
    result: list[dict] = []

    def add(value: str, extra: dict | None = None):
        active = [*marks, extra] if extra else marks
        if result and result[-1]["type"] == "text" and result[-1].get("marks", []) == active:
            result[-1]["text"] += value
        elif value:
            result.append(text(value, list(active)))

    for item in items:
        kind, value = item["t"], item.get("c")
        if kind == "Str":
            add(value)
        elif kind in {"Space", "SoftBreak"}:
            add(" ")
        elif kind == "LineBreak":
            result.append({"type": "hardBreak"})
        elif kind in _MARKS:
            result += _inline(value, [*marks, {"type": _MARKS[kind]}])
        elif kind == "Code":
            add(value[1], {"type": "code"})
        elif kind == "Math":
            result.append({"type": "inlineMath", "attrs": {"latex": value[1]}})
        elif kind == "Link":
            url = value[2][0]
            result += _inline(value[1], [*marks, {"type": "link", "attrs": {"href": url}}] if re.match(r"(https?|mailto):", url) else marks)
        elif kind == "Quoted":
            quote = "'" if value[0]["t"] == "SingleQuote" else '"'
            add(quote)
            result += _inline(value[1], marks)
            add(quote)
        elif kind == "Image":
            result += _inline(value[1], marks)
        elif isinstance(value, list) and value and isinstance(value[-1], list):
            result += _inline([part for part in value[-1] if isinstance(part, dict)], marks)
    return result


def inline(items: list) -> list[dict]:
    merged = []
    for node in _inline(items, []):
        merged += _with_citations(node) if node["type"] == "text" else [node]
    return merged


def _cells(rows: list, kind: str) -> list[dict]:
    return [{"type": "tableRow", "content": [
        {"type": kind, "attrs": {"colspan": cell[3], "rowspan": cell[2]}, "content": blocks(cell[4]) or [paragraph()]} for cell in row[1]
    ]} for row in rows if row[1]]


def _para(items: list) -> list[dict]:
    """Display maths becomes its own block, so a paragraph that holds one is split around it."""
    result, run = [], []
    for item in items:
        if item["t"] == "Math" and item["c"][0]["t"] == "DisplayMath":
            result += [paragraph(inline(run))] if inline(run) else []
            result.append({"type": "blockMath", "attrs": {"latex": item["c"][1].strip()}})
            run = []
        else:
            run.append(item)
    content = inline(run)
    return result + ([paragraph(content)] if any(node["type"] != "text" or node["text"].strip() for node in content) else [])


def blocks(items: list) -> list[dict]:
    result = []
    for item in items:
        kind, value = item["t"], item.get("c")
        if kind in {"Para", "Plain"}:
            result += _para(value)
        elif kind == "Header":
            result.append({"type": "heading", "attrs": {"level": min(4, max(3, value[0])), "sectionId": None}, "content": inline(value[2])})
        elif kind in {"BulletList", "OrderedList"}:
            rows = value if kind == "BulletList" else value[1]
            result.append({"type": "bulletList" if kind == "BulletList" else "orderedList",
                           **({"attrs": {"start": value[0][0]}} if kind == "OrderedList" else {}),
                           "content": [{"type": "listItem", "content": _list_item(row)} for row in rows]})
        elif kind == "BlockQuote":
            result.append({"type": "blockquote", "content": blocks(value) or [paragraph()]})
        elif kind == "CodeBlock":
            result.append({"type": "codeBlock", "attrs": {"language": (value[0][1] or [None])[0]}, "content": [text(value[1])] if value[1] else []})
        elif kind == "HorizontalRule":
            result.append({"type": "horizontalRule"})
        elif kind == "Table":
            rows = _cells(value[3][1], "tableHeader")
            for body in value[4]:
                rows += _cells(body[3], "tableCell")
            if rows:
                result.append({"type": "table", "content": rows})
        elif kind in {"Div", "Figure"}:
            result += blocks(value[-1])
    return result


def _list_item(items: list) -> list[dict]:
    content = blocks(items)
    # The editor needs a paragraph first inside every list item.
    return content if content and content[0]["type"] == "paragraph" else [paragraph(), *content]


def from_markdown(source: str) -> list[dict]:
    if not source.strip():
        return []
    return blocks(json.loads(pypandoc.convert_text(source, "json", format=_READ))["blocks"])


def document(title: str, sections: list[list[dict]], *, references: bool = True) -> dict:
    content = [heading(1, title), *(node for section in sections for node in section)]
    if len(content) == 1:
        content.append(paragraph())
    return {"type": "doc", "content": [*content, *([{"type": "references"}] if references else [])]}
