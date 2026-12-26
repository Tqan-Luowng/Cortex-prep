import asyncio
import hashlib
import uuid
from pathlib import Path

from app.core.config import Settings
from app.core.errors import (
    EmptyDocumentError,
    FileTooLargeError,
    InvalidFileTypeError,
)
from app.llm.client import GeminiAsyncClient
from app.parsers.chunker import chunk_markdown
from app.parsers.docx_parser import parse_docx_to_markdown
from app.parsers.mode_detector import detect_suggested_mode
from app.parsers.ocr_fallback import ocr_page_image_to_markdown
from app.parsers.pdf_parser import parse_pdf_to_markdown
from app.parsers.style_markers import CORRECT_MARKER
from app.schemas.common import TokenUsage
from app.storage.file_store import FileStore
from app.storage.repository import TutorRepository


class DocumentService:
    def __init__(
        self,
        settings: Settings,
        repo: TutorRepository,
        file_store: FileStore,
        llm_client: GeminiAsyncClient,
    ) -> None:
        self._settings = settings
        self._repo = repo
        self._file_store = file_store
        self._llm = llm_client

    async def ingest_bytes(
        self,
        filename: str,
        file_bytes: bytes,
        *,
        api_key_override: str | None = None,
    ) -> dict:
        ext = Path(filename or "").suffix.lower()
        if ext not in {".pdf", ".docx"}:
            raise InvalidFileTypeError()
        if len(file_bytes) > self._settings.max_upload_bytes:
            raise FileTooLargeError(self._settings.max_upload_mb)
        if not file_bytes:
            raise EmptyDocumentError()

        doc_id = f"doc_{uuid.uuid4().hex[:12]}"
        file_hash = hashlib.sha256(file_bytes).hexdigest()
        warnings: list[str] = []

        if ext == ".pdf":
            parsed = await asyncio.to_thread(
                parse_pdf_to_markdown,
                file_bytes,
                doc_id,
                self._file_store,
                min_chars_per_page=self._settings.min_chars_per_page,
            )
            ocr_pages_done = 0
            scan_pages = [p for p in parsed.pages if p.needs_ocr and p.ocr_image_bytes]
            if scan_pages:
                max_ocr = self._settings.max_ocr_pages_per_upload
                has_key = bool(api_key_override or self._settings.gemini_api_key.strip())
                if not has_key:
                    warnings.append(
                        f"Phát hiện {len(scan_pages)} trang PDF scan nhưng chưa có GEMINI_API_KEY để chạy OCR."
                    )
                else:
                    usage = TokenUsage()
                    for p in scan_pages[:max_ocr]:
                        try:
                            ocr_md = await ocr_page_image_to_markdown(
                                self._llm,
                                p.ocr_image_bytes or b"",
                                api_key_override=api_key_override,
                                usage=usage,
                            )
                            if ocr_md:
                                extra_assets = "\n".join(f"![image](asset:{a})" for a in p.asset_ids)
                                p.markdown = f"{ocr_md}\n\n{extra_assets}".strip()
                                p.clean_char_count = len(ocr_md)
                                ocr_pages_done += 1
                        except Exception as exc:
                            warnings.append(f"OCR thất bại ở trang {p.page_num}: {exc}")
                    if len(scan_pages) > max_ocr:
                        warnings.append(
                            f"Tài liệu có {len(scan_pages)} trang scan, chỉ OCR tối đa {max_ocr} trang mỗi lần upload."
                        )
                    parsed.markdown = "\n\n---\n\n".join(p.markdown for p in parsed.pages if p.markdown).strip()
                    parsed.ocr_pages_count = ocr_pages_done
        else:
            parsed = await asyncio.to_thread(
                parse_docx_to_markdown,
                file_bytes,
                doc_id,
                self._file_store,
            )

        if not parsed.markdown.strip():
            self._file_store.delete_document_files(doc_id)
            raise EmptyDocumentError()

        md_path = await asyncio.to_thread(
            self._file_store.save_markdown, doc_id, parsed.markdown
        )
        chunks = await asyncio.to_thread(
            chunk_markdown,
            parsed.markdown,
            doc_id,
            min_words=self._settings.chunk_min_words,
            max_words=self._settings.chunk_max_words,
            overlap_chars=self._settings.chunk_overlap_chars,
        )
        suggested_mode = detect_suggested_mode(parsed.markdown)
        assets_payload = [
            {
                "asset_id": a.asset_id,
                "filename": a.filename,
                "media_type": a.media_type,
                "page": a.page,
                "size_bytes": a.size_bytes,
                "url": f"/api/v1/documents/{doc_id}/assets/{a.asset_id}",
            }
            for a in parsed.assets
        ]

        saved = await self._repo.create_document(
            {
                "doc_id": doc_id,
                "filename": filename,
                "file_type": ext.lstrip("."),
                "file_hash": file_hash,
                "markdown_path": str(md_path),
                "page_count": parsed.page_count,
                "ocr_pages_count": parsed.ocr_pages_count,
                "asset_count": len(assets_payload),
                "char_count": len(parsed.markdown),
                "word_count": len(parsed.markdown.split()),
                "suggested_mode": suggested_mode,
                "outline": parsed.outline,
                "assets": assets_payload,
            },
            chunks,
        )
        return {
            **saved,
            "warnings": warnings,
            "has_marked_answers": CORRECT_MARKER in parsed.markdown,
        }
