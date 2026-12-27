"""One door for every LLM call: pacing, retries, provider fallback, validation, usage and the per-run budget."""
import asyncio
import contextlib
import contextvars
import json
import logging
import random
import re
import time
from collections import deque
from dataclasses import dataclass, field
from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.agents.prompts import render
from app.core.config import settings
from app.repositories.run_repository import run_repository

logger = logging.getLogger("scholarflow.llm")
Output = TypeVar("Output", bound=BaseModel)
TIMEOUT = httpx.Timeout(connect=8, read=75, write=20, pool=8)
SERVER_RETRIES = 2


class LLMError(Exception):
    """No provider could answer. The message is safe to show to the student."""

    def __init__(self, message: str, retry_after: float | None = None):
        super().__init__(message)
        self.retry_after = retry_after


class LLMNotConfigured(LLMError):
    def __init__(self):
        super().__init__("No writing service is set up. Add GROQ_API_KEY or GEMINI_API_KEY to backend/.env.")


class LLMBudgetReached(LLMError):
    def __init__(self):
        super().__init__("This run reached its limit of writing-service calls.")


class LLMInvalidOutput(LLMError):
    """The model kept returning output that does not fit the schema."""


@dataclass
class Pace:
    """Sliding one-minute window, plus a block after a 429."""
    requests: int = 0
    tokens: int = 0
    used: deque = field(default_factory=deque)
    blocked_until: float = 0

    def wait(self, tokens: int) -> float:
        now = time.monotonic()
        while self.used and self.used[0][0] <= now - 60:
            self.used.popleft()
        delay = max(0.0, self.blocked_until - now)
        if self.requests and len(self.used) >= self.requests:
            delay = max(delay, self.used[len(self.used) - self.requests][0] + 60 - now)
        if self.tokens:
            total = sum(size for _, size in self.used)
            for stamp, size in self.used:
                if total + min(tokens, self.tokens) <= self.tokens:
                    break
                total -= size
                delay = max(delay, stamp + 60 - now)
        return delay

    def take(self, tokens: int) -> list:
        entry = [time.monotonic(), tokens]
        self.used.append(entry)
        return entry


@dataclass
class Provider:
    name: str
    url: str
    key: str
    model: str
    pace: Pace
    extra: dict = field(default_factory=dict)
    strict_schema: bool = False


_paces: dict[tuple[str, str], Pace] = {}


def providers(prefer_small: bool = False) -> list[Provider]:
    """Configured providers in the order they are tried: Groq, the fallback, then Groq's smaller model."""
    def pace(name: str, model: str) -> Pace:
        limits = (settings.groq_requests_per_minute, settings.groq_tokens_per_minute) if name == "groq" else (0, 0)
        found = _paces.setdefault((name, model), Pace())
        found.requests, found.tokens = limits
        return found

    def groq(model: str, key: str) -> Provider:
        extra = {"reasoning_effort": "low"} if "gpt-oss" in model else {}
        return Provider("groq", "https://api.groq.com/openai/v1/chat/completions", key, model, pace("groq", model), extra, "gpt-oss" in model)

    main = [groq(settings.groq_model, settings.groq_api_key)] if settings.groq_api_key else []
    small_key = settings.humanizer_groq_api_key or settings.groq_api_key
    small = [groq(settings.humanizer_groq_model, small_key)] if small_key and settings.humanizer_groq_model != settings.groq_model else []
    other = []
    if settings.llm_fallback_provider == "gemini" and settings.gemini_api_key:
        other = [Provider("gemini", "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", settings.gemini_api_key, settings.gemini_model, pace("gemini", settings.gemini_model), {"reasoning_effort": "low"})]
    elif settings.llm_fallback_provider == "openrouter" and settings.openrouter_api_key:
        other = [Provider("openrouter", "https://openrouter.ai/api/v1/chat/completions", settings.openrouter_api_key, settings.openrouter_model, pace("openrouter", settings.openrouter_model))]
    return [*small, *other, *main] if prefer_small else [*main, *other, *small]


def configured() -> bool:
    return bool(providers())


@dataclass
class _Run:
    id: str
    calls: int
    step: str = ""


_current: contextvars.ContextVar[_Run | None] = contextvars.ContextVar("llm_run", default=None)


@contextlib.contextmanager
def tracked(run_id: str):
    """Counts and logs every call made inside the block, continuing from what the run already used."""
    token = _current.set(_Run(run_id, run_repository.count_calls(run_id)))
    try:
        yield
    finally:
        _current.reset(token)


def calls_left() -> int:
    run = _current.get()
    return settings.llm_max_calls_per_run - run.calls if run else settings.llm_max_calls_per_run


def _log(provider: Provider, step: str, outcome: str, usage: dict | None = None) -> None:
    run, usage = _current.get(), usage or {}
    sent, received = int(usage.get("prompt_tokens") or 0), int(usage.get("completion_tokens") or 0)
    logger.info("llm step=%s provider=%s model=%s outcome=%s tokens=%s+%s", step, provider.name, provider.model, outcome, sent, received)
    if run:
        run.calls += outcome == "ok"
        run_repository.log_usage(run.id, step, provider.name, provider.model, sent, received, outcome)


def _retry_after(response: httpx.Response) -> float:
    try:
        return max(1.0, float(response.headers.get("retry-after", "")))
    except ValueError:
        found = re.search(r"(?:retry|try again) in (?:(\d+)m)?([\d.]+)s", response.text)
        return max(1.0, int(found[1] or 0) * 60 + float(found[2])) if found else 20.0


