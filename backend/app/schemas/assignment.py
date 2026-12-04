from datetime import date, datetime
from pydantic import BaseModel, ConfigDict, Field, field_validator

class DraftChart(BaseModel):
    type: str
    title: str
    labels: list[str]
    dataset_label: str
    data: list[float]
    path: str = ""
    url: str = ""

class DraftImage(BaseModel):
    query: str
    url: str
    caption: str
    path: str = ""

class DraftSection(BaseModel):
    heading: str
    body: str
    chart: DraftChart | None = None
    image: DraftImage | None = None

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

class AnalysisRequest(BaseModel):
    assignment_id: str = Field(min_length=1, max_length=64)

class DraftRequest(BaseModel):
    prompt: str = Field(default="", max_length=5000)

class AnalysisResult(BaseModel):
    configured: bool
    summary: str
    requirements: list[str] = Field(default_factory=list)
    message: str = ""
