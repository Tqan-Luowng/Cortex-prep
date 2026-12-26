import asyncio
import io
import json
import subprocess
from pathlib import Path

import docx
from docx.shared import RGBColor
from docx.enum.text import WD_COLOR_INDEX
import pymupdf
import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.main import create_app
from app.parsers.chunker import chunk_markdown
from app.parsers.style_markers import CORRECT_MARKER
from app.schemas.common import TokenUsage
from app.services.bank_pack_service import BankEnrichmentBatch, BankExtractionBatch, ExtractedBankQuestion, QuestionEnrichmentItem
from app.services.dedup_validator import deduplicate_and_link_siblings, should_lock_option_order, validate_cram_pack
from app.services.remediation_service import _ExplainWrongLLMPayload
from app.services.study_pack_service import GeneratedQuestionDraft, QuestionBatchDraft
from app.services.summary_service import ChunkDigest, ConfusablePairDraft, FullDocumentSummary, KeywordCueDraft, SectionSummaryOut


def _tiny_png_bytes() -> bytes:
    """Create a valid 64x64 PNG via PyMuPDF Pixmap."""
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 64, 64), False)
    pix.set_rect(pix.irect, (30, 120, 220))
    return pix.tobytes("png")


def _build_sample_docx_with_styles_and_image() -> bytes:
    doc = docx.Document()
    doc.add_heading("Chương 1: Cơ sở dữ liệu", level=1)
    p_q1 = doc.add_paragraph("Câu 1: Khóa chính (Primary Key) có đặc điểm nào sau đây?")
    p_a1 = doc.add_paragraph("A. Cho phép giá trị NULL")
    p_b1 = doc.add_paragraph()
    r_b1 = p_b1.add_run("B. Duy nhất và không NULL")
    r_b1.font.color.rgb = RGBColor(0xD0, 0x00, 0x00)  # Red text marks correct answer
    p_c1 = doc.add_paragraph("C. Có thể trùng lặp giữa các hàng")
    p_d1 = doc.add_paragraph("D. Chỉ áp dụng cho cột kiểu số")

    p_q2 = doc.add_paragraph("Câu 2: Quan sát sơ đồ sau và chọn đáp án đúng?")
    p_img = doc.add_paragraph()
    p_img.add_run().add_picture(io.BytesIO(_tiny_png_bytes()))
    p_a2 = doc.add_paragraph()
    r_a2 = p_a2.add_run("A. Chuẩn 3NF")
    r_a2.font.highlight_color = WD_COLOR_INDEX.YELLOW  # Highlight marks correct answer
    doc.add_paragraph("B. Chuẩn 1NF")
    doc.add_paragraph("C. Không chuẩn hóa")
    doc.add_paragraph("D. Dạng phi quan hệ")

    p_q3 = doc.add_paragraph("Câu 3: Toán tử JOIN dùng để làm gì?")
    p_a3 = doc.add_paragraph()
    r_a3 = p_a3.add_run("A. Kết hợp dữ liệu từ nhiều bảng")
    r_a3.bold = True  # Bold option line marks correct answer
    doc.add_paragraph("B. Xóa bảng khỏi database")
    doc.add_paragraph("C. Đổi tên cột")
    doc.add_paragraph("D. Sao lưu file log")

    tbl = doc.add_table(rows=2, cols=2)
    tbl.cell(0, 0).text = "Khái niệm"
    tbl.cell(0, 1).text = "Ý nghĩa"
    tbl.cell(1, 0).text = "1NF"
    tbl.cell(1, 1).text = "Giá trị nguyên tử"

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _build_sample_pdf_with_style_and_image() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Chuong 1: Java Core", fontsize=22, color=(0, 0, 0))
    page.insert_text((72, 115), "Cau 1: Tu khoa nao de ke thua lop trong Java?", fontsize=12, color=(0, 0, 0))
    page.insert_text((72, 140), "A. implements", fontsize=11, color=(0, 0, 0))
    page.insert_text((72, 160), "B. extends", fontsize=11, color=(0.85, 0.05, 0.05))  # Red answer
    page.insert_text((72, 180), "C. inherits", fontsize=11, color=(0, 0, 0))
    page.insert_text((72, 200), "D. super", fontsize=11, color=(0, 0, 0))
    page.insert_image(pymupdf.Rect(72, 230, 180, 338), stream=_tiny_png_bytes())

    # Add a second scanned-like page (image only, no text)
    scan_page = doc.new_page()
    scan_page.insert_image(pymupdf.Rect(50, 50, 350, 350), stream=_tiny_png_bytes())

    data = doc.tobytes()
    doc.close()
    return data


