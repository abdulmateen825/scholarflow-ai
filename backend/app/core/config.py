from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]

class Settings(BaseSettings):
    app_name: str = "ScholarFlow AI"
    debug: bool | str = False

    @property
    def debug_enabled(self) -> bool:
        return self.debug is True or str(self.debug).strip().lower() in {"1", "true", "yes", "on"}
    frontend_url: str = "http://localhost:5173"
    backend_url: str = "http://localhost:8000"
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    humanizer_enabled: bool = True
    humanizer_groq_api_key: str | None = None
    humanizer_groq_model: str = "openai/gpt-oss-20b"
    # Used when Groq is rate limited or failing: "gemini", "openrouter" or "" for none.
    llm_fallback_provider: str = "gemini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.8-flash"
    openrouter_api_key: str = ""
    openrouter_model: str = "openrouter/free"
    # Requests are paced to these per-model limits so a run rarely meets a 429.
    groq_requests_per_minute: int = 10
    groq_tokens_per_minute: int = 8000
    llm_max_calls_per_run: int = 25
    llm_max_wait_seconds: int = 90
    tavily_api_key: str = ""
    openalex_api_key: str = ""
    unsplash_access_key: str = ""
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/api/v1/auth/google/callback"
    google_scopes: str = "https://www.googleapis.com/auth/classroom.courses.readonly https://www.googleapis.com/auth/classroom.coursework.me.readonly https://www.googleapis.com/auth/classroom.coursework.students.readonly https://www.googleapis.com/auth/classroom.coursework.me https://www.googleapis.com/auth/drive.readonly https://www.googleapis.com/auth/drive.file"
    google_classroom_mcp_url: str = "https://classroommcp.googleapis.com/mcp/v1"
    google_drive_mcp_url: str = "https://drivemcp.googleapis.com/mcp/v1"
    google_mcp_access_token: str = ""
    upload_dir: Path = ROOT.parent / "uploads"
    database_path: Path = ROOT.parent / "data" / "scholarflow.sqlite3"
    checkpoint_path: Path = ROOT.parent / "data" / "agent_checkpoints.sqlite3"
    export_assets_dir: Path = ROOT / "export_assets"
    max_upload_mb: int = 15

    model_config = SettingsConfigDict(env_file=ROOT / ".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def cors_origins(self) -> list[str]:
        return list(dict.fromkeys([self.frontend_url, "http://localhost:5173", "http://127.0.0.1:5173"]))

@lru_cache
def get_settings() -> Settings:
    return Settings()

settings = get_settings()
