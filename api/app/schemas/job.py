from typing import Any, Literal
from pydantic import BaseModel, Field


class CramPackJobRequest(BaseModel):
    doc_id: str
    mode: Literal["study_material", "question_bank"]
    title: str = ""
    target_questions: int | Literal["auto"] = "auto"
    learner_profile: str = ""
    model: str | None = None


class SummaryJobRequest(BaseModel):
    doc_id: str
    model: str | None = None


class JobCreatedResponse(BaseModel):
    job_id: str
    doc_id: str
    job_type: str
    status: str


class JobStatusResponse(BaseModel):
    job_id: str
    doc_id: str
    job_type: str
    status: Literal["queued", "running", "completed", "failed"]
    progress_pct: int = 0
    stage: str = "queued"
    message: str = ""
    result: Any | None = None
    warnings: list[str] = Field(default_factory=list)
    usage: dict[str, Any] = Field(default_factory=dict)
    error_code: str | None = None
    error_message: str | None = None
    created_at: str
    updated_at: str
    completed_at: str | None = None
