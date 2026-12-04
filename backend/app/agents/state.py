from typing import Annotated, Any, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field


class AssignmentGraphState(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]
    assignment_id: str
    assignment_title: str
    course_name: str
    instructions: str
    attachments_text: str
    author_name: str
    summary: str
    requirements: list[str]
    needs_external_research: bool
    needs_charts: bool
    outline: list[dict[str, Any]]
    sources: list[dict[str, Any]]
    charts: list[dict[str, Any]]
    tool_iterations: int
    draft_sections: list[dict[str, Any]]
    humanized_sections: list[dict[str, Any]]
    references: list[dict[str, Any]]
    validation_passed: bool
    critique_notes: list[str]
    revision_count: int
    stage_logs: list[str]
    style_sample: str
    personal_notes: str
    draft_title: str
    configured: bool
    generation_message: str
    humanize_result: dict[str, Any]
    tone: str
    load_author_profile: bool
    fallback_tools_attempted: bool
    analysis_cached: bool
    tavily_search_count: int


class AssignmentAnalysis(BaseModel):
    summary: str
    requirements: list[str] = Field(default_factory=list)
    needs_external_research: bool = False
    needs_charts: bool = False
    outline: list[dict[str, Any]] = Field(default_factory=list)


class DraftSectionOutput(BaseModel):
    heading: str
    body: str
    chart: dict[str, Any] | None = None


class AssignmentDraftOutput(BaseModel):
    sections: list[DraftSectionOutput] = Field(default_factory=list)


class HumanizedSectionOutput(BaseModel):
    heading: str
    body: str


class HumanizedDraftOutput(BaseModel):
    sections: list[HumanizedSectionOutput] = Field(default_factory=list)


