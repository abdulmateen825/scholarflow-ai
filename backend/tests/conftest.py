import json
import tempfile
from pathlib import Path

import httpx
import pytest

from app.agents import llm
from app.core.config import settings
from app.db.database import initialize_database


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    """Every test gets its own database and folders, and no real keys or services."""
    folder = tempfile.TemporaryDirectory(prefix="scholarflow-test-", ignore_cleanup_errors=True)
    tmp_path = Path(folder.name)
    for name, value in {"database_path": tmp_path / "test.sqlite3", "checkpoint_path": tmp_path / "checkpoints.sqlite3", "export_assets_dir": tmp_path / "assets", "upload_dir": tmp_path / "uploads",
                        "groq_api_key": "groq-test", "groq_model": "openai/gpt-oss-120b", "humanizer_groq_api_key": "", "humanizer_groq_model": "openai/gpt-oss-20b", "gemini_api_key": "gemini-test",
                        "llm_fallback_provider": "gemini", "openrouter_api_key": "", "tavily_api_key": "", "unsplash_access_key": "", "openalex_api_key": "", "google_mcp_access_token": "",
                        "groq_requests_per_minute": 0, "groq_tokens_per_minute": 0, "llm_max_calls_per_run": 25, "llm_max_wait_seconds": 90}.items():
        monkeypatch.setattr(settings, name, value)
    llm._paces.clear()
    initialize_database()
    yield tmp_path
    folder.cleanup()


def reply(content, status=200, headers=None) -> httpx.Response:
    if status != 200:
        return httpx.Response(status, json={"error": {"message": "failed"}}, headers=headers)
    text = content if isinstance(content, str) else json.dumps(content)
    return httpx.Response(200, json={"choices": [{"message": {"content": text}}], "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150}})


class Student:
    """Stands in for every provider: answers by schema, and can fail on chosen steps."""

    def __init__(self):
        self.calls: list[tuple[str, str]] = []
        self.answers = {}
        self.fail = lambda provider, kind, count: None

    async def send(self, _client, provider, messages, _max_tokens, schema, _temperature):
        kind = schema.__name__ if schema else "text"
        self.calls.append((provider.name, kind))
        failure = self.fail(provider, kind, sum(call[1] == kind for call in self.calls))
        if failure is not None:
            return failure
        answer = self.answers[kind]
        return reply(answer(messages[-1]["content"]) if callable(answer) else answer)


@pytest.fixture
def student(monkeypatch):
    fake = Student()
    monkeypatch.setattr(llm, "_send", fake.send)

    async def no_sleep(_seconds):
        return None
    monkeypatch.setattr(llm.asyncio, "sleep", no_sleep)
    return fake
