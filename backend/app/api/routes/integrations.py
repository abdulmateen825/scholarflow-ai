from fastapi import APIRouter
from app.core.config import settings
from app.humanizer.rewriter import rewriter
from app.integrations.google_mcp import google_mcp

router = APIRouter()


@router.get("/")
async def integrations():
    auth = await google_mcp.auth_status()
    return {"integrations": await google_mcp.status(),
            "groq": {"configured": bool(settings.groq_api_key), "model": settings.groq_model},
            "humanizer": {"configured": rewriter.configured, "enabled": settings.humanizer_enabled, "model": settings.humanizer_groq_model},
            "oauth": {"configured": bool(settings.google_client_id and settings.google_client_secret), **auth},
            "tavily": {"configured": bool(settings.tavily_api_key)}}


