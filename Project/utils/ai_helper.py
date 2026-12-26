# =============================================================================
# MODULE: ai_helper.py
# MỤC ĐÍCH: Đóng gói toàn bộ logic giao tiếp với Google Gemini AI API.
#           Cung cấp 5 chức năng AI chính: tóm tắt, hỏi đáp, tạo quiz,
#           phân tích học lực, và OCR ảnh/tài liệu scan.
# KIẾN THỨC SỬ DỤNG:
#   - API Integration: kết nối và sử dụng dịch vụ AI của Google (RESTful API qua SDK)
#   - RAG (Retrieval-Augmented Generation): bổ sung tài liệu vào prompt để AI trả lời
#   - Prompt Engineering: thiết kế lời nhắc (prompt) để định hướng hành vi AI
#   - JSON Serialization/Deserialization: chuyển đổi giữa dict/list Python và chuỗi JSON
#   - Global State Pattern: biến toàn cục lưu model đang dùng
#   - Type Hints: khai báo kiểu dữ liệu tham số và giá trị trả về
#   - Exception Handling: bắt lỗi API và trả về thông báo thân thiện
# =============================================================================

# os: thư viện chuẩn để đọc biến môi trường hệ thống (như API Key từ .env)
import os

# json: thư viện chuẩn Python để xử lý định dạng JSON
# json.loads(): chuỗi JSON → Python object (dict/list)
# json.dumps(): Python object → chuỗi JSON
import json

# google.generativeai: SDK chính thức của Google để tương tác với Gemini API
# Được cài qua: pip install google-generativeai
# Quy ước đặt tên "genai" là alias ngắn gọn, được dùng phổ biến trong tài liệu Google
import google.generativeai as genai


# =============================================================================
# BIẾN TOÀN CỤC (Global Variable)
# Lưu tên model AI đang được chọn, dùng chung cho toàn bộ module
# Kỹ thuật: Global State - chia sẻ trạng thái giữa các hàm trong module
# Giá trị mặc định: gemini-2.5-flash (nhanh, phù hợp đa số tác vụ)
# =============================================================================
_current_model = "gemini-2.5-flash"


# =============================================================================
# HÀM: setup_gemini_client
# NHIỆM VỤ: Xác thực API Key với Google AI, thiết lập kết nối cho phiên làm việc
# KIẾN THỨC: API Authentication, Input Validation
# =============================================================================
def setup_gemini_client(api_key: str):
    """
    Cấu hình Gemini API Key cho toàn bộ SDK.

    Sau khi gọi hàm này, tất cả các request đến Gemini API trong phiên này
    sẽ tự động đính kèm API Key đã cấu hình.

    Tham số:
        api_key (str): Khóa API lấy từ Google AI Studio
    Ném ra:
        ValueError nếu api_key rỗng hoặc None
    """
    # Input Validation: kiểm tra đầu vào trước khi xử lý
    # Kỹ thuật: Truthy/Falsy check - chuỗi rỗng ("") và None đều là False
    if not api_key:
        raise ValueError("Vui lòng cung cấp Gemini API Key.")

    # genai.configure(): hàm thiết lập cấu hình toàn cục của SDK
    # Lưu API Key vào bộ nhớ thư viện → mọi request sau đều dùng key này
    # Tương tự như "đăng nhập" vào dịch vụ Google AI
    genai.configure(api_key=api_key)


# =============================================================================
# HÀM: set_model / get_current_model
# NHIỆM VỤ: Cho phép thay đổi model AI ngay trong lúc chạy (runtime)
# KIẾN THỨC: Global Variable, Getter/Setter Pattern
# =============================================================================
def set_model(model_name: str):
    """
    Cập nhật model Gemini đang được sử dụng.
    Thay đổi có hiệu lực ngay với tất cả các lần gọi API tiếp theo.
    """
    global _current_model   # Khai báo sử dụng biến toàn cục (Global Variable)
                             # Nếu không có từ khóa "global", Python tạo biến local mới
    _current_model = model_name


def get_current_model() -> str:
    """Trả về tên model AI đang được sử dụng."""
    return _current_model


# =============================================================================
# HÀM NỘI BỘ: _get_model_instance  (Private Helper)
# NHIỆM VỤ: Tạo instance model Gemini từ tên model đang được chọn
# Quy ước: tên bắt đầu bằng "_" → hàm nội bộ, không gọi từ bên ngoài module
# =============================================================================
def _get_model_instance():
    """
    Tạo và trả về instance của GenerativeModel.
    Hàm nội bộ (private helper) - chỉ dùng trong module này.
    """
    # GenerativeModel: class đại diện cho một model Gemini cụ thể
    # Mỗi lần gọi tạo một instance mới với model name hiện tại
    return genai.GenerativeModel(_current_model)


