"""Bounded Groq invocation with controlled rate-limit failover."""
import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
from fastapi import HTTPException

from app.core.config import settings


class GroqRateLimitError(HTTPException):
    def __init__(self, retry_after: float | None = None):
        delay = max(1, int(retry_after or 1))
        super().__init__(429, f"Groq rate limit reached; retry in {delay}s")


def _client(model: str, max_tokens: int):
    from langchain_groq import ChatGroq

    key = settings.humanizer_groq_api_key or settings.groq_api_key if model == settings.humanizer_groq_model else settings.groq_api_key
    if not key:
        raise RuntimeError("GROQ_API_KEY is not configured")
    return ChatGroq(
        model=model, api_key=key, temperature=0.2,
        max_tokens=min(int(max_tokens), 3500), max_retries=0,
        timeout=httpx.Timeout(connect=5.0, read=25.0, write=20.0, pool=5.0),
    )


def _status(exc: Exception) -> int | None:
    return getattr(exc, "status_code", None) or getattr(getattr(exc, "response", None), "status_code", None)


def _retry_after(exc: Exception) -> float | None:
    response = getattr(exc, "response", None)
    value = getattr(response, "headers", {}).get("retry-after") if response else None
    try:
        return max(0.0, float(value)) if value is not None else None
    except (TypeError, ValueError):
        return None


async def invoke_groq_safe(operation: Callable[[Any], Awaitable[Any]], *, model: str | None = None, max_tokens: int = 3500):
    primary = model or settings.groq_model
    small = settings.humanizer_groq_model or "openai/gpt-oss-20b"

    async def invoke(selected: str):
        return await operation(_client(selected, max_tokens))

    try:
        return await invoke(primary)
    except Exception as exc:
        if _status(exc) != 429:
            raise
        delay = _retry_after(exc)
        if primary != small:
            try:
                return await invoke(small)
            except Exception as fallback_exc:
                if _status(fallback_exc) != 429:
                    raise
                delay = _retry_after(fallback_exc)
        if delay is not None and delay <= 8:
            await asyncio.sleep(delay)
            try:
                return await invoke(small)
            except Exception as retry_exc:
                if _status(retry_exc) != 429:
                    raise
                delay = _retry_after(retry_exc) or delay
        raise GroqRateLimitError(delay)
