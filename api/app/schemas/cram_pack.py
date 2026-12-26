from typing import Any, Literal
from pydantic import BaseModel, Field


class CramMeta(BaseModel):
    deckId: str
    title: str
    createdAt: str
    learnerProfile: str = ""
    recommendedMinutes: int = 60


class TimeAllocationItem(BaseModel):
    phase: Literal["triage", "compress", "drill", "deathlist", "lastlook"]
    label: str
    minutes: int


class EliminationRule(BaseModel):
    id: str
    title: str
    spot: str
    action: str


class CramStrategy(BaseModel):
    summary: str
    timeAllocation: list[TimeAllocationItem] = Field(default_factory=list)
    eliminationRules: list[EliminationRule] = Field(default_factory=list)


class KeywordMapItem(BaseModel):
    cue: str
    target: str


class ConfusablePair(BaseModel):
    conceptA: str
    conceptB: str
    distinction: str


class CramCluster(BaseModel):
    id: str
    category: str
    priority: Literal["high", "medium", "low"] = "medium"
    title: str
    mentalModel: str
    keywordMap: list[KeywordMapItem] = Field(default_factory=list)
    confusablePairs: list[ConfusablePair] = Field(default_factory=list)
    questionIds: list[str] = Field(default_factory=list)


class CramQuestion(BaseModel):
    id: str
    num: int
    category: str
    kind: Literal["theory", "exercise"] = "theory"
    defaultBucket: Literal["A", "B", "C"] = "B"
    isTrap: bool = False
    clusterId: str | None = None
    stem: str
    options: list[str] = Field(min_length=2, max_length=6)
    correctIndex: int = Field(ge=0)
    lockOptionOrder: bool = False
    siblingIds: list[str] = Field(default_factory=list)
    img: str | None = None
    keyCue: str = ""
    shortExplain: str = ""
    defaultMnemonic: str = ""


class CramPackV1(BaseModel):
    """Exact Pydantic match for QuizMaker/CRAM_PACK_SPEC.md (schemaVersion 1.0)."""

    schemaVersion: Literal["1.0"] = "1.0"
    meta: CramMeta
    strategy: CramStrategy
    clusters: list[CramCluster] = Field(default_factory=list)
    images: dict[str, Any] = Field(default_factory=dict)
    questions: list[CramQuestion] = Field(default_factory=list)