# =============================================================================
# HÀM: generate_summary
# NHIỆM VỤ: Gửi nội dung tài liệu cho AI và nhận lại bản tóm tắt
# KIẾN THỨC:
#   - Prompt Engineering: thiết kế prompt có cấu trúc rõ ràng
#   - String truncation: cắt văn bản dài để tránh vượt token limit
#   - f-string (Formatted String Literal): nhúng biến vào chuỗi
# =============================================================================
def generate_summary(document_text: str) -> str:
    """
    Tạo bản tóm tắt tổng quan của tài liệu học tập bằng Gemini AI.

    Tham số:
        document_text (str): Toàn bộ nội dung văn bản tài liệu
    Trả về:
        Chuỗi Markdown chứa tóm tắt (chủ đề, các mục, mục tiêu học tập)
        Trả về thông báo lỗi nếu không tạo được (không ném exception)
    """
    try:
        # String Slicing (cắt chuỗi): lấy 50.000 ký tự đầu tiên
        # Cú pháp: chuỗi[start:end] - bỏ qua start=0 → viết tắt là [:50000]
        # Lý do cắt tại 50.000:
        #   - Tóm tắt không cần toàn bộ tài liệu; nội dung chính ở phần đầu
        #   - Giảm số token gửi đi → tiết kiệm quota API và tăng tốc phản hồi
        #   - ~50.000 ký tự tiếng Việt ≈ khoảng 30-50 trang tài liệu thông thường
        truncated_text = document_text[:50000]

        # PROMPT ENGINEERING: Thiết kế lời nhắc có cấu trúc
        # Các thành phần của một prompt tốt:
        #   1. Định nghĩa vai trò cho AI ("Bạn là trợ giảng chuyên nghiệp")
        #   2. Nhiệm vụ cụ thể với danh sách đánh số
        #   3. Yêu cầu định dạng output ("Markdown", "tiếng Việt")
        #   4. Dữ liệu đầu vào (nội dung tài liệu)
        # f-string với triple quotes (""" """): cho phép viết chuỗi nhiều dòng
        # có nhúng biến → gọi là Multi-line f-string
        prompt = f"""
Bạn là một trợ giảng chuyên nghiệp. Hãy đọc tài liệu học tập dưới đây và viết một bản tóm tắt tổng quan:
1. **Chủ đề chính**: Tài liệu này nói về cái gì?
2. **Các chương/Mục chính**: Liệt kê các phần kiến thức cốt lõi được đề cập dưới dạng danh sách gạch đầu dòng.
3. **Mục tiêu học tập**: Người học sẽ đạt được gì sau khi nghiên cứu tài liệu này?

YÊU CẦU: Viết bằng tiếng Việt, ngắn gọn, súc tích, định dạng Markdown rõ ràng, trực quan.

TÀI LIỆU:
{truncated_text}
"""
        # Tạo instance model và gọi API
        model = _get_model_instance()
        # generate_content(): gửi prompt đến Gemini API và nhận phản hồi
        # Đây là lời gọi đồng bộ (synchronous) - chương trình chờ đến khi có kết quả
        response = model.generate_content(prompt)

        # response.text: thuộc tính chứa nội dung văn bản trong phản hồi
        return response.text

    except Exception as e:
        # Không ném exception ra ngoài - trả về chuỗi thông báo lỗi
        # Lý do: hàm này không bắt buộc - nếu thất bại, app vẫn chạy được
        return f"Không thể tạo tóm tắt tự động. Lỗi: {str(e)}"


