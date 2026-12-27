import pytest
from pydantic import BaseModel, Field

from app.agents import llm
from app.agents.schemas import Plan
from app.core.config import settings
from app.repositories.run_repository import run_repository
from tests.conftest import reply


class Answer(BaseModel):
    score: int = Field(ge=1, le=5)


async def test_rate_limit_moves_to_another_provider(student):
    student.answers["text"] = "Hello."
    student.fail = lambda provider, _kind, _count: reply("", 429, {"retry-after": "600"}) if provider.name == "groq" else None
    assert await llm.write_text("write", "Hi") == "Hello."
    assert [name for name, _ in student.calls] == ["groq", "gemini"]
    # While Groq is blocked, the next call goes straight to the provider that works.
    await llm.write_text("write", "Hi")
    assert student.calls[-1][0] == "gemini" and len(student.calls) == 3


async def test_server_errors_are_retried_then_passed_on(student):
    student.answers["text"] = "Hello."
    student.fail = lambda _provider, _kind, _count: reply("", 503) if len(student.calls) <= 2 else None
    assert await llm.write_text("write", "Hi") == "Hello."
    assert len(student.calls) == 3


async def test_a_bad_key_is_not_retried(student):
    student.answers["text"] = "Hello."
    student.fail = lambda provider, _kind, _count: reply("", 401) if provider.name == "groq" and provider.model == settings.groq_model else None
    await llm.write_text("write", "Hi")
    assert [name for name, _ in student.calls] == ["groq", "gemini"]


async def test_everything_limited_gives_a_clear_error(student):
    student.fail = lambda *_: reply("", 429, {"retry-after": "3600"})
    with pytest.raises(llm.LLMError, match="free limit"):
        await llm.write_text("write", "Hi")


async def test_invalid_output_is_sent_back_with_the_reason(student):
    seen = []
    def answer(prompt):
        seen.append(prompt)
        return {"score": 9} if len(seen) == 1 else {"score": 4}
    student.answers["Answer"] = answer
    assert (await llm.structured("review", "Score it", Answer)).score == 4
    assert "less than or equal to 5" in seen[1]


async def test_usage_is_logged_and_the_budget_holds(student, monkeypatch):
    monkeypatch.setattr(settings, "llm_max_calls_per_run", 2)
    student.answers["text"] = "Hello."
    with llm.tracked("run-1"):
        await llm.write_text("write", "one")
        await llm.write_text("write", "two")
        with pytest.raises(llm.LLMBudgetReached):
            await llm.write_text("write", "three")
    assert run_repository.usage("run-1") == {"calls": 2, "prompt_tokens": 200, "completion_tokens": 100}
    with llm.tracked("run-1"):
        assert llm.calls_left() == 0


def test_pace_waits_for_room_in_the_minute():
    pace = llm.Pace(requests=2, tokens=1000)
    assert pace.wait(600) == 0
    pace.take(600)
    assert 55 < pace.wait(600) <= 60
    assert pace.wait(300) == 0
    pace.take(300)
    assert pace.wait(10) > 55


def test_strict_schema_requires_every_property():
    schema = llm._strict(Plan.model_json_schema())
    section = schema["$defs"]["OutlineSection"]
    assert set(section["required"]) == set(section["properties"]) and section["additionalProperties"] is False
    assert "minimum" not in str(schema)
