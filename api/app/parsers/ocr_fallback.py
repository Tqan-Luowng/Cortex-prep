from google.genai import types

from app.llm.client import GeminiAsyncClient
from app.schemas.common import TokenUsage


async def ocr_page_image_to_markdown(
    llm_client: GeminiAsyncClient,
    image_bytes: bytes,
    *,
    mime_type: str = "image/png",
    model: str | None = None,
    api_key_override: str | None = None,
    usage: TokenUsage | None = None,
) -> str:
    """Extract clean Markdown text from a scanned PDF page image using Gemini Vision."""
    prompt = (
        "Hãy trích xuất toàn bộ văn bản từ trang tài liệu scan này sang định dạng Markdown sạch. "
        "Giữ nguyên cấu trúc tiêu đề (#, ##), danh sách, bảng biểu và ký hiệu đáp án nếu có. "
        "Không thêm nhận xét hay giải thích bên ngoài."
    )
    image_part = types.Part.from_bytes(data=image_bytes, mime_type=mime_type)
    return await llm_client.generate_text(
        contents=[image_part, prompt],
        model=model,
        temperature=0.1,
        api_key_override=api_key_override,
        usage=usage,
        stage="ocr_page",
    )
