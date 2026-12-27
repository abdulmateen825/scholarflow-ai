from datetime import date, datetime
from collections.abc import Mapping
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

class DraftChart(BaseModel):
    type: str = "image"
    title: str = ""
    labels: list[str] = Field(default_factory=list)
    dataset_label: str = ""
    data: list[float] = Field(default_factory=list)
    path: str = ""
    url: str = ""
    caption: str | None = None
    image_path: str | None = None
    image_url: str | None = None

    @model_validator(mode="before")
    @classmethod
    def normalize_chart(cls, value):
        if not isinstance(value, Mapping):
            return {}
        data = dict(value)
        path = data.get("image_path") or data.get("path")
        url = data.get("image_url") or data.get("url")
        if path and not data.get("image_path"):
            data["image_path"] = path
        if url and not data.get("image_url"):
            data["image_url"] = url
        caption = data.get("caption")
        title = data.get("title")
        has_image = bool(data.get("image_path") or data.get("image_url"))
        if has_image and not title:
            data["title"] = caption or "Figure"
            data["type"] = "image"
        elif not isinstance(data.get("type"), str) or not data.get("type"):
            data["type"] = "image"
        if not isinstance(data.get("title"), str):
            data["title"] = str(data.get("title") or caption or "Figure")
        if not isinstance(data.get("caption"), str):
            data["caption"] = None
        if not isinstance(data.get("labels"), list):
            data["labels"] = []
        else:
            data["labels"] = [str(item) for item in data["labels"]]
        if not isinstance(data.get("data"), list):
            data["data"] = []
        else:
            values = []
            for item in data["data"]:
                try:
                    values.append(float(item))
                except (TypeError, ValueError):
                    continue
            data["data"] = values
        for key in ("dataset_label", "path", "url", "image_path", "image_url"):
            if data.get(key) is not None and not isinstance(data[key], str):
                data[key] = str(data[key])
        if not data.get("type"):
            data["type"] = "image"
        if not isinstance(data.get("dataset_label"), str):
            data["dataset_label"] = ""
        return data

class DraftImage(BaseModel):
    query: str
    url: str = Field(max_length=4_200_000)
    caption: str
    path: str = ""

class DraftSection(BaseModel):
    heading: str
    body: str
    chart: DraftChart | None = None
    image: DraftImage | None = None

    @model_validator(mode="before")
    @classmethod
    def discard_malformed_chart(cls, value):
        if not isinstance(value, Mapping):
            return value
        data = dict(value)
        chart = data.get("chart")
        if chart is not None and not isinstance(chart, (Mapping, DraftChart)):
            data["chart"] = None
        return data

class DraftReference(BaseModel):
    id: int
    title: str
    url: str
    citation: str

class AssignmentDraft(BaseModel):
    title: str
    author: str = ""
    sections: list[DraftSection]
    references: list[DraftReference] = Field(default_factory=list)

class AssignmentCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=20000)
    course: str = Field(default="", max_length=160)
    due_date: date | None = None

    @field_validator("title", "course")
    @classmethod
    def normalize_text(cls, value: str) -> str:
        return value.strip()

    @field_validator("description")
    @classmethod
    def normalize_description(cls, value: str) -> str:
        return value.strip()

class Assignment(AssignmentCreate):
    model_config = ConfigDict(from_attributes=True)
    id: str
    status: str = "Not started"
    created_at: datetime
    attachment_names: list[str] = []
    extracted_text: str = ""
    draft_json: AssignmentDraft | None = None
    humanized_draft_json: AssignmentDraft | None = None
    classroom_course_id: str | None = None
    classroom_coursework_id: str | None = None
    classroom_link: str | None = None
    analysis_summary: str | None = None
    analysis_requirements: list[str] = Field(default_factory=list)
    analysis_outline: list[dict] = Field(default_factory=list)
    classroom_materials: list[dict] = Field(default_factory=list)

class AnalysisRequest(BaseModel):
    assignment_id: str = Field(min_length=1, max_length=64)

class DraftRequest(BaseModel):
    prompt: str = Field(default="", max_length=5000)

class RunRequest(BaseModel):
    prompt: str = Field(default="", max_length=5000)
    citation_style: Literal["apa", "mla", "harvard"] = "apa"
