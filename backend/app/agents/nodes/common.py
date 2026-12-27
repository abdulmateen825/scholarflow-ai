import re

STAGES = ["Reading the brief", "Planning the sections", "Finding sources", "Writing", "Drawing diagrams", "Finding pictures", "Reviewing", "Putting it together"]


def progress(stage: int, message: str) -> dict:
    return {"stage": stage, "stages": STAGES, "message": message}


def counted(state: dict, step: str) -> dict:
    attempts = dict(state.get("attempts") or {})
    attempts[step] = attempts.get(step, 0) + 1
    return attempts


def words(text: str) -> int:
    return len(re.findall(r"\S*\w\S*", text))


def spec_of(state: dict, section_id: str) -> dict:
    return next(item for item in state["outline"] if item["id"] == section_id)


def replaced(items: list[dict], changed: dict, key: str = "id") -> list[dict]:
    return [changed if item[key] == changed[key] else item for item in items]


def sources_for(state: dict, section_id: str) -> list[dict]:
    return [item for item in state.get("sources") or [] if section_id in item["section_ids"]]


def outline_text(state: dict) -> str:
    return "\n".join(f"{item['id']}. {item['heading']}: {item['goal']}" for item in state["outline"])


def source_text(sources: list[dict], length: int = 900) -> str:
    return "\n\n".join(
        f"[{item['id']}] {item['title']} ({', '.join(filter(None, [', '.join(item['authors'][:3]), str(item['year'] or ''), item['container']])) or 'no date'})\n{item['snippet'][:length]}" for item in sources
    ) or "None."
