# =============================================================================
# FILE: app.py
# MỤC ĐÍCH: Điểm vào (Entry Point) của ứng dụng AI Smart Tutor.
#           Xây dựng toàn bộ giao diện web và điều phối luồng xử lý giữa
#           người dùng ↔ document_parser ↔ ai_helper ↔ Google Gemini API.
# KIẾN THỨC SỬ DỤNG:
#   - Streamlit Framework: xây dựng web app bằng Python thuần
#   - Session State: lưu trữ dữ liệu bền vững giữa các lần Streamlit rerun
#   - CSS Injection: tùy chỉnh giao diện bằng HTML/CSS thuần nhúng vào Streamlit
#   - Walrus Operator (:=): gán và kiểm tra giá trị trong một bước
#   - Layout Management: st.columns(), st.tabs(), st.sidebar
#   - Plotly: thư viện vẽ biểu đồ tương tác (radar chart, bar chart)
#   - Conditional Rendering: hiển thị nội dung khác nhau theo trạng thái ứng dụng
# =============================================================================

# streamlit: framework chính - biến script Python thành web app tương tác
# Mỗi lần user tương tác, Streamlit chạy lại toàn bộ file app.py từ đầu
import streamlit as st

# plotly.graph_objects: API cấp thấp của Plotly để tạo biểu đồ tùy chỉnh
# go.Scatterpolar: biểu đồ radar (mạng nhện) | go.Bar: biểu đồ cột
import plotly.graph_objects as go

# Import các module tự viết:
# "as parser" và "as ai" là alias (tên rút gọn) để gọi cho ngắn hơn
import utils.document_parser as parser  # Module xử lý tài liệu (PDF/DOCX)
import utils.ai_helper as ai            # Module giao tiếp Gemini API

# json: dùng trong tab Quiz để xử lý dữ liệu câu hỏi dạng dict/list
import json

# os, pathlib: đọc/ghi file .env để lưu API Key bền vững giữa các lần mở app
import os
from pathlib import Path


# =============================================================================
# TỰ ĐỘNG LOAD API KEY TỪ FILE .env
# Kỹ thuật: Persistent Storage - lưu cấu hình ra file để dùng lại
# File .env nằm cùng thư mục với app.py
# =============================================================================
ENV_FILE = Path(__file__).parent / ".env"

def load_api_key_from_file() -> str:
    """Đọc API Key đã lưu từ file .env. Trả về chuỗi rỗng nếu chưa có."""
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("GEMINI_API_KEY=") and not line.startswith("#"):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""

def save_api_key_to_file(api_key: str):
    """Lưu API Key vào file .env để dùng lại lần sau."""
    content = f'GEMINI_API_KEY="{api_key}"\n'
    ENV_FILE.write_text(content, encoding="utf-8")

# Đọc key đã lưu (nếu có) — chạy một lần khi app khởi động
_saved_key = load_api_key_from_file()


# =============================================================================
# CẤU HÌNH TRANG (Page Config)
# PHẢI gọi TRƯỚC BẤT KỲ lệnh Streamlit nào khác - đây là quy tắc bắt buộc
# Kỹ thuật: Streamlit API configuration - thiết lập metadata trang web
# =============================================================================
st.set_page_config(
    page_title="AI Smart Tutor - Trợ Giảng Thông Minh",  # Tiêu đề tab trình duyệt
    page_icon="🎓",                                         # Favicon (icon tab)
    layout="wide",                                          # Dùng full chiều rộng màn hình
    initial_sidebar_state="expanded"                        # Sidebar mở sẵn khi vào trang
)


