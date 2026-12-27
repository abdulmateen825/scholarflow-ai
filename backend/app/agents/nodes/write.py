import re

from app.agents import llm
from app.agents.nodes.common import counted, outline_text, progress, replaced, source_text, sources_for, spec_of
from app.agents.prompts import render
from app.documents.build import CITED


def tidy(text: str, heading: str) -> str:
    """Removes a repeated heading, code fences and a self-made reference list, and settles on one maths notation."""
    text = re.sub(r"^```(?:markdown|md)?\s*\n(.*)\n```\s*$", r"\1", text.strip(), flags=re.S)
    text = re.sub(r"\\\((.+?)\\\)", r"$\1$", text)
    text = re.sub(r"\\\[(.+?)\\\]", r"$$\1$$", text, flags=re.S)
    text = re.sub(rf"^\s*(?:#+\s*|\*\*)?{re.escape(heading)}(?:\*\*)?:?\s*\n+", "", text, flags=re.I)
    text = re.sub(r"\n#+\s*(?:references|bibliography|works cited|sources)\s*\n.*$", "", text, flags=re.S | re.I)
    text = re.sub(r"\[\s*Source\s*(S\d+)\s*\]|【\s*(S\d+)[^】]*】", lambda found: f"[{found[1] or found[2]}]", text, flags=re.I)
    # Sections sit under a level 2 heading, so anything larger would break the document's order.
    return re.sub(r"^#{1,2}(?=\s)", "###", text, flags=re.M).strip()


def keep_known_citations(text: str, allowed: set[str]) -> tuple[str, list[str], list[str]]:
    """Returns the text without citations to unknown sources, the ids it cites, and the ids removed."""
    used: list[str] = []
    removed: list[str] = []

    def check(match: re.Match) -> str:
        ids = re.findall(r"S\d+", match[1])
        good = [value for value in ids if value in allowed]
        used.extend(good)
        removed.extend(value for value in ids if value not in allowed)
        return f"[{', '.join(good)}]" if good else ""

    text = CITED.sub(check, text)
    # Plain numbers such as [3] are citations the model made up in another style.
    text, numbered = re.subn(r"\s*\[\d{1,2}\](?!\()", "", text)
    removed += ["a numbered citation"] if numbered else []
    return re.sub(r"[ \t]+([.,;:])", r"\1", text), list(dict.fromkeys(used)), list(dict.fromkeys(removed))


async def write_section(state: dict, section: dict) -> dict:
    spec, sources = spec_of(state, section["id"]), sources_for(state, section["id"])
    order = [item["id"] for item in state["outline"]]
    index = order.index(section["id"])
    previous = next((item["content"] for item in state["sections"] if index and item["id"] == order[index - 1]), "")
    target = spec["target_words"]
    notes = ""
    if section["notes"]:
        notes = "This is a revision. Fix these points and keep what already works:\n" + "\n".join(f"- {note}" for note in section["notes"])
        if section["content"]:
            notes += f"\n\nCurrent text:\n<material>\n{section['content'][:6000]}\n</material>\n"
    text = await llm.write_text("write", render(
        "write", work_type=state["work_type"].replace("_", " "), title=state["assignment"]["title"], heading=spec["heading"], goal=spec["goal"],
        target_words=target, min_words=int(target * 0.8), max_words=int(target * 1.2), outline=outline_text(state), previous=previous[-600:] or "This is the first section.",
        sources=source_text(sources), requirements="\n".join(f"- {item}" for item in state["requirements"][:14]) or "- None listed", notes=notes,
        allowed_ids=", ".join(item["id"] for item in sources) or "none, so do not cite anything",
    ), max_tokens=min(3000, int(target * 2.2) + 700))
    content, used, removed = keep_known_citations(tidy(text, spec["heading"]), {item["id"] for item in sources})
    if not content:
        raise llm.LLMInvalidOutput("The writing service returned an empty section.")
    left_over = [f"A citation to a source that does not exist was removed ({', '.join(removed)}). Check that the claim is still supported."] if removed else []
    return {**section, "content": content, "source_ids": used, "status": "written", "notes": left_over}


async def write_node(state: dict) -> dict:
    """Writes the next waiting section. One section per step, so a resumed run never repeats finished ones."""
    waiting = [item for item in state["sections"] if item["status"] == "pending"]
    section = await write_section(state, waiting[0])
    sections = replaced(state["sections"], section)
    position = next(index for index, item in enumerate(sections, 1) if item["id"] == section["id"])
    verb = "Revised" if section["rounds"] else "Wrote"
    return {"sections": sections, "attempts": counted(state, f"write:{section['id']}"), "progress": progress(3, f"{verb} section {position} of {len(sections)}")}
