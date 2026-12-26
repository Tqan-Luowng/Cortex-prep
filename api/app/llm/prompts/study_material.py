def build_study_questions_prompt(
    heading_path: str,
    content: str,
    cluster_id: str,
    cluster_title: str,
    num_questions: int,
    confusable_pairs_text: str,
    batch_focus: str,
) -> str:
    return f"""
Bạn là chuyên gia thiết kế câu hỏi kiểm tra hiểu sâu (CHỐNG HỌC VẸT).
Hãy soạn chính xác {num_questions} câu hỏi trắc nghiệm bằng tiếng Việt dựa trên tài liệu sau.

Cụm kiến thức: {cluster_title} (clusterId: {cluster_id})
Mục tài liệu: {heading_path}
Trọng tâm batch này: {batch_focus}
Các cặp khái niệm dễ nhầm cần khai thác: {confusable_pairs_text or "(tự xác định từ tài liệu)"}

YÊU CẦU TƯ DUY HIỂU SÂU:
- Phân bổ câu hỏi đa dạng theo 4 tầng:
  1) Khái niệm & Cơ chế (hỏi tại sao / hệ quả, không chép nguyên văn định nghĩa)
  2) Tình huống ứng dụng / kịch bản / đoạn code ngắn
  3) Phân biệt cặp dễ nhầm (A vs B)
  4) Bẫy / phản ví dụ / tìm nhận định sai (gắn isTrap = true)
- Mỗi câu có đúng 4 phương án phân biệt rõ ràng, không trùng lặp, viết dạng plain text (không dùng cú pháp Markdown phức tạp).
- correctIndex là số nguyên 0..3.
- shortExplain: giải thích ngắn gọn 1-2 câu plain text vì sao đáp án đúng và vì sao phương án nhiễu dễ sai.
- keyCue: từ khóa neo ngắn gọn cho Tờ Chốt Hạ.
- defaultMnemonic: mẹo nhớ ngắn (ưu tiên cho câu nhóm C hoặc TRAP).
- defaultBucket: "A" (cơ bản/dễ suy ra), "B" (hiểu bản chất), "C" (cần ghi nhớ).

TÀI LIỆU:
{content}
""".strip()


def build_strategy_prompt(title: str, learner_profile: str, clusters_overview: str, stats_text: str) -> str:
    return f"""
Bạn là chuyên gia chiến lược ôn thi cho CramEngine.
Dựa trên tổng quan các cụm kiến thức và thống kê bộ đề dưới đây, hãy tạo chiến lược ôn tập ngắn gọn, đánh thẳng vào điểm dễ mất điểm:
Tên bộ đề: {title}
Hồ sơ người học: {learner_profile or "Người học muốn hiểu sâu bản chất tài liệu"}
Thống kê câu hỏi: {stats_text}

CÁC CỤM KIẾN THỨC:
{clusters_overview}

Yêu cầu:
- summary: 2-3 câu thực dụng chỉ rõ vùng trọng tâm.
- timeAllocation: 5 pha chuẩn (triage, compress, drill, deathlist, lastlook), tổng khoảng 60 phút.
- eliminationRules: 3-6 quy tắc loại trừ nhanh (id: R1, R2..., title, spot, action).
""".strip()
