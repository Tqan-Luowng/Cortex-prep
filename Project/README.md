<div align="center">
  <img src="logo.jpg" alt="AI Smart Tutor Logo" width="120" />
  <h1>AI Smart Tutor</h1>
  <p><strong>Hệ thống Trợ giảng Thông minh — Powered by Google Gemini AI</strong></p>

  <p>
    <img src="https://img.shields.io/badge/Python-3.10+-blue?logo=python&logoColor=white" />
    <img src="https://img.shields.io/badge/Streamlit-1.35+-FF4B4B?logo=streamlit&logoColor=white" />
    <img src="https://img.shields.io/badge/Google_Gemini-API-4285F4?logo=google&logoColor=white" />
    <img src="https://img.shields.io/badge/License-MIT-green" />
  </p>

  <p>
    <a href="#-tinh-nang">Tính năng</a> •
    <a href="#-cai-dat">Cài đặt</a> •
    <a href="#-cau-truc-du-an">Cấu trúc</a> •
    <a href="#-cong-nghe">Công nghệ</a>
  </p>
</div>

---

## Giới thiệu

**AI Smart Tutor** là ứng dụng trợ giảng thông minh, giúp người học chủ động ôn tập và kiểm tra kiến thức từ chính tài liệu của mình. Thay vì đọc tài liệu thụ động, người dùng có thể tương tác trực tiếp với nội dung thông qua hệ thống AI.

> **Ý tưởng cốt lõi:** Upload tài liệu lên → AI đọc hiểu → Trả lời câu hỏi, tạo đề thi, phân tích điểm yếu của bạn — tất cả dựa trên nội dung tài liệu của chính bạn.

---

## Tính năng

| Tính năng | Mô tả |
|-----------|-------|
| 📋 **Tóm tắt tự động** | AI đọc tài liệu và tạo bản tóm tắt có cấu trúc: chủ đề, các mục chính, mục tiêu học tập |
| 💬 **Hỏi đáp Q&A (RAG)** | Đặt câu hỏi, AI trả lời dựa trên nội dung tài liệu — không bịa đặt thông tin |
| 📝 **Tạo đề trắc nghiệm** | Tự động tạo 3–30 câu hỏi với 3 mức độ khó (Dễ / Trung bình / Khó) |
| 📊 **Phân tích học lực** | Sau khi làm bài, AI phân tích điểm mạnh, điểm yếu và đề xuất lộ trình ôn tập cá nhân hóa |
| 🔑 **Lưu API Key tự động** | Nhập API Key một lần duy nhất, ứng dụng tự nhớ cho các lần sau |

---

## Cài đặt

### Yêu cầu hệ thống

