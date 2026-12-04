from fastapi import APIRouter
from app.core.config import settings
from app.integrations.google_mcp import google_mcp

router = APIRouter()


@router.get("/")
async def integrations():
    return {"integrations": await google_mcp.status(),
            "groq": {"configured": bool(settings.groq_api_key), "model": settings.groq_model},
            "tavily": {"configured": bool(settings.tavily_api_key)}}