# =============================================================================
# HÀM: answer_question
# NHIỆM VỤ: Trả lời câu hỏi của người học dựa trên nội dung tài liệu
# KIẾN THỨC:
#   - RAG (Retrieval-Augmented Generation): kỹ thuật cốt lõi
#     → Thay vì hỏi AI thuần túy, đưa tài liệu vào prompt để AI "tham khảo"
#     → Giảm hallucination (AI bịa thông tin), tăng độ chính xác
#   - Sliding Window Context: chỉ giữ lại N tin nhắn gần nhất
#   - List Slicing: chat_history[-6:] lấy 6 phần tử cuối của list
# =============================================================================
def answer_question(document_text: str, chat_history: list, user_question: str) -> str:
    """
    Trả lời câu hỏi người học theo kỹ thuật RAG (Retrieval-Augmented Generation).

    Ghép 3 nguồn thông tin vào một prompt: tài liệu + lịch sử chat + câu hỏi mới.
    AI trả lời DỰA TRÊN tài liệu → chính xác, tránh bịa đặt.

    Tham số:
        document_text (str): Toàn bộ nội dung văn bản tài liệu
        chat_history (list): Lịch sử hội thoại - list các dict {"role": ..., "content": ...}
        user_question (str): Câu hỏi mới từ người dùng
    Trả về:
        Chuỗi Markdown là câu trả lời của AI
    """
    try:
        # Cắt tài liệu tại 120.000 ký tự - lớn hơn generate_summary vì Q&A
        # cần đọc chi tiết hơn, không chỉ nội dung tổng quan
        # Gemini Flash hỗ trợ ~1 triệu token nên 120k ký tự rất an toàn
        context_text = document_text[:120000]

        # XỬ LÝ LỊCH SỬ CHAT với Sliding Window:
        # chat_history[-6:]: List Slicing lấy 6 phần tử cuối cùng
        # Kỹ thuật: Sliding Window - chỉ giữ "cửa sổ" N tin nhắn gần nhất
        # Lý do không lấy toàn bộ history:
        #   - Giới hạn kích thước prompt (token limit)
        #   - Tin nhắn cũ ít liên quan hơn → giảm nhiễu
        #   - Tiết kiệm chi phí API (tính theo số token)
        formatted_history = ""
        for message in chat_history[-6:]:
            # Toán tử điều kiện (Conditional Expression / Ternary Operator)
            # Cú pháp: giá_trị_true if điều_kiện else giá_trị_false
            # Ngắn gọn hơn so với if/else thông thường
            role = "Người học" if message["role"] == "user" else "Trợ giảng"
            formatted_history += f"{role}: {message['content']}\n"

        # PROMPT CẤU TRÚC 3 PHẦN - Kỹ thuật RAG:
        # [Vai trò AI] → [Tài liệu tham khảo] → [Ngữ cảnh hội thoại] → [Câu hỏi]
        prompt = f"""
Bạn là một Trợ giảng thông minh, tận tâm và chuyên nghiệp.
Nhiệm vụ của bạn là hỗ trợ người học học tập và ôn thi dựa trên nội dung TÀI LIỆU HỌC TẬP bên dưới.

Hãy tuân thủ các quy tắc sau:
1. Trả lời câu hỏi một cách chính xác, trực tiếp, dễ hiểu và mang tính giáo dục sư phạm cao.
2. Dựa chủ yếu vào thông tin trong TÀI LIỆU HỌC TẬP. Nếu thông tin không có trong tài liệu, hãy thông báo lịch sự cho người học biết, sau đó bạn VẪN CÓ THỂ giải thích mở rộng thêm dựa trên kiến thức chung ngoài đời để giúp họ hiểu sâu hơn (ghi rõ đây là phần giải thích thêm bên ngoài tài liệu).
3. Sử dụng các định dạng Markdown như in đậm, danh sách gạch đầu dòng hoặc khối mã (code block) để câu trả lời trực quan hơn.

TÀI LIỆU HỌC TẬP:
{context_text}

LỊCH SỬ TRÒ CHUYỆN GẦN ĐÂY:
{formatted_history}

CÂU HỎI MỚI CỦA NGƯỜI HỌC:
{user_question}
"""
        model = _get_model_instance()
        response = model.generate_content(prompt)
        return response.text

    except Exception as e:
        return f"Đã xảy ra lỗi trong quá trình xử lý câu trả lời: {str(e)}"


