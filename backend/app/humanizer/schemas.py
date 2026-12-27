from typing import Literal
from pydantic import BaseModel, Field, model_validator

Tone = Literal["natural_student", "concise_academic", "conversational"]

class HumanizeRequest(BaseModel):
    text: str | None = Field(default=None, max_length=50000)
    assignment_id: str | None = Field(default=None, max_length=64)
    tone: Tone = "natural_student"
    style_sample: str | None = Field(default=None, max_length=1500)
    personal_notes: str | None = Field(default=None, max_length=3000)
    save_to_assignment: bool = True

    @model_validator(mode="after")
    def require_text_or_assignment(self):
        if bool(self.text and self.text.strip()) == bool(self.assignment_id):
            raise ValueError("Provide exactly one of text or assignment_id")
        return self

class HumanizeMetrics(BaseModel):
    burstiness_score: float
    opener_diversity_score: float
    avg_sentence_length: float
    filler_phrases_found: list[str] = Field(default_factory=list)
    needs_polish: bool

class HumanizeResponse(BaseModel):
    configured: bool
    refined_text: str = ""
    refined_draft: dict | None = None
    before_metrics: HumanizeMetrics
    after_metrics: HumanizeMetrics
    message: str = ""
