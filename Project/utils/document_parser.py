# =============================================================================
# MODULE: document_parser.py
# MỤC ĐÍCH: Trích xuất văn bản thuần túy từ các file tài liệu (PDF, DOCX/DOC)
#           để cung cấp nội dung cho các hàm AI trong ai_helper.py xử lý.
# KIẾN THỨC SỬ DỤNG:
#   - File I/O với thư viện bên thứ ba (pypdf, python-docx)
#   - Strategy Pattern: mỗi định dạng file có hàm xử lý riêng biệt
#   - In-memory file (io.BytesIO): xử lý file trực tiếp trong RAM
#   - Exception Handling (try/except/raise): bắt và ném lại lỗi rõ ràng
#   - Type Hints (-> str): khai báo kiểu dữ liệu trả về của hàm
# =============================================================================

# io: thư viện chuẩn Python để làm việc với luồng dữ liệu nhị phân trong bộ nhớ
# Được dùng để tạo BytesIO – một "file ảo" trong RAM, không cần ghi ra đĩa cứng
import io

# PdfReader: class từ thư viện pypdf để đọc và phân tích cấu trúc file PDF
from pypdf import PdfReader

# docx: thư viện python-docx để đọc file Word (.docx) theo chuẩn Open XML
import docx


# =============================================================================
# HÀM 1: parse_pdf
# NHIỆM VỤ: Đọc từng trang PDF và ghép nội dung văn bản thành một chuỗi duy nhất
# KIẾN THỨC: File parsing, vòng lặp for, kiểm tra điều kiện, xử lý ngoại lệ
# =============================================================================
def parse_pdf(file_obj) -> str:
    """
    Đọc tệp PDF và trích xuất tất cả nội dung văn bản.

    Tham số:
        file_obj: file-like object (có thể là BytesIO hoặc file thật)
    Trả về:
        Chuỗi văn bản toàn bộ tài liệu, mỗi trang cách nhau bằng 2 dòng trống
    Ném ra:
        ValueError nếu có lỗi khi đọc file
    """
    # try/except: Kỹ thuật xử lý ngoại lệ (Exception Handling)
    # Nếu có bất kỳ lỗi nào xảy ra bên trong khối try → chuyển xuống except
    try:
        # Khởi tạo đối tượng đọc PDF từ file_obj
        # PdfReader tự phân tích cấu trúc nhị phân của file PDF
        reader = PdfReader(file_obj)

        # Khai báo list rỗng để chứa nội dung từng trang
        # Dùng list thay vì nối chuỗi trực tiếp vì list append() hiệu quả hơn
        # (tránh tạo nhiều chuỗi tạm thời trong bộ nhớ - kỹ thuật tối ưu chuỗi)
        text_content = []

        # enumerate(): hàm tích hợp Python trả về cả INDEX (page_num) lẫn GIÁ TRỊ (page)
        # Kỹ thuật: dùng enumerate thay vì range(len(...)) để code Pythonic hơn
        for page_num, page in enumerate(reader.pages):
            # extract_text(): phương thức của pypdf, phân tích luồng nội dung PDF
            # Trả về chuỗi văn bản hoặc None/chuỗi rỗng nếu trang chỉ có ảnh
            text = page.extract_text()

            # Kiểm tra Truthy/Falsy: trong Python, chuỗi rỗng "" và None đều là False
            # → if text: bỏ qua cả trang trống lẫn trang scan (chỉ có ảnh, không có chữ)
            # Kỹ thuật: Truthy/Falsy check - ngắn gọn hơn "if text is not None and text != ''"
            if text:
                text_content.append(text)

        # str.join(): nối các phần tử trong list thành một chuỗi
        # "\n\n" là dấu phân cách → tạo 2 dòng trống giữa mỗi trang
        # Kỹ thuật: str.join() hiệu quả hơn nhiều so với vòng lặp nối chuỗi (+=)
        return "\n\n".join(text_content)

    except Exception as e:
        # Exception as e: bắt bất kỳ loại lỗi nào và lưu vào biến e
        # raise ValueError: chuyển lỗi thành ValueError với thông báo rõ ràng hơn
        # f-string: định dạng chuỗi với biến (f"...{biến}...") - Python 3.6+
        # Kỹ thuật: Re-raising với context - cung cấp thông báo lỗi thân thiện hơn
        raise ValueError(f"Lỗi khi xử lý file PDF: {str(e)}")