# =============================================================================
# CSS INJECTION (Tùy chỉnh giao diện)
# KIẾN THỨC:
#   - st.markdown(unsafe_allow_html=True): nhúng HTML/CSS thật vào Streamlit
#     unsafe_allow_html=True: bỏ qua cơ chế sanitize HTML mặc định của Streamlit
#   - CSS Gradient: tạo hiệu ứng màu chuyển dần (linear-gradient)
#   - CSS Transition: tạo animation khi hover (chuyển đổi mượt mà)
#   - CSS Box Shadow: tạo bóng đổ để tạo chiều sâu cho card
#   - CSS Border-radius: bo tròn góc phần tử
# =============================================================================
st.markdown("""
<style>
    /* Màu nền chung của ứng dụng - xám rất nhạt để tạo cảm giác sạch sẽ */
    .main {
        background-color: #f7f9fc;
    }

    /* ================================================================
       HEADER CONTAINER - Thanh tiêu đề gradient ở đầu trang
       Kỹ thuật CSS: linear-gradient (màu chuyển dần 2 màu xanh)
       135deg: góc nghiêng của gradient (từ góc trái trên → phải dưới)
    ================================================================ */
    .header-container {
        background: linear-gradient(135deg, #1e3c72 0%, #2a5298 100%);
        color: white;
        padding: 2rem 2.5rem;
        border-radius: 16px;    /* Bo góc 16px */
        margin-bottom: 2rem;
        box-shadow: 0 10px 30px rgba(42, 82, 152, 0.15);  /* Bóng đổ màu xanh nhạt */
        text-align: left;
    }
    .header-container h1 {
        margin: 0;
        font-size: 2.6rem;
        font-weight: 800;
        color: white !important;  /* !important: ghi đè style mặc định Streamlit */
        letter-spacing: -0.5px;   /* Thu hẹp khoảng cách chữ một chút */
    }
    .header-container p {
        margin: 0.5rem 0 0 0;
        opacity: 0.9;
        font-size: 1.1rem;
        font-weight: 300;   /* Font mỏng hơn cho chú thích */
    }

    /* ================================================================
       QUIZ CARD - Thẻ chứa từng câu hỏi trắc nghiệm
       Kỹ thuật CSS: Transition (animation hover), border-left (viền trái nổi bật)
    ================================================================ */
    .quiz-card {
        background-color: #ffffff;
        padding: 1.5rem;
        border-radius: 12px;
        border-left: 5px solid #2a5298;  /* Viền xanh 5px bên trái làm điểm nhấn */
        margin-bottom: 1.5rem;
        box-shadow: 0 4px 12px rgba(0,0,0,0.04);
        transition: transform 0.2s;  /* Kỹ thuật: CSS Transition - animation mượt 0.2s */
    }
    .quiz-card:hover {
        transform: translateY(-2px);  /* Di chuyển lên 2px khi rê chuột - hiệu ứng "nổi" */
    }

    /* Badge nhỏ hiển thị tên chủ đề (category) trong quiz card */
    .quiz-category {
        background-color: #eef2f7;
        color: #2a5298;
        font-size: 0.78rem;
        font-weight: 700;
        padding: 0.25rem 0.75rem;
        border-radius: 20px;          /* Bo tròn hoàn toàn → hình viên thuốc (pill shape) */
        display: inline-block;
        margin-bottom: 0.8rem;
        text-transform: uppercase;    /* Chuyển toàn bộ text thành CHỮ HOA */
        letter-spacing: 0.5px;
    }

    /* Sidebar: nền trắng với đường viền phải nhạt */
    section[data-testid="stSidebar"] {
        background-color: #ffffff;
        border-right: 1px solid #e2e8f0;
    }

    /* ================================================================
       FEEDBACK CARDS - Thẻ phản hồi đáp án sau khi nộp bài
       Hai loại: correct (xanh lá) và incorrect (đỏ)
       Kỹ thuật: Color Psychology - xanh = đúng/tốt, đỏ = sai/cảnh báo
    ================================================================ */
    .feedback-correct {
        background-color: #e6f4ea;   /* Xanh lá rất nhạt */
        color: #137333;              /* Xanh lá đậm cho text */
        padding: 1rem 1.25rem;
        border-radius: 8px;
        margin-top: 0.8rem;
        border-left: 4px solid #137333;  /* Viền xanh lá bên trái */
        font-size: 0.95rem;
    }
    .feedback-incorrect {
        background-color: #fce8e6;   /* Đỏ rất nhạt */
        color: #c5221f;              /* Đỏ đậm cho text */
        padding: 1rem 1.25rem;
        border-radius: 8px;
        margin-top: 0.8rem;
        border-left: 4px solid #c5221f;  /* Viền đỏ bên trái */
        font-size: 0.95rem;
    }

    /* Thẻ thông báo chung màu trắng, dùng cho các thông tin tổng kết */
    .highlight-box {
        background: white;
        padding: 1.5rem;
        border-radius: 12px;
        border: 1px solid #e2e8f0;
        box-shadow: 0 4px 6px rgba(0,0,0,0.02);
    }
</style>
""", unsafe_allow_html=True)   # unsafe_allow_html=True: cho phép nhúng HTML/CSS thật


# =============================================================================
# KHỞI TẠO SESSION STATE
# KIẾN THỨC: Streamlit Session State
#   - Vấn đề: Streamlit chạy lại TOÀN BỘ app.py từ đầu mỗi khi user tương tác
#     → Mọi biến Python thông thường bị reset về giá trị ban đầu
#   - Giải pháp: st.session_state - dictionary đặc biệt, dữ liệu tồn tại
#     giữa các lần rerun trong cùng một phiên làm việc (browser session)
#   - Pattern chuẩn: "if key not in st.session_state" → chỉ khởi tạo nếu chưa có
#     Nếu không có pattern này: mỗi lần rerun sẽ reset tất cả → mất dữ liệu!
# =============================================================================

# api_key: lưu API Key đã nhập, tránh người dùng phải nhập lại mỗi khi click
# Ưu tiên: 1) key đã lưu trong file .env  2) chuỗi rỗng (chưa cấu hình)
if "api_key" not in st.session_state:
    st.session_state.api_key = _saved_key

# Nếu có key đã lưu → tự động kết nối Gemini ngay khi mở app
if _saved_key and not st.session_state.get("_api_initialized"):
    try:
        ai.setup_gemini_client(_saved_key)
        st.session_state["_api_initialized"] = True
    except Exception:
        pass  # Nếu key hết hạn sẽ báo lỗi khi dùng thật

# document_text: nội dung văn bản đã trích xuất từ tài liệu (có thể rất dài)
if "document_text" not in st.session_state:
    st.session_state.document_text = ""

# document_name: tên file hiện tại - dùng để phát hiện khi người dùng tải file MỚI
if "document_name" not in st.session_state:
    st.session_state.document_name = ""

# summary: bản tóm tắt AI đã tạo - cache lại, không gọi API lại khi rerun
if "summary" not in st.session_state:
    st.session_state.summary = ""

# chat_history: lịch sử hội thoại Q&A - list[dict] với keys "role" và "content"
# Ví dụ: [{"role": "user", "content": "..."}, {"role": "assistant", "content": "..."}]
if "chat_history" not in st.session_state:
    st.session_state.chat_history = []

