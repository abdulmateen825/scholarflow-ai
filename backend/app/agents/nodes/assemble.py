from app.agents.nodes.common import counted, progress
from app.documents.build import document, from_markdown, heading


def figure_node(figure: dict) -> dict:
    if figure["type"] == "mermaid":
        return {"type": "mermaid", "attrs": {"code": figure["code"], "caption": figure["caption"]}}
    return {"type": "figureImage", "attrs": {"src": figure["url"], "caption": figure["caption"], "credit": figure["credit"], "creditUrl": figure["credit_url"], "license": figure["license"]}}


def assemble_node(state: dict) -> dict:
    parts = []
    for spec in state["outline"]:
        content = next(item["content"] for item in state["sections"] if item["id"] == spec["id"])
        nodes = from_markdown(content)
        # A figure reads best after the paragraph that introduces it.
        first = next((index for index, node in enumerate(nodes, 1) if node["type"] == "paragraph"), 0)
        figures = [figure_node(item) for item in state["figures"] if item["section_id"] == spec["id"]]
        parts.append([heading(2, spec["heading"], spec["id"]), *nodes[:first], *figures, *nodes[first:]])
    return {"document": document(state["assignment"]["title"], parts), "attempts": counted(state, "assemble"), "progress": progress(8, "Draft ready")}
