from app.agents.nodes.common import counted, progress, replaced, spec_of
from app.integrations.research import find_sources, merge_sources
from app.repositories.source_repository import source_repository


async def research_node(state: dict) -> dict:
    """Finds sources for the next section that needs them."""
    waiting = [item for item in state["sections"] if item["status"] == "needs_research"]
    section = dict(waiting[0])
    spec = spec_of(state, section["id"])
    # A second look uses the heading, so it does not repeat the search that fell short.
    query = spec["research_query"] if not section["rounds"] else f"{spec['heading']} {spec['research_query']}"
    found, notes = await find_sources(query)
    sources, number = merge_sources(state["sources"], found, section["id"], state["next_source"])
    source_repository.save(state["assignment"]["id"], sources)
    if not found:
        notes.append(f"No sources were found for \"{spec['heading']}\".")
    section["status"] = "pending"
    asked = [item for item in state["outline"] if item["needs_research"]]
    position = next((index for index, item in enumerate(asked, 1) if item["id"] == section["id"]), 1)
    return {
        "sources": sources, "next_source": number, "sections": replaced(state["sections"], section), "errors": [*state["errors"], *notes],
        "attempts": counted(state, f"research:{section['id']}"), "progress": progress(2, f"Found sources for section {position} of {len(asked)}"),
    }
