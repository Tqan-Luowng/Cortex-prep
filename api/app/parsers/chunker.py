import re
import uuid
from dataclasses import dataclass

from app.parsers.style_markers import ASSET_REF_RE, CORRECT_MARKER

HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")


@dataclass
class MarkdownSection:
    heading_path: str
    content: str
    page_start: int | None = None
    page_end: int | None = None


def _split_large_text(text: str, max_words: int, overlap_chars: int) -> list[str]:
    words = text.split()
    if len(words) <= max_words:
        return [text]

    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    parts: list[str] = []
    current: list[str] = []
    current_words = 0

    for para in paragraphs:
        p_words = len(para.split())
        if current and current_words + p_words > max_words:
            chunk_str = "\n\n".join(current)
            parts.append(chunk_str)
            overlap = chunk_str[-overlap_chars:].strip() if overlap_chars > 0 else ""
            current = [overlap, para] if overlap else [para]
            current_words = sum(len(x.split()) for x in current)
        else:
            current.append(para)
            current_words += p_words

    if current:
        parts.append("\n\n".join(current))
    return parts


def chunk_markdown(
    markdown: str,
    doc_id: str,
    *,
    min_words: int = 250,
    max_words: int = 2200,
    overlap_chars: int = 150,
) -> list[dict]:
    """Split Markdown by heading hierarchy, merge tiny sections, and split huge ones."""
    lines = markdown.splitlines()
    heading_stack: list[tuple[int, str]] = []
    raw_sections: list[MarkdownSection] = []
    buffer: list[str] = []
    current_path = "Tổng quan"

    def _flush() -> None:
        text = "\n".join(buffer).strip()
        if text:
            raw_sections.append(MarkdownSection(heading_path=current_path, content=text))
        buffer.clear()

    for line in lines:
        match = HEADING_RE.match(line)
        if match:
            _flush()
            level = len(match.group(1))
            title = match.group(2).strip()
            while heading_stack and heading_stack[-1][0] >= level:
                heading_stack.pop()
            heading_stack.append((level, title))
            current_path = " > ".join(t for _, t in heading_stack)
            buffer.append(line)
        else:
            buffer.append(line)
    _flush()

    if not raw_sections:
        return []

    # Merge small consecutive sections to preserve context
    merged: list[MarkdownSection] = []
    for sec in raw_sections:
        if not merged:
            merged.append(sec)
            continue
        prev = merged[-1]
        prev_words = len(prev.content.split())
        sec_words = len(sec.content.split())
        if prev_words < min_words and prev_words + sec_words <= max_words:
            merged[-1] = MarkdownSection(
                heading_path=prev.heading_path if prev_words >= sec_words else sec.heading_path,
                content=f"{prev.content}\n\n{sec.content}",
            )
        else:
            merged.append(sec)

    # Split oversized sections cleanly
    final_chunks: list[dict] = []
    order_idx = 0
    for sec in merged:
        sub_parts = _split_large_text(sec.content, max_words=max_words, overlap_chars=overlap_chars)
        for part in sub_parts:
            asset_ids = list(dict.fromkeys(ASSET_REF_RE.findall(part)))
            final_chunks.append(
                {
                    "chunk_id": f"ch_{uuid.uuid4().hex[:10]}",
                    "doc_id": doc_id,
                    "order_idx": order_idx,
                    "heading_path": sec.heading_path,
                    "content": part,
                    "char_count": len(part),
                    "word_count": len(part.split()),
                    "page_start": sec.page_start,
                    "page_end": sec.page_end,
                    "has_marked_answers": CORRECT_MARKER in part,
                    "asset_ids": asset_ids,
                }
            )
            order_idx += 1

    return final_chunks
