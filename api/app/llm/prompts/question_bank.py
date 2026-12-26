def build_bank_extraction_prompt(chunk_text: str) -> str:
    return f"""
Bạn là bộ trích xuất ngân hàng câu hỏi trắc nghiệm chính xác tuyệt đối.
Hãy trích xuất TẤT CẢ câu hỏi trắc nghiệm có trong đoạn văn bản sau.

QUY TẮC BẮT BUỘC:
1. GIỮ NGUYÊN VĂN nội dung câu hỏi (stem) và các phương án trả lời (options). KHÔNG diễn đạt lại, KHÔNG tự sửa chữ.
2. Xóa nhãn đánh dấu nội bộ "[MARKED_CORRECT]" khỏi chuỗi options trả về, nhưng BẮT BUỘC dùng nó để xác định đúng `correctIndex` và đặt `answer_source = "marked_style"`.
3. Nếu văn bản có dòng ghi đáp án rõ (VD: "Đáp án: B"), dùng đáp án đó và đặt `answer_source = "explicit"`.
4. Nếu câu hỏi không có bất kỳ dấu hiệu đáp án nào, giải cẩn thận nhất có thể và đặt `answer_source = "inferred"`.
5. Giữ nguyên số thứ tự câu gốc ở trường `num` (nếu có).
6. Nếu có tham chiếu ảnh `asset:<ten_file>`, ghi `<ten_file>` vào trường `img`.
7. Nếu đoạn không có câu hỏi trắc nghiệm nào, trả về mảng rỗng.

VĂN BẢN:
{chunk_text}
""".strip()


def build_bank_enrichment_prompt(items_json: str) -> str:
    return f"""
Bạn là chuyên gia phân loại câu hỏi ôn thi cho CramEngine.
Hãy trả về metadata làm giàu cho TỪNG câu hỏi theo đúng `id` (KHÔNG sửa nội dung câu hỏi hay đáp án gốc).

Với mỗi câu:
- category: tên chương/chủ đề ngắn gọn nhất quán
- kind: "theory" hoặc "exercise"
- defaultBucket: "A" (cơ bản/dễ suy ra), "B" (hiểu bản chất), "C" (thuần ghi nhớ)
- isTrap: true nếu câu dễ nhầm/bẫy ngôn từ/dễ sai
- keyCue: từ khóa neo ngắn gọn plain text
- shortExplain: giải thích 1-2 câu plain text vì sao đúng & vì sao phương án nhiễu dễ sai
- defaultMnemonic: mẹo nhớ ngắn (nếu hữu ích)

DANH SÁCH CÂU HỎI:
{items_json}
""".strip()
