"""Shared timeout policy and client factory for Google REST APIs."""
import httpx

GOOGLE_TIMEOUT = httpx.Timeout(connect=5, read=15, write=20, pool=5)


def google_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=GOOGLE_TIMEOUT)
