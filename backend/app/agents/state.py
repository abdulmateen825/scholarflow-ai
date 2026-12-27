from typing import Any, TypedDict


class RunState(TypedDict, total=False):
    """Everything a run knows. Records are the dictionaries of the models in schemas.py, so checkpoints stay simple."""
    run_id: str
    citation_style: str
    assignment: dict[str, Any]
    work_type: str
    summary: str
    requirements: list[str]
    outline: list[dict[str, Any]]
    sources: list[dict[str, Any]]
    next_source: int
    sections: list[dict[str, Any]]
    figures: list[dict[str, Any]]
    review: dict[str, dict[str, Any]]
    attempts: dict[str, int]
    errors: list[str]
    progress: dict[str, Any]
    document: dict[str, Any]
