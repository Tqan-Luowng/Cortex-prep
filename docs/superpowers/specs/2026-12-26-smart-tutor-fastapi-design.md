# Design Specification: Nâng cấp AI Smart Tutor thành Local-First FastAPI Service cho CramEngine

- **Ngày lập:** 2026-12-26
- **Dự án đích:** `smart_ai_tutor` (tách & nâng cấp thành FastAPI backend thuần túy)
- **Hệ thống tiêu thụ chính:** CramEngine (`QuizMaker` — React + Node/Express, khuôn `.cram.json` v1.0)
- **Trạng thái:** Đã chốt & đang triển khai theo từng milestone (có kiểm thử sau mỗi bước)

---

## 0. Các quyết định bổ sung đã chốt sau Builder Check (2026-12-26)

1. **Đáp án đúng trong `question_bank` được đánh dấu bằng định dạng trực quan:** `pdf_parser.py` (span-level flags/color qua PyMuPDF) và `docx_parser.py` (run-level `bold`, `underline`, `font.color.rgb`, `highlight_color`) **bắt buộc** giữ lại dấu hiệu trực quan bằng marker `[MARKED_CORRECT]` (kèm nhãn style như `bold`/`color`/`underline`/`highlight`) trước khi chuyển sang Markdown.
2. **Hỗ trợ hình ảnh/sơ đồ nhúng (cả trên trang slide có chữ và câu hỏi kèm ảnh):** Trích xuất ảnh nhúng trong PDF/DOCX vào `data/assets/{doc_id}/`, gắn tham chiếu `![image](asset:<asset_id>)` vào Markdown/chunk, cung cấp endpoint `GET /api/v1/documents/{doc_id}/assets/{asset_id}`, và hỗ trợ ánh xạ `images` / `question.img` trong `CramPackV1`.
3. **Tối ưu cho Free Tier & phân vai Agent vs API Key:**
   - API Key ưu tiên cho các tác vụ nhẹ (giải thích sâu câu sai, tóm tắt gọn, OCR trang scan khi cần, hoặc sinh/làm giàu batch nhỏ) với giới hạn đồng thời bảo thủ (`MAX_LLM_CONCURRENCY=2`, `LLM_MIN_INTERVAL_SEC`).
   - Hỗ trợ **workflow cho Agent**: `GET /api/v1/documents/{doc_id}/export-bundle` trả về toàn bộ Markdown có marker đáp án, danh sách chunks và danh sách assets để Agent soạn `.cram.json` chất lượng cao không tốn quota API.
   - `CramEngine` UI (`QuizArena.jsx`) hiển thị **plain text** (không render Markdown/LaTeX) và `progressStore.js` không lưu lựa chọn sai của user → `user_selected_index` trong `/remediation/explain-wrong` là tùy chọn (`int | None = None`), `why_user_choice_wrong` cho phép `str | None`.

---

## 1. Mục đích & Lý do (Intent & Why)

`smart_ai_tutor` hiện là một ứng dụng Streamlit (`Project/app.py`) kèm một bản nháp FastAPI (`Project/api_server.py`) còn nhiều lỗi nền tảng. Trong khi đó, **CramEngine (`QuizMaker`)** đã có sẵn giao diện luyện thi 5 pha hoàn chỉnh (`StrategyView`, `TriageView`, `CheatSheetView`, `QuizArena`, `LastLookView`), cơ chế theo dõi câu sai/đoán bừa (`progressStore.js` + Death List) và chuẩn dữ liệu `.cram.json` v1.0 (`CRAM_PACK_SPEC.md`).

Nút thắt lớn nhất của CramEngine hiện tại là:
1. Muốn biến tài liệu học tập (Slide/Giáo trình hoặc Ngân hàng đề PDF/DOCX) thành gói `.cram.json` v1.0 phải nhờ Agent bên ngoài biên soạn thủ công.
2. Khi người học làm sai hoặc đoán bừa trong CramEngine, hệ thống mới chỉ có 1 dòng giải thích ngắn (`shortExplain`), chưa có AI chẩn đoán lỗ hổng gốc và giải thích sâu từng câu sai dựa trên tài liệu nguồn.

**Mục tiêu đợt này:** Nâng cấp `smart_ai_tutor` thành một **Local-First FastAPI Service** ổn định, khắc phục triệt để toàn bộ lỗi của bản cũ, phục vụ đúng các năng lực AI giá trị cao nhất để ghép mượt với UI của CramEngine ở giai đoạn tiếp theo.

---

## 2. Phạm vi: Goals, Non-Goals & Anti-Goals

### 2.1. Goals (Phải đạt)
1. **Chuyển đổi tài liệu sang Markdown cục bộ (0 token AI):** Hỗ trợ PDF và DOCX bằng thư viện open-source nhẹ chạy CPU (`pymupdf4llm` cho PDF, `python-docx` → Markdown cho DOCX), chỉ fallback sang **Gemini Vision OCR** cho riêng các trang PDF scan không có lớp text.
2. **Băm nhỏ (Chunking) theo cấu trúc tài liệu:** Tách Markdown theo cây tiêu đề (`#`, `##`, `###`) để mọi tác vụ AI phủ 100% nội dung (chấm dứt tình trạng cắt chuỗi `[:50000]` làm sót nửa sau tài liệu).
3. **Tóm tắt toàn tài liệu theo Map-Reduce:** Giữ tính năng tóm tắt nhưng chạy theo chunk để tạo dàn ý tổng quan + cấu trúc kiến thức đầy đủ.
4. **2 chế độ tạo `.cram.json` v1.0 tương thích 100% với `QuizMaker/backend/src/packLoader.js`:**
   - **`question_bank` (Ngân hàng đề có sẵn):** Trích xuất giữ nguyên nội dung câu hỏi/đáp án gốc, dùng AI làm giàu metadata (`clusters`, `defaultBucket`, `isTrap`, `keyCue`, `shortExplain`, `defaultMnemonic`, `siblingIds`, `strategy`).
   - **`study_material` (Slide / Giáo trình thuần kiến thức):** Lập `clusters` (`mentalModel`, `confusablePairs`, `keywordMap`) và sinh bộ câu hỏi **quy mô lớn (>30 câu, không bị trần cứng 30 câu)** theo từng chunk song song, phân bổ 4 tầng tư duy hiểu sâu chống học vẹt.
