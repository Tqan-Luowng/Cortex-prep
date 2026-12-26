import asyncio
import math
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from app.core.config import Settings
from app.core.errors import AppError
from app.llm.client import GeminiAsyncClient
from app.llm.prompts.study_material import build_strategy_prompt, build_study_questions_prompt
from app.schemas.common import TokenUsage
from app.schemas.cram_pack import CramStrategy
from app.services.dedup_validator import (
    deduplicate_and_link_siblings,
    sanitize_question_dict,
    slugify,
    validate_cram_pack,
)
from app.services.job_runner import ProgressCallback
from app.services.summary_service import ChunkDigest, SummaryService


class GeneratedQuestionDraft(BaseModel):
    category: str = "Chung"
    kind: Literal["theory", "exercise"] = "theory"
    defaultBucket: Literal["A", "B", "C"] = "B"
    isTrap: bool = False
    stem: str
    options: list[str] = Field(min_length=4, max_length=4)
    correctIndex: int = Field(ge=0, le=3)
    keyCue: str = ""
    shortExplain: str = ""
    defaultMnemonic: str = ""


class QuestionBatchDraft(BaseModel):
    questions: list[GeneratedQuestionDraft] = Field(default_factory=list)


BATCH_FOCUSES = [
    "Ưu tiên câu hỏi cơ chế/tại sao và tình huống vận dụng thực tế.",
    "Ưu tiên câu hỏi phân biệt cặp khái niệm dễ nhầm và câu bẫy/phản ví dụ (isTrap=true).",
    "Ưu tiên bài tập/kịch bản suy luận nhiều bước và điều kiện biên ít người để ý.",
]


def compute_question_blueprint(
    mapped: list[tuple[dict, ChunkDigest]],
    target_questions: int | Literal["auto"],
    max_target: int = 200,
) -> list[tuple[dict, ChunkDigest, int]]:
    """Allocate target questions across all chunks proportional to knowledge density."""
    if not mapped:
        return []
    total_words = sum(max(50, ch["word_count"]) for ch, _ in mapped)
    total_density = sum(max(1, dg.knowledge_density) for _, dg in mapped)

    if target_questions == "auto":
        estimated = int(round((total_words / 1000.0) * 4.5 + total_density * 1.2))
        target = max(12, min(max_target, max(30, estimated) if total_words >= 3000 else estimated))
    else:
        target = max(5, min(max_target, int(target_questions)))

    allocations: list[int] = []
    for _, dg in mapped:
        share = (max(1, dg.knowledge_density) / total_density) * target
        allocations.append(max(1, int(round(share))))

    # Adjust total to match target smoothly
    while sum(allocations) < target:
        idx = max(range(len(mapped)), key=lambda i: mapped[i][1].knowledge_density / max(1, allocations[i]))
        allocations[idx] += 1
    while sum(allocations) > target and any(a > 1 for a in allocations):
        idx = max((i for i, a in enumerate(allocations) if a > 1), key=lambda i: allocations[i])
        allocations[idx] -= 1

    return [(ch, dg, count) for (ch, dg), count in zip(mapped, allocations)]


def _split_batches(count: int, max_per_batch: int = 10) -> list[tuple[int, str]]:
    if count <= 0:
        return []
    num_batches = math.ceil(count / max_per_batch)
    base = count // num_batches
    rem = count % num_batches
    out: list[tuple[int, str]] = []
    for b in range(num_batches):
        n = base + (1 if b < rem else 0)
        focus = BATCH_FOCUSES[b % len(BATCH_FOCUSES)]
        out.append((n, focus))
    return out


