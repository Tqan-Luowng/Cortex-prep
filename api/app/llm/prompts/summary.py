def build_chunk_summary_prompt(heading_path: str, content: str) -> str:
    return f"""
Bạn là trợ giảng chuyên nghiệp. Hãy đọc đoạn tài liệu sau (Mục: {heading_path}) và trích xuất JSON theo schema yêu cầu:
- section_summary: tóm tắt cô đọng 2-4 câu giữ nguyên ý chính xác
- key_concepts: 3-8 khái niệm/cơ chế/quy tắc cốt lõi
- confusable_pairs: các cặp khái niệm dễ nhầm trong đoạn này (nếu có)
- keyword_cues: các cặp từ khóa -> kết luận nhanh
- knowledge_density: chấm 1-5 (1: giới thiệu ngắn, 5: rất dày kiến thức trọng tâm)

NỘI DUNG:
{content}
""".strip()


def build_reduce_summary_prompt(section_digests: str) -> str:
    return f"""
Bạn là chuyên gia sư phạm. Dưới đây là bản tóm tắt của TẤT CẢ các phần trong tài liệu (từ đầu đến cuối).
Hãy hợp nhất thành bản tóm tắt toàn diện theo JSON schema:
- overview: tổng quan chủ đề, mục đích và phạm vi tài liệu
- sections: giữ đầy đủ các phần chính theo thứ tự từ đầu đến cuối
- core_takeaways: các nguyên lý/kiến thức nền tảng quan trọng nhất
- learning_objectives: mục tiêu người học đạt được sau khi nắm vững tài liệu

CÁC PHẦN:
{section_digests}
""".strip()
