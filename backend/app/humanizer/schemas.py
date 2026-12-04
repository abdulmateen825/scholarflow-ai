from typing import Literal
from pydantic import BaseModel, Field

Tone = Literal["natural_student", "concise_academic", "conversational"]

class HumanizeRequest(BaseModel):
    text: str | None = Field(default=None, max_length=50000)
    assignment_id: str | None = Field(default=None, max_length=64)
    tone: Tone = "natural_student"
    style_sample: str | None = Field(default=None, max_length=1500)
    save_to_assignment: bool = True

class ParagraphDiagnostic(BaseModel):
    index: int
    before_burstiness: float
    after_burstiness: float
    filler_phrases_found: list[str] = Field(default_factory=list)
    rewritten: bool
    skipped_reason: str = ""
    preserved_tokens: int = 0

class HumanizeMetrics(BaseModel):
    burstiness_score: float
    avg_sentence_length: float
    filler_phrases_found: list[str] = Field(default_factory=list)
    needs_polish: bool
    paragraphs_rewritten: int = 0
    paragraphs_skipped: int = 0
    citations_preserved: int = 0
    protected_tokens_preserved: int = 0

class HumanizeResponse(BaseModel):
    configured: bool
    refined_text: str = ""
    refined_draft: dict | None = None
    before_metrics: HumanizeMetrics
    after_metrics: HumanizeMetrics
    paragraph_diagnostics: list[ParagraphDiagnostic] = Field(default_factory=list)
    message: str = ""