# =============================================================================
# HÀM: generate_quiz
# NHIỆM VỤ: Yêu cầu AI tạo bộ câu hỏi trắc nghiệm dưới dạng JSON chuẩn
# KIẾN THỨC:
#   - JSON-forced Output: ép AI trả về JSON thuần với response_mime_type
#   - JSON Parsing: json.loads() chuyển chuỗi JSON thành list Python
#   - Type Checking: isinstance() kiểm tra kiểu dữ liệu
#   - Defensive Programming: kiểm tra và xử lý nhiều trường hợp output từ AI
# =============================================================================
def generate_quiz(document_text: str, num_questions: int = 5, difficulty: str = "Trung bình") -> list:
    """
    Tạo bộ câu hỏi trắc nghiệm dựa trên tài liệu, trả về dạng Python list.

    Dùng kỹ thuật JSON-forced output để đảm bảo AI trả về đúng định dạng.

    Tham số:
        document_text (str): Nội dung tài liệu
        num_questions (int): Số câu hỏi cần tạo (3-30), mặc định 5
        difficulty (str): Mức độ khó - "Dễ" / "Trung bình" / "Khó"
    Trả về:
        list[dict] - Danh sách câu hỏi, mỗi câu là một dict với các key:
            question, options (list 4 phần tử), correct_index (0-3),
            explanation, category
    Ném ra:
        ValueError nếu không tạo được hoặc JSON không hợp lệ
    """
    try:
        # Cắt tài liệu tại 80.000 ký tự - đủ để AI hiểu toàn bộ nội dung
        # và tạo câu hỏi phân tán đều các chủ đề
        context_text = document_text[:80000]

        # PROMPT ENGINEERING CHO JSON OUTPUT:
        # Cung cấp "JSON schema" (mẫu cấu trúc) trong prompt để AI biết định dạng cần tạo
        # {{...}} trong f-string: cặp {{ }} được ký tự { } thực trong output
        # (vì f-string dùng {} cho biến, cần {{}} để thoát ký tự ngoặc nhọn thật)
        prompt = f"""
Nhiệm vụ của bạn là tạo ra một bộ câu hỏi trắc nghiệm khách quan gồm chính xác {num_questions} câu hỏi dựa trên tài liệu học tập sau đây.
Mức độ khó của câu hỏi: {difficulty} (Dễ / Trung bình / Khó).

TÀI LIỆU HỌC TẬP:
{context_text}

YÊU CẦU ĐẶC BIỆT (BẮT BUỘC):
1. Tạo đúng {num_questions} câu hỏi trắc nghiệm.
2. Mỗi câu hỏi phải có đúng 4 phương án lựa chọn trong mảng 'options'.
3. Chỉ định chính xác chỉ số đáp án đúng 'correct_index' từ 0 đến 3 (tương ứng với vị trí phương án đúng trong mảng 'options').
4. Viết phần giải thích 'explanation' chi tiết, chỉ rõ phần kiến thức nào trong tài liệu chứng minh cho đáp án đó.
5. Mỗi câu hỏi phải thuộc về một chủ đề cụ thể 'category' trích xuất từ tài liệu. Điều này quan trọng để phân tích điểm mạnh/yếu của học viên.
6. Kết quả trả về phải là một chuỗi JSON hợp lệ dạng mảng:
[
  {{
    "question": "Nội dung câu hỏi trắc nghiệm?",
    "options": ["Phương án A", "Phương án B", "Phương án C", "Phương án D"],
    "correct_index": 0,
    "explanation": "Giải thích chi tiết lý do đáp án A đúng dựa trên tài liệu...",
    "category": "Tên chủ đề kiến thức"
  }}
]
"""
        model = _get_model_instance()

        # TÍNH NĂNG ĐẶC BIỆT: JSON-forced Output
        # response_mime_type="application/json" → ép Gemini trả về JSON THUẦN
        # Không có tùy chọn này, AI có thể trả về: "Đây là JSON: ```json...```"
        # → gây lỗi khi json.loads() vì có text thừa bao quanh
        # GenerationConfig: lớp cấu hình kiểm soát hành vi sinh văn bản của model
        response = model.generate_content(
            prompt,
            generation_config=genai.GenerationConfig(
                response_mime_type="application/json"  # Bắt buộc AI trả về JSON thuần túy
            )
        )

        # JSON DESERIALIZATION: chuyển chuỗi JSON → Python object
        # json.loads(): "loads" = "load string"
        # Nếu chuỗi không phải JSON hợp lệ → ném json.JSONDecodeError
        quiz_data = json.loads(response.text)

        # DEFENSIVE PROGRAMMING: kiểm tra kiểu dữ liệu trả về
        # isinstance(obj, type): kiểm tra obj có phải kiểu type không
        # AI thỉnh thoảng bọc list trong dict: {"questions": [...]}
        # thay vì trả trực tiếp [...]
        if not isinstance(quiz_data, list):
            if isinstance(quiz_data, dict) and "questions" in quiz_data:
                # Unwrap: lấy list từ bên trong dict
                quiz_data = quiz_data["questions"]
            else:
                raise ValueError("Định dạng JSON trả về không phải dạng mảng câu hỏi.")

        return quiz_data

    except Exception as e:
        # Ném exception ra ngoài để app.py có thể bắt và hiển thị st.error()
        raise ValueError(f"Không thể tự động tạo Quiz trắc nghiệm. Lỗi: {str(e)}")


