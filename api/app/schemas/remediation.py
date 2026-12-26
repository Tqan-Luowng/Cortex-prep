from pydantic import BaseModel, Field


class WrongItemInput(BaseModel):
    question_id: str
    stem: str
    options: list[str] = Field(min_length=2, max_length=6)
    correct_index: int = Field(ge=0)
    # Optional because CramEngine's progressStore.js does not persist which wrong option was clicked
    user_selected_index: int | None = Field(default=None, ge=0)
    category: str = "Chung"
    was_guess: bool = False
    short_explain: str = ""


class ExplainWrongRequest(BaseModel):
    doc_id: str | None = None
    wrong_items: list[WrongItemInput] = Field(min_length=1, max_length=20)
    learner_profile: str = ""
    model: str | None = None


class WeaknessPattern(BaseModel):
    topic: str
    question_ids: list[str]
    root_cause: str
    conceptual_fix: str


class WrongItemExplanation(BaseModel):
    question_id: str
    why_correct: str
    why_user_choice_wrong: str | None = None
    common_trap: str = ""
    mental_model_tip: str = ""
    source_headings: list[str] = Field(default_factory=list)


class ExplainWrongResponse(BaseModel):
    weakness_patterns: list[WeaknessPattern] = Field(default_factory=list)
    explanations: list[WrongItemExplanation] = Field(default_factory=list)
    usage: dict[str, int] = Field(default_factory=dict)
