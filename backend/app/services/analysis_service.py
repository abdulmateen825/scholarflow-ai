from app.integrations.ai.groq_adapter import groq_adapter
from app.services.image_search import resolve_image


async def analyze_assignment(text: str) -> AnalysisResult:
    return await groq_adapter.analyze(text)


async def draft_assignment(text: str, prompt: str = "", sources: list[dict] | None = None) -> dict:
    result = await groq_adapter.draft(text, prompt, sources)
    if not result.get("configured") or result.get("message"):
        return result
    sections = result.get("sections", [])
    for section in sections:
        chart = section.get("chart")
        if chart and (chart.get("type") not in {"bar", "line", "pie", "doughnut"} or len(chart.get("labels", [])) != len(chart.get("data", []))):
            section["chart"] = None
        query = section.pop("image_query", None)
        caption = section.pop("image_caption", None)
        image_url = await resolve_image(query) if query else ""
        section["image"] = {"query": query or "", "url": image_url, "caption": caption or ""} if query and image_url else None
    source_ids = {str(source.get("url", "")): index for index, source in enumerate(sources or [], 1)}
    references = []
    for ref in result.get("references", []):
        source_id = source_ids.get(str(ref.get("url", "")))
        if source_id:
            references.append({**ref, "id": source_id})
    result["references"] = references
    result["sections"] = sections
    return result