# =============================================================================
# HÀM: analyze_performance
# NHIỆM VỤ: Phân tích kết quả làm bài, tạo báo cáo năng lực cá nhân hóa
# KIẾN THỨC:
#   - Data Aggregation: tổng hợp dữ liệu từ nhiều nguồn
#   - JSON Serialization: json.dumps() chuyển Python object → chuỗi JSON
#   - ensure_ascii=False: giữ nguyên ký tự Unicode (tiếng Việt)
#   - Conditional Expression: toán tử if/else một dòng
# =============================================================================
def analyze_performance(quiz_data: list, user_answers: dict) -> str:
    """
    Phân tích kết quả bài làm và tạo báo cáo học lực cá nhân hóa bằng AI.

    Tham số:
        quiz_data (list): Danh sách câu hỏi từ generate_quiz()
        user_answers (dict): Đáp án người dùng chọn - {str(index): int(answer_index)}
                             Ví dụ: {"0": 2, "1": 0, "3": 3}
    Trả về:
        Chuỗi Markdown là báo cáo phân tích chi tiết (điểm mạnh, yếu, lộ trình)
    """
    try:
        # DATA AGGREGATION: tổng hợp kết quả từng câu thành danh sách chi tiết
        # enumerate(quiz_data): lặp với cả index (i) lẫn giá trị (q)
        summary_details = []
        for i, q in enumerate(quiz_data):
            # Chuyển index integer → string vì user_answers dùng string key
            # Lý do: JSON chỉ hỗ trợ string key, Streamlit widget key cũng là string
            q_index = str(i)

            # dict.get(key): lấy giá trị theo key, trả về None nếu không tìm thấy
            # An toàn hơn dict[key] vì không ném KeyError khi key không tồn tại
            selected_idx = user_answers.get(q_index)

            # So sánh đáp án người dùng với đáp án đúng
            is_correct = (selected_idx == q['correct_index'])

            # Conditional Expression (Ternary Operator):
            # Lấy text đáp án người dùng chọn, hoặc "Không trả lời" nếu bỏ qua
            selected_text = q['options'][selected_idx] if selected_idx is not None else "Không trả lời"
            correct_text = q['options'][q['correct_index']]

            # Thêm dict kết quả của câu này vào list tổng hợp
            summary_details.append({
                "num": i + 1,                        # Số thứ tự câu (bắt đầu từ 1)
                "question": q['question'],
                "category": q['category'],
                "user_selected": selected_text,
                "correct_answer": correct_text,
                "result": "Đúng" if is_correct else "Sai",  # Conditional Expression
                "explanation": q['explanation']
            })

        # JSON SERIALIZATION: chuyển list Python → chuỗi JSON để nhúng vào prompt
        # ensure_ascii=False: giữ nguyên ký tự tiếng Việt (không chuyển sang \uXXXX)
        # indent=2: định dạng JSON dễ đọc (thụt lề 2 space)
        summary_json = json.dumps(summary_details, ensure_ascii=False, indent=2)

        # PROMPT ENGINEERING CHO PHÂN TÍCH HỌC LỰC:
        # Cung cấp dữ liệu JSON đã tổng hợp → AI phân tích và viết báo cáo
        prompt = f"""
Bạn là một Chuyên gia Đánh giá Giáo dục & Định hướng Học tập bằng Trí tuệ Nhân tạo.
Hãy phân tích kết quả làm bài trắc nghiệm của học viên dưới đây và viết một báo cáo phân tích chi tiết, mang tính sư phạm và truyền cảm hứng cao.

DỮ LIỆU BÀI LÀM CỦA HỌC VIÊN:
{summary_json}

YÊU CẦU BÁO CÁO PHÂN TÍCH (VIẾT DƯỚI DẠNG MARKDOWN CHUYÊN NGHIỆP):
1. **Đánh giá tổng quan**: Phân tích tỷ lệ trả lời đúng, nhận xét sơ bộ về kết quả.
2. **Phân tích điểm mạnh (Strengths)**:
   - Chỉ ra các chủ đề kiến thức (categories) mà học viên làm tốt.
   - Giải thích học viên đã nắm vững những khái niệm/kỹ năng nào.
3. **Phân tích điểm yếu & Lỗ hổng kiến thức (Weaknesses)**:
   - Chỉ ra các chủ đề kiến thức (categories) mà học viên trả lời sai.
   - Giải thích lỗ hổng kiến thức tiềm ẩn ở đây là gì.
4. **Lộ trình ôn tập & Khuyến nghị học tập cá nhân hóa**:
   - Gợi ý lộ trình từng bước (Step-by-step) để học viên ôn tập lại hiệu quả.
   - Đưa ra các phương pháp học tập cụ thể phù hợp với phần học viên còn yếu.
5. **Lời khuyên truyền cảm hứng**: Lời khích lệ ngắn gọn để duy trì động lực học tập.

Lưu ý: Viết bằng tiếng Việt, trình bày trực quan, sinh động (sử dụng emoji, bảng biểu nếu cần thiết), tránh chung chung.
"""
        model = _get_model_instance()
        response = model.generate_content(prompt)
        return response.text

    except Exception as e:
        # Trả về thông báo lỗi, không ném exception
        return f"Không thể tạo báo cáo phân tích năng lực học tập. Lỗi: {str(e)}"


