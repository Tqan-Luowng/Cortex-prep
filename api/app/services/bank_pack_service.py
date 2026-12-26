import asyncio
import json
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from app.core.config import Settings
from app.core.errors import AppError
from app.llm.client import GeminiAsyncClient
from app.llm.prompts.question_bank import build_bank_enrichment_prompt, build_bank_extraction_prompt
from app.llm.prompts.study_material import build_strategy_prompt
from app.schemas.common import TokenUsage
from app.schemas.cram_pack import CramStrategy
from app.services.dedup_validator import (
    jaccard_similarity,
    sanitize_question_dict,
    slugify,
    validate_cram_pack,
)
from app.services.job_runner import ProgressCallback


class ExtractedBankQuestion(BaseModel):
    num: int | None = None
    stem: str
    options: list[str] = Field(min_length=2, max_length=6)
    correctIndex: int = Field(default=0, ge=0)
    answer_source: Literal["marked_style", "explicit", "inferred"] = "inferred"
    img: str | None = None


class BankExtractionBatch(BaseModel):
    questions: list[ExtractedBankQuestion] = Field(default_factory=list)


class QuestionEnrichmentItem(BaseModel):
    id: str
    category: str = "Chung"
    kind: Literal["theory", "exercise"] = "theory"
    defaultBucket: Literal["A", "B", "C"] = "B"
    isTrap: bool = False
    keyCue: str = ""
    shortExplain: str = ""
    defaultMnemonic: str = ""


class BankEnrichmentBatch(BaseModel):
    items: list[QuestionEnrichmentItem] = Field(default_factory=list)