5. **Chẩn đoán điểm yếu & Giải thích sâu câu sai:** Nhận danh sách câu user làm sai / đoán bừa từ CramEngine → phân tích lỗ hổng gốc và giải thích cặn kẽ từng câu (vì sao đúng, vì sao phương án chọn bị sai, cách tư duy đúng) để user đọc hiểu rồi làm lại chính các câu đó trên Death List của CramEngine.
6. **Chạy nền bất đồng bộ + Lưu trữ cục bộ nhẹ (SQLite):** Các tác vụ nặng (tạo `.cram.json` 50–150+ câu, tóm tắt toàn tài liệu) chạy qua Async Job API có tiến độ chi tiết, không bao giờ timeout HTTP.
7. **Khắc phục triệt để lỗi kiến trúc cũ** và tổ chức kế hoạch triển khai theo từng bước nhỏ, có kiểm thử tự động chặt chẽ sau mỗi bước.

### 2.2. Non-Goals (Ngoài phạm vi đợt này)
- **Không sửa code/UI trong repo `QuizMaker`** ở đợt này (chỉ đảm bảo contract API + kiểm tra tương thích với `packLoader.js`; phần nối UI sẽ thực hiện ở đợt kế tiếp).
- **Bỏ hoàn toàn Hỏi đáp Q&A (`/ask`)** vì tốn token và không cần thiết trong app.
- **Bỏ hoàn toàn báo cáo thống kê học lực chung chung (`/analyze` cũ)** vì CramEngine đã tự tính tiến độ/Death List.
- **Không sinh thêm câu hỏi mới để vá điểm yếu** — người học sẽ xem giải thích sâu rồi luyện lại chính các câu sai trên CramEngine.
- **Không dựng hạ tầng phân tán** (Redis, Celery, Vector DB, Kubernetes) và **không xóa** `Project/app.py` (giữ nguyên làm bản tham khảo/legacy).

### 2.3. Anti-Goals (Thất bại về bản chất dù code chạy được)
- Làm sai lệch nội dung câu hỏi hoặc đáp án gốc khi xử lý tài liệu chế độ `question_bank`.
- Cắt bỏ phần cuối tài liệu hoặc chỉ sinh câu hỏi tập trung ở 20% đầu tài liệu.
- Sinh bộ câu hỏi học vẹt kiểu chép nguyên văn định nghĩa, trùng lặp ý giữa các câu.
- Chặn event loop FastAPI bằng lệnh gọi SDK/parser đồng bộ, hoặc gây xung đột API key/model toàn cục giữa các request đồng thời.
- Nuốt ngoại lệ thành chuỗi trả về HTTP 200 như bản cũ khiến client không phân biệt được thành công/thất bại để retry.

---

## 3. Các phương án đã cân nhắc & Quyết định kiến trúc

| Phương án | Mô tả | Đánh đổi | Quyết định |
|---|---|---|---|
| **A. Stateless Sync API** | Mọi endpoint gửi thẳng file/text và chờ trả kết quả trong 1 HTTP request. | Code ngắn nhất nhưng chắc chắn **timeout** khi sinh 60–150+ câu, không hiển thị được tiến độ trên UI, và phải gửi lại toàn bộ tài liệu mỗi lần giải thích câu sai. | Loại |
| **B. Local-First FastAPI + SQLite & Async Job** | Lưu file Markdown cục bộ + 3 bảng SQLite (`documents`, `chunks`, `jobs`). Tác vụ nặng chạy bất đồng bộ có tiến độ; tác vụ nhẹ gọi trực tiếp theo `doc_id`. | Thêm lớp quản lý job & storage gọn bằng SQLite, đổi lại không bao giờ timeout, tái sử dụng tài liệu đã parse, chạy trong 1 process Python duy nhất, khớp triết lý local-first của CramEngine. | **Đã chọn** |
| **C. Phân tán (Celery/Redis + Vector DB)** | Hàng đợi phân tán + lưu embedding trong Vector DB. | Over-engineering nặng so với CramEngine (local/LAN app dùng JSON), tốn công cài đặt/vận hành mà không nâng chất lượng câu hỏi. | Loại |

**Quyết định về Database:** Dùng **SQLite** cục bộ (1 file `data/tutor.db`), truy cập thông qua lớp Repository độc lập (`app/storage/repository.py`) để nếu sau này cần chuyển sang MS SQL Server chỉ cần thay implementation ở lớp này mà không ảnh hưởng tầng nghiệp vụ hay API.

---

## 4. Bản đồ khắc phục triệt để các lỗi của bản cũ

