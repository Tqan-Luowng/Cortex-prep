# CortexPrep API

**AI Knowledge Ingestion, Pack Generation & Remediation Engine for CramEngine.**

> Chuyển đổi tài liệu học tập (PDF/DOCX) sang Markdown có cấu trúc, giữ nguyên dấu đáp án trực quan & hình ảnh nhúng, tóm tắt toàn tài liệu theo Map-Reduce, xuất gói đề `.cram.json` v1.0 và giải thích sâu từng câu sai.

---

## Tính năng cốt lõi

- **Parse PDF / DOCX → Markdown cục bộ (0 token AI):**
  - Đọc PDF bằng `pymupdf` và DOCX bằng `python-docx` (giữ đúng thứ tự đoạn văn & bảng xen kẽ).
  - Tự phát hiện **đáp án đánh dấu trực quan** (chữ màu, highlight, gạch chân, in đậm trên dòng phương án) và gắn nhãn `[MARKED_CORRECT]`.
  - Trích xuất **ảnh/sơ đồ nhúng** vào `data/assets/<doc_id>/` và phục vụ qua HTTP endpoint riêng.
  - Chỉ fallback sang **Gemini Vision OCR** (`google-genai` async) cho riêng trang PDF scan thiếu chữ.
- **Băm nhỏ theo cấu trúc tiêu đề (`#`, `##`, `###`):** Phủ 100% tài liệu từ đầu đến cuối, không cắt mất phần sau.
- **Export Bundle cho Agent (`GET /api/v1/documents/{doc_id}/export-bundle`):** Xuất trọn gói Markdown kèm `[MARKED_CORRECT]`, danh sách chunks và URL ảnh để Agent soạn `.cram.json` chất lượng cao mà không tốn quota API.
- **Async Jobs nhẹ cho Free Tier (SQLite + Background `asyncio`):**
  - `POST /api/v1/jobs/summary` — Tóm tắt toàn tài liệu theo Map-Reduce.
  - `POST /api/v1/jobs/cram-pack` — Hỗ trợ 2 chế độ:
    - `study_material`: sinh bộ `.cram.json` v1.0 quy mô lớn (>30 câu hiểu sâu 4 tầng, khử trùng lặp, tự khóa `lockOptionOrder`).
    - `question_bank`: trích nguyên văn câu hỏi/đáp án gốc, tách riêng bước làm giàu metadata.
- **Giải thích sâu câu sai (`POST /api/v1/remediation/explain-wrong`):** Truy hồi chunk liên quan cục bộ, gom nhóm lỗ hổng gốc (`weakness_patterns`) và giải thích kỹ từng câu sai/đoán bừa dạng plain text để người học làm lại ngay trên Death List của CramEngine.

---

## Cấu trúc thư mục

```text
cortex-prep/
├── api/                 # FastAPI Backend v2.0 (Modular Monolith)
│   ├── app/
│   │   ├── api/v1/      # health, documents, jobs, remediation
│   │   ├── core/        # config, errors, logging, security
│   │   ├── llm/         # google-genai async client & prompts
│   │   ├── parsers/     # pdf, docx, ocr fallback, chunker, style markers
│   │   ├── schemas/     # Pydantic DTO & CramPackV1
│   │   ├── services/    # document, summary, study/bank pack, remediation, job_runner
│   │   └── storage/     # SQLite repository & FileStore
│   ├── tests/           # pytest unit, integration & Node packLoader compat tests
│   ├── .env.example
│   └── requirements.txt
├── docs/                # Tài liệu thiết kế (spec-des)
└── Project/             # Bản Streamlit cũ (legacy reference)
```

---

## Cài đặt & Chạy nhanh

```powershell
cd api
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
# Điền GEMINI_API_KEY vào .env nếu dùng các tác vụ có gọi AI (summary, cram-pack, explain-wrong, OCR)

.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

- Swagger UI: `http://127.0.0.1:8000/docs`
- Health check: `http://127.0.0.1:8000/api/v1/health/ready`

## Kiểm thử

```powershell
cd api
.\.venv\Scripts\python.exe -m pytest -v
```

---

## Kết nối với CramEngine

CortexPrep API được thiết kế để chạy song song và làm backend AI cho **CramEngine** (cổng `3001` / `5173`). Khi mở dự án từ CramEngine bằng `start-all.bat` hoặc `npm run dev`, CortexPrep sẽ được tự động khởi chạy ở cổng `8000`.
