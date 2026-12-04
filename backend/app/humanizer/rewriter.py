from app.core.config import settings
from app.humanizer.schemas import Tone

_TONE_GUIDANCE = {
    "natural_student": "Use a clear, natural student voice with varied sentence lengths. Keep the ideas precise and do not add claims.",
    "concise_academic": "Use concise academic prose. Remove redundancy while preserving the author's meaning and evidence.",
    "conversational": "Use a readable, conversational voice while remaining appropriate for coursework.",
}

class GroqParagraphRewriter:
    @property
    def configured(self) -> bool:
        return settings.humanizer_enabled and bool(settings.humanizer_groq_api_key)

    async def rewrite(self, locked_paragraph: str, tone: Tone, style_sample: str | None = None) -> str:
        if not self.configured:
            raise RuntimeError("Humanizer is disabled or HUMANIZER_GROQ_API_KEY is not configured")
        from groq import AsyncGroq
        client = AsyncGroq(api_key=settings.humanizer_groq_api_key)
        style_instruction = f"\nUse this short user-provided style sample as a voice guide only; do not reuse its content:\n{style_sample[:1500]}" if style_sample else ""
        response = await client.chat.completions.create(
            model=settings.humanizer_groq_model,
            temperature=0.85,
            top_p=0.92,
            frequency_penalty=0.45,
            messages=[
                {"role":"system","content":f"Lightly polish one paragraph. Keep its meaning, factual claims, and academic integrity unchanged. Preserve every __LOCK_n__ placeholder exactly once and in order. Do not add citations, data, or sources. {_TONE_GUIDANCE[tone]}{style_instruction} Return only the rewritten paragraph."},
                {"role":"user","content":locked_paragraph},
            ],
        )
        return (response.choices[0].message.content or "").strip()

rewriter = GroqParagraphRewriter()