| Lỗi hiện có trong `smart_ai_tutor` | Nguyên nhân gốc | Giải pháp triệt để |
|---|---|---|
| Crash `AttributeError` ở `/summarize` | `parser.extract_text()` gọi `.name/.read()/.seek()` kiểu Streamlit trên FastAPI `UploadFile` (dùng `.filename` và `await .read()`). | Parser nhận `(file_bytes: bytes, filename: str)` thuần Python, hoàn toàn độc lập với FastAPI và Streamlit. |
| Race condition `api_key` & `_current_model` | `ai_helper.py` dùng `genai.configure()` và biến toàn cục `_current_model`. | Chuyển sang SDK **`google-genai`** mới (`genai.Client(api_key=...)` tạo trong `lifespan`, truyền `model` tường minh trên từng lệnh gọi, nếu có override key theo request thì khởi tạo client cục bộ không đụng state chung). |
| Nghẽn event loop FastAPI | Route khai báo `async def` nhưng gọi `model.generate_content()` và parser PDF/DOCX đồng bộ. | Dùng `await client.aio.models.generate_content(...)` cho mọi lời gọi Gemini; bọc tác vụ parse CPU-bound bằng `asyncio.to_thread(...)`. |
| Nuốt lỗi & trả HTTP 200 kèm `{"success": false}` | Các hàm `ai_helper.py` bắt `Exception` và trả chuỗi text lỗi. | Ném custom domain exceptions (`AppError`, `UpstreamLLMError`, `ValidationError`...) và map thống nhất sang HTTP status code (`400/404/422/429/502/504`) + error envelope chuẩn. |
| OCR fallback bị bỏ quên (dead code) | `extract_text_with_gemini()` tồn tại trong `ai_helper.py` nhưng cả `app.py` lẫn `api_server.py` không nối vào; còn dùng `time.sleep(2)` blocking và chưa xóa file tạm trên đĩa. | Tích hợp OCR theo từng trang scan (chỉ trang có text dưới ngưỡng), truyền bytes/Part trực tiếp qua `google-genai` async (không để rác file tạm trên đĩa). |
| Truyền `document_text` lặp lại qua `Form(...)` | API cũ không có JSON body và không lưu tài liệu đã parse. | Dùng JSON Pydantic models cho mọi endpoint (trừ upload file multipart), lưu tài liệu theo `doc_id`. |
| Thiếu dependency & bảo mật | `requirements.txt` thiếu `fastapi`, `uvicorn`, `python-multipart`; không có auth nội bộ hay CORS cấu hình được. | Tách `requirements.txt` đầy đủ có ghim phiên bản tối thiểu; thêm middleware `X-API-Key` (bật/tắt qua env), `X-Request-ID`, CORS từ biến môi trường. |

---

## 5. Kiến trúc hệ thống & Cấu trúc thư mục

### 5.1. Cấu trúc thư mục đề xuất trong `smart_ai_tutor/`
Giữ nguyên `Project/app.py` (không xóa), tổ chức mã nguồn FastAPI mới rõ ràng ở thư mục `backend/` (hoặc nâng cấp gói `app/` cạnh `Project/` — khuyến nghị đặt ở `smart_ai_tutor/api/` để hoàn toàn tách biệt với bản Streamlit cũ `Project/` và không gây xung đột import):

```text
smart_ai_tutor/
├── Project/                         # GIỮ NGUYÊN bản Streamlit cũ (legacy reference)
├── docs/superpowers/specs/          # Tài liệu thiết kế & kế hoạch
└── api/                             # FastAPI Service mới (Modular Monolith)
    ├── app/
    │   ├── main.py                  # FastAPI app, lifespan, middlewares, exception handlers
    │   ├── core/
    │   │   ├── config.py            # pydantic-settings (.env, models, limits, paths)
    │   │   ├── errors.py            # Domain exceptions + ErrorEnvelope chuẩn
    │   │   ├── logging.py           # Structured JSON logging + request_id context
    │   │   └── security.py          # X-API-Key dependency + optional X-Gemini-Key
    │   ├── api/v1/
    │   │   ├── router.py            # Tổng hợp router /api/v1
    │   │   ├── health.py            # /health/live, /health/ready
    │   │   ├── documents.py         # /documents/ingest, GET/DELETE /documents
    │   │   ├── jobs.py              # /jobs/cram-pack, /jobs/summary, GET /jobs/{id}
    │   │   └── remediation.py       # /remediation/explain-wrong
    │   ├── schemas/
    │   │   ├── common.py            # ErrorResponse, TokenUsage, Pagination
    │   │   ├── document.py          # IngestResponse, DocumentDetail, ChunkOut
    │   │   ├── cram_pack.py         # Pydantic schema chuẩn 100% CRAM_PACK_SPEC v1.0
    │   │   ├── job.py               # JobCreateRequests, JobStatusResponse
    │   │   └── remediation.py       # ExplainWrongRequest, ExplainWrongResponse
    │   ├── parsers/
    │   │   ├── pdf_parser.py        # pymupdf4llm + phát hiện trang scan
    │   │   ├── docx_parser.py       # python-docx → Markdown (headings, lists, tables)
    │   │   ├── ocr_fallback.py      # Gemini Vision OCR theo trang (async)
    │   │   ├── chunker.py           # Structural Markdown chunker + heading_path
    │   │   └── mode_detector.py     # Gợi ý tự động question_bank vs study_material
    │   ├── llm/
    │   │   ├── client.py            # Wrapper async google-genai, retry, timeout, semaphore
    │   │   └── prompts/             # Prompt template tách file & có version
    │   │       ├── summary.py
    │   │       ├── study_material.py
    │   │       ├── question_bank.py
    │   │       └── remediation.py
    │   ├── services/
    │   │   ├── document_service.py  # Điều phối parse → OCR fallback → chunk → lưu SQLite
    │   │   ├── summary_service.py   # Map-Reduce tóm tắt toàn tài liệu
    │   │   ├── study_pack_service.py# Pipeline study_material (>30 câu hiểu sâu → .cram.json)
    │   │   ├── bank_pack_service.py # Pipeline question_bank (trích nguyên văn + làm giàu)
    │   │   ├── dedup_validator.py   # Khử trùng lặp câu hỏi & kiểm định CramPackV1
    │   │   ├── remediation_service.py # Truy hồi chunk + giải thích sâu câu sai
    │   │   └── job_runner.py        # Quản lý background asyncio task + cập nhật tiến độ SQLite
    │   └── storage/
    │       ├── database.py          # Khởi tạo kết nối SQLite + schema DDL
    │       ├── repository.py        # Giao diện Repository (Documents, Chunks, Jobs)
    │       └── file_store.py        # Lưu/đọc file Markdown cục bộ theo doc_id
    ├── data/                        # Runtime data (gitignored): tutor.db + markdown/
    ├── tests/                       # Unit + Integration + Contract tests (pytest)
    ├── .env.example
    └── requirements.txt
```