class FakeLLMClient:
    """Deterministic fake async LLM client matching GeminiAsyncClient interface."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def close(self) -> None:
        pass

    async def generate_text(self, contents, *, model=None, temperature=0.3, api_key_override=None, usage: TokenUsage | None = None, stage="text") -> str:
        self.calls.append(stage)
        if usage is not None:
            usage.add(50, 20, 1)
        return "## Trang scan OCR\nNội dung trích xuất từ trang scan."

    async def generate_structured(self, contents, *, response_schema, model=None, temperature=0.2, api_key_override=None, usage: TokenUsage | None = None, stage="structured"):
        self.calls.append(stage)
        if usage is not None:
            usage.add(100, 80, 1)

        if response_schema is ChunkDigest:
            return ChunkDigest(
                section_summary="Tóm tắt cô đọng mục kiến thức.",
                key_concepts=["Khóa chính", "Chuẩn hóa 3NF"],
                confusable_pairs=[ConfusablePairDraft(conceptA="1NF", conceptB="3NF", distinction="3NF loại phụ thuộc bắc cầu")],
                keyword_cues=[KeywordCueDraft(cue="Primary Key", target="Duy nhất & NOT NULL")],
                knowledge_density=4,
            )
        if response_schema is FullDocumentSummary:
            return FullDocumentSummary(
                overview="Tổng quan toàn tài liệu.",
                sections=[SectionSummaryOut(heading="Chương 1", summary="Tóm tắt chương 1", key_points=["Ý 1"])],
                core_takeaways=["Nắm bản chất chuẩn hóa"],
                learning_objectives=["Phân biệt 1NF/2NF/3NF"],
            )
        if response_schema is QuestionBatchDraft:
            # Parse requested count from prompt or emit 10 distinct questions
            import re
            m = re.search(r"chính xác\s+(\d+)\s+câu", str(contents))
            n = int(m.group(1)) if m else 5
            base = len(self.calls) * 100
            qs = []
            for i in range(n):
                uid = base + i
                topic_word = ["index", "transaction", "deadlock", "trigger", "view", "stored_proc", "isolation", "sharding", "replica", "backup"][i % 10]
                verb_word = ["tối ưu", "phát hiện", "khắc phục", "thiết kế", "so sánh", "phân tích", "kiểm thử"][(uid // 2) % 7]
                ctx_word = ["ecommerce", "banking", "iot", "lms", "erp", "healthcare", "analytics", "auth", "billing"][(uid // 3) % 9]
                qs.append(
                    GeneratedQuestionDraft(
                        category="Cơ sở dữ liệu",
                        kind="exercise" if i % 2 == 0 else "theory",
                        defaultBucket="B" if i % 3 else "C",
                        isTrap=(i % 5 == 0),
                        stem=f"Bài toán {uid} hệ {ctx_word}: khi {verb_word} {topic_word} mức {uid % 13} thì kết quả nào đúng nhất?",
                        options=[
                            f"Hệ quả đúng số {uid}",
                            f"Phương án nhiễu A-{uid}",
                            f"Phương án nhiễu B-{uid}",
                            "Tất cả các đáp án trên" if i == 0 else f"Phương án nhiễu C-{uid}",
                        ],
                        correctIndex=0,
                        keyCue=f"Từ khóa neo {uid}",
                        shortExplain="Giải thích ngắn plain text.",
                        defaultMnemonic="Mẹo nhớ ngắn." if i % 3 == 0 else "",
                    )
                )
            return QuestionBatchDraft(questions=qs)
        if response_schema is BankExtractionBatch:
            return BankExtractionBatch(
                questions=[
                    ExtractedBankQuestion(
                        num=1,
                        stem="Khóa chính (Primary Key) có đặc điểm nào sau đây?",
                        options=[
                            "Cho phép giá trị NULL",
                            "Duy nhất và không NULL",
                            "Có thể trùng lặp giữa các hàng",
                            "Chỉ áp dụng cho cột kiểu số",
                        ],
                        correctIndex=1,
                        answer_source="marked_style",
                    ),
                    ExtractedBankQuestion(
                        num=2,
                        stem="Câu hỏi không đánh dấu đáp án?",
                        options=["Opt A", "Opt B", "Opt C", "Opt D"],
                        correctIndex=0,
                        answer_source="inferred",
                    ),
                ]
            )
        if response_schema is BankEnrichmentBatch:
            return BankEnrichmentBatch(
                items=[
                    QuestionEnrichmentItem(
                        id="1",
                        category="CSDL",
                        kind="theory",
                        defaultBucket="A",
                        isTrap=False,
                        keyCue="PK = Unique + NOT NULL",
                        shortExplain="Khóa chính bắt buộc duy nhất và không NULL.",
                    ),
                    QuestionEnrichmentItem(
                        id="2",
                        category="CSDL",
                        kind="theory",
                        defaultBucket="C",
                        isTrap=True,
                        keyCue="Kiểm tra kỹ đáp án",
                        shortExplain="Lưu ý kiểm tra lại đáp án gốc.",
                    ),
                ]
            )
        if response_schema is _ExplainWrongLLMPayload:
            from app.schemas.remediation import WeaknessPattern, WrongItemExplanation
            return _ExplainWrongLLMPayload(
                weakness_patterns=[
                    WeaknessPattern(
                        topic="CSDL",
                        question_ids=["1"],
                        root_cause="Nhầm tính chất khóa chính với khóa ngoại.",
                        conceptual_fix="Khóa chính luôn duy nhất và NOT NULL.",
                    )
                ],
                explanations=[
                    WrongItemExplanation(
                        question_id="1",
                        why_correct="Khóa chính dùng định danh duy nhất mỗi dòng.",
                        why_user_choice_wrong=None,
                        common_trap="Tưởng rằng khóa chính cho phép NULL giống UNIQUE.",
                        mental_model_tip="Nhớ PK = NOT NULL + UNIQUE.",
                    )
                ],
            )
        # CramStrategy fallback
        from app.schemas.cram_pack import CramStrategy, TimeAllocationItem, EliminationRule
        return CramStrategy(
            summary="Tập trung vào cụm trọng tâm và câu bẫy.",
            timeAllocation=[
                TimeAllocationItem(phase="triage", label="Rà nhóm A", minutes=5),
                TimeAllocationItem(phase="compress", label="Đọc cụm nén", minutes=15),
                TimeAllocationItem(phase="drill", label="Làm đề mù", minutes=25),
                TimeAllocationItem(phase="deathlist", label="Xử tử câu sai", minutes=10),
                TimeAllocationItem(phase="lastlook", label="Chốt hạ", minutes=5),
            ],
            eliminationRules=[
                EliminationRule(id="R1", title="Loại trừ nhanh", spot="Dấu hiệu nhiễu", action="Chọn bản chất")
            ],
        )


def test_chunker_covers_full_document_without_tail_loss():
    sections = []
    for i in range(1, 7):
        body = " ".join([f"kienthuc{i}_{w}" for w in range(320)])
        sections.append(f"# Chương {i}\n\n{body}")
    full_md = "\n\n".join(sections)
    chunks = chunk_markdown(full_md, "doc_test", min_words=100, max_words=500, overlap_chars=50)
    assert len(chunks) >= 6
    assert "kienthuc1_0" in chunks[0]["content"]
    assert "kienthuc6_319" in chunks[-1]["content"]


def test_dedup_and_lock_option_order():
    assert should_lock_option_order(["A", "B", "Tất cả các đáp án trên", "D"]) is True
    assert should_lock_option_order(["Option 1", "Option 2", "Option 3"]) is False
    qs = [
        {"id": "1", "stem": "Khóa chính dùng để định danh duy nhất mỗi bản ghi trong bảng", "siblingIds": []},
        {"id": "2", "stem": "Khóa chính dùng để định danh duy nhất mỗi bản ghi trong bảng", "siblingIds": []},
        {"id": "3", "stem": "Câu hỏi hoàn toàn khác về mạng máy tính TCP IP", "siblingIds": []},
    ]
    kept, dropped = deduplicate_and_link_siblings(qs)
    assert len(kept) == 2
    assert dropped == 1


@pytest.mark.asyncio
async def test_ingest_docx_preserves_style_markers_images_and_export_bundle(tmp_path):
    settings = Settings(data_dir=str(tmp_path), auth_enabled=True, internal_api_key="secret123", gemini_api_key="fake")
    fake_llm = FakeLLMClient()
    app = create_app(settings_override=settings, llm_client_override=fake_llm)

    docx_bytes = _build_sample_docx_with_styles_and_image()
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # Unauthorized check
            r_unauth = await client.get("/api/v1/documents")
            assert r_unauth.status_code == 401
            assert r_unauth.json()["error"]["code"] == "UNAUTHORIZED"

            headers = {"X-API-Key": "secret123"}
            r_ing = await client.post(
                "/api/v1/documents/ingest",
                files={"file": ("de_thi_csdl.docx", docx_bytes, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
                headers=headers,
            )
            assert r_ing.status_code == 200
            data = r_ing.json()
            doc_id = data["doc_id"]
            assert data["suggested_mode"] == "question_bank"
            assert data["has_marked_answers"] is True
            assert data["asset_count"] == 1

            # Verify exported bundle contains [MARKED_CORRECT] for red, highlight, and bold options
            r_bundle = await client.get(f"/api/v1/documents/{doc_id}/export-bundle", headers=headers)
            assert r_bundle.status_code == 200
            md = r_bundle.json()["markdown"]
            assert f"B. Duy nhất và không NULL {CORRECT_MARKER}" in md
            assert f"A. Chuẩn 3NF {CORRECT_MARKER}" in md
            assert f"A. Kết hợp dữ liệu từ nhiều bảng {CORRECT_MARKER}" in md
            assert "![image](asset:" in md

            # Verify asset image endpoint serves bytes
            asset_url = data["assets"][0]["url"]
            r_asset = await client.get(asset_url, headers=headers)
            assert r_asset.status_code == 200
            assert len(r_asset.content) > 100


@pytest.mark.asyncio
async def test_ingest_pdf_style_markers_images_and_ocr_fallback(tmp_path):
    settings = Settings(data_dir=str(tmp_path), gemini_api_key="fake", min_chars_per_page=40)
    fake_llm = FakeLLMClient()
    app = create_app(settings_override=settings, llm_client_override=fake_llm)

    pdf_bytes = _build_sample_pdf_with_style_and_image()
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            r = await client.post(
                "/api/v1/documents/ingest",
                files={"file": ("java_slide.pdf", pdf_bytes, "application/pdf")},
            )
            assert r.status_code == 200
            data = r.json()
            assert data["page_count"] == 2
            assert data["ocr_pages_count"] == 1
            assert data["asset_count"] >= 1
            assert "ocr_page" in fake_llm.calls

            r_bundle = await client.get(f"/api/v1/documents/{data['doc_id']}/export-bundle")
            md = r_bundle.json()["markdown"]
            assert f"B. extends {CORRECT_MARKER}" in md
            assert "Trang scan OCR" in md


@pytest.mark.asyncio
async def test_end_to_end_study_bank_summary_remediation_and_cram_engine_compat(tmp_path):
    settings = Settings(data_dir=str(tmp_path), gemini_api_key="fake", chunk_min_words=20, chunk_max_words=400)
    fake_llm = FakeLLMClient()
    app = create_app(settings_override=settings, llm_client_override=fake_llm)

    async with app.router.lifespan_context(app):
        # Seed a 6-chapter document directly via DocumentService helper
        doc_bytes = _build_sample_docx_with_styles_and_image()
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            r_ing = await client.post(
                "/api/v1/documents/ingest",
                files={"file": ("bank.docx", doc_bytes, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
            )
            doc_id = r_ing.json()["doc_id"]

            # 1) Map-Reduce Summary job
            r_sum = await client.post("/api/v1/jobs/summary", json={"doc_id": doc_id})
            assert r_sum.status_code == 202
            sum_job_id = r_sum.json()["job_id"]
            for _ in range(50):
                rj = await client.get(f"/api/v1/jobs/{sum_job_id}")
                if rj.json()["status"] in ("completed", "failed"):
                    break
                await asyncio.sleep(0.05)
            assert rj.json()["status"] == "completed"
            assert rj.json()["result"]["overview"]

            # 2) Study material pack with >30 questions (60 questions!)
            r_study = await client.post(
                "/api/v1/jobs/cram-pack",
                json={"doc_id": doc_id, "mode": "study_material", "title": "CSDL Chuyên sâu", "target_questions": 60},
            )
            assert r_study.status_code == 202
            study_job_id = r_study.json()["job_id"]
            for _ in range(80):
                rj = await client.get(f"/api/v1/jobs/{study_job_id}")
                if rj.json()["status"] in ("completed", "failed"):
                    break
                await asyncio.sleep(0.05)
            study_res = rj.json()
            assert study_res["status"] == "completed"
            pack = study_res["result"]
            assert len(pack["questions"]) == 60
            assert validate_cram_pack(pack) is not None
            assert any(q["lockOptionOrder"] for q in pack["questions"])

            # Cross-check compatibility with real QuizMaker/backend/src/packLoader.js via Node
            pack_loader_path = Path(r"C:\Users\FPTSHOP\Documents\GitHub\QuizMaker\backend\src\packLoader.js")
            if pack_loader_path.exists():
                pack_file = tmp_path / "study.cram.json"
                pack_file.write_text(json.dumps(pack, ensure_ascii=False), encoding="utf-8")
                node_script = (
                    f"const {{ normalizePack }} = require({json.dumps(str(pack_loader_path))});"
                    f"const fs = require('fs');"
                    f"const raw = JSON.parse(fs.readFileSync({json.dumps(str(pack_file))}, 'utf-8'));"
                    f"const norm = normalizePack(raw, 'test');"
                    f"if (norm.questions.length !== 60) process.exit(2);"
                    f"console.log('CRAM_OK:' + norm.questions.length);"
                )
                proc = subprocess.run(["node", "-e", node_script], capture_output=True, text=True, check=False)
                assert proc.returncode == 0, f"Node compat failed: {proc.stderr}"
                assert "CRAM_OK:60" in proc.stdout

            # 3) Question bank pack preserves original stems/answers verbatim & warns on inferred
            r_bank = await client.post(
                "/api/v1/jobs/cram-pack",
                json={"doc_id": doc_id, "mode": "question_bank", "title": "Ngân hàng đề CSDL"},
            )
            assert r_bank.status_code == 202
            bank_job_id = r_bank.json()["job_id"]
            for _ in range(50):
                rj = await client.get(f"/api/v1/jobs/{bank_job_id}")
                if rj.json()["status"] in ("completed", "failed"):
                    break
                await asyncio.sleep(0.05)
            bank_res = rj.json()
            assert bank_res["status"] == "completed"
            assert bank_res["result"]["questions"][0]["stem"] == "Khóa chính (Primary Key) có đặc điểm nào sau đây?"
            assert bank_res["result"]["questions"][0]["correctIndex"] == 1
            assert any("tự suy luận" in w for w in bank_res["warnings"])

            # 4) Remediation explain-wrong with user_selected_index=None (matches CramEngine progressStore.js)
            r_rem = await client.post(
                "/api/v1/remediation/explain-wrong",
                json={
                    "doc_id": doc_id,
                    "wrong_items": [
                        {
                            "question_id": "1",
                            "stem": "Khóa chính (Primary Key) có đặc điểm nào sau đây?",
                            "options": ["Cho phép NULL", "Duy nhất và không NULL", "Trùng lặp", "Chỉ số"],
                            "correct_index": 1,
                            "user_selected_index": None,
                            "category": "CSDL",
                            "was_guess": True,
                        }
                    ],
                },
            )
            assert r_rem.status_code == 200
            rem_data = r_rem.json()
            assert len(rem_data["weakness_patterns"]) == 1
            assert len(rem_data["explanations"]) == 1
            assert rem_data["explanations"][0]["why_user_choice_wrong"] is None
