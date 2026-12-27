"""Turns editor JSON into Pandoc's document tree, which Pandoc writes as Word or Typst."""
import re
from collections.abc import Callable
from dataclasses import dataclass

from app.documents.citations import api_version, csl_items, language, to_meta
from app.documents.read import cited_ids, plain, title_of

NO_ATTR = ["", [], []]
_MARKS = {"bold": "Strong", "italic": "Emph", "underline": "Underline", "strike": "Strikeout"}
_RTL = re.compile(r"[\u0590-\u08ff\ufb1d-\ufdff\ufe70-\ufeff]")
_LETTER = re.compile(r"[^\W\d_]")
REFERENCE_HEADING = {"mla": "Works Cited"}


@dataclass
class Picture:
    name: str
    width: float
    height: float


def words(value: str) -> list[dict]:
    return [{"t": "Space"} if part.isspace() else {"t": "Str", "c": part} for part in re.split(r"([ \t\n]+)", value) if part]


def is_rtl(value: str) -> bool:
    return len(_RTL.findall(value)) * 2 > len(_LETTER.findall(value))


class _Writer:
    def __init__(self, known: set[str], style: str, picture: Callable[[dict], Picture | None], target: str, plain_maths: bool):
        self.known, self.style, self.picture, self.target, self.plain_maths = known, style, picture, target, plain_maths
        self.figures = 0
        self.has_references = False

    def maths(self, latex: str, display: bool) -> dict:
        if self.plain_maths:
            return {"t": "Code", "c": [NO_ATTR, latex]}
        return {"t": "Math", "c": [{"t": "DisplayMath" if display else "InlineMath"}, latex]}

    def inline(self, nodes: list[dict]) -> list[dict]:
        result: list[dict] = []
        for node in nodes or []:
            kind, attrs = node.get("type"), node.get("attrs") or {}
            if kind == "text":
                marks = {mark["type"]: mark.get("attrs") or {} for mark in node.get("marks") or []}
                items = [{"t": "Code", "c": [NO_ATTR, node["text"]]}] if "code" in marks else words(node["text"])
                for name, tag in _MARKS.items():
                    if name in marks:
                        items = [{"t": tag, "c": items}]
                if re.match(r"(?:https?|mailto):", (marks.get("link") or {}).get("href") or ""):
                    items = [{"t": "Link", "c": [NO_ATTR, items, [marks["link"].get("href") or "", ""]]}]
                result += items
            elif kind == "citation" and attrs.get("sourceId") in self.known:
                item = {"citationId": attrs["sourceId"], "citationPrefix": [], "citationSuffix": [], "citationMode": {"t": "NormalCitation"}, "citationNoteNum": 1, "citationHash": 0}
                if result and result[-1]["t"] == "Cite":
                    result[-1]["c"][0].append(item)
                else:
                    result.append({"t": "Cite", "c": [[item], []]})
            elif kind == "inlineMath" and attrs.get("latex"):
                result.append(self.maths(attrs["latex"], False))
            elif kind == "hardBreak":
                result.append({"t": "LineBreak"})
        return result

    def directed(self, block: dict, node: dict) -> list[dict]:
        if not is_rtl(plain(node)):
            return [block]
        if self.target == "typst":
            return [{"t": "RawBlock", "c": ["typst", "#[#set text(dir: rtl)"]}, block, {"t": "RawBlock", "c": ["typst", "]"]}]
        return [{"t": "Div", "c": [["", [], [["dir", "rtl"]]], [block]]}]

    def caption(self, attrs: dict) -> list[dict]:
        items = words(f"Figure {self.figures}. {(attrs.get('caption') or '').strip()}".strip())
        if attrs.get("credit"):
            credit = words(attrs["credit"])
            items += [{"t": "Space"}, *([{"t": "Link", "c": [NO_ATTR, credit, [attrs["creditUrl"], ""]]}] if (attrs.get("creditUrl") or "").startswith("https://") else credit)]
        return items

    def figure(self, node: dict) -> list[dict]:
        attrs = node.get("attrs") or {}
        if node["type"] == "figureImage" and not attrs.get("src") or node["type"] == "mermaid" and not (attrs.get("code") or "").strip():
            return []
        self.figures += 1
        caption, picture = self.caption(attrs), self.picture(node)
        if not picture:
            return [{"t": "Para", "c": [{"t": "Emph", "c": [*words("Picture not available."), {"t": "Space"}, *caption]}]}]
        size = ["", [], [["width", f"{picture.width:.2f}in"], ["height", f"{picture.height:.2f}in"]]]
        image = {"t": "Image", "c": [size, words(attrs.get("caption") or f"Figure {self.figures}"), [picture.name, ""]]}
        return [{"t": "Figure", "c": [NO_ATTR, [None, [{"t": "Plain", "c": caption}]], [{"t": "Plain", "c": [image]}]]}]

    def table(self, node: dict) -> list[dict]:
        rows = [row.get("content") or [] for row in node.get("content") or []]
        if not rows or not rows[0]:
            return []
        columns = sum((cell.get("attrs") or {}).get("colspan") or 1 for cell in rows[0])

        def row_of(cells: list[dict]) -> list:
            return [NO_ATTR, [[NO_ATTR, {"t": "AlignDefault"}, (cell.get("attrs") or {}).get("rowspan") or 1, (cell.get("attrs") or {}).get("colspan") or 1,
                               self.blocks(cell.get("content") or [], tight=True)] for cell in cells]]
        head = rows[:1] if all(cell["type"] == "tableHeader" for cell in rows[0]) and len(rows) > 1 else []
        return [{"t": "Table", "c": [NO_ATTR, [None, []], [[{"t": "AlignDefault"}, {"t": "ColWidthDefault"}]] * columns, [NO_ATTR, [row_of(row) for row in head]],
                                     [[NO_ATTR, 0, [], [row_of(row) for row in rows[len(head):]]]], [NO_ATTR, []]]}]

    def references(self) -> list[dict]:
        if self.has_references or not self.known:
            return []
        self.has_references = True
        return [{"t": "Header", "c": [1, ["", ["unnumbered"], []], words(REFERENCE_HEADING.get(self.style, "References"))]}, {"t": "Div", "c": [["refs", [], []], []]}]

    def blocks(self, nodes: list[dict], tight: bool = False) -> list[dict]:
        result: list[dict] = []
        for node in nodes:
            kind, attrs, content = node.get("type"), node.get("attrs") or {}, node.get("content") or []
            if kind == "paragraph":
                if items := self.inline(content):
                    result += self.directed({"t": "Plain" if tight else "Para", "c": items}, node)
            elif kind == "heading":
                if items := self.inline(content):
                    result += self.directed({"t": "Header", "c": [max(1, int(attrs.get("level") or 2) - 1), NO_ATTR, items]}, node)
            elif kind in {"bulletList", "orderedList"}:
                rows = [self.blocks(item.get("content") or [], tight=True) for item in content]
                result.append({"t": "BulletList", "c": rows} if kind == "bulletList" else {"t": "OrderedList", "c": [[int(attrs.get("start") or 1), {"t": "Decimal"}, {"t": "Period"}], rows]})
            elif kind == "blockquote":
                result.append({"t": "BlockQuote", "c": self.blocks(content)})
            elif kind == "codeBlock":
                result.append({"t": "CodeBlock", "c": [["", [attrs["language"]] if attrs.get("language") else [], []], plain(node)]})
            elif kind == "horizontalRule":
                result.append({"t": "HorizontalRule"})
            elif kind == "blockMath" and attrs.get("latex"):
                result.append({"t": "Para", "c": [self.maths(attrs["latex"], True)]})
            elif kind == "table":
                result += self.table(node)
            elif kind in {"figureImage", "mermaid", "chart"}:
                result += self.figure(node)
            elif kind == "references":
                result += self.references()
        return result


def tree(content: dict, sources: list[dict], style: str, *, author: str, details: str, picture: Callable[[dict], Picture | None], target: str, plain_maths: bool = False) -> dict:
    cited = set(cited_ids(content))
    sources = [item for item in sources if item["id"] in cited]
    writer = _Writer({item["id"] for item in sources}, style, picture, target, plain_maths)
    nodes = list(content.get("content") or [])
    title = title_of(content)
    if title:
        # The first level 1 heading is the document's title, not a chapter.
        nodes.pop(next(index for index, node in enumerate(nodes) if node.get("type") == "heading" and node["attrs"].get("level") == 1 and plain(node).strip()))
    blocks = writer.blocks(nodes)
    blocks += writer.references()
    meta = {name: {"t": "MetaInlines", "c": words(value)} for name, value in (("title", title), ("subtitle", details)) if value}
    if author:
        meta["author"] = {"t": "MetaList", "c": [{"t": "MetaInlines", "c": words(author)}]}
    if sources:
        meta |= {"references": to_meta(csl_items(sources)), "link-citations": {"t": "MetaBool", "c": True}, **language(style)}
    return {"pandoc-api-version": api_version(), "meta": meta, "blocks": blocks}