# =============================================================================
# HÀM: extract_text_with_gemini
# NHIỆM VỤ: OCR (nhận dạng chữ) từ ảnh scan hoặc file .doc cũ bằng Gemini Vision
# KIẾN THỨC:
#   - Gemini File API: upload file tạm lên Google để AI đọc trực tiếp
#   - Multimodal AI: Gemini có thể xử lý cả văn bản lẫn hình ảnh/file
#   - Resource cleanup: xóa file sau khi dùng (tránh lãng phí quota storage)
#   - try/finally: đảm bảo cleanup luôn được thực hiện dù có lỗi hay không
# =============================================================================
def extract_text_with_gemini(file_bytes: bytes, file_suffix: str) -> str:
    """
    Dùng Gemini Vision để OCR (đọc chữ) từ ảnh scan hoặc file không hỗ trợ.

    Kỹ thuật: Upload file lên Gemini File API → AI đọc trực tiếp → Trích xuất text.
    Đây là "Fallback" khi các parser thông thường (pypdf/python-docx) thất bại.

    Tham số:
        file_bytes (bytes): Nội dung file dạng bytes
        file_suffix (str): Phần mở rộng file, ví dụ ".jpg", ".doc"
    Trả về:
        Chuỗi văn bản đã được nhận dạng từ file ảnh/scan
    """
    import tempfile    # Tạo file tạm thời trên đĩa cứng
    import time        # Dùng time.sleep() để chờ file được xử lý

    uploaded_file_ref = None    # Tham chiếu đến file đã upload lên Gemini

    try:
        # Tạo file tạm thời để lưu bytes ra đĩa trước khi upload
        # suffix=file_suffix: đặt đuôi file đúng để Gemini nhận biết định dạng
        # delete=False: không xóa ngay khi đóng (cần giữ để upload)
        with tempfile.NamedTemporaryFile(suffix=file_suffix, delete=False) as tmp:
            tmp.write(file_bytes)      # Ghi bytes vào file tạm
            tmp_path = tmp.name        # Lưu đường dẫn file tạm

        # Gemini File API: upload file lên server Google
        # File được lưu tạm thời, tự xóa sau ~48 giờ nếu không xóa thủ công
        uploaded_file_ref = genai.upload_file(tmp_path)

        # Chờ file được xử lý hoàn tất trên server Google
        # Kỹ thuật: Polling (kiểm tra trạng thái theo chu kỳ)
        time.sleep(2)

        # Tạo prompt yêu cầu Gemini đọc và trích xuất văn bản từ file đã upload
        model = _get_model_instance()
        response = model.generate_content([
            uploaded_file_ref,    # File đã upload làm input đầu tiên (Multimodal)
            "Hãy trích xuất toàn bộ văn bản từ tài liệu này. "
            "Chỉ trả về nội dung văn bản thuần túy, không thêm nhận xét hay giải thích."
        ])
        return response.text

    except Exception as e:
        raise ValueError(f"Không thể OCR tài liệu bằng Gemini: {str(e)}")

    finally:
        # try/finally: khối finally LUÔN ĐƯỢC THỰC HIỆN dù có lỗi hay không
        # Kỹ thuật: Resource Cleanup - đảm bảo giải phóng tài nguyên
        # Xóa file khỏi Gemini File API để không lãng phí storage quota
        if uploaded_file_ref:
            try:
                genai.delete_file(uploaded_file_ref.name)
            except Exception:
                pass    # Bỏ qua lỗi xóa file - không ảnh hưởng đến chức năng chính
