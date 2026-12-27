import re

from app.agents import llm
from app.agents.nodes.common import counted, outline_text, progress, replaced, source_text, sources_for, spec_of
from app.agents.prompts import render
from app.documents.build import CITED


# The app places real figures itself, so a note asking for one is left-over text.
_FIGURE = r"(?:diagram|figure|image|picture|illustration|flow[- ]?chart|schematic)"
_FIGURE_NOTE = re.compile(rf"^[\s*_>\\]*(?:\[?\s*{_FIGURE}\s+placeholder\b|\\?\[\s*(?:insert|add|place)\b[^\]\n]*{_FIGURE}).*$", re.I | re.M)


def plain_signs(text: str) -> str:
    """Models like special hyphens and spaces that many fonts and searches do not handle."""
    return text.replace("\u2011", "-").replace("\u2010", "-").replace("\u202f", " ").replace("\u00a0", " ")


def tidy(text: str, heading: str) -> str:
    """Removes a repeated heading, code fences and a self-made reference list, and settles on one maths notation."""
    text = re.sub(r"^```(?:markdown|md)?\s*\n(.*)\n```\s*$", r"\1", plain_signs(text).strip(), flags=re.S)
    text = re.sub(r"\n{3,}", "\n\n", _FIGURE_NOTE.sub("", text)).strip()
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

    text = re.sub(r"(?<=[^\s(\[])\[(?=\s*S\d)", " [", CITED.sub(check, text))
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
    shown = [f"a diagram ({spec.get('diagram_brief') or 'of the main process'})"] if spec.get("needs_diagram") else []
    shown += ["a picture"] if spec.get("needs_image") else []
    figures = f"The app adds {' and '.join(shown)} after your first paragraph. You may refer to it in a sentence, but never write a placeholder or a note about inserting it." if shown else "This section has no figures, so do not mention any."
    text = await llm.write_text("write", render(
        "write", work_type=state["work_type"].replace("_", " "), title=state["assignment"]["title"], heading=spec["heading"], goal=spec["goal"],
        target_words=target, min_words=int(target * 0.8), max_words=int(target * 1.2), outline=outline_text(state), previous=previous[-600:] or "This is the first section.",
        sources=source_text(sources), requirements="\n".join(f"- {item}" for item in state["requirements"][:14]) or "- None listed", notes=notes, figures=figures,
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