- Python **3.10+**
- Google Gemini API Key — miễn phí tại [Google AI Studio](https://aistudio.google.com/)

### Bước 1: Clone repository

```bash
git clone https://github.com/your-username/smart_ai_tutor.git
cd smart_ai_tutor/Project
```

### Bước 2: Cài dependencies

```bash
pip install -r requirements.txt
```

### Bước 3: Chạy ứng dụng

```bash
streamlit run app.py
```

Mở trình duyệt tại: **http://localhost:8501**

### Bước 4: Nhập API Key

Lần đầu mở app → nhập Gemini API Key vào ô sidebar bên trái → ứng dụng tự lưu, **lần sau không cần nhập lại**.

---

## Cấu trúc dự án

```
Project/
├── app.py                  # Giao diện chính (Streamlit)
├── api_server.py           # REST API server (FastAPI) — cho AI agents
├── requirements.txt        # Danh sách thư viện
├── logo.jpg                # Logo ứng dụng
├── .env                    # API Key đã lưu (tự sinh, không commit)
└── utils/
    ├── ai_helper.py        # Logic gọi Google Gemini API
    └── document_parser.py  # Trích xuất văn bản từ PDF/DOCX
```

---

## Công nghệ sử dụng

| Thành phần | Công nghệ | Vai trò |
|------------|-----------|---------|
| **Frontend** | [Streamlit](https://streamlit.io/) | Giao diện web |
| **AI Model** | [Google Gemini 2.5 Flash](https://ai.google.dev/) | Xử lý ngôn ngữ tự nhiên |
| **PDF Parser** | [pypdf](https://pypdf.readthedocs.io/) | Đọc file PDF |
| **DOCX Parser** | [python-docx](https://python-docx.readthedocs.io/) | Đọc file Word |
| **Biểu đồ** | [Plotly](https://plotly.com/) | Radar chart năng lực |
| **API Server** | [FastAPI](https://fastapi.tiangolo.com/) | REST API cho AI agents |

---

## Kiến trúc hệ thống

```
┌─────────────────────────────────────────┐
│           NGƯỜI DÙNG (Browser)          │
└──────────────┬──────────────────────────┘
               │
┌──────────────▼──────────────────────────┐
│         app.py  (Streamlit UI)          │
│  Tab 1: Tóm tắt & Q&A                  │
│  Tab 2: Trắc nghiệm                    │
│  Tab 3: Phân tích học lực              │
└──────┬───────────────────┬──────────────┘
       │                   │
┌──────▼──────┐    ┌───────▼────────────┐
│ document_   │    │   ai_helper.py     │
│ parser.py   │    │                    │
│             │    │ generate_summary() │
│ parse_pdf() │    │ answer_question()  │
│parse_docx() │    │ generate_quiz()    │
└─────────────┘    │ analyze_perform()  │
                   └────────┬───────────┘
                            │
                ┌───────────▼───────────┐
                │   Google Gemini API   │
                │  (gemini-2.5-flash)   │
                └───────────────────────┘
```

---

## Kỹ thuật nổi bật

### RAG (Retrieval-Augmented Generation)

Nội dung tài liệu được đưa vào prompt cùng câu hỏi, AI trả lời **dựa trên tài liệu thực tế**, không hallucinate.

```python
prompt = f"""
TÀI LIỆU HỌC TẬP: {document_text[:120000]}
LỊCH SỬ TRÒ CHUYỆN: {chat_history[-6:]}
CÂU HỎI: {user_question}
"""
```

### JSON-forced Quiz Generation

Dùng `response_mime_type="application/json"` để ép Gemini trả về JSON thuần — không cần regex hay string cleaning.

```python
response = model.generate_content(
    prompt,
    generation_config=genai.GenerationConfig(
        response_mime_type="application/json"
    )
)
quiz_data = json.loads(response.text)
```

### Persistent API Key Storage

API Key được lưu vào file `.env` local — mở app lần sau không cần nhập lại.

```python
def save_api_key_to_file(api_key: str):
    ENV_FILE.write_text(f'GEMINI_API_KEY="{api_key}"\n', encoding="utf-8")

def load_api_key_from_file() -> str:
    # Tự động đọc key khi app khởi động
    ...
```

---

## API Server (cho AI Agents)

Ngoài giao diện web, dự án cung cấp **REST API** để các AI Agent tích hợp:

```bash
pip install fastapi uvicorn python-multipart
python api_server.py
# Docs: http://localhost:8000/docs
```

| Endpoint | Method | Chức năng |
|----------|--------|-----------|
| `/` | GET | Health check |
| `/summarize` | POST | Tóm tắt file PDF/DOCX |
| `/ask` | POST | Hỏi đáp Q&A |
| `/quiz` | POST | Tạo đề trắc nghiệm |
| `/analyze` | POST | Phân tích kết quả bài làm |

---

## Định dạng file hỗ trợ

| Định dạng | Hỗ trợ | Ghi chú |
|-----------|--------|---------|
| `.pdf` | ✅ | Kể cả PDF nhiều trang |
| `.docx` | ✅ | Word 2007 trở lên |
| `.doc` | ⚠️ | Fallback sang Gemini Vision OCR |
| Ảnh scan | ✅ | Qua Gemini Vision OCR |

---

## Biến môi trường

| Biến | Mô tả | Bắt buộc |
|------|-------|----------|
| `GEMINI_API_KEY` | Google Gemini API Key | ✅ |

> **Bảo mật:** File `.env` được thêm vào `.gitignore` — không bao giờ commit API Key lên GitHub.

---

## Đóng góp

Mọi đóng góp đều được chào đón!

1. Fork repository
2. Tạo branch mới: `git checkout -b feature/ten-tinh-nang`
3. Commit: `git commit -m 'Add: mô tả tính năng'`
4. Push: `git push origin feature/ten-tinh-nang`
5. Tạo Pull Request

---

## License

MIT License — xem file [LICENSE](LICENSE) để biết thêm chi tiết.

---

<div align="center">
  <p>Phát triển bởi <strong>Trung Quân</strong> — 2026</p>
  <p>
    <a href="https://aistudio.google.com/">Google AI Studio</a> •
    <a href="https://streamlit.io/">Streamlit</a> •
    <a href="https://ai.google.dev/">Google Gemini</a>
  </p>
</div>
