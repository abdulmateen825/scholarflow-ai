import re

from app.agents import llm
from app.agents.nodes.common import counted, outline_text, progress, source_text, sources_for, spec_of, words
from app.agents.prompts import render
from app.agents.schemas import Review

MAX_ROUNDS = 2
BATCH = 11_000


def checked(state: dict, section: dict) -> list[dict]:
    """Problems code can find for certain."""
    spec, count = spec_of(state, section["id"]), words(section["content"])
    issues = [{"severity": "must_fix", "text": note} for note in section["notes"]]
    if count < spec["target_words"] * 0.6:
        issues.append({"severity": "must_fix", "text": f"This section has {count} words. The plan asks for about {spec['target_words']}."})
    elif not spec["target_words"] * 0.75 <= count <= spec["target_words"] * 1.35:
        issues.append({"severity": "note", "text": f"This section has {count} words. The plan asks for about {spec['target_words']}."})
    if spec["needs_research"] and not section["source_ids"]:
        found = bool(sources_for(state, section["id"]))
        issues.append({"severity": "must_fix" if found else "note", "text": "Nothing here is cited yet." if found else "No sources were found for this section. Add your own before you rely on its claims."})
    last = section["content"].rstrip().rsplit("\n", 1)[-1]
    if not re.match(r"\s*(?:[-*+|>#]|\d+[.)])", last) and last[-1:] not in set(".!?:)]}|$`\"'”’*>0123456789"):
        issues.append({"severity": "must_fix", "text": "The last sentence stops part way."})
    return issues


async def _ask(state: dict, sections: list[dict]) -> dict[str, dict]:
    cited = {source_id for section in sections for source_id in section["source_ids"]}
    prompt = render(
        "review", work_type=state["work_type"].replace("_", " "), title=state["assignment"]["title"], outline=outline_text(state),
        requirements="\n".join(filter(None, [*state["requirements"][:16], state["assignment"].get("rubric", "")[:2500]])) or "None listed.",
        sources=source_text([item for item in state["sources"] if item["id"] in cited], 350),
        sections="\n\n".join(f"## {item['id']}: {spec_of(state, item['id'])['heading']}\n{item['content']}" for item in sections),
    )
    review = await llm.structured("review", prompt, Review, max_tokens=500 + 260 * len(sections), attempts=2)
    return {item.section_id: item.model_dump() for item in review.sections}


async def review_node(state: dict) -> dict:
    """Reviews new or revised sections, then sends weak ones back while rounds and calls remain."""
    due = [item for item in state["sections"] if item["status"] == "written"]
    batches, size = [[]], 0
    for section in due:
        if batches[-1] and size + len(section["content"]) > BATCH:
            batches.append([])
            size = 0
        batches[-1].append(section)
        size += len(section["content"])
    answers: dict[str, dict] = {}
    errors = list(state["errors"])
    for batch in batches:
        try:
            if batch and llm.calls_left() > 0:
                answers |= await _ask(state, batch)
        except llm.LLMInvalidOutput:
            errors.append("The automatic review could not be read for some sections, so check them closely yourself.")
    review, sections = dict(state["review"]), []
    for section in state["sections"]:
        if section["status"] != "written":
            sections.append(section)
            continue
        answer = answers.get(section["id"]) or {"rubric_score": None, "evidence_score": None, "consistency_score": None, "verdict": "accept", "issues": []}
        issues = [*checked(state, section), *answer["issues"]]
        must_fix = [issue["text"] for issue in issues if issue["severity"] == "must_fix"]
        review[section["id"]] = {"scores": {name: answer[f"{name}_score"] for name in ("rubric", "evidence", "consistency")}, "issues": issues}
        # Each rewrite needs a call, and so does the review that follows.
        planned = sum(item["status"] in {"pending", "needs_research"} for item in sections)
        if (must_fix or answer["verdict"] != "accept") and section["rounds"] < MAX_ROUNDS and llm.calls_left() >= planned + 2:
            status = "needs_research" if answer["verdict"] == "research" else "pending"
            sections.append({**section, "rounds": section["rounds"] + 1, "status": status, "notes": [issue["text"] for issue in issues] or ["Improve how this section meets its goal."]})
        else:
            sections.append({**section, "status": "accepted", "notes": []})
    again = sum(item["status"] != "accepted" for item in sections)
    message = f"Improving {again} section{'s' if again != 1 else ''}" if again else "Review finished"
    return {"sections": sections, "review": review, "errors": errors, "attempts": counted(state, "review"), "progress": progress(6, message)}
