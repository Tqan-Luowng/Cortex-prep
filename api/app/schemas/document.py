from typing import Any, Literal
from pydantic import BaseModel, Field


class AssetInfo(BaseModel):
    asset_id: str
    filename: str
    media_type: str
    page: int | None = None
    size_bytes: int = 0
    url: str = ""


class DocumentSummary(BaseModel):
    doc_id: str
    filename: str
    file_type: str
    page_count: int
    ocr_pages_count: int
    asset_count: int
    char_count: int
    word_count: int
    chunk_count: int
    suggested_mode: Literal["study_material", "question_bank"]
    created_at: str


class DocumentDetail(DocumentSummary):
    outline: list[str] = Field(default_factory=list)
    assets: list[AssetInfo] = Field(default_factory=list)


class IngestResponse(DocumentDetail):
    warnings: list[str] = Field(default_factory=list)
    has_marked_answers: bool = False


class ChunkOut(BaseModel):
    chunk_id: str
    order_idx: int
    heading_path: str
    content: str
    char_count: int
    word_count: int
    page_start: int | None = None
    page_end: int | None = None
    has_marked_answers: bool = False
    asset_ids: list[str] = Field(default_factory=list)


class DocumentExportBundle(BaseModel):
    """Agent-friendly bundle containing marked Markdown, chunks, and asset URLs."""

    document: DocumentDetail
    markdown: str
    chunks: list[ChunkOut]
    usage_note: str = (
        "Dùng markdown/chunks kèm marker [MARKED_CORRECT] và danh sách assets để soạn "
        "file .cram.json v1.0 mà không tốn quota Gemini API."
    )
    extra: dict[str, Any] = Field(default_factory=dict)