### 5.2. Sơ đồ luồng tổng quan

```mermaid
flowchart LR
    UI["CramEngine UI / Client"] -->|"1. POST /documents/ingest (PDF/DOCX)"| ING["Parse -> Markdown + Chunk"]
    ING -->|"Lưu file .md + chunks"| DB[("SQLite + data/markdown")]
    ING -->|"doc_id + outline + suggested_mode"| UI

    UI -->|"2a. POST /jobs/cram-pack (study_material | question_bank)"| JOB["Async JobRunner"]
    UI -->|"2b. POST /jobs/summary"| JOB
    JOB -->|"Đọc chunks"| DB
    JOB -->|"Async parallel (Semaphore)"| GEM["Gemini API (google-genai)"]
    JOB -->|"Cập nhật tiến độ & kết quả .cram.json"| DB
    UI -->|"Poll GET /jobs/{job_id}"| DB

    UI -->|"3. POST /remediation/explain-wrong (doc_id + câu sai)"| REM["Remediation Service"]
    REM -->|"Lấy chunk liên quan (BM25/keyword)"| DB
    REM -->|"Structured JSON"| GEM
    REM -->|"Lỗ hổng gốc + giải thích sâu từng câu"| UI
```

---

## 6. Thiết kế dữ liệu (SQLite Storage Schema)

Ba bảng tối giản trong `data/tutor.db` (bật `PRAGMA journal_mode=WAL; PRAGMA foreign_keys=ON;`):

1. **`documents`**
   - `doc_id TEXT PRIMARY KEY` (UUIDv4 hoặc slug + short-id)
   - `filename TEXT NOT NULL`
   - `file_type TEXT NOT NULL` (`pdf` | `docx`)
   - `file_hash TEXT NOT NULL` (SHA-256 để phát hiện upload trùng nếu cần)
   - `markdown_path TEXT NOT NULL`
   - `page_count INTEGER NOT NULL DEFAULT 0`
   - `ocr_pages_count INTEGER NOT NULL DEFAULT 0`
   - `char_count INTEGER NOT NULL`
   - `word_count INTEGER NOT NULL`
   - `chunk_count INTEGER NOT NULL`
   - `suggested_mode TEXT NOT NULL` (`study_material` | `question_bank`)
   - `outline_json TEXT NOT NULL` (danh sách tiêu đề chương/mục)
   - `created_at TEXT NOT NULL` (ISO-8601 UTC)

2. **`chunks`**
   - `chunk_id TEXT PRIMARY KEY`
   - `doc_id TEXT NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE`
   - `order_idx INTEGER NOT NULL`
   - `heading_path TEXT NOT NULL` (VD: `"Chương 2 > 2.1 Chuẩn hóa CSDL"`)
   - `content TEXT NOT NULL`
   - `char_count INTEGER NOT NULL`
   - `word_count INTEGER NOT NULL`
   - `page_start INTEGER` / `page_end INTEGER` (nullable cho DOCX)
   - Index: `idx_chunks_doc_order(doc_id, order_idx)`

3. **`jobs`**
   - `job_id TEXT PRIMARY KEY`
   - `doc_id TEXT NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE`
   - `job_type TEXT NOT NULL` (`cram_pack_study` | `cram_pack_bank` | `summary`)
   - `status TEXT NOT NULL` (`queued` | `running` | `completed` | `failed`)
   - `progress_pct INTEGER NOT NULL DEFAULT 0` (0..100)
   - `stage TEXT NOT NULL DEFAULT 'queued'` (VD: `mapping_chunks`, `building_blueprint`, `generating_questions`, `deduplicating`, `synthesizing_strategy`)
   - `message TEXT NOT NULL DEFAULT ''`
   - `params_json TEXT NOT NULL`
   - `result_json TEXT` (JSON kết quả `.cram.json` v1.0 hoặc bản tóm tắt)
   - `warnings_json TEXT` (danh sách cảnh báo nếu có chunk partial-fallback)
   - `usage_json TEXT` (`input_tokens`, `output_tokens`, `llm_calls`)
   - `error_code TEXT` / `error_message TEXT`
   - `created_at TEXT NOT NULL` / `updated_at TEXT NOT NULL` / `completed_at TEXT`

