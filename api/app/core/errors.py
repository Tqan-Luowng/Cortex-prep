from typing import Any


class AppError(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 400,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or {}


class InvalidFileTypeError(AppError):
    def __init__(self, message: str = "Chỉ hỗ trợ tệp PDF (.pdf) hoặc Word (.docx).") -> None:
        super().__init__("INVALID_FILE_TYPE", message, status_code=400)


class FileTooLargeError(AppError):
    def __init__(self, max_mb: int) -> None:
        super().__init__(
            "FILE_TOO_LARGE",
            f"Dung lượng tệp vượt quá giới hạn {max_mb} MB.",
            status_code=413,
            details={"max_mb": max_mb},
        )


class EmptyDocumentError(AppError):
    def __init__(self, message: str = "Không trích xuất được nội dung văn bản từ tài liệu.") -> None:
        super().__init__("EMPTY_DOCUMENT", message, status_code=422)


class DocumentNotFoundError(AppError):
    def __init__(self, doc_id: str) -> None:
        super().__init__(
            "DOCUMENT_NOT_FOUND",
            f"Không tìm thấy tài liệu '{doc_id}'.",
            status_code=404,
            details={"doc_id": doc_id},
        )


class AssetNotFoundError(AppError):
    def __init__(self, doc_id: str, asset_name: str) -> None:
        super().__init__(
            "ASSET_NOT_FOUND",
            f"Không tìm thấy ảnh/asset '{asset_name}' trong tài liệu '{doc_id}'.",
            status_code=404,
            details={"doc_id": doc_id, "asset_name": asset_name},
        )


class JobNotFoundError(AppError):
    def __init__(self, job_id: str) -> None:
        super().__init__(
            "JOB_NOT_FOUND",
            f"Không tìm thấy tác vụ '{job_id}'.",
            status_code=404,
            details={"job_id": job_id},
        )


class UnauthorizedError(AppError):
    def __init__(self, message: str = "Thiếu hoặc sai X-API-Key.") -> None:
        super().__init__("UNAUTHORIZED", message, status_code=401)


class MissingGeminiKeyError(AppError):
    def __init__(self) -> None:
        super().__init__(
            "MISSING_GEMINI_KEY",
            "Chưa cấu hình GEMINI_API_KEY trên server hoặc trong header X-Gemini-Key.",
            status_code=400,
        )


class LLMTimeoutError(AppError):
    def __init__(self, message: str = "Gemini API phản hồi quá thời gian chờ.") -> None:
        super().__init__("LLM_TIMEOUT", message, status_code=504)


class LLMRateLimitedError(AppError):
    def __init__(self, message: str = "Gemini API đang bị giới hạn tốc độ, vui lòng thử lại sau.") -> None:
        super().__init__("LLM_RATE_LIMITED", message, status_code=429)


class LLMSchemaError(AppError):
    def __init__(self, message: str = "Dữ liệu JSON từ Gemini không khớp schema yêu cầu.") -> None:
        super().__init__("LLM_SCHEMA_ERROR", message, status_code=502)


class LLMUpstreamError(AppError):
    def __init__(self, message: str = "Lỗi khi gọi Gemini API.") -> None:
        super().__init__("LLM_UPSTREAM_ERROR", message, status_code=502)
