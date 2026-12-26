"""
API Server cho AI Smart Tutor
Chạy song song với Streamlit app, cung cấp REST API để các AI Agent gọi.
Chạy lệnh: python api_server.py
Sau đó truy cập: http://localhost:8000/docs để xem tài liệu API
"""

from fastapi import FastAPI, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
import uvicorn
import os
import sys

# Thêm thư mục gốc vào Python path để import utils
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

import utils.document_parser as parser
import utils.ai_helper as ai

# ============================================================
# Khởi tạo FastAPI app
# ============================================================
app = FastAPI(
    title="AI Smart Tutor API",
    description="API cho phép AI Agent (Claude, Open WebUI...) dùng chức năng của AI Smart Tutor",
    version="1.0.0"
)

# Cho phép Open WebUI và các client khác gọi API (CORS)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Đọc API Key từ biến môi trường
GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "")


def _setup_ai(api_key: str = ""):
    """Thiết lập Gemini API Key - ưu tiên key truyền vào, fallback sang env"""
    key = api_key or GEMINI_KEY
    if not key:
        raise ValueError("Cần cung cấp GEMINI_API_KEY")
    ai.setup_gemini_client(key)


# ============================================================
# ENDPOINT 1: Kiểm tra server còn sống không
# ============================================================
@app.get("/")
def health_check():
    return {
        "status": "running",
        "service": "AI Smart Tutor API",
        "endpoints": ["/summarize", "/ask", "/quiz", "/analyze"]
    }


# ============================================================
# ENDPOINT 2: Tóm tắt tài liệu
# Nhận file PDF/DOCX, trả về bản tóm tắt Markdown
# ============================================================
@app.post("/summarize")
async def summarize_document(
    file: UploadFile = File(...),
    api_key: str = Form(default="")
):
    """
    Upload file PDF hoặc DOCX → nhận bản tóm tắt từ AI
    """
    try:
        _setup_ai(api_key)

        # Trích xuất văn bản từ file
        extracted_text = parser.extract_text(file)

        if not extracted_text.strip():
            return {"error": "Không trích xuất được văn bản từ file này"}

        # Tạo tóm tắt bằng AI
        summary = ai.generate_summary(extracted_text)

        return {
            "success": True,
            "document_name": file.filename,
            "char_count": len(extracted_text),
            "summary": summary,
            "document_text": extracted_text  # Trả về để dùng cho /ask và /quiz
        }

    except Exception as e:
        return {"success": False, "error": str(e)}


# ============================================================
# ENDPOINT 3: Hỏi đáp theo nội dung tài liệu (RAG)
# ============================================================
@app.post("/ask")
async def ask_question(
    document_text: str = Form(...),
    question: str = Form(...),
    api_key: str = Form(default="")
):
    """
    Đặt câu hỏi về nội dung tài liệu → nhận câu trả lời từ AI
    """
    try:
        _setup_ai(api_key)
        answer = ai.answer_question(document_text, [], question)
        return {
            "success": True,
            "question": question,
            "answer": answer
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


# ============================================================
# ENDPOINT 4: Tạo đề trắc nghiệm
# ============================================================
@app.post("/quiz")
async def generate_quiz(
    document_text: str = Form(...),
    num_questions: int = Form(default=5),
    difficulty: str = Form(default="Trung bình"),
    api_key: str = Form(default="")
):
    """
    Tạo bộ câu hỏi trắc nghiệm từ nội dung tài liệu
    difficulty: 'Dễ' | 'Trung bình' | 'Khó'
    """
    try:
        _setup_ai(api_key)
        questions = ai.generate_quiz(document_text, num_questions, difficulty)
        return {
            "success": True,
            "num_questions": len(questions),
            "difficulty": difficulty,
            "questions": questions
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


# ============================================================
# ENDPOINT 5: Phân tích kết quả làm bài
# ============================================================
@app.post("/analyze")
async def analyze_results(
    quiz_json: str = Form(...),    # JSON string của quiz_data
    answers_json: str = Form(...), # JSON string của user_answers
    api_key: str = Form(default="")
):
    """
    Phân tích kết quả bài làm → báo cáo điểm mạnh/yếu + lộ trình ôn tập
    """
    try:
        import json
        _setup_ai(api_key)

        quiz_data = json.loads(quiz_json)
        user_answers = json.loads(answers_json)

        report = ai.analyze_performance(quiz_data, user_answers)
        return {
            "success": True,
            "report": report
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


# ============================================================
# Chạy server
# ============================================================
if __name__ == "__main__":
    print("=" * 50)
    print("AI Smart Tutor API Server đang khởi động...")
    print("API docs: http://localhost:8000/docs")
    print("=" * 50)

    # Kiểm tra API Key
    if not GEMINI_KEY:
        print("⚠️  CẢNH BÁO: Chưa có GEMINI_API_KEY trong biến môi trường")
        print("   Bạn cần truyền api_key vào từng request, hoặc:")
        print("   set GEMINI_API_KEY=your_key_here  (Windows)")

    uvicorn.run(app, host="0.0.0.0", port=8000, reload=False)