**Crash Recovery lúc khởi động (`lifespan`):** Mọi job đang có `status IN ('queued', 'running')` từ lần chạy trước (do tắt server đột ngột) sẽ được tự động đánh dấu `status = 'failed'`, `error_code = 'SERVER_RESTARTED'` để không bao giờ bị treo vĩnh viễn.

---

## 7. Thiết kế chi tiết các Pipeline lõi

### 7.1. Ingestion: PDF/DOCX → Markdown & Structural Chunking
- **PDF (`pymupdf4llm`):**
  - Trích xuất từng trang với `page_chunks=True` để biết chính xác văn bản theo từng trang.
  - **Phát hiện trang scan:** Nếu một trang có `< 40` ký tự văn bản sạch **và** trang đó chứa hình ảnh (kiểm tra qua `pymupdf` `page.get_images()`), chỉ render riêng trang đó sang PNG (DPI ~150) và gửi vào `ocr_fallback.py` (Gemini Vision async) để lấy Markdown rồi ghép lại đúng vị trí trang.
  - Tài liệu text thuần tốn **0 token AI** ở bước ingest.
- **DOCX (`python-docx` → Markdown):**
  - Duyệt đúng thứ tự tài liệu (cả đoạn văn lẫn bảng xen kẽ qua XML body children, khắc phục hạn chế của `document_parser.py` cũ vốn gom hết đoạn văn lên trên và đẩy hết bảng xuống cuối!).
  - Map `Heading 1..6` → `# .. ######`, giữ danh sách bullet/số, render bảng thành Markdown pipe table (giữ logic lọc merged cells trùng).
- **Structural Chunker:**
  - Tách theo ranh giới tiêu đề `#`, `##`, `###`, duy trì stack `heading_path`.
  - **Gộp chunk quá nhỏ:** nếu một mục `< 250` từ và cùng chương cha, gộp với mục kế tiếp để LLM đủ ngữ cảnh.
  - **Tách chunk quá lớn:** nếu một mục `> 2.200` từ (~9.000–11.000 ký tự), tách theo đoạn văn (`\n\n`) kèm overlap nhẹ ~150 ký tự để không đứt giữa định nghĩa/ví dụ.
  - Kết quả: 100% tài liệu được giữ nguyên vẹn từ trang đầu đến trang cuối.
- **Auto Mode Detector (`mode_detector.py`):**
  - Quét heuristic đơn giản trên Markdown (mật độ pattern `Câu 1:`, `Question 1`, các dòng `A. / B. / C. / D.`). Nếu phát hiện mật độ cấu trúc trắc nghiệm cao → gợi ý `suggested_mode = "question_bank"`, ngược lại gợi ý `"study_material"`. Người dùng vẫn có quyền chọn tường minh khi tạo job.

### 7.2. Pipeline A — `study_material` (Slide / Giáo trình → `.cram.json` >30 câu hiểu sâu)
Chia làm **4 giai đoạn** (cập nhật tiến độ vào SQLite sau mỗi bước):

1. **Stage 1 — Map từng Chunk (`10% → 35%`):**
   - Chạy song song theo từng chunk (giới hạn `Semaphore(4)`).
   - Mỗi chunk trả về JSON cấu trúc (`ChunkAnalysis`):
     - `section_summary` (tóm tắt cô đọng nội dung mục)
     - `key_concepts` (các khái niệm/cơ chế cốt lõi)
     - `confusable_pairs` (các cặp khái niệm dễ nhầm + điểm phân biệt)
     - `keyword_cues` (`cue -> target`)
     - `knowledge_density` (điểm 1–5 đánh giá độ dày kiến thức để chia tỷ trọng câu hỏi)
2. **Stage 2 — Reduce Clusters & Lập Blueprint (`35% → 50%`):**
   - Hợp nhất kết quả Map thành danh sách `clusters` chuẩn `.cram.json` (`id`, `category`, `priority`, `title`, `mentalModel`, `keywordMap`, `confusablePairs`).
   - **Tính Blueprint phân bổ số câu hỏi (vượt trần 30 câu một cách kiểm soát):**
     - Nếu `target_questions == "auto"`: tự tính dựa trên tổng `knowledge_density` và số từ (VD: khoảng 3–6 câu / 1.000 từ tùy độ dày, mặc định trong dải 30–120 câu).
     - Nếu người dùng truyền số nguyên `N` (cho phép **10 → 200 câu**, cấu hình được trần tối đa trong env): phân bổ `N` câu cho từng chunk tỷ lệ thuận với `knowledge_density`, đảm bảo mọi chunk có kiến thức đều có tối thiểu 1–2 câu (không bao giờ bỏ sót chương cuối).
     - Nếu 1 chunk được giao `> 12` câu, tự động chia thành nhiều sub-batch (mỗi sub-batch tối đa 10–12 câu với yêu cầu góc hỏi không trùng nhau) để JSON output luôn gọn, không bị cắt giữa chừng và chất lượng câu hỏi không bị loãng.
3. **Stage 3 — Sinh câu hỏi hiểu sâu song song (`50% → 85%`):**
   - Prompt ép phân bổ câu hỏi theo **4 tầng tư duy chống học vẹt** (không cho sinh kiểu chép định nghĩa nguyên văn):
     - **Khái niệm & Cơ chế (~30%):** hỏi *tại sao* hoặc *hệ quả* thay vì hỏi thuộc lòng định nghĩa.
     - **Tình huống ứng dụng (~35%):** đưa kịch bản/đoạn code/ví dụ ngắn buộc người học vận dụng kiến thức để chọn đáp án.
     - **Phân biệt cặp dễ nhầm (~20%):** đánh thẳng vào `confusablePairs` của cluster để phân biệt A với B.
     - **Bẫy & Phản ví dụ (~15%, gắn `isTrap: true`):** tìm nhận định sai, điều kiện biên, ngoại lệ dễ mất điểm oan.
   - Mỗi câu xuất thẳng đủ trường chuẩn `.cram.json`: `category`, `kind` (`theory` | `exercise`), `defaultBucket` (`A`/`B`/`C`), `isTrap`, `clusterId`, `stem`, `options` (đúng 4 phương án phân biệt rõ, không trùng lặp), `correctIndex` (`0..3`), `keyCue`, `shortExplain`, `defaultMnemonic`.