# quiz_data: list câu hỏi trắc nghiệm hiện tại (None = chưa tạo quiz)
if "quiz_data" not in st.session_state:
    st.session_state.quiz_data = None

# quiz_user_answers: đáp án người dùng chọn - dict {str(index): int(answer_index)}
# Ví dụ: {"0": 2, "1": 0, "2": 3} - câu 0 chọn đáp án C (index 2), v.v.
if "quiz_user_answers" not in st.session_state:
    st.session_state.quiz_user_answers = {}

# quiz_submitted: boolean kiểm soát việc hiển thị form làm bài vs kết quả
if "quiz_submitted" not in st.session_state:
    st.session_state.quiz_submitted = False

# performance_analysis: báo cáo AI đã tạo - cache để không gọi API lại
if "performance_analysis" not in st.session_state:
    st.session_state.performance_analysis = ""


# =============================================================================
# SIDEBAR - THANH CÔNG CỤ BÊN TRÁI
# KIẾN THỨC: st.sidebar / "with" context manager
#   - "with st.sidebar:" → mọi thứ bên trong render vào sidebar thay vì main
#   - Context Manager Pattern: tự động quản lý phạm vi (scope) của widgets
# =============================================================================
with st.sidebar:
    # Logo ứng dụng — dùng file local thay vì URL ngoài (không cần internet)
    logo_path = Path(__file__).parent / "logo.jpg"
    if logo_path.exists():
        st.image(str(logo_path), width=120)
    else:
        st.markdown("## 🎓")
    st.title("AI Smart Tutor")
    st.caption("Trợ giảng thông minh")

    # ─────────────────────────────────────────────────────────────────
    # NHẬP API KEY + LƯU TỰ ĐỘNG
    # Kỹ thuật: Persistent Storage — lưu vào .env để tự load lần sau
    # type="password" → Streamlit ẩn ký tự đầu vào (hiển thị ***)
    # ─────────────────────────────────────────────────────────────────
    api_key_input = st.text_input(
        "🔑 Gemini API Key",
        value=st.session_state.api_key,     # Hiển thị key đã lưu (nếu có)
        type="password",                    # Ẩn ký tự đầu vào
        help="Lấy API Key miễn phí tại Google AI Studio (https://aistudio.google.com/)",
        placeholder="Nhập key lần đầu, sẽ nhớ cho lần sau..."
    )

    # Chỉ xử lý khi có key MỚI (khác key cũ đang lưu)
    # Kỹ thuật: Change Detection - so sánh giá trị mới với giá trị đang lưu
    if api_key_input and api_key_input != st.session_state.api_key:
        try:
            ai.setup_gemini_client(api_key_input)         # Xác thực với Google AI
            st.session_state.api_key = api_key_input      # Lưu vào session
            st.session_state["_api_initialized"] = True
            save_api_key_to_file(api_key_input)           # 💾 Lưu vào file .env
            st.success("✅ Đã kết nối & lưu key! Lần sau mở app không cần nhập lại.")
            st.rerun()
        except Exception as e:
            st.error(f"❌ Lỗi cấu hình API: {str(e)}")

    # Hiển thị trạng thái key
    if st.session_state.api_key:
        st.success("🟢 API Key đã kết nối", icon=None)
    else:
        st.warning("🔴 Chưa có API Key")

    st.markdown("---")  # Đường kẻ ngang phân cách
    st.subheader("📂 Tải tài liệu học tập")

    # ─────────────────────────────────────────────────────────────────
    # FILE UPLOADER
    # Kỹ thuật: File Upload Widget - Streamlit xử lý file đa phần (multipart form)
    # type=[...]: giới hạn định dạng file được phép tải lên
    # ─────────────────────────────────────────────────────────────────
    uploaded_file = st.file_uploader(
        "Kéo thả hoặc chọn file",
        type=["pdf", "docx"],
        help="Hỗ trợ định dạng PDF (.pdf) và Word (.docx)"
    )

    # Xử lý file khi đã upload VÀ có API Key
    # Kỹ thuật: Guard Clause - kiểm tra điều kiện tiên quyết trước khi xử lý
    if uploaded_file is not None and st.session_state.api_key:

        # Phát hiện FILE MỚI: so sánh tên file hiện tại với tên file đang lưu
        # Kỹ thuật: Change Detection - tránh xử lý lại file đã xử lý rồi
        if uploaded_file.name != st.session_state.document_name:

            # st.spinner(): hiển thị vòng tròn loading trong khi xử lý
            with st.spinner("🔄 Đang phân tích cấu trúc tài liệu..."):
                try:
                    # Gọi module parser để trích xuất văn bản
                    extracted_text = parser.extract_text(uploaded_file)
                    st.session_state.document_text = extracted_text
                    st.session_state.document_name = uploaded_file.name

                    # RESET STATE: xóa dữ liệu cũ liên quan đến tài liệu trước
                    # Kỹ thuật: State Reset - đảm bảo dữ liệu mới và cũ không lẫn nhau
                    st.session_state.summary = ""
                    st.session_state.chat_history = []
                    st.session_state.quiz_data = None
                    st.session_state.quiz_user_answers = {}
                    st.session_state.quiz_submitted = False
                    st.session_state.performance_analysis = ""

                except Exception as e:
                    st.error(f"Lỗi khi đọc tài liệu: {str(e)}")

            # Tự động tạo tóm tắt ngay sau khi tải tài liệu thành công
            # Kỹ thuật: Eager Loading - tải trước dữ liệu để người dùng không phải chờ
            if st.session_state.document_text:
                with st.spinner("🤖 AI đang tạo bản tóm tắt nội dung tài liệu..."):
                    summary_text = ai.generate_summary(st.session_state.document_text)
                    st.session_state.summary = summary_text
                st.rerun()  # Chạy lại để hiển thị tóm tắt mới trong Tab 1

    # Hiển thị thông tin tài liệu đang học (nếu có)
    if st.session_state.document_name:
        st.info(f"📄 **Tài liệu đang học:**\n{st.session_state.document_name}")

        # Tính thống kê văn bản
        char_count = len(st.session_state.document_text)    # Đếm ký tự
        word_count = len(st.session_state.document_text.split())  # str.split(): tách theo khoảng trắng

        # f-string với :, định dạng số có dấu phẩy ngăn cách hàng nghìn
        # Ví dụ: 12345 → "12,345"
        st.markdown(f"""
        - 🔠 Số ký tự: `{char_count:,}`
        - 📝 Số từ: `{word_count:,}`
        """)

    st.markdown("---")
    # Footer sidebar: thông tin tác giả
    st.markdown("""
    <div style='text-align: center; color: #888888; font-size: 0.8rem;'>
        Phát triển bởi <b>Trung Quân</b><br>
        Hệ thống trợ giảng AI thông minh 2026
    </div>
    """, unsafe_allow_html=True)


