"""The original Polish call for drafts in the first format, kept for older clients."""
from app.agents import llm
from app.humanizer.schemas import HumanizeResponse, Tone
from app.services.polish_service import metrics, polish_texts


async def polish_draft(draft: dict, tone: Tone = "natural_student", style_sample: str | None = None, personal_notes: str | None = None) -> HumanizeResponse:
    bodies = [section.get("body", "") for section in draft.get("sections", [])]
    paragraphs = [(index, text) for index, body in enumerate(bodies) for text in body.split("\n\n")]
    before = metrics("\n\n".join(bodies))
    try:
        polished = await polish_texts([text for _, text in paragraphs], tone, style_sample, personal_notes)
    except llm.LLMError as exc:
        return HumanizeResponse(configured=False, refined_text="\n\n".join(bodies), before_metrics=before, after_metrics=before, message=str(exc))
    rows = [{**section, "body": "\n\n".join(text for (index, _), text in zip(paragraphs, polished) if index == position)} for position, section in enumerate(draft.get("sections", []))]
    text = "\n\n".join(row["body"] for row in rows)
    return HumanizeResponse(configured=True, refined_text=text, refined_draft={**draft, "sections": rows}, before_metrics=before, after_metrics=metrics(text), message="Wording improved. Citations and numbers were kept.")