class BankPackService:
    """Preserves original question_bank stems/options/answers verbatim while enriching metadata."""

    def __init__(self, settings: Settings, llm_client: GeminiAsyncClient) -> None:
        self._settings = settings
        self._llm = llm_client

    async def build_pack(
        self,
        doc: dict,
        chunks: list[dict],
        *,
        title: str = "",
        learner_profile: str = "",
        model: str | None = None,
        api_key_override: str | None = None,
        on_progress: ProgressCallback | None = None,
    ) -> dict:
        if not chunks:
            raise AppError("EMPTY_DOCUMENT", "Tài liệu không có chunk nào để trích xuất đề.", status_code=422)

        usage = TokenUsage()
        warnings: list[str] = []
        extracted_raw: list[dict] = []
        done = 0
        total = max(1, len(chunks))

        async def _extract(idx: int, ch: dict) -> None:
            nonlocal done
            try:
                res = await self._llm.generate_structured(
                    contents=build_bank_extraction_prompt(ch["content"]),
                    response_schema=BankExtractionBatch,
                    model=model,
                    temperature=0.05,
                    api_key_override=api_key_override,
                    usage=usage,
                    stage="extract_bank_questions",
                )
                for q in res.questions:
                    extracted_raw.append(q.model_dump())
            except Exception as exc:
                warnings.append(f"Trích xuất chunk #{idx + 1} lỗi: {exc}")
            finally:
                done += 1
                if on_progress:
                    pct = 10 + int((done / total) * 35)
                    await on_progress(pct, "extracting_questions", f"Đang trích xuất câu hỏi ({done}/{total})...")

        await asyncio.gather(*[_extract(i, ch) for i, ch in enumerate(chunks)])

        # Deduplicate overlap hits while keeping original wording verbatim
        unique_questions: list[dict] = []
        inferred_count = 0
        for idx, q in enumerate(extracted_raw):
            stem = q["stem"].strip()
            if not stem:
                continue
            if any(jaccard_similarity(stem, ex["stem"]) >= 0.90 for ex in unique_questions):
                continue
            sanitized = sanitize_question_dict(q, len(unique_questions))
            if sanitized is None:
                continue
            if q.get("answer_source") == "inferred":
                inferred_count += 1
            sanitized["id"] = str(len(unique_questions) + 1)
            sanitized["num"] = int(q.get("num") or (len(unique_questions) + 1))
            unique_questions.append(sanitized)

        if not unique_questions:
            raise AppError(
                "EMPTY_DOCUMENT",
                "Không tìm thấy câu hỏi trắc nghiệm hợp lệ trong tài liệu.",
                status_code=422,
            )
        if inferred_count:
            warnings.append(
                f"Có {inferred_count} câu không có dấu hiệu đáp án gốc (bold/màu/gạch chân/highlight hoặc dòng Đáp án) nên AI đã tự suy luận — vui lòng rà soát lại."
            )

        # Stage 2: Enrich metadata ONLY by id (LLM never touches stem/options/correctIndex)
        batch_size = 15
        batches = [unique_questions[i : i + batch_size] for i in range(0, len(unique_questions), batch_size)]
        enrich_map: dict[str, QuestionEnrichmentItem] = {}
        e_done = 0

        async def _enrich(batch: list[dict]) -> None:
            nonlocal e_done
            payload = [
                {
                    "id": q["id"],
                    "stem": q["stem"],
                    "options": q["options"],
                    "correctIndex": q["correctIndex"],
                }
                for q in batch
            ]
            try:
                res = await self._llm.generate_structured(
                    contents=build_bank_enrichment_prompt(json.dumps(payload, ensure_ascii=False)),
                    response_schema=BankEnrichmentBatch,
                    model=model,
                    temperature=0.2,
                    api_key_override=api_key_override,
                    usage=usage,
                    stage="enrich_bank_metadata",
                )
                for item in res.items:
                    enrich_map[item.id] = item
            except Exception as exc:
                warnings.append(f"Làm giàu metadata batch lỗi (giữ nguyên câu gốc): {exc}")
            finally:
                e_done += 1
                if on_progress:
                    pct = 45 + int((e_done / max(1, len(batches))) * 35)
                    await on_progress(pct, "enriching_metadata", f"Đang gắn nhãn câu hỏi ({e_done}/{len(batches)})...")

        await asyncio.gather(*[_enrich(b) for b in batches])

        # Merge metadata strictly without modifying stem/options/correctIndex
        by_category: dict[str, list[dict]] = {}
        for q in unique_questions:
            meta = enrich_map.get(q["id"])
            if meta:
                q["category"] = meta.category or "Chung"
                q["kind"] = meta.kind
                q["defaultBucket"] = meta.defaultBucket
                q["isTrap"] = meta.isTrap
                q["keyCue"] = meta.keyCue
                q["shortExplain"] = meta.shortExplain
                q["defaultMnemonic"] = meta.defaultMnemonic
            by_category.setdefault(q["category"], []).append(q)

        # Build clusters & link siblingIds within same category
        clusters: list[dict] = []
        for c_idx, (cat, qlist) in enumerate(by_category.items()):
            cid = f"cl_{c_idx + 1}"
            for q in qlist:
                q["clusterId"] = cid
            for i in range(len(qlist)):
                for j in range(i + 1, len(qlist)):
                    if jaccard_similarity(qlist[i]["stem"], qlist[j]["stem"]) >= 0.58:
                        qlist[i]["siblingIds"].append(qlist[j]["id"])
                        qlist[j]["siblingIds"].append(qlist[i]["id"])
            clusters.append(
                {
                    "id": cid,
                    "category": cat,
                    "priority": "high" if any(q["isTrap"] for q in qlist) else "medium",
                    "title": f"Cụm kiến thức: {cat}",
                    "mentalModel": f"Gồm {len(qlist)} câu hỏi thuộc chủ đề {cat} từ ngân hàng đề gốc.",
                    "keywordMap": [
                        {"cue": q["stem"][:80], "target": q["options"][q["correctIndex"]]}
                        for q in qlist[:8]
                    ],
                    "confusablePairs": [],
                    "questionIds": [q["id"] for q in qlist],
                }
            )

        if on_progress:
            await on_progress(90, "synthesizing_strategy", "Đang tổng hợp chiến lược làm đề...")

        deck_title = title.strip() or f"{doc['filename']} ({len(unique_questions)} câu)"
        stats = {
            "total": len(unique_questions),
            "A": sum(1 for q in unique_questions if q["defaultBucket"] == "A"),
            "B": sum(1 for q in unique_questions if q["defaultBucket"] == "B"),
            "C": sum(1 for q in unique_questions if q["defaultBucket"] == "C"),
            "traps": sum(1 for q in unique_questions if q["isTrap"]),
        }
        clusters_overview = "\n".join(f"- {c['title']} ({len(c['questionIds'])} câu)" for c in clusters)
        try:
            strategy_obj = await self._llm.generate_structured(
                contents=build_strategy_prompt(deck_title, learner_profile, clusters_overview, str(stats)),
                response_schema=CramStrategy,
                model=model,
                temperature=0.25,
                api_key_override=api_key_override,
                usage=usage,
                stage="synthesize_strategy",
            )
            strategy = strategy_obj.model_dump()
        except Exception as exc:
            warnings.append(f"Dùng chiến lược mặc định do lỗi LLM: {exc}")
            strategy = {
                "summary": f"Ngân hàng đề gốc {len(unique_questions)} câu. Lướt nhanh nhóm A, dồn lực vào B, C và câu bẫy.",
                "timeAllocation": [
                    {"phase": "triage", "label": "Rà nhanh nhóm A", "minutes": 5},
                    {"phase": "compress", "label": "Đọc Cụm nén", "minutes": 15},
                    {"phase": "drill", "label": "Làm đề mù B + C + TRAP", "minutes": 25},
                    {"phase": "deathlist", "label": "Xử tử câu sai", "minutes": 10},
                    {"phase": "lastlook", "label": "Chốt hạ 5 phút cuối", "minutes": 5},
                ],
                "eliminationRules": [],
            }

        images_map = {a["asset_id"]: a["url"] for a in doc.get("assets", [])}
        pack_dict = {
            "schemaVersion": "1.0",
            "meta": {
                "deckId": slugify(deck_title),
                "title": deck_title,
                "createdAt": date.today().isoformat(),
                "learnerProfile": learner_profile or "Người học luyện tập từ ngân hàng đề gốc.",
                "recommendedMinutes": 60,
            },
            "strategy": strategy,
            "clusters": clusters,
            "images": images_map,
            "questions": unique_questions,
        }
        validated = validate_cram_pack(pack_dict)
        return {
            "message": f"Đã chuyển hóa {len(validated.questions)} câu hỏi từ ngân hàng đề gốc sang .cram.json.",
            "result": validated.model_dump(),
            "warnings": warnings,
            "usage": usage.model_dump(),
        }