# =============================================================================
# GIAO DIỆN CHÍNH (MAIN CONTENT AREA)
# Phần bên phải sidebar - nơi hiển thị nội dung chính của ứng dụng
# =============================================================================

# Header: nhúng HTML trực tiếp để dùng CSS class đã định nghĩa ở trên
st.markdown("""
<div class="header-container">
    <h1>Hệ Thống Trợ Giảng Thông Minh (AI Smart Tutor)</h1>
    <p>Giải pháp tối ưu hóa ôn thi & học tập cá nhân hóa dựa trên tài liệu học tập của riêng bạn</p>
</div>
""", unsafe_allow_html=True)


# =============================================================================
# GUARD CLAUSES: Kiểm tra điều kiện tiên quyết trước khi hiển thị nội dung chính
# Kỹ thuật: Early Return Pattern - dừng sớm nếu điều kiện chưa đủ
# st.stop(): dừng thực thi script từ điểm này, không render gì thêm
# =============================================================================

# Kiểm tra 1: Chưa có API Key → hiển thị màn hình chào + hướng dẫn
if not st.session_state.api_key:
    st.info("💡 **Chào mừng bạn!** Hãy nhập mã **Gemini API Key** trực tiếp bên dưới để kích hoạt trợ giảng.")

    # Thêm ô nhập key ngay trên màn hình chính (ngoài sidebar) để dễ thấy hơn
    main_api_key = st.text_input(
        "Nhập Gemini API Key của bạn tại đây:",
        type="password",
        help="Lấy API Key miễn phí tại Google AI Studio (https://aistudio.google.com/)"
    )

    if main_api_key:
        try:
            ai.setup_gemini_client(main_api_key)
            st.session_state.api_key = main_api_key
            st.success("✅ Kết nối API Key thành công! Đang tải lại dữ liệu...")
            st.rerun()  # Chạy lại toàn bộ app với API Key mới
        except Exception as e:
            st.error(f"❌ Khóa API không hợp lệ: {str(e)}")

    # Hướng dẫn lấy API Key dưới dạng HTML có định dạng đẹp
    st.markdown("""
    <div class="highlight-box" style="margin-top: 1.5rem;">
        <h4>Cách lấy Gemini API Key miễn phí:</h4>
        <ol>
            <li>Truy cập <a href="https://aistudio.google.com/" target="_blank">Google AI Studio</a>.</li>
            <li>Đăng nhập bằng tài khoản Google của bạn.</li>
            <li>Bấm chọn nút <b>"Get API key"</b>.</li>
            <li>Sao chép khóa API (chuỗi ký tự dài) và dán vào ô nhập bên trên.</li>
        </ol>
    </div>
    """, unsafe_allow_html=True)

    st.stop()   # Dừng render - không hiển thị gì thêm cho đến khi có API Key

# Kiểm tra 2: Chưa tải tài liệu → nhắc người dùng upload file
if not st.session_state.document_text:
    st.info("📂 **Tải tài liệu lên:** Vui lòng kéo thả file học tập của bạn (PDF hoặc DOCX) vào thanh bên để trợ giảng phân tích.")
    st.stop()   # Dừng render - không hiển thị tabs khi chưa có tài liệu


# =============================================================================
# TABS - GIAO DIỆN ĐA TAB
# KIẾN THỨC: st.tabs() - tạo nhiều tab trong một trang
#   - Trả về tuple các tab objects
#   - Sử dụng "with tab_n:" để thêm nội dung vào từng tab
#   - Kỹ thuật: Multi-Panel Layout - tổ chức UI phức tạp thành nhiều panel
# =============================================================================
tab1, tab2, tab3 = st.tabs([
    "📚 Tài liệu & Hỏi đáp (Q&A)",       # Tab 1
    "📝 Trắc nghiệm ôn luyện (Quiz)",      # Tab 2
    "📊 Đánh giá & Định hướng học tập"    # Tab 3
])


