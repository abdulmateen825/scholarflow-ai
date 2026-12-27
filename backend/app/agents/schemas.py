"""Typed records the agent passes between steps. Nodes store them in graph state as plain dictionaries."""
from typing import Literal

from pydantic import BaseModel, Field, field_validator

WorkType = Literal["essay", "report", "lab_report", "case_study", "code_explanation", "other"]


class Material(BaseModel):
    id: str
    name: str
    status: Literal["read", "unreadable"]
    text: str = ""
    note: str = ""


class AssignmentBrief(BaseModel):
    id: str
    title: str
    instructions: str = ""
    due_date: str | None = None
    course: str = ""
    materials: list[Material] = Field(default_factory=list)
    rubric: str = ""
    student_request: str = ""


class OutlineSection(BaseModel):
    id: str = ""
    heading: str = Field(min_length=2, max_length=140)
    goal: str = Field(min_length=5)
    target_words: int = Field(ge=40, le=1500)
    needs_research: bool
    research_query: str = ""
    needs_diagram: bool
    diagram_brief: str = ""
    needs_image: bool
    image_query: str = ""
    image_kind: Literal["photo", "academic"] = "photo"

    @field_validator("heading")
    @classmethod
    def one_line(cls, value: str) -> str:
        return " ".join(value.split()).strip(" #*:")


class Plan(BaseModel):
    work_type: WorkType
    summary: str
    requirements: list[str] = Field(default_factory=list, max_length=20)
    sections: list[OutlineSection] = Field(min_length=2, max_length=9)

    @field_validator("sections")
    @classmethod
    def distinct_headings(cls, value: list[OutlineSection]) -> list[OutlineSection]:
        names = [section.heading.casefold() for section in value]
        if len(set(names)) != len(names):
            raise ValueError("Section headings must be different from each other")
        return value


class Source(BaseModel):
    id: str
    title: str
    authors: list[str] = Field(default_factory=list)
    year: int | None = None
    url: str = ""
    doi: str = ""
    container: str = ""
    volume: str = ""
    issue: str = ""
    pages: str = ""
    accessed: str = ""
    kind: Literal["article", "web"] = "web"
    snippet: str = ""
    section_ids: list[str] = Field(default_factory=list)


class SectionDraft(BaseModel):
    id: str
    content: str = ""
    source_ids: list[str] = Field(default_factory=list)
    status: Literal["pending", "needs_research", "written", "accepted"] = "pending"
    rounds: int = 0
    notes: list[str] = Field(default_factory=list)


class Figure(BaseModel):
    id: str
    type: Literal["mermaid", "image"]
    section_id: str
    caption: str
    code: str = ""
    url: str = ""
    credit: str = ""
    credit_url: str = ""
    license: str = ""


class DiagramOutput(BaseModel):
    code: str = Field(min_length=8)
    caption: str = Field(min_length=3, max_length=200)


class ReviewIssue(BaseModel):
    severity: Literal["must_fix", "note"]
    text: str = Field(min_length=3)


class SectionReview(BaseModel):
    section_id: str
    rubric_score: int = Field(ge=1, le=5)
    evidence_score: int = Field(ge=1, le=5)
    consistency_score: int = Field(ge=1, le=5)
    verdict: Literal["accept", "rewrite", "research"]
    issues: list[ReviewIssue] = Field(default_factory=list)


class Review(BaseModel):
    sections: list[SectionReview]
