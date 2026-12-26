def build_explain_wrong_prompt(
    items_json: str,
    context_text: str,
    learner_profile: str,
) -> str:
    ctx_section = f"\nTÀI LIỆU THAM KHẢO LIÊN QUAN:\n{context_text}\n" if context_text.strip() else ""
    return f"""
Bạn là Trợ giảng sư phạm tận tâm. Người học vừa làm sai hoặc đoán bừa các câu hỏi dưới đây.
Nhiệm vụ: CHỈ chẩn đoán lỗ hổng gốc và giải thích THẬT KỸ từng câu để người học hiểu bản chất rồi tự làm lại chính các câu đó.
KHÔNG sinh thêm câu hỏi mới.

Hồ sơ người học: {learner_profile or "Không cung cấp"}
{ctx_section}
DANH SÁCH CÂU SAI / ĐOÁN BỪA:
{items_json}

YÊU CẦU ĐẦU RA (JSON plain text rõ ràng, dễ đọc trực tiếp trên UI không render Markdown):
1. weakness_patterns: gom nhóm các câu sai cùng chủ đề/lỗ hổng gốc:
   - topic, question_ids, root_cause (nhầm bản chất ở đâu), conceptual_fix (cách hiểu đúng ngắn gọn).
2. explanations: giải thích từng câu theo đúng question_id:
   - why_correct: giải thích sâu vì sao đáp án đúng (bám tài liệu nếu có).
   - why_user_choice_wrong: nếu có user_selected_index khác correct_index, giải thích cụ thể vì sao phương án người học chọn bị sai; nếu user_selected_index là null hoặc was_guess = true, đặt null hoặc giải thích ngắn điểm dễ phân vân giữa các phương án nhiễu.
   - common_trap: bẫy tư duy cần cảnh giác.
   - mental_model_tip: cách nhớ bản chất để không sai lại.
""".strip()