# =============================================================================
# TAB 1: TÀI LIỆU & HỎI ĐÁP (Q&A)
# KIẾN THỨC:
#   - st.columns([1, 1.2]): chia layout 2 cột theo tỷ lệ (không phải pixel)
#   - st.container(height=...): tạo vùng cuộn với chiều cao cố định
#   - st.chat_message(): widget hiển thị bong bóng chat
#   - Walrus Operator (:=): gán giá trị VÀ kiểm tra điều kiện trong một bước
# =============================================================================
with tab1:
    # Chia màn hình thành 2 cột: tỷ lệ 1:1.2 (cột phải rộng hơn một chút)
    col_left, col_right = st.columns([1, 1.2])

    # CỘT TRÁI: Tóm tắt tài liệu
    with col_left:
        st.subheader("📋 Tóm tắt & Cấu trúc tài liệu")
        if st.session_state.summary:
            # st.markdown(): render chuỗi Markdown thành HTML đẹp
            st.markdown(st.session_state.summary)
        else:
            st.info("Không có bản tóm tắt nào được tạo.")

    # CỘT PHẢI: Cửa sổ Chat Q&A
    with col_right:
        st.subheader("💬 Trò chuyện cùng Trợ giảng AI")
        st.caption("Trợ giảng sẽ trả lời các câu hỏi dựa trên nội dung tài liệu của bạn. Bạn cũng có thể hỏi các kiến thức mở rộng.")

        # st.container(height=400): tạo vùng cuộn cố định 400px
        # Kỹ thuật: Scrollable Container - giữ chat window có kích thước cố định,
        # nội dung mới thêm vào tự động cuộn xuống
        chat_container = st.container(height=400)
        with chat_container:
            # Tin nhắn chào mặc định của AI (luôn hiển thị đầu tiên)
            st.chat_message("assistant").write(
                "Xin chào! Tôi đã đọc kỹ tài liệu của bạn. "
                "Bạn có câu hỏi nào cần giải thích hoặc làm rõ không?"
            )

            # Hiển thị TOÀN BỘ lịch sử chat từ session_state
            # st.chat_message("user"): bong bóng bên phải
            # st.chat_message("assistant"): bong bóng bên trái
            for msg in st.session_state.chat_history:
                st.chat_message(msg["role"]).write(msg["content"])

        # Ô nhập tin nhắn mới - luôn nằm dưới chat container
        # WALRUS OPERATOR (:=): Python 3.8+
        # "if user_prompt := st.chat_input(...)" tương đương:
        #   user_prompt = st.chat_input(...)
        #   if user_prompt:
        # Ngắn gọn và Pythonic hơn cách truyền thống
        if user_prompt := st.chat_input("Nhập câu hỏi của bạn về tài liệu..."):

            # Thêm tin nhắn người dùng vào history ngay lập tức
            st.session_state.chat_history.append({"role": "user", "content": user_prompt})
            st.chat_message("user").write(user_prompt)

            # Gọi AI và hiển thị câu trả lời
            with st.chat_message("assistant"):
                with st.spinner("Trợ giảng đang suy nghĩ..."):
                    ai_response = ai.answer_question(
                        st.session_state.document_text,
                        st.session_state.chat_history[:-1],  # Bỏ tin nhắn vừa thêm (tránh trùng)
                        user_prompt
                    )
                    st.write(ai_response)

            # Lưu câu trả lời AI vào history
            st.session_state.chat_history.append({"role": "assistant", "content": ai_response})

            # st.rerun(): buộc Streamlit chạy lại app.py từ đầu
            # Mục đích: render lại chat_container với tin nhắn mới trong scroll area
            st.rerun()


