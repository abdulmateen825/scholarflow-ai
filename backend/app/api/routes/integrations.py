from fastapi import APIRouter
from app.core.config import settings
from app.agents import llm
from app.api.routes.humanizer import polish_ready
from app.integrations.google_mcp import google_mcp

router = APIRouter()


@router.get("/")
async def integrations():
    auth = await google_mcp.auth_status()
    return {"integrations": await google_mcp.status(),
            "groq": {"configured": llm.configured(), "model": settings.groq_model},
            "fallback": {"configured": len({provider.name for provider in llm.providers()}) > 1, "provider": settings.llm_fallback_provider},
            "humanizer": {"configured": polish_ready(), "enabled": settings.humanizer_enabled, "model": settings.humanizer_groq_model},
            "oauth": {"configured": bool(settings.google_client_id and settings.google_client_secret), **auth},
            "tavily": {"configured": bool(settings.tavily_api_key)}}