4. **Stage 4 — Hậu xử lý, Khử trùng lặp & Tổng hợp `strategy` (`85% → 100%`):**
   - Kiểm định cấu trúc từng câu (đủ 4 phương án không rỗng, không trùng phương án trong cùng câu, `0 <= correctIndex <= 3`).
   - Khử câu hỏi trùng lặp giữa các chunk bằng chuẩn hóa text + độ tương đồng token (Jaccard/SequenceMatcher ngưỡng ~0.82); phát hiện câu cùng khái niệm gần nhau để gắn `siblingIds` (hoặc loại bỏ câu trùng hoàn toàn).
   - Đặt `lockOptionOrder: true` cho câu có đáp án kiểu *"Tất cả các đáp án trên" / "Cả A và B"* (khớp logic `hygieneScan.js` của CramEngine).
   - Gọi 1 lần LLM tổng hợp `strategy` (`summary`, `timeAllocation`, `eliminationRules`) dựa trên toàn bộ `clusters` & thống kê bucket.
   - Validate lần cuối bằng Pydantic `CramPackV1` và lưu vào `jobs.result_json`.

### 7.3. Pipeline B — `question_bank` (Ngân hàng đề có sẵn → `.cram.json`)
Nguyên tắc sống còn: **Bảo toàn 100% câu hỏi và đáp án gốc.**

1. **Stage 1 — Trích xuất câu hỏi gốc (`10% → 45%`):**
   - Chia Markdown thành các đoạn chứa nhóm câu hỏi (không cắt ngang giữa 1 câu hỏi nhờ ranh giới `Câu N` / `Question N` hoặc overlap kiểm soát).
   - Với mỗi batch, gọi LLM với `response_schema` trích xuất **nguyên văn** `num`, `stem`, `options`, `correctIndex` (nếu tài liệu có đánh dấu đáp án), và `answer_source` (`explicit` nếu có trong file, `inferred` nếu đề không ghi đáp án và AI phải giải — đánh dấu cảnh báo rõ trong `warnings` để người dùng biết).
   - Khử trùng lặp nếu câu nằm ở vùng overlap (giữ bản đầy đủ hơn).
2. **Stage 2 — Làm giàu siêu dữ liệu theo batch (`45% → 80%`):**
   - Chia danh sách câu hỏi thành batch 15–20 câu, gọi song song (không gửi lại stem để AI sửa — chỉ nhận `id -> metadata` gồm `category`, `kind`, `defaultBucket`, `isTrap`, `keyCue`, `shortExplain`, `defaultMnemonic`, rồi **merge bằng code Python** vào câu hỏi gốc). Cách tách này đảm bảo về mặt kỹ thuật LLM **không thể sửa nhầm `stem`/`options`/`correctIndex` gốc**.
3. **Stage 3 — Tổng hợp `clusters`, `siblingIds` & `strategy` (`80% → 100%`):**
   - Gom các câu theo `category` để tạo `clusters` (`mentalModel`, `confusablePairs`, `keywordMap`, `questionIds`), phát hiện câu trùng biến thể (`siblingIds`), sinh `strategy` và validate `CramPackV1`.

### 7.4. Pipeline C — Map-Reduce Summary (`POST /api/v1/jobs/summary`)
- Tái sử dụng kết quả Map từng chunk (có thể cache trong bảng/metadata nếu cùng `doc_id`) → Reduce thành bản tóm tắt toàn diện có cấu trúc:
  - `overview`: chủ đề & phạm vi toàn tài liệu
  - `sections`: danh sách tóm tắt theo từng chương/mục (phủ đủ từ đầu đến cuối)
  - `core_takeaways`: các nguyên lý/khái niệm nền tảng phải nắm
  - `learning_objectives`: mục tiêu cần đạt

### 7.5. Pipeline D — Chẩn đoán & Giải thích sâu câu sai (`POST /api/v1/remediation/explain-wrong`)
- **Mục tiêu:** Giải thích sâu đúng các câu user làm sai / đoán bừa để user hiểu bản chất rồi làm lại trên Death List của CramEngine (**không sinh câu hỏi mới**).
- **Truy hồi ngữ cảnh tài liệu (khi có `doc_id`):**
  - Dùng khớp từ khóa trọng số nhẹ (BM25 / TF-IDF token overlap cục bộ trên bảng `chunks` của `doc_id`, thuần Python — không cần Vector DB) để lấy tối đa 1–2 chunk liên quan nhất cho mỗi nhóm câu sai.
  - Nếu không có `doc_id` (VD: user làm bộ đề nạp từ nguồn ngoài), vẫn hoạt động bình thường dựa trên nội dung câu hỏi, đáp án và kiến thức nền.
- **Đầu ra JSON có cấu trúc (`ExplainWrongResponse`):**
  - `weakness_patterns`: gom nhóm các lỗ hổng kiến thức gốc (`topic`, `question_ids`, `root_cause`, `conceptual_fix`).
  - `explanations`: chi tiết cho từng câu sai (`question_id`, `why_correct`, `why_user_choice_wrong`, `common_trap`, `mental_model_tip`, `source_headings`).
