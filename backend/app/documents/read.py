"""Reads editor JSON: citations, sections, word counts and Markdown."""
import re
from collections.abc import Iterator

_WRAP = {"bold": "**", "italic": "*", "strike": "~~", "code": "`"}


def walk(node: dict) -> Iterator[dict]:
    yield node
    for child in node.get("content") or []:
        yield from walk(child)


def cited_ids(doc: dict) -> list[str]:
    """Cited source ids, in the order they first appear."""
    return list(dict.fromkeys(str(node["attrs"]["sourceId"]) for node in walk(doc) if node.get("type") == "citation"))


def plain(node: dict) -> str:
    if node.get("type") == "text":
        return node.get("text", "")
    if node.get("type") == "hardBreak":
        return " "
    return "".join(plain(child) for child in node.get("content") or [])


def word_count(nodes: list[dict]) -> int:
    return sum(len(re.findall(r"\S+", plain(node))) for top in nodes for node in walk(top) if node.get("type") in {"paragraph", "heading"})


def title_of(doc: dict) -> str:
    return next((plain(node).strip() for node in doc.get("content") or [] if node.get("type") == "heading" and node["attrs"].get("level") == 1), "")


def sections(doc: dict) -> list[dict]:
    """Each level 2 heading opens a section. Content before the first one has no heading."""
    found, current = [], {"id": None, "heading": "", "nodes": []}
    for node in doc.get("content") or []:
        if node.get("type") == "references" or (node.get("type") == "heading" and node["attrs"].get("level") == 1):
            continue
        if node.get("type") == "heading" and node["attrs"].get("level") == 2:
            if current["heading"] or current["nodes"]:
                found.append(current)
            current = {"id": node["attrs"].get("sectionId"), "heading": plain(node).strip(), "nodes": []}
        else:
            current["nodes"].append(node)
    if current["heading"] or current["nodes"]:
        found.append(current)
    return found


def _escape(value: str) -> str:
    return re.sub(r"([\\*_`$\[\]~])", r"\\\1", value)


def inline_markdown(nodes: list[dict]) -> str:
    parts = []
    for node in nodes or []:
        kind, attrs = node.get("type"), node.get("attrs") or {}
        if kind == "text":
            marks = {mark["type"]: mark.get("attrs") or {} for mark in node.get("marks") or []}
            value = node["text"]
            if "code" in marks:
                parts.append(f"`{value}`")
                continue
            lead, body, trail = re.match(r"(\s*)(.*?)(\s*)$", value, re.S).groups()
            body = _escape(body)
            for name, sign in _WRAP.items():
                if name in marks and body:
                    body = f"{sign}{body}{sign}"
            if "link" in marks and body:
                body = f"[{body}]({marks['link'].get('href', '')})"
            parts.append(lead + body + trail)
        elif kind == "citation":
            parts.append(f"[{attrs.get('sourceId')}]")
        elif kind == "inlineMath":
            parts.append(f"${attrs.get('latex', '')}$")
        elif kind == "hardBreak":
            parts.append("\\\n")
    return "".join(parts)


def to_markdown(nodes: list[dict], indent: str = "") -> str:
    parts = []
    for node in nodes or []:
        kind, attrs, content = node.get("type"), node.get("attrs") or {}, node.get("content") or []
        if kind == "paragraph":
            value = inline_markdown(content)
        elif kind == "heading":
            value = f"{'#' * int(attrs.get('level', 3))} {inline_markdown(content)}"
        elif kind in {"bulletList", "orderedList"}:
            start, rows = int(attrs.get("start") or 1), []
            for index, item in enumerate(content):
                sign = "- " if kind == "bulletList" else f"{start + index}. "
                body = to_markdown(item.get("content")).replace("\n", "\n" + " " * max(4, len(sign)))
                rows.append(sign + body)
            value = "\n".join(rows)
        elif kind == "blockquote":
            value = "> " + to_markdown(content).replace("\n", "\n> ")
        elif kind == "codeBlock":
            value = f"```{attrs.get('language') or ''}\n{plain(node)}\n```"
        elif kind == "blockMath":
            value = f"$$\n{attrs.get('latex', '')}\n$$"
        elif kind == "horizontalRule":
            value = "---"
        elif kind == "table":
            rows = [[to_markdown(cell.get("content")).replace("\n", " ").replace("|", "\\|") for cell in row.get("content") or []] for row in content]
            if not rows:
                continue
            value = "\n".join("| " + " | ".join(row) + " |" for row in [rows[0], ["---"] * len(rows[0]), *rows[1:]])
        else:
            continue
        parts.append(value)
    return "\n\n".join(parts)
