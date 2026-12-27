"""Prompt templates, one folder per version. Change PROMPT_VERSION to switch every prompt at once."""
from functools import lru_cache
from pathlib import Path
from string import Template

PROMPT_VERSION = "v1"


@lru_cache
def _template(name: str, version: str) -> Template:
    return Template((Path(__file__).parent / version / f"{name}.md").read_text(encoding="utf-8"))


def render(name: str, **values: object) -> str:
    return _template(name, PROMPT_VERSION).substitute({key: str(value) for key, value in values.items()})
