import json
import re
from pydantic import BaseModel, Field

from app.core.errors import DocumentNotFoundError
from app.llm.client import GeminiAsyncClient
from app.llm.prompts.remediation import build_explain_wrong_prompt
from app.schemas.common import TokenUsage
from app.schemas.remediation import (
    ExplainWrongRequest,
    ExplainWrongResponse,
    WeaknessPattern,
    WrongItemExplanation,
)
from app.storage.repository import TutorRepository


class _ExplainWrongLLMPayload(BaseModel):
    weakness_patterns: list[WeaknessPattern] = Field(default_factory=list)
    explanations: list[WrongItemExplanation] = Field(default_factory=list)


def _tokenize(text: str) -> set[str]:
    cleaned = re.sub(r"[^\w\s]", " ", text.lower(), flags=re.UNICODE)
    return {t for t in cleaned.split() if len(t) > 1}


def retrieve_relevant_chunks(chunks: list[dict], query_text: str, top_k: int = 2) -> list[dict]:
    """Lightweight local keyword-overlap retriever (zero vector DB overhead)."""
    if not chunks:
        return []
    q_tokens = _tokenize(query_text)
    if not q_tokens:
        return chunks[:top_k]

    scored: list[tuple[float, dict]] = []
    for ch in chunks:
        c_tokens = _tokenize(f"{ch.get('heading_path', '')} {ch.get('content', '')}")
        overlap = len(q_tokens & c_tokens)
        if overlap > 0:
            score = overlap / (len(q_tokens) ** 0.5)
            scored.append((score, ch))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [ch for _, ch in scored[:top_k]]


class RemediationService:
    def __init__(self, repo: TutorRepository, llm_client: GeminiAsyncClient) -> None:
        self._repo = repo
        self._llm = llm_client

    async def explain_wrong_items(
        self,
        payload: ExplainWrongRequest,
        *,
        api_key_override: str | None = None,
    ) -> ExplainWrongResponse:
        usage = TokenUsage()
        context_chunks: list[dict] = []

        if payload.doc_id:
            doc = await self._repo.get_document(payload.doc_id)
            if doc is None:
                raise DocumentNotFoundError(payload.doc_id)
            all_chunks = await self._repo.get_chunks(payload.doc_id)
            query = " ".join(
                f"{item.category} {item.stem} {' '.join(item.options)}"
                for item in payload.wrong_items
            )
            context_chunks = retrieve_relevant_chunks(all_chunks, query, top_k=3)

        context_text = "\n\n---\n\n".join(
            f"[{ch['heading_path']}]\n{ch['content'][:2500]}" for ch in context_chunks
        )
        source_headings = [ch["heading_path"] for ch in context_chunks]

        items_data = []
        for item in payload.wrong_items:
            correct_text = (
                item.options[item.correct_index]
                if 0 <= item.correct_index < len(item.options)
                else ""
            )
            user_text = (
                item.options[item.user_selected_index]
                if item.user_selected_index is not None and 0 <= item.user_selected_index < len(item.options)
                else None
            )
            items_data.append(
                {
                    "question_id": item.question_id,
                    "category": item.category,
                    "stem": item.stem,
                    "options": item.options,
                    "correct_index": item.correct_index,
                    "correct_text": correct_text,
                    "user_selected_index": item.user_selected_index,
                    "user_selected_text": user_text,
                    "was_guess": item.was_guess,
                    "short_explain": item.short_explain,
                }
            )

        prompt = build_explain_wrong_prompt(
            items_json=json.dumps(items_data, ensure_ascii=False, indent=2),
            context_text=context_text,
            learner_profile=payload.learner_profile,
        )
        result = await self._llm.generate_structured(
            contents=prompt,
            response_schema=_ExplainWrongLLMPayload,
            model=payload.model,
            temperature=0.25,
            api_key_override=api_key_override,
            usage=usage,
            stage="explain_wrong",
        )
        # Attach matched source headings for transparency
        explanations = [
            exp.model_copy(update={"source_headings": exp.source_headings or source_headings})
            for exp in result.explanations
        ]
        return ExplainWrongResponse(
            weakness_patterns=result.weakness_patterns,
            explanations=explanations,
            usage=usage.model_dump(),
        )
