import httpx
import json
from datetime import datetime, timezone, timedelta
from app.core.config import settings
from app.repositories.google_token_repository import google_token_repository

class GoogleMCP:
    """Minimal Streamable HTTP MCP client. Google Workspace MCP is a remote preview service."""
    @staticmethod
    def _payload(response: httpx.Response) -> dict:
        if "text/event-stream" in response.headers.get("content-type", ""):
            for line in response.text.splitlines():
                if line.startswith("data:"):
                    try: return json.loads(line[5:].strip())
                    except json.JSONDecodeError: continue
            return {}
        try: return response.json()
        except ValueError: return {}

    async def request(self, url: str, method: str, params: dict | None = None, session_id: str | None = None) -> tuple[dict, str | None, int]:
        headers = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
        token = await self.access_token()
        if token: headers["Authorization"] = f"Bearer {token}"
        if session_id: headers["Mcp-Session-Id"] = session_id
        async with httpx.AsyncClient(timeout=12) as client:
            if method != "initialize" and session_id is None:
                init = await client.post(url, headers=headers, json={"jsonrpc":"2.0","id":0,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"ScholarFlow AI","version":"1.0.0"}}})
                if init.is_error:
                    return self._payload(init), None, init.status_code
                session_id = init.headers.get("Mcp-Session-Id")
                if session_id: headers["Mcp-Session-Id"] = session_id
                await client.post(url, headers=headers, json={"jsonrpc":"2.0","method":"notifications/initialized"})
        body = {"jsonrpc":"2.0", "id":1, "method":method, "params":params or {}}
        async with httpx.AsyncClient(timeout=12) as client:
            response = await client.post(url, headers=headers, json=body)
        return self._payload(response), response.headers.get("Mcp-Session-Id") or session_id, response.status_code

    async def list_tools(self, url: str) -> dict:
        result, _, code = await self.request(url, "tools/list")
        if code in (401, 403): return {"available":False,"message":"Google MCP requires OAuth authentication and authorized scopes."}
        if code >= 400: return {"available":False,"message":f"MCP endpoint returned HTTP {code}."}
        if code >= 400 or "error" in result: return {"available":False,"message":"MCP initialization succeeded but tools/list failed."}
        tools = result.get("result",{}).get("tools",[])
        return {"available":True,"message":f"Connected; discovered {len(tools)} tools.","tools":tools}

    async def call_tool(self, name: str, arguments: dict) -> dict:
        """Call a named MCP tool after discovering the configured service's tools."""
        pairs = [("Google Classroom", settings.google_classroom_mcp_url), ("Google Drive", settings.google_drive_mcp_url)]
        for service, url in pairs:
            discovered = await self.list_tools(url)
            if not discovered.get("available"): continue
            if any(tool.get("name") == name for tool in discovered.get("tools", [])):
                result, _, code = await self.request(url,"tools/call",{"name":name,"arguments":arguments})
                if code in (401,403): return {"error":"Google authentication expired or lacks permissions."}
                if code >= 400: return {"error":f"Google MCP tool request failed with HTTP {code}."}
                payload = result.get("result",result)
                if isinstance(payload, dict):
                    if payload.get("isError"):
                        return {"error":"Google MCP tool returned an error."}
                    structured = payload.get("structuredContent")
                    if isinstance(structured, (dict, list)):
                        return structured
                    content = payload.get("content")
                    if isinstance(content, list):
                        texts = [part.get("text", "") for part in content if isinstance(part, dict) and part.get("type") == "text"]
                        joined = "\n".join(text for text in texts if text)
                        if joined:
                            try:
                                return json.loads(joined)
                            except json.JSONDecodeError:
                                return {"text": joined}
                return payload
        return {"error":f"Tool '{name}' was not available from the authenticated Classroom or Drive MCP server."}

    async def check(self, name: str, url: str) -> dict:
        if not url: return {"name": name, "configured": False, "available": False, "message": "MCP endpoint is not configured."}
        try:
            result = await self.list_tools(url)
            return {"name":name,"configured":True,**result}
        except httpx.HTTPError:
            return {"name": name, "configured": True, "available": False, "message": "MCP endpoint could not be reached."}

    async def status(self) -> list[dict]:
        return await __import__("asyncio").gather(self.check("Google Classroom", settings.google_classroom_mcp_url), self.check("Google Drive", settings.google_drive_mcp_url))

    async def access_token(self) -> str:
        token = google_token_repository.get()
        if not token:
            return settings.google_mcp_access_token
        expiry = datetime.fromisoformat(token["expires_at"]) if token.get("expires_at") else None
        if expiry and expiry > datetime.now(timezone.utc) + timedelta(seconds=60):
            return token["access_token"]
        if not token.get("refresh_token"):
            raise httpx.HTTPStatusError("Google authorization expired; reconnect the account", request=httpx.Request("POST", token["token_uri"]), response=httpx.Response(401))
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(token["token_uri"], data={"client_id":token["client_id"],"client_secret":settings.google_client_secret,"refresh_token":token["refresh_token"],"grant_type":"refresh_token"})
            response.raise_for_status()
        data = response.json()
        new_expiry = datetime.now(timezone.utc) + timedelta(seconds=int(data.get("expires_in",3600)))
        google_token_repository.update_access(data["access_token"],new_expiry.isoformat())
        return data["access_token"]

google_mcp = GoogleMCP()