- **Giới hạn an toàn:** Giới hạn tối đa **20 câu sai / request** (nếu nhiều hơn, trả HTTP 422 báo client chia batch, hoặc dùng chế độ chia nhỏ nội bộ 10 câu/batch chạy song song trong 1 request để đảm bảo độ chi tiết cho từng câu).

---

## 8. Hợp đồng API (`/api/v1`)

### 8.1. Chuẩn chung
- **Base path:** `/api/v1`
- **Headers:**
  - `X-API-Key`: khóa nội bộ giữa CramEngine/client và Smart Tutor (kiểm tra khi `AUTH_ENABLED=true`).
  - `X-Gemini-Key` *(tùy chọn)*: ghi đè `GEMINI_API_KEY` của server cho request đó.
  - `X-Request-ID` *(tùy chọn)*: server tự sinh UUID nếu client không gửi, trả lại trong response header và mọi dòng log.
- **Error Envelope thống nhất (cho mọi mã 4xx/5xx):**
  ```json
  {
    "error": {
      "code": "LLM_RATE_LIMITED",
      "message": "Gemini API đang bị giới hạn tốc độ, vui lòng thử lại sau.",
      "details": {},
      "request_id": "req_9f2a..."
    }
  }
  ```
- **Mã lỗi chuẩn hóa:** `INVALID_FILE_TYPE`, `FILE_TOO_LARGE`, `EMPTY_DOCUMENT`, `DOCUMENT_NOT_FOUND`, `JOB_NOT_FOUND`, `VALIDATION_ERROR`, `UNAUTHORIZED`, `MISSING_GEMINI_KEY`, `LLM_TIMEOUT`, `LLM_RATE_LIMITED`, `LLM_SCHEMA_ERROR`, `LLM_UPSTREAM_ERROR`, `SERVER_RESTARTED`.

### 8.2. Danh sách Endpoints

| Method | Path | Kiểu | Mô tả |
|---|---|---|---|
| `GET` | `/api/v1/health/live` | Sync | Kiểm tra process FastAPI đang chạy |
| `GET` | `/api/v1/health/ready` | Sync | Kiểm tra SQLite truy cập được + `GEMINI_API_KEY` đã cấu hình |
| `POST` | `/api/v1/documents/ingest` | Multipart | Upload `.pdf` / `.docx` (giới hạn mặc định 25MB) → parse Markdown + chunk + lưu SQLite → trả `doc_id`, thống kê, `outline`, `suggested_mode` |
| `GET` | `/api/v1/documents` | Sync | Danh sách tài liệu đã nạp |
| `GET` | `/api/v1/documents/{doc_id}` | Sync | Chi tiết tài liệu, dàn ý (`outline`), thống kê chunk/OCR |
| `GET` | `/api/v1/documents/{doc_id}/chunks` | Sync | Xem danh sách các chunk Markdown đã băm (hữu ích để kiểm tra & debug) |
| `DELETE` | `/api/v1/documents/{doc_id}` | Sync | Xóa tài liệu, chunks, jobs liên quan và file `.md` (chỉ khi client chủ động gọi) |
| `POST` | `/api/v1/jobs/cram-pack` | Async (`202`) | Khởi tạo job tạo `.cram.json` v1.0 (`doc_id`, `mode: "study_material" \| "question_bank"`, `title`, `target_questions: int \| "auto"`, `learner_profile`, `model`) |
| `POST` | `/api/v1/jobs/summary` | Async (`202`) | Khởi tạo job tóm tắt toàn tài liệu Map-Reduce (`doc_id`, `model`) |
| `GET` | `/api/v1/jobs/{job_id}` | Sync | Lấy trạng thái job (`status`, `progress_pct`, `stage`, `message`, `result`, `warnings`, `usage`, `error`) |
| `POST` | `/api/v1/remediation/explain-wrong` | Sync | Chẩn đoán điểm yếu & giải thích sâu cho danh sách câu sai/đoán bừa (`doc_id?`, `wrong_items[]`, `learner_profile?`) |

---

## 9. Độ tin cậy, Hiệu năng & Quan sát (Observability)

- **Concurrency & Rate Limit:** Dùng `asyncio.Semaphore(MAX_LLM_CONCURRENCY)` (mặc định `4`, cấu hình qua `.env`) để gọi song song nhanh nhưng không vượt rate limit của Gemini API.
- **Timeout & Retry:** Mỗi lời gọi Gemini đặt timeout `60s`, retry tối đa `3` lần với exponential backoff + jitter cho lỗi tạm thời (`429`, `500`, `503`, lỗi mạng); **không** retry lỗi xác thực (`401`/`403`) hay lỗi schema dữ liệu đầu vào (`400`).
- **Partial Failure Tolerance:** Khi sinh đề từ nhiều chunk, nếu 1 chunk lỗi sau hết retry thì ghi nhận vào `job.warnings` và tiếp tục hoàn thành các chunk còn lại (chỉ fail cả job nếu >50% chunk lỗi hoặc tổng câu hỏi = 0).
- **Observability:** Structured JSON log cho mọi request và từng stage của job gồm `request_id`, `job_id`, `stage`, `model`, `latency_ms`, `input_tokens`, `output_tokens`, `status`.
- **Tương thích trực tiếp với CramEngine:** Đầu ra `result` của `/jobs/cram-pack` khớp 100% schema `CRAM_PACK_SPEC.md` (`schemaVersion: "1.0"`, `meta`, `strategy`, `clusters`, `questions`) để CramEngine gọi trực tiếp `POST /api/decks/import` hoặc lưu thành `backend/data/packs/<deck-id>.cram.json` mà không cần chuyển đổi lại.