# =============================================================================
# TAB 2: TRẮC NGHIỆM ÔN LUYỆN
# KIẾN THỨC:
#   - st.slider(): widget thanh trượt chọn số nguyên
#   - st.selectbox(): widget dropdown chọn một trong nhiều tùy chọn
#   - st.radio(): widget chọn một đáp án (radio button)
#   - index=None: radio không chọn sẵn đáp án nào (yêu cầu người dùng phải chọn)
#   - key=f"q_{idx}": mỗi widget phải có key duy nhất để Streamlit phân biệt
#   - Conditional Rendering: hiển thị form làm bài HOẶC kết quả tùy trạng thái
# =============================================================================
with tab2:
    st.subheader("📝 Tự động thiết kế đề ôn tập trắc nghiệm")
    st.write("AI sẽ quét tài liệu của bạn để biên soạn bộ câu hỏi trắc nghiệm khách quan nhằm kiểm tra mức độ nắm bắt kiến thức.")

    # Bộ cấu hình Quiz trong 3 cột ngang
    col_cfg1, col_cfg2, col_cfg3 = st.columns([1, 1, 1])

    with col_cfg1:
        # Slider: thanh trượt - min=3, max=30, mặc định=5
        num_q = st.slider("Số lượng câu hỏi:", min_value=3, max_value=30, value=5)

    with col_cfg2:
        # Selectbox: dropdown - index=1 → mặc định chọn "Trung bình" (vị trí 1)
        diff_level = st.selectbox("Độ khó đề thi:", ["Dễ", "Trung bình", "Khó"], index=1)

    with col_cfg3:
        st.write(" ")
        st.write(" ")
        # Nút tạo Quiz - use_container_width: nút chiếm toàn bộ chiều rộng cột
        if st.button("🚀 Bắt đầu tạo Quiz mới", use_container_width=True):
            with st.spinner("🧠 AI đang phân tích tài liệu và soạn đề thi..."):
                try:
                    # Gọi AI tạo quiz, lưu kết quả vào session
                    q_data = ai.generate_quiz(st.session_state.document_text, num_q, diff_level)
                    st.session_state.quiz_data = q_data

                    # Reset trạng thái làm bài cũ
                    st.session_state.quiz_user_answers = {}
                    st.session_state.quiz_submitted = False
                    st.session_state.performance_analysis = ""
                except Exception as e:
                    st.error(str(e))
            st.rerun()  # Render lại để hiển thị bài quiz mới

    st.markdown("---")

    # HIỂN THỊ BÀI QUIZ (nếu đã tạo)
    # Kỹ thuật: Guard Clause - chỉ hiển thị khi quiz_data không phải None
    if st.session_state.quiz_data is not None:
        quiz_list = st.session_state.quiz_data

        # ─────────────────────────────────────────────────────────────────
        # TRẠNG THÁI 1: CHƯA NỘP BÀI → hiển thị form làm bài
        # ─────────────────────────────────────────────────────────────────
        if not st.session_state.quiz_submitted:
            st.info("👉 Hãy trả lời tất cả các câu hỏi dưới đây rồi bấm nút **Nộp bài & Phân tích**.")

            # enumerate(quiz_list): lặp với cả chỉ số (idx) lẫn giá trị (q)
            for idx, q in enumerate(quiz_list):
                q_key = str(idx)  # Dùng string vì dict key sẽ lưu dạng string

                # Nhúng HTML card trực tiếp - dùng CSS class đã định nghĩa ở trên
                # f-string: nhúng q['category'] và q['question'] vào HTML
                st.markdown(f"""
                <div class="quiz-card">
                    <span class="quiz-category">Chủ đề: {q['category']}</span>
                    <h4>Câu {idx+1}: {q['question']}</h4>
                </div>
                """, unsafe_allow_html=True)

                # Radio Button: chọn một trong các phương án
                # index=None: không chọn sẵn → người dùng bắt buộc phải chọn
                # key=f"q_{idx}": key duy nhất cho mỗi radio → tránh conflict giữa các câu
                # Kỹ thuật: Dynamic Widget Key - tạo key động theo vòng lặp
                selected = st.radio(
                    "Chọn phương án trả lời:",
                    options=q["options"],    # List 4 phương án
                    index=None,              # Không chọn sẵn câu nào
                    key=f"q_{idx}"           # Key duy nhất cho widget này
                )

                # Lưu đáp án nếu đã chọn
                if selected is not None:
                    # list.index(value): tìm vị trí của value trong list → trả về integer 0-3
                    selected_idx = q["options"].index(selected)
                    st.session_state.quiz_user_answers[q_key] = selected_idx

                st.markdown("<br>", unsafe_allow_html=True)  # Khoảng cách giữa các câu

            # Nút nộp bài - type="primary": hiển thị màu xanh nổi bật
            if st.button("📤 Nộp bài & Phân tích kết quả", type="primary", use_container_width=True):
                # Validation: kiểm tra đã làm hết chưa
                # len(): đếm số phần tử trong list/dict
                if len(st.session_state.quiz_user_answers) < len(quiz_list):
                    st.warning("⚠️ Bạn chưa hoàn thành tất cả các câu hỏi. Vui lòng chọn đáp án cho toàn bộ câu hỏi trước khi nộp bài.")
                else:
                    st.session_state.quiz_submitted = True  # Đánh dấu đã nộp
                    st.success("🎉 Bạn đã nộp bài thành công!")
                    st.rerun()  # Render lại để chuyển sang giao diện kết quả

        # ─────────────────────────────────────────────────────────────────
        # TRẠNG THÁI 2: ĐÃ NỘP BÀI → hiển thị đáp án và giải thích
        # ─────────────────────────────────────────────────────────────────
        else:
            st.subheader("📑 Kết quả bài làm chi tiết")

            correct_count = 0  # Đếm số câu đúng

            for idx, q in enumerate(quiz_list):
                q_key = str(idx)
                user_ans = st.session_state.quiz_user_answers.get(q_key)  # Đáp án người dùng chọn
                correct_ans = q["correct_index"]                           # Đáp án đúng

                is_correct = (user_ans == correct_ans)  # Boolean: đúng hay sai
                if is_correct:
                    correct_count += 1

                # Hiển thị tiêu đề câu hỏi
                st.markdown(f"""
                <div class="quiz-card">
                    <span class="quiz-category">Chủ đề: {q['category']}</span>
                    <h4>Câu {idx+1}: {q['question']}</h4>
                </div>
                """, unsafe_allow_html=True)

                # Hiển thị từng phương án với icon phân biệt
                # Kỹ thuật: Conditional Rendering theo từng option
                for o_idx, opt in enumerate(q["options"]):
                    if o_idx == correct_ans:
                        # Đáp án đúng: icon xanh + in đậm
                        st.markdown(f"🟢 **{opt} (Đáp án đúng)**")
                    elif o_idx == user_ans:
                        # Đáp án người dùng chọn sai: icon đỏ + gạch ngang (~~text~~)
                        st.markdown(f"🔴 ~~{opt}~~ **(Lựa chọn của bạn - Sai)**")
                    else:
                        # Các đáp án khác: icon xám
                        st.markdown(f"⚪ {opt}")

                # Hiển thị card phản hồi màu xanh (đúng) hoặc đỏ (sai)
                if is_correct:
                    st.markdown(f"""
                    <div class="feedback-correct">
                        <b>🌟 Đúng rồi!</b><br>
                        {q['explanation']}
                    </div>
                    """, unsafe_allow_html=True)
                else:
                    st.markdown(f"""
                    <div class="feedback-incorrect">
                        <b>❌ Chưa đúng!</b><br>
                        <b>Đáp án đúng:</b> {q['options'][correct_ans]}<br>
                        <b>Giải thích:</b> {q['explanation']}
                    </div>
                    """, unsafe_allow_html=True)

                # Đường kẻ ngang phân cách giữa các câu (dashed line)
                st.markdown("<hr style='border: 0.5px dashed #ccc;'>", unsafe_allow_html=True)

            # Tính và hiển thị điểm tổng
            # f-string với :.1f: định dạng số thực với 1 chữ số thập phân
            score_percent = (correct_count / len(quiz_list)) * 100
            st.markdown(f"""
            <div class="highlight-box" style="text-align: center; background-color: #f0f4f9;">
                <h3>📊 Kết quả chung: <b>{correct_count}/{len(quiz_list)}</b> câu đúng ({score_percent:.1f}%)</h3>
                <p>Hãy chuyển qua tab <b>"Đánh giá & Định hướng học tập"</b> để xem phân tích chi tiết.</p>
            </div>
            """, unsafe_allow_html=True)

            # Nút làm lại bài mới
            if st.button("🔄 Làm lại bài trắc nghiệm khác", use_container_width=True):
                st.session_state.quiz_submitted = False
                st.session_state.quiz_user_answers = {}
                st.session_state.performance_analysis = ""
                st.rerun()

    else:
        # Quiz chưa được tạo → hiển thị hướng dẫn
        st.info("💡 Bạn chưa khởi tạo bài ôn tập trắc nghiệm nào. Hãy thiết lập thông số bên trên và bấm nút **Bắt đầu tạo Quiz mới**.")


