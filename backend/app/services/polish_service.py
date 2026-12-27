"""Improves wording paragraph by paragraph. Anything that comes back damaged keeps the student's original text."""
import copy
import json

from pydantic import BaseModel, Field

from app.agents import llm
from app.agents.prompts import render
from app.documents.build import from_markdown
from app.documents.read import inline_markdown, plain, walk, word_count
from app.humanizer.locker import lock
from app.humanizer.metrics import analyze_text
from app.humanizer.schemas import HumanizeMetrics, Tone

BATCH = 6_000
_TONES = {
    "natural_student": "a clear, natural student voice with varied sentence lengths",
    "concise_academic": "concise academic prose without repetition",
    "conversational": "easy to read and still right for coursework",
}


class PolishedParagraph(BaseModel):
    id: int
    text: str = Field(min_length=1)


class Polished(BaseModel):
    paragraphs: list[PolishedParagraph]


async def polish_texts(texts: list[str], tone: Tone, style_sample: str | None, notes: str | None) -> list[str]:
    locked = [lock(text) for text in texts]
    batches, size = [[]], 0
    for index, item in enumerate(locked):
        if batches[-1] and size + len(item.text) > BATCH:
            batches.append([])
            size = 0
        batches[-1].append(index)
        size += len(item.text)
    result = list(texts)
    for batch in filter(None, batches):
        prompt = render("polish", tone=_TONES[tone],
                        style=f"Match the voice of this sample, without reusing its content:\n<material>\n{style_sample}\n</material>\n" if style_sample else "",
                        notes=f"Work these class notes in only where they fit a paragraph:\n<material>\n{notes}\n</material>\n" if notes else "",
                        paragraphs=json.dumps([{"id": index, "text": locked[index].text} for index in batch], ensure_ascii=False))
        length = sum(len(locked[index].text) for index in batch)
        answer = await llm.structured("polish", prompt, Polished, max_tokens=min(3500, length // 3 + 700), attempts=2, prefer_small=True)
        for paragraph in answer.paragraphs:
            restored = locked[paragraph.id].unlock(paragraph.text) if paragraph.id in batch else None
            if restored and len(restored) > len(texts[paragraph.id]) * 0.4:
                result[paragraph.id] = restored.strip()
    return result


def metrics(text: str) -> dict:
    values = analyze_text(text)
    values.pop("paragraphs", None)
    return HumanizeMetrics(**values).model_dump(mode="json")


async def polish_document(content: dict, tone: Tone, style_sample: str | None = None, notes: str | None = None) -> dict:
    """Returns the document with better wording, how many paragraphs changed, and before and after measures."""
    result = copy.deepcopy(content)
    targets = [node for node in walk(result) if node.get("type") == "paragraph" and word_count([node]) >= 8]
    texts = [inline_markdown(node["content"]) for node in targets]
    before = metrics("\n\n".join(plain(node) for node in targets))
    changed = 0
    for node, old, new in zip(targets, texts, await polish_texts(texts, tone, style_sample, notes) if texts else []):
        nodes = from_markdown(new.replace("\n\n", " ")) if new != old else []
        if len(nodes) == 1 and nodes[0]["type"] == "paragraph":
            node["content"] = nodes[0]["content"]
            changed += 1
    return {"content": result, "changed": changed, "paragraphs": len(targets), "before": before, "after": metrics("\n\n".join(plain(node) for node in targets))}