def _strict(schema: dict) -> dict:
    """Groq's strict mode needs every property required and no extras or value limits. Pydantic still checks the limits."""
    if isinstance(schema, list):
        return [_strict(item) for item in schema]
    if not isinstance(schema, dict):
        return schema
    dropped = {"default", "title", "minLength", "maxLength", "minimum", "maximum", "minItems", "maxItems"}
    result = {key: ({name: _strict(value) for name, value in part.items()} if key in {"properties", "$defs"} else _strict(part))
              for key, part in schema.items() if key not in dropped}
    if "properties" in result:
        result |= {"required": list(result["properties"]), "additionalProperties": False}
    return result


async def _send(client: httpx.AsyncClient, provider: Provider, messages: list[dict], max_tokens: int, schema: type[BaseModel] | None, temperature: float) -> httpx.Response:
    body = {"model": provider.model, "messages": messages, "max_tokens": max_tokens, "temperature": temperature, **provider.extra}
    if schema:
        body["response_format"] = {"type": "json_schema", "json_schema": {"name": schema.__name__, "strict": provider.strict_schema, "schema": _strict(schema.model_json_schema())}}
    return await client.post(provider.url, headers={"Authorization": f"Bearer {provider.key}"}, json=body)


async def _answer(step: str, messages: list[dict], max_tokens: int, schema: type[BaseModel] | None, temperature: float, prefer_small: bool) -> str:
    chain = providers(prefer_small)
    if not chain:
        raise LLMNotConfigured
    if calls_left() <= 0:
        raise LLMBudgetReached
    size = sum(len(message["content"]) for message in messages) // 4 + max_tokens
    deadline = time.monotonic() + settings.llm_max_wait_seconds
    failures: dict[int, int] = {}
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        while True:
            open_chain = [(index, provider) for index, provider in enumerate(chain) if failures.get(index, 0) <= SERVER_RETRIES]
            if not open_chain:
                raise LLMError("The writing service is not answering. Your work so far is kept, so you can continue in a few minutes.")
            # The first provider that is free now, otherwise the one that frees up soonest.
            waits = [(provider.pace.wait(size), order) for order, (_, provider) in enumerate(open_chain)]
            delay, order = next((item for item in waits if item[0] <= 1), min(waits))
            if time.monotonic() + delay > deadline:
                raise LLMError("The free limit of the writing service is used up for now. Your work so far is kept, so you can continue later.", delay)
            if delay:
                await asyncio.sleep(delay)
            index, provider = open_chain[order]
            entry = provider.pace.take(size)
            try:
                response = await _send(client, provider, messages, max_tokens, schema, temperature)
            except httpx.HTTPError as exc:
                failures[index] = failures.get(index, 0) + 1
                _log(provider, step, exc.__class__.__name__)
                await asyncio.sleep(min(8, 2 ** failures[index]) * random.uniform(0.5, 1))
                continue
            if response.status_code == 429:
                provider.pace.blocked_until = time.monotonic() + _retry_after(response)
                _log(provider, step, "rate_limited")
                continue
            if response.status_code >= 500:
                failures[index] = failures.get(index, 0) + 1
                _log(provider, step, f"http_{response.status_code}")
                await asyncio.sleep(min(8, 2 ** failures[index]) * random.uniform(0.5, 1))
                continue
            if response.is_error:
                # A bad key, an unknown model or an oversized request will not improve by asking again.
                failures[index] = SERVER_RETRIES + 1
                _log(provider, step, f"http_{response.status_code}")
                logger.warning("%s refused a request with HTTP %s: %s", provider.name, response.status_code, response.text[:300])
                continue
            try:
                data = response.json()
                text = data["choices"][0]["message"]["content"] or ""
            except (ValueError, KeyError, IndexError, TypeError):
                failures[index] = failures.get(index, 0) + 1
                _log(provider, step, "bad_response")
                continue
            usage = data.get("usage") or {}
            entry[1] = int(usage.get("total_tokens") or size)
            _log(provider, step, "ok", usage)
            return text


def _messages(prompt: str) -> list[dict]:
    return [{"role": "system", "content": render("system")}, {"role": "user", "content": prompt}]


async def write_text(step: str, prompt: str, *, max_tokens: int = 2000, temperature: float = 0.4) -> str:
    text = (await _answer(step, _messages(prompt), max_tokens, None, temperature, False)).strip()
    if not text:
        raise LLMInvalidOutput("The writing service returned an empty answer.")
    return text


def _json(text: str) -> str:
    start, end = text.find("{"), text.rfind("}")
    return text[start:end + 1] if start >= 0 and end > start else text


async def structured(step: str, prompt: str, schema: type[Output], *, max_tokens: int = 2000, attempts: int = 3, prefer_small: bool = False) -> Output:
    """Asks for JSON that fits the schema and, when it does not, asks again with the validation error."""
    messages = _messages(f"{prompt}\n\nAnswer with one JSON object that fits this schema:\n{json.dumps(_strict(schema.model_json_schema()), separators=(',', ':'))}")
    problem = ""
    for _ in range(attempts):
        text = await _answer(step, messages, max_tokens, schema, 0.2, prefer_small)
        try:
            return schema.model_validate_json(_json(text))
        except ValidationError as exc:
            problem = "; ".join(f"{'.'.join(map(str, error['loc'])) or 'answer'}: {error['msg']}" for error in exc.errors()[:6])
            messages = [*messages[:2], {"role": "assistant", "content": text[:4000]}, {"role": "user", "content": f"That answer is not valid: {problem}. Return the corrected JSON object only."}]
    raise LLMInvalidOutput(f"The writing service returned an answer in the wrong format ({problem}).")