---

## 10. Lộ trình chia nhỏ thực thi & Cổng kiểm thử sau mỗi bước (Milestones)

Mỗi bước dưới đây là một đơn vị nhỏ độc lập. **Chỉ chuyển sang bước tiếp theo khi toàn bộ kiểm thử của bước hiện tại đạt 100%.**

| Bước | Phạm vi triển khai | Cổng kiểm thử bắt buộc (Verification Gate) |
|---|---|---|
| **M1: Nền móng FastAPI & SQLite** | Cấu trúc `api/app/`, `config.py`, `errors.py`, `security.py`, `logging.py`, `/health/live`, `/health/ready`, SQLite schema + `Repository` + `FileStore`. | `pytest` kiểm tra health endpoints, xác thực `X-API-Key`, error envelope chuẩn, CRUD 3 bảng SQLite trên `:memory:` DB, và crash-recovery job lúc startup. |
| **M2: Ingestion & Structural Chunker** | `pdf_parser.py` (`pymupdf4llm`), `docx_parser.py` (giữ đúng thứ tự đoạn + bảng + merged cells), `ocr_fallback.py`, `chunker.py`, `mode_detector.py`, và nhóm route `/api/v1/documents/*`. | `pytest` kiểm tra parse file PDF thật & DOCX có bảng/heading; mock trang scan chỉ gọi OCR đúng trang thiếu text; test chunker giữ `heading_path` & không sót cuối file; test `POST /documents/ingest` qua `httpx.AsyncClient` (sửa triệt để lỗi `UploadFile`). |
| **M3: Async LLM Client & JobRunner** | `llm/client.py` (`google-genai` async + Pydantic `response_schema` + retry/timeout + semaphore + token usage) và `job_runner.py` cập nhật trạng thái vào SQLite. | `pytest` với mock `google-genai`: kiểm tra gọi song song nhiều request với `X-Gemini-Key` khác nhau không xung đột state; test retry khi gặp 429; test vòng đời job `queued → running → completed/failed`. |
| **M4: Map-Reduce Summary & Schema `CramPackV1`** | `schemas/cram_pack.py` (khớp 100% `CRAM_PACK_SPEC.md`), `summary_service.py`, `POST /jobs/summary`, `GET /jobs/{id}`. | `pytest` chạy Map-Reduce trên tài liệu dài giả lập (nhiều chương), kiểm chứng mọi chương đầu–giữa–cuối đều có mặt trong kết quả và token usage được ghi nhận đúng. |
| **M5: Pipeline `study_material` (>30 câu hiểu sâu)** | `study_pack_service.py` (Map → Clusters/Blueprint → Chunked 4-tier quiz gen → `dedup_validator.py` → Strategy) + `POST /jobs/cram-pack` (`mode="study_material"`). | `pytest` giả lập tài liệu nhiều chương sinh 60–100 câu: kiểm chứng vượt mốc 30 câu, phủ đều mọi chunk, có đủ 4 tầng tư duy, khử trùng lặp hoạt động, `lockOptionOrder` đúng, và pass `CramPackV1`. |
| **M6: Pipeline `question_bank`** | `bank_pack_service.py` (trích xuất nguyên văn + merge metadata theo batch không sửa câu gốc + clusters + `siblingIds` + strategy) + nối vào `POST /jobs/cram-pack` (`mode="question_bank"`). | `pytest` với mẫu ngân hàng đề: khẳng định 100% `stem`, `options`, `correctIndex` không bị biến đổi ở bước làm giàu; kiểm tra cảnh báo khi câu hỏi gốc thiếu đáp án; pass `CramPackV1`. |
| **M7: Giải thích sâu câu sai & Kiểm định tích hợp CramEngine** | `remediation_service.py` (BM25/keyword retriever cục bộ + giải thích sâu theo batch) + `POST /remediation/explain-wrong` + kiểm thử tương thích chéo với `QuizMaker/backend/src/packLoader.js` + `README.md` & `requirements.txt`. | `pytest` đầy đủ toàn suite (có và không có `doc_id`, batch giới hạn, lỗi 422); **Cross-check test:** đẩy JSON output từ `CramPackV1` qua chính hàm `normalizePack()` của `QuizMaker/backend/src/packLoader.js` bằng Node để chứng minh CramEngine đọc vào 0 lỗi. |

---

## 11. Các quyết định để mở cho bước lập kế hoạch chi tiết (Left to the Builder)

- Ngưỡng chính xác của `MIN_CHARS_PER_PAGE` (mặc định đề xuất `40`), kích thước chunk tối đa (đề xuất `2.200` từ), và ngưỡng Jaccard khử trùng lặp (đề xuất `0.82`) — có thể tinh chỉnh qua biến môi trường trong `config.py`.
- Lựa chọn thư viện async SQLite (`aiosqlite`) hoặc `sqlite3` bọc `asyncio.to_thread` miễn tuân thủ hợp đồng bất đồng bộ của `Repository`.
- Hình thức chi tiết của prompt tiếng Việt trong `app/llm/prompts/` miễn tuân thủ schema đầu ra Pydantic và các ràng buộc nghiệp vụ ở Mục 7.
- Quy ước port chạy local mặc định đề xuất là `8000` (tách biệt với port `3001` của CramEngine backend và `5173` của CramEngine frontend).
