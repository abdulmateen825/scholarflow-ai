from app.integrations.ai.groq_adapter import groq_adapter


async def analyze_assignment(text: str) -> AnalysisResult:
    return await groq_adapter.analyze(text)


async def draft_assignment(text: str, prompt: str = "") -> dict:
    return await groq_adapter.draft(text, prompt)
