import asyncio
import json
from pydantic import BaseModel, Field

from app.llm.client import GeminiAsyncClient
from app.llm.prompts.summary import build_chunk_summary_prompt, build_reduce_summary_prompt
from app.schemas.common import TokenUsage
from app.services.job_runner import ProgressCallback


class ConfusablePairDraft(BaseModel):
    conceptA: str
    conceptB: str
    distinction: str


class KeywordCueDraft(BaseModel):
    cue: str
    target: str


class ChunkDigest(BaseModel):
    section_summary: str
    key_concepts: list[str] = Field(default_factory=list)
    confusable_pairs: list[ConfusablePairDraft] = Field(default_factory=list)
    keyword_cues: list[KeywordCueDraft] = Field(default_factory=list)
    knowledge_density: int = Field(default=3, ge=1, le=5)


class SectionSummaryOut(BaseModel):
    heading: str
    summary: str
    key_points: list[str] = Field(default_factory=list)


class FullDocumentSummary(BaseModel):
    overview: str
    sections: list[SectionSummaryOut] = Field(default_factory=list)
    core_takeaways: list[str] = Field(default_factory=list)
    learning_objectives: list[str] = Field(default_factory=list)


class SummaryService:
    def __init__(self, llm_client: GeminiAsyncClient) -> None:
        self._llm = llm_client

    async def map_chunks(
        self,
        chunks: list[dict],
        *,
        model: str | None = None,
        api_key_override: str | None = None,
        usage: TokenUsage | None = None,
        on_progress: ProgressCallback | None = None,
        pct_start: int = 10,
        pct_end: int = 65,
    ) -> tuple[list[tuple[dict, ChunkDigest]], list[str]]:
        results: list[tuple[dict, ChunkDigest] | None] = [None] * len(chunks)
        warnings: list[str] = []
        done = 0
        total = max(1, len(chunks))

        async def _process(idx: int, ch: dict) -> None:
            nonlocal done
            try:
                prompt = build_chunk_summary_prompt(ch["heading_path"], ch["content"])
                digest = await self._llm.generate_structured(
                    contents=prompt,
                    response_schema=ChunkDigest,
                    model=model,
                    temperature=0.2,
                    api_key_override=api_key_override,
                    usage=usage,
                    stage="map_chunk",
                )
                results[idx] = (ch, digest)
            except Exception as exc:
                warnings.append(f"Chunk #{idx + 1} ({ch['heading_path']}) map lỗi: {exc}")
                results[idx] = (
                    ch,
                    ChunkDigest(
                        section_summary=ch["content"][:220],
                        key_concepts=[],
                        knowledge_density=2,
                    ),
                )
            finally:
                done += 1
                if on_progress:
                    pct = pct_start + int((done / total) * (pct_end - pct_start))
                    await on_progress(pct, "mapping_chunks", f"Đang phân tích mục {done}/{total}...")

        await asyncio.gather(*[_process(i, ch) for i, ch in enumerate(chunks)])
        return [r for r in results if r is not None], warnings

    async def run_summary(
        self,
        chunks: list[dict],
        *,
        model: str | None = None,
        api_key_override: str | None = None,
        on_progress: ProgressCallback | None = None,
    ) -> dict:
        usage = TokenUsage()
        mapped, warnings = await self.map_chunks(
            chunks,
            model=model,
            api_key_override=api_key_override,
            usage=usage,
            on_progress=on_progress,
            pct_start=10,
            pct_end=70,
        )
        if on_progress:
            await on_progress(78, "reducing_summary", "Đang hợp nhất bản tóm tắt toàn tài liệu...")

        digests_payload = [
            {
                "order": i + 1,
                "heading": ch["heading_path"],
                "summary": dg.section_summary,
                "key_concepts": dg.key_concepts,
            }
            for i, (ch, dg) in enumerate(mapped)
        ]
        reduce_prompt = build_reduce_summary_prompt(
            json.dumps(digests_payload, ensure_ascii=False, indent=2)
        )
        final_summary = await self._llm.generate_structured(
            contents=reduce_prompt,
            response_schema=FullDocumentSummary,
            model=model,
            temperature=0.2,
            api_key_override=api_key_override,
            usage=usage,
            stage="reduce_summary",
        )
        return {
            "message": f"Đã tóm tắt đầy đủ {len(chunks)} mục tài liệu.",
            "result": final_summary.model_dump(),
            "warnings": warnings,
            "usage": usage.model_dump(),
        }
