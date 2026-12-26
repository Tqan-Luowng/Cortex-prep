# CortexPrep API (v2.0)

> **CortexPrep** — AI Knowledge Ingestion, Pack Generation & Remediation Engine.
> (Nâng cấp từ dự án cũ *AI Smart Tutor*.)

Local-First FastAPI backend phục vụ **CramEngine (`QuizMaker`)** với chuẩn dữ liệu `.cram.json` v1.0.
Bản Streamlit cũ tại `../Project/` được giữ nguyên để tham khảo.

## Tính năng chính

1. **Chuyển PDF/DOCX → Markdown cục bộ (0 token AI):**
   - **Phát hiện đáp án đánh dấu trực quan** (chữ màu, highlight, gạch chân, in đậm trên dòng phương án) và gắn nhãn `[MARKED_CORRECT]` cho cả PDF (`pymupdf`) và DOCX (`python-docx`).
   - **Trích xuất hình ảnh/sơ đồ nhúng** (kể cả trên trang có chữ lẫn câu hỏi kèm ảnh) vào `data/assets/<doc_id>/`, phục vụ qua `GET /api/v1/documents/{doc_id}/assets/{asset_name}`.
   - **OCR fallback theo từng trang scan** bằng Gemini Vision async (`google-genai`).
   - **Băm cấu trúc Markdown theo tiêu đề** (`#`, `##`, `###`) — phủ 100% tài liệu từ đầu đến cuối.
2. **Export Bundle cho Agent (`GET /api/v1/documents/{doc_id}/export-bundle`):**
   - Xuất Markdown đã gắn `[MARKED_CORRECT]`, danh sách chunks và URL ảnh để Agent soạn `.cram.json` chất lượng cao mà **không tốn quota API Key**.
3. **Async Jobs nhẹ cho Free Tier (SQLite + Background asyncio tasks):**
   - `POST /api/v1/jobs/summary`: Tóm tắt toàn tài liệu theo Map-Reduce.
   - `POST /api/v1/jobs/cram-pack`:
     - `mode: "study_material"`: sinh gói `.cram.json` v1.0 quy mô lớn (>30 câu hiểu sâu 4 tầng, khử trùng lặp, gắn `lockOptionOrder`).
     - `mode: "question_bank"`: trích xuất giữ nguyên nội dung câu hỏi & đáp án gốc, chỉ làm giàu metadata bằng batch riêng.
   - `GET /api/v1/jobs/{job_id}`: theo dõi tiến độ `queued → running → completed | failed`.
4. **Giải thích sâu câu sai (`POST /api/v1/remediation/explain-wrong`):**
   - Phân tích lỗ hổng gốc và giải thích kỹ từng câu sai/đoán bừa dựa trên tài liệu (BM25/keyword retrieval cục bộ) để user hiểu bản chất rồi làm lại chính các câu đó trên Death List của CramEngine.
   - `user_selected_index` là tùy chọn (`null` nếu CramEngine chưa lưu phương án sai).

## Cài đặt & Chạy

```powershell
cd C:\Users\FPTSHOP\Documents\GitHub\smart_ai_tutor\api
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
# Điền GEMINI_API_KEY vào .env nếu dùng các endpoint gọi Gemini
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Tài liệu OpenAPI tương tác: `http://localhost:8000/docs`

## Kiểm thử

```powershell
cd C:\Users\FPTSHOP\Documents\GitHub\smart_ai_tutor\api
.\.venv\Scripts\python.exe -m pytest -v
```
