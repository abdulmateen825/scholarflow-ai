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

    async def draft(self, context: str, prompt: str = "", sources: list[dict] | None = None) -> dict:
        if not self.configured:
            return {"configured": False, "title": "", "sections": [], "references": [], "message": "Add GROQ_API_KEY to backend/.env to enable assignment drafting."}
        sources = sources or []
        source_text = "\n".join(f"[{index}] {source.get('title','Untitled')} — {source.get('url','')}\n{source.get('content','')}" for index, source in enumerate(sources, 1))
        source_rule = "Cite supplied sources inline as [1], [2], etc. Populate references only from supplied sources; never invent URLs." if sources else "Live web references are unconfigured. Do not include external URLs or references, and do not fabricate citations."
        try:
            result = await self._complete(
                "Create a structured academic assignment draft. Return JSON exactly shaped as {title:string,sections:[{heading:string,body:string,chart:{type,title,labels,dataset_label,data}|null,image_query:string|null,image_caption:string|null}],references:[{id,title,url,citation}]}. Chart types are bar,line,pie,doughnut and numeric data must align with labels. Use image_query only when a real illustrative image materially helps. " + source_rule,
                f"Assignment context:\n{context}\n\nStudent instructions:\n{prompt or 'Create a useful structured draft.'}\n\nApproved sources (number is citation ID):\n{source_text or 'None supplied.'}")
            return {"configured": True, **result, "message": ""}
        except Exception:
            return {"configured": True, "title": "", "sections": [], "references": [], "message": "Groq drafting failed. Check the API key, model, and service status."}


groq_adapter = GroqAdapter()