# =============================================================================
# HÀM 2: parse_docx
# NHIỆM VỤ: Đọc file Word, lấy cả đoạn văn thông thường lẫn dữ liệu trong bảng
# KIẾN THỨC: Object-oriented API, nested loops, xử lý merged cells, str.strip()
# =============================================================================
def parse_docx(file_obj) -> str:
    """
    Đọc tệp DOCX và trích xuất tất cả nội dung văn bản bao gồm
    cả đoạn văn thông thường và dữ liệu trong bảng biểu.

    Tham số:
        file_obj: file-like object của file .docx hoặc .doc
    Trả về:
        Chuỗi văn bản toàn bộ nội dung, bảng biểu được định dạng "cột1 | cột2"
    """
    try:
        # docx.Document(): mở file Word theo chuẩn Open XML (định dạng .docx)
        # Chấp nhận cả đường dẫn file (str) lẫn file-like object (BytesIO)
        doc = docx.Document(file_obj)

        # list rỗng tích lũy toàn bộ nội dung văn bản
        text_content = []

        # ─────────────────────────────────────────────────────────────────
        # PHẦN 1: ĐỌC CÁC ĐOẠN VĂN THÔNG THƯỜNG (Paragraphs)
        # Trong file Word, mỗi đoạn văn (paragraph) là một đối tượng riêng
        # bao gồm: tiêu đề, đoạn text, bullet point, v.v.
        # ─────────────────────────────────────────────────────────────────
        for para in doc.paragraphs:
            # str.strip(): xóa khoảng trắng (space, tab, newline) ở đầu và cuối chuỗi
            # Kỹ thuật: dùng strip() để bỏ qua đoạn chỉ có ký tự trắng (dòng trống trong Word)
            if para.text.strip():
                text_content.append(para.text)

        # ─────────────────────────────────────────────────────────────────
        # PHẦN 2: ĐỌC DỮ LIỆU TRONG BẢNG BIỂU (Tables)
        # Vòng lặp 3 cấp lồng nhau: bảng → hàng → ô
        # Kỹ thuật: Nested loops (vòng lặp lồng nhau)
        # ─────────────────────────────────────────────────────────────────
        for table in doc.tables:          # Lặp qua từng bảng trong tài liệu
            for row in table.rows:        # Lặp qua từng hàng trong bảng
                row_data = []             # List chứa nội dung các ô trong hàng này

                for cell in row.cells:    # Lặp qua từng ô trong hàng
                    cell_text = cell.text.strip()

                    # XỬ LÝ MERGED CELLS (ô gộp):
                    # Khi nhiều ô được gộp (merge) trong Word, thư viện python-docx
                    # trả về CÙNG MỘT NỘI DUNG cho tất cả các ô đã gộp đó.
                    # Điều kiện kép:
                    #   1. cell_text: ô phải có nội dung (không rỗng)
                    #   2. not row_data or row_data[-1] != cell_text:
                    #      - "not row_data": đây là ô đầu tiên (list còn rỗng), LUÔN thêm vào
                    #      - "row_data[-1] != cell_text": ô này khác ô vừa thêm → không trùng
                    # Kỹ thuật: Short-circuit evaluation (đánh giá ngắn mạch)
                    if cell_text and (not row_data or row_data[-1] != cell_text):
                        row_data.append(cell_text)

                # Chỉ thêm hàng vào kết quả nếu hàng có dữ liệu
                if row_data:
                    # Dùng " | " làm dấu phân cách giữa các cột → dễ đọc như bảng văn bản
                    text_content.append(" | ".join(row_data))

        return "\n\n".join(text_content)

    except Exception as e:
        raise ValueError(f"Lỗi khi xử lý file DOCX: {str(e)}")


# =============================================================================
# HÀM 3: extract_text  ←  HÀM ĐIỀU PHỐI TRUNG TÂM (Dispatcher/Router)
# NHIỆM VỤ: Nhận file từ Streamlit, phát hiện định dạng, gọi hàm xử lý đúng
# KIẾN THỨC:
#   - Strategy Pattern: chọn thuật toán (hàm) phù hợp dựa trên điều kiện
#   - io.BytesIO: tạo bản sao file trong RAM để xử lý an toàn
#   - str.endswith(): kiểm tra đuôi mở rộng của tên file
#   - file.seek(0): reset con trỏ đọc về đầu file
# =============================================================================
def extract_text(uploaded_file) -> str:
    """
    Hàm tổng hợp (Dispatcher) để tự động phát hiện định dạng tệp
    và gọi hàm trích xuất văn bản phù hợp.

    Tham số:
        uploaded_file: đối tượng UploadedFile từ Streamlit
                       (có thuộc tính .name, .read(), .seek())
    Trả về:
        Chuỗi văn bản đã trích xuất từ tài liệu
    Ném ra:
        ValueError nếu định dạng không được hỗ trợ
    """
    # .lower(): chuyển tên file sang chữ thường để so sánh không phân biệt hoa/thường
    # Ví dụ: "BaoCao.PDF" → "baocao.pdf"
    file_name = uploaded_file.name.lower()

    # io.BytesIO(): tạo đối tượng "file ảo" trong RAM (In-memory file)
    # Lý do PHẢI dùng BytesIO thay vì dùng uploaded_file trực tiếp:
    #   - Streamlit UploadedFile có con trỏ đọc (file pointer) chỉ đọc được MỘT LẦN
    #   - Sau khi read() xong, con trỏ ở cuối file, gọi read() lần 2 sẽ trả về rỗng
    #   - BytesIO tạo bản sao độc lập trong RAM, có thể seek() về đầu bất cứ lúc nào
    # Kỹ thuật: In-memory buffering
    file_bytes = io.BytesIO(uploaded_file.read())

    # seek(0): di chuyển con trỏ đọc về vị trí 0 (đầu file)
    # Mục đích: reset con trỏ của uploaded_file gốc để Streamlit có thể dùng lại nếu cần
    uploaded_file.seek(0)

    # Kiểm tra phần mở rộng file và gọi hàm parser tương ứng
    # Kỹ thuật: Strategy Pattern - phân nhánh logic xử lý theo loại input
    if file_name.endswith('.pdf'):
        return parse_pdf(file_bytes)

    elif file_name.endswith('.docx') or file_name.endswith('.doc'):
        # Lưu ý kỹ thuật:
        # - .docx: định dạng Open XML hiện đại, python-docx xử lý hoàn hảo
        # - .doc: định dạng nhị phân cũ (Word 97-2003), python-docx CÓ THỂ thất bại
        #         Nếu thất bại, parse_docx sẽ ném ValueError, app.py sẽ bắt lỗi này
        #         và kích hoạt Gemini OCR Fallback để xử lý thay thế
        return parse_docx(file_bytes)

    else:
        # Nếu định dạng không hỗ trợ → ném ValueError với thông báo rõ ràng
        # Người dùng nhìn thấy thông báo này qua st.error() ở app.py
        raise ValueError(
            "Định dạng tệp không được hỗ trợ. "
            "Vui lòng chỉ tải lên tệp PDF (.pdf) hoặc Word (.docx/.doc)."
        )
