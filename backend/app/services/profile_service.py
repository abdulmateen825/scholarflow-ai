from app.integrations.google_http import google_client
from app.integrations.google_mcp import google_mcp
from app.repositories.google_token_repository import google_token_repository


async def google_author_name() -> str:
    """The student's name from their Google account, or empty when it is not available."""
    try:
        name = str((google_token_repository.get() or {}).get("profile_name") or "").strip()
        if name:
            return name
        token = await google_mcp.access_token()
        async with google_client() as client:
            response = await client.get("https://www.googleapis.com/drive/v3/about", params={"fields": "user(displayName)"}, headers={"Authorization": f"Bearer {token}"})
        response.raise_for_status()
        name = str(response.json().get("user", {}).get("displayName") or "").strip()
        if name:
            google_token_repository.update_profile_name(name)
        return name
    except Exception:
        return ""