# =============================================================================
# TAB 3: ĐÁNH GIÁ & ĐỊNH HƯỚNG HỌC TẬP
# KIẾN THỨC:
#   - Data Aggregation: nhóm kết quả theo category, tính tỷ lệ
#   - Plotly Graph Objects: vẽ biểu đồ radar (Scatterpolar) và bar chart
#   - Conditional Chart: chọn loại biểu đồ phù hợp theo số lượng categories
#   - st.progress(): thanh tiến trình (0.0 đến 1.0)
#   - Caching Pattern: lưu báo cáo AI vào session_state, không gọi lại API
# =============================================================================
with tab3:
    st.subheader("📊 Báo cáo phân tích năng lực & Gợi ý lộ trình")

    # Guard: chỉ hiển thị khi đã làm và nộp bài
    if not st.session_state.quiz_submitted:
        st.info("✍️ **Vui lòng làm bài trắc nghiệm:** Bạn cần hoàn thành bài trắc nghiệm ở Tab **Trắc nghiệm ôn luyện (Quiz)** và bấm **Nộp bài** để AI lấy dữ liệu phân tích học lực.")
    else:
        quiz_list = st.session_state.quiz_data
        user_answers = st.session_state.quiz_user_answers

        # ─────────────────────────────────────────────────────────────────
        # DATA AGGREGATION: Nhóm dữ liệu theo chủ đề (Category)
        # Kỹ thuật: Dictionary Accumulation - xây dựng dict tổng hợp từ vòng lặp
        # ─────────────────────────────────────────────────────────────────
        category_stats = {}  # {"Tên chủ đề": {"total": n, "correct": m}, ...}
        correct_count = 0

        for idx, q in enumerate(quiz_list):
            q_key = str(idx)
            category = q["category"]
            user_ans = user_answers.get(q_key)
            correct_ans = q["correct_index"]

            is_correct = (user_ans == correct_ans)
            if is_correct:
                correct_count += 1

            # Khởi tạo entry cho category mới nếu chưa tồn tại
            # Kỹ thuật: Lazy Initialization - khởi tạo khi cần, không khởi tạo trước
            if category not in category_stats:
                category_stats[category] = {"total": 0, "correct": 0}

            category_stats[category]["total"] += 1
            if is_correct:
                category_stats[category]["correct"] += 1

        # Tính tỷ lệ % đúng cho mỗi category (dùng dict comprehension)
        # Kỹ thuật: Dict Comprehension - tạo dict mới từ dict có sẵn theo công thức
        category_scores = {
            cat: {
                "score": val["correct"] / val["total"],   # Tỷ lệ 0.0 - 1.0
                "correct": val["correct"],
                "total": val["total"]
            }
            for cat, val in category_stats.items()
        }

        # Tính điểm tổng
        score_percent = (correct_count / len(quiz_list)) * 100

        # Chia layout thành 2 cột
        col_s1, col_s2 = st.columns([1, 1.2])

        # CỘT TRÁI: Điểm số + thống kê từng chủ đề
        with col_s1:
            # Card điểm số lớn với màu xanh đậm
            st.markdown(f"""
            <div class="highlight-box" style="margin-bottom: 1.5rem; border-top: 5px solid #2a5298;">
                <h4 style="margin: 0; color: #555;">KẾT QUẢ BÀI LÀM</h4>
                <h1 style="margin: 0.5rem 0; font-size: 3.5rem; color: #1e3c72;">{score_percent:.1f}%</h1>
                <p style="margin: 0; color: #777;">Tỷ lệ trả lời đúng: <b>{correct_count}</b> trên tổng số <b>{len(quiz_list)}</b> câu hỏi.</p>
            </div>
            """, unsafe_allow_html=True)

            # Thống kê từng chủ đề với thanh tiến trình
            st.markdown("##### 📌 Tỷ lệ đúng theo phần kiến thức:")
            for cat, data in category_scores.items():
                mastery_percent = data["score"] * 100
                st.markdown(f"- **{cat}**: `{data['correct']}/{data['total']}` đúng ({mastery_percent:.1f}%)")
                # st.progress(value): thanh tiến trình, value từ 0.0 đến 1.0
                st.progress(data["score"])

        # CỘT PHẢI: Biểu đồ Plotly
        with col_s2:
            # Chuẩn bị dữ liệu cho biểu đồ
            categories = list(category_scores.keys())        # Danh sách tên chủ đề
            scores = [v["score"] * 100 for v in category_scores.values()]  # Điểm % (list comprehension)

            # CONDITIONAL CHART: chọn loại biểu đồ theo số lượng categories
            if len(categories) < 3:
                # ít hơn 3 chủ đề → Radar chart trông kỳ → dùng Bar Chart
                # go.Bar: biểu đồ cột đứng
                fig = go.Figure(data=[
                    go.Bar(
                        x=categories,                              # Trục X: tên chủ đề
                        y=scores,                                  # Trục Y: điểm %
                        marker_color='#2a5298',                    # Màu cột
                        text=[f"{s:.1f}%" for s in scores],       # Nhãn trên cột
                        textposition='auto',
                        width=0.4                                   # Độ rộng cột
                    )
                ])
                fig.update_layout(
                    title="<b>Tỷ lệ chính xác theo chủ đề (%)</b>",
                    yaxis=dict(range=[0, 105], title="Tỷ lệ (%)"),
                    xaxis=dict(title="Chủ đề kiến thức"),
                    height=300,
                    margin=dict(l=40, r=40, t=50, b=40),
                    paper_bgcolor='rgba(0,0,0,0)',  # Nền trong suốt
                    plot_bgcolor='rgba(0,0,0,0)'   # Vùng plot trong suốt
                )
            else:
                # >= 3 chủ đề → Radar Chart (biểu đồ mạng nhện)
                # Kỹ thuật: Plotly Scatterpolar - scatter plot trên hệ tọa độ cực
                # Phải "đóng vòng" bằng cách thêm điểm đầu vào cuối list
                radar_categories = categories + [categories[0]]   # Thêm điểm đầu vào cuối → đóng vòng
                radar_scores = scores + [scores[0]]               # Thêm điểm đầu vào cuối

                fig = go.Figure(data=go.Scatterpolar(
                    r=radar_scores,          # r: khoảng cách từ tâm (điểm %)
                    theta=radar_categories,  # theta: góc (tên chủ đề)
                    fill='toself',           # Tô màu vùng bên trong
                    fillcolor='rgba(42, 82, 152, 0.2)',  # Màu tô trong suốt 20%
                    line=dict(color='#2a5298', width=2.5),
                    marker=dict(size=8, color='#1e3c72')
                ))
                fig.update_layout(
                    polar=dict(
                        radialaxis=dict(
                            visible=True,
                            range=[0, 100],              # Trục từ 0% đến 100%
                            tickfont=dict(size=9)
                        ),
                        angularaxis=dict(
                            tickfont=dict(weight="bold")
                        )
                    ),
                    showlegend=False,
                    title="<b>Biểu đồ Năng lực Kiến thức Đa chiều</b>",
                    height=320,
                    margin=dict(l=50, r=50, t=60, b=40),
                    paper_bgcolor='rgba(0,0,0,0)',
                    plot_bgcolor='rgba(0,0,0,0)'
                )

            # Render biểu đồ Plotly vào Streamlit
            # use_container_width=True: biểu đồ chiếm toàn bộ chiều rộng cột
            st.plotly_chart(fig, use_container_width=True)

        st.markdown("---")

        # ─────────────────────────────────────────────────────────────────
        # PHÂN TÍCH AI - BÁO CÁO HỌC LỰC
        # Kỹ thuật: Caching Pattern - chỉ gọi API một lần, lưu vào session_state
        # Nếu đã có kết quả trong session → dùng lại, không gọi API lại
        # ─────────────────────────────────────────────────────────────────
        st.subheader("🤖 Phân tích sư phạm chuyên sâu từ AI Trợ Giảng")

        if not st.session_state.performance_analysis:
            # Chưa có báo cáo → gọi AI tạo
            with st.spinner("🧠 AI đang đối soát đáp án, đánh giá điểm mạnh/yếu và lập lộ trình ôn tập cá nhân..."):
                analysis_report = ai.analyze_performance(quiz_list, user_answers)
                st.session_state.performance_analysis = analysis_report  # Cache kết quả
            st.rerun()  # Render lại để hiển thị báo cáo mới

        # Hiển thị báo cáo đã được cache trong session_state
        st.markdown(st.session_state.performance_analysis)
