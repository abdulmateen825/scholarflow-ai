import base64, hashlib, secrets
from datetime import datetime, timezone
from urllib.parse import urlencode
from fastapi import APIRouter, HTTPException
from fastapi.responses import RedirectResponse
from app.core.config import settings
from app.repositories.google_token_repository import google_token_repository
from app.integrations.google_mcp import google_mcp
from app.integrations.google_http import google_client

router = APIRouter()
_states: dict[str, str] = {}

@router.get("/login")
async def login():
    if not settings.google_client_id or not settings.google_client_secret:
        raise HTTPException(503, "Google OAuth client is not configured")
    state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(64)
    _states[state] = verifier
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    query = urlencode({"client_id":settings.google_client_id,"redirect_uri":settings.google_redirect_uri,"response_type":"code","scope":settings.google_scopes,"access_type":"offline","prompt":"consent","state":state,"code_challenge":challenge,"code_challenge_method":"S256"})
    return {"authorization_url":f"https://accounts.google.com/o/oauth2/v2/auth?{query}"}

@router.get("/callback")
async def callback(code: str = "", state: str = "", error: str = ""):
    if error or not code:
        _states.pop(state, None)
        return RedirectResponse(settings.frontend_url + "/?google=cancelled")
    verifier = _states.pop(state, None)
    if not verifier: raise HTTPException(400, "Invalid or expired OAuth state")
    async with google_client() as client:
        response = await client.post("https://oauth2.googleapis.com/token", data={"code":code,"client_id":settings.google_client_id,"client_secret":settings.google_client_secret,"redirect_uri":settings.google_redirect_uri,"grant_type":"authorization_code","code_verifier":verifier})
    if response.is_error: raise HTTPException(502, "Google token exchange failed")
    data = response.json()
    profile_name = ""
    try:
        async with google_client() as client:
            profile = await client.get(
                "https://www.googleapis.com/drive/v3/about",
                params={"fields": "user(displayName)"},
                headers={"Authorization": f"Bearer {data['access_token']}"},
            )
            profile.raise_for_status()
            profile_name = str(profile.json().get("user", {}).get("displayName") or "").strip()
    except Exception:
        # Keep OAuth successful if the profile endpoint is unavailable.
        profile_name = ""
    expiry = datetime.now(timezone.utc).timestamp() + int(data.get("expires_in", 3600))
    google_token_repository.save({"access_token":data["access_token"],"refresh_token":data.get("refresh_token", ""),"token_uri":"https://oauth2.googleapis.com/token","client_id":settings.google_client_id,"scopes":data.get("scope",settings.google_scopes),"expires_at":datetime.fromtimestamp(expiry,timezone.utc).isoformat(),"profile_name":profile_name})
    return RedirectResponse(settings.frontend_url + "/?google=connected")

@router.get("/status")
async def status():
    auth = await google_mcp.auth_status()
    token = google_token_repository.get() if auth["auth_mode"] == "oauth" else None
    return {**auth,"profile_name":token.get("profile_name", "") if token else "","scopes":token["scopes"].split() if token and token.get("scopes") else [],"expires_at":token.get("expires_at") if token else None}

@router.post("/disconnect")
async def disconnect():
    token=google_token_repository.get()
    if token:
        async with google_client() as client:
            await client.post("https://oauth2.googleapis.com/revoke",params={"token":token["refresh_token"] or token["access_token"]})
        google_token_repository.delete()
    return await google_mcp.auth_status()
