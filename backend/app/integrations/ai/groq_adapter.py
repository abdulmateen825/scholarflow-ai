import json
from app.core.config import settings


class GroqAdapter:
    @property
    def configured(self) -> bool:
        return bool(settings.groq_api_key)

    async def _complete(self, system: str, prompt: str) -> dict:
        from groq import AsyncGroq
        client = AsyncGroq(api_key=settings.groq_api_key)
        response = await client.chat.completions.create(
            model=settings.groq_model,
            response_format={"type": "json_object"},
            messages=[{"role": "system", "content": system}, {"role": "user", "content": prompt[:30000]}],
        )
        return json.loads(response.choices[0].message.content or "{}")

    async def analyze(self, text: str) -> dict:
        if not self.configured:
            return {"configured": False, "summary": "", "requirements": [], "message": "Add GROQ_API_KEY to backend/.env to enable assignment analysis."}
        try:
            result = await self._complete(
                "Analyze the assignment instructions. Return JSON with summary (string) and requirements (array of concise strings). Do not invent requirements.", text)
            return {"configured": True, "summary": str(result.get("summary", "")), "requirements": result.get("requirements", []), "message": ""}
        except Exception:
            return {"configured": True, "summary": "", "requirements": [], "message": "Groq analysis failed. Check the API key, model, and service status."}

    async def draft(self, context: str, prompt: str = "") -> dict:
        if not self.configured:
            return {"configured": False, "title": "", "outline": [], "draft": "", "message": "Add GROQ_API_KEY to backend/.env to enable assignment drafting."}
        try:
            result = await self._complete(
                "Create an educational assignment draft or solution guide based only on supplied instructions. Do not fabricate citations or facts. Return JSON with title (string), outline (array of strings), and draft (string). Make clear where the student should add their own research or examples.",
                f"Assignment context:\n{context}\n\nStudent instructions:\n{prompt or 'Create a useful structured draft.'}")
            return {"configured": True, "title": str(result.get("title", "Draft")), "outline": result.get("outline", []), "draft": str(result.get("draft", "")), "message": ""}
        except Exception:
            return {"configured": True, "title": "", "outline": [], "draft": "", "message": "Groq drafting failed. Check the API key, model, and service status."}


groq_adapter = GroqAdapter()