class StudyPackService:
    def __init__(self, settings: Settings, llm_client: GeminiAsyncClient) -> None:
        self._settings = settings
        self._llm = llm_client
        self._summary_service = SummaryService(llm_client)

    async def build_pack(
        self,
        doc: dict,
        chunks: list[dict],
        *,
        title: str = "",
        target_questions: int | Literal["auto"] = "auto",
        learner_profile: str = "",
        model: str | None = None,
        api_key_override: str | None = None,
        on_progress: ProgressCallback | None = None,
    ) -> dict:
        if not chunks:
            raise AppError("EMPTY_DOCUMENT", "Tài liệu không có chunk nào để tạo bộ đề.", status_code=422)

        usage = TokenUsage()
        mapped, warnings = await self._summary_service.map_chunks(
            chunks,
            model=model,
            api_key_override=api_key_override,
            usage=usage,
            on_progress=on_progress,
            pct_start=8,
            pct_end=35,
        )

        if on_progress:
            await on_progress(38, "building_blueprint", "Đang lập cụm kiến thức & phân bổ câu hỏi...")

        # Build clusters directly from mapped chunk digests
        clusters: list[dict] = []
        for idx, (ch, dg) in enumerate(mapped):
            cat = ch["heading_path"].split(" > ")[0][:60]
            priority = "high" if dg.knowledge_density >= 4 else ("medium" if dg.knowledge_density >= 2 else "low")
            clusters.append(
                {
                    "id": f"cl_{idx + 1}",
                    "category": cat,
                    "priority": priority,
                    "title": ch["heading_path"],
                    "mentalModel": dg.section_summary,
                    "keywordMap": [k.model_dump() for k in dg.keyword_cues],
                    "confusablePairs": [p.model_dump() for p in dg.confusable_pairs],
                    "questionIds": [],
                }
            )

        blueprint = compute_question_blueprint(
            mapped, target_questions, max_target=self._settings.max_target_questions
        )
        tasks: list[tuple[int, dict, ChunkDigest, int, str]] = []
        for idx, (ch, dg, count) in enumerate(blueprint):
            for n_batch, focus in _split_batches(count, max_per_batch=10):
                tasks.append((idx, ch, dg, n_batch, focus))

        raw_questions: list[dict] = []
        failed_batches = 0
        done_batches = 0
        total_batches = max(1, len(tasks))

        async def _gen_batch(cluster_idx: int, ch: dict, dg: ChunkDigest, n_q: int, focus: str) -> None:
            nonlocal failed_batches, done_batches
            cluster = clusters[cluster_idx]
            pairs_text = "; ".join(
                f"{p.conceptA} vs {p.conceptB} ({p.distinction})" for p in dg.confusable_pairs
            )
            prompt = build_study_questions_prompt(
                heading_path=ch["heading_path"],
                content=ch["content"],
                cluster_id=cluster["id"],
                cluster_title=cluster["title"],
                num_questions=n_q,
                confusable_pairs_text=pairs_text,
                batch_focus=focus,
            )
            try:
                batch_res = await self._llm.generate_structured(
                    contents=prompt,
                    response_schema=QuestionBatchDraft,
                    model=model,
                    temperature=0.45,
                    api_key_override=api_key_override,
                    usage=usage,
                    stage="generate_study_questions",
                )
                for q in batch_res.questions:
                    q_dict = q.model_dump()
                    q_dict["clusterId"] = cluster["id"]
                    if not q_dict.get("category") or q_dict["category"] == "Chung":
                        q_dict["category"] = cluster["category"]
                    raw_questions.append(q_dict)
            except Exception as exc:
                failed_batches += 1
                warnings.append(f"Batch câu hỏi '{ch['heading_path']}' lỗi: {exc}")
            finally:
                done_batches += 1
                if on_progress:
                    pct = 40 + int((done_batches / total_batches) * 45)
                    await on_progress(
                        pct,
                        "generating_questions",
                        f"Đang sinh câu hỏi (batch {done_batches}/{total_batches})...",
                    )

        await asyncio.gather(*[_gen_batch(*t) for t in tasks])

        if failed_batches > len(tasks) / 2 or not raw_questions:
            raise AppError(
                "LLM_UPSTREAM_ERROR",
                "Quá nhiều batch sinh câu hỏi thất bại, không thể tạo bộ đề.",
                status_code=502,
            )

        if on_progress:
            await on_progress(88, "deduplicating", "Đang kiểm định & khử trùng lặp câu hỏi...")

        sanitized: list[dict] = []
        for idx, rq in enumerate(raw_questions):
            sq = sanitize_question_dict(rq, idx)
            if sq is not None:
                sanitized.append(sq)

        deduped, dropped = deduplicate_and_link_siblings(
            sanitized, drop_threshold=self._settings.dedup_jaccard_threshold
        )
        if dropped:
            warnings.append(f"Đã loại bỏ {dropped} câu hỏi trùng lặp nội dung.")

        # Re-assign sequential IDs cleanly and update cluster questionIds & siblingIds map
        id_map: dict[str, str] = {}
        for new_idx, q in enumerate(deduped):
            old_id = q["id"]
            new_id = str(new_idx + 1)
            id_map[old_id] = new_id
            q["id"] = new_id
            q["num"] = new_idx + 1

        cluster_lookup = {c["id"]: c for c in clusters}
        for q in deduped:
            q["siblingIds"] = [id_map[s] for s in q["siblingIds"] if s in id_map and id_map[s] != q["id"]]
            cid = q.get("clusterId")
            if cid and cid in cluster_lookup:
                cluster_lookup[cid]["questionIds"].append(q["id"])

        clusters = [c for c in clusters if c["questionIds"]]

        if on_progress:
            await on_progress(94, "synthesizing_strategy", "Đang tổng hợp chiến lược ôn tập...")

        deck_title = title.strip() or f"{doc['filename']} ({len(deduped)} câu)"
        stats = {
            "total": len(deduped),
            "A": sum(1 for q in deduped if q["defaultBucket"] == "A"),
            "B": sum(1 for q in deduped if q["defaultBucket"] == "B"),
            "C": sum(1 for q in deduped if q["defaultBucket"] == "C"),
            "traps": sum(1 for q in deduped if q["isTrap"]),
        }
        clusters_overview = "\n".join(
            f"- {c['title']} ({len(c['questionIds'])} câu, ưu tiên {c['priority']}): {c['mentalModel']}"
            for c in clusters
        )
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
                "summary": f"Bộ đề {len(deduped)} câu phủ đều {len(clusters)} mục kiến thức. Ưu tiên đọc Cụm nén rồi luyện nhóm B, C và TRAP.",
                "timeAllocation": [
                    {"phase": "triage", "label": "Rà nhanh nhóm A", "minutes": 5},
                    {"phase": "compress", "label": "Đọc Cụm nén & Cặp dễ nhầm", "minutes": 15},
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
                "learnerProfile": learner_profile or "Người học muốn hiểu sâu bản chất tài liệu.",
                "recommendedMinutes": 60,
            },
            "strategy": strategy,
            "clusters": clusters,
            "images": images_map,
            "questions": deduped,
        }
        validated = validate_cram_pack(pack_dict)
        return {
            "message": f"Đã tạo gói .cram.json gồm {len(validated.questions)} câu hỏi và {len(validated.clusters)} cụm kiến thức.",
            "result": validated.model_dump(),
            "warnings": warnings,
            "usage": usage.model_dump(),
        }
