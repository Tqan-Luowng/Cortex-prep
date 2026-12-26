import io
from pathlib import Path
from typing import Iterator

import docx
from docx.document import Document as DocxDocument
from docx.oxml.table import CT_Tbl
from docx.oxml.text.paragraph import CT_P
from docx.table import Table
from docx.text.paragraph import Paragraph

from app.parsers.style_markers import (
    CORRECT_MARKER,
    OPTION_LINE_RE,
    ExtractedAsset,
    ParsedDocument,
    ParsedPage,
    is_distinct_color,
)
from app.storage.file_store import FileStore


def _iter_block_items(parent: DocxDocument) -> Iterator[Paragraph | Table]:
    parent_elm = parent.element.body
    for child in parent_elm.iterchildren():
        if isinstance(child, CT_P):
            yield Paragraph(child, parent)
        elif isinstance(child, CT_Tbl):
            yield Table(child, parent)


def _rgb_to_int(color_obj) -> int | None:
    if color_obj is None:
        return None
    rgb = getattr(color_obj, "rgb", None)
    if rgb is None:
        return None
    try:
        return int(str(rgb), 16)
    except (ValueError, TypeError):
        return None


def _analyze_paragraph_answer_styles(para: Paragraph) -> list[str]:
    """Detect visual styling on a paragraph's non-empty runs (bold, color, underline, highlight)."""
    text = para.text.strip()
    if not text:
        return []

    total_chars = 0
    bold_chars = 0
    underline_chars = 0
    color_chars = 0
    highlight_chars = 0

    for run in para.runs:
        rt = run.text or ""
        n = len(rt.strip())
        if n == 0:
            continue
        total_chars += n
        if run.bold:
            bold_chars += n
        if run.underline:
            underline_chars += n
        if is_distinct_color(_rgb_to_int(run.font.color)):
            color_chars += n
        if run.font.highlight_color is not None:
            highlight_chars += n

    if total_chars == 0:
        return []

    tags: list[str] = []
    # Highlight, distinct color, or underline on >= 35% of text is a strong correct-answer marker.
    if highlight_chars / total_chars >= 0.35:
        tags.append("highlight")
    if color_chars / total_chars >= 0.35:
        tags.append("color")
    if underline_chars / total_chars >= 0.35:
        tags.append("underline")
    # Bold is very common in headings/stems, so only treat bold as CORRECT_MARKER on option lines.
    if OPTION_LINE_RE.match(text) and bold_chars / total_chars >= 0.6:
        tags.append("bold")
    return tags


def _extract_paragraph_images(
    para: Paragraph,
    doc: DocxDocument,
    doc_id: str,
    file_store: FileStore,
    img_counter: list[int],
    assets: list[ExtractedAsset],
) -> list[str]:
    """Extract embedded images referenced inside a DOCX paragraph XML."""
    refs: list[str] = []
    ns = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
    r_embed_attr = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed"

    for blip in para._element.findall(".//a:blip", namespaces=ns):
        rel_id = blip.get(r_embed_attr)
        if not rel_id:
            continue
        part = doc.part.related_parts.get(rel_id)
        if part is None:
            continue
        content_type = getattr(part, "content_type", "image/png") or "image/png"
        ext = Path(getattr(part, "partname", "img.png")).suffix.lower() or ".png"
        if ext not in {".png", ".jpg", ".jpeg", ".webp", ".gif"}:
            ext = ".png"
        img_counter[0] += 1
        asset_id = f"docx_img_{img_counter[0]}{ext}"
        data = part.blob
        file_store.save_asset(doc_id, asset_id, data)
        assets.append(
            ExtractedAsset(
                asset_id=asset_id,
                filename=asset_id,
                media_type=content_type,
                page=None,
                size_bytes=len(data),
            )
        )
        refs.append(asset_id)
    return refs


def _table_to_markdown(table: Table) -> str:
    rows_md: list[str] = []
    for r_idx, row in enumerate(table.rows):
        cells: list[str] = []
        for cell in row.cells:
            cell_text = " ".join(p.text.strip() for p in cell.paragraphs if p.text.strip())
            if cells and cells[-1] == cell_text and cell_text:
                cells.append("")
            else:
                cells.append(cell_text.replace("|", "\\|"))
        if any(cells):
            rows_md.append("| " + " | ".join(cells) + " |")
            if r_idx == 0:
                rows_md.append("| " + " | ".join(["---"] * len(cells)) + " |")
    return "\n".join(rows_md)


def parse_docx_to_markdown(
    file_bytes: bytes,
    doc_id: str,
    file_store: FileStore,
) -> ParsedDocument:
    try:
        doc = docx.Document(io.BytesIO(file_bytes))
    except Exception as exc:
        raise ValueError(f"Không thể đọc tệp DOCX: {exc}") from exc

    blocks: list[str] = []
    outline: list[str] = []
    assets: list[ExtractedAsset] = []
    img_counter = [0]

    for item in _iter_block_items(doc):
        if isinstance(item, Paragraph):
            text = item.text.strip()
            style_name = (item.style.name if item.style else "") or ""
            img_refs = _extract_paragraph_images(item, doc, doc_id, file_store, img_counter, assets)

            if text:
                if style_name.lower().startswith("heading"):
                    digits = "".join(ch for ch in style_name if ch.isdigit())
                    level = max(1, min(6, int(digits))) if digits else 2
                    heading_line = f"{'#' * level} {text}"
                    blocks.append(heading_line)
                    outline.append(text)
                else:
                    line = text
                    if style_name.lower().startswith("list"):
                        if not OPTION_LINE_RE.match(line):
                            line = f"- {line}"
                    style_tags = _analyze_paragraph_answer_styles(item)
                    if style_tags:
                        line = f"{line} {CORRECT_MARKER}"
                    blocks.append(line)

            for asset_id in img_refs:
                blocks.append(f"![image](asset:{asset_id})")

        elif isinstance(item, Table):
            md_table = _table_to_markdown(item)
            if md_table:
                blocks.append(md_table)

    full_md = "\n\n".join(blocks).strip()
    page = ParsedPage(
        page_num=1,
        markdown=full_md,
        clean_char_count=len(full_md),
        has_images=bool(assets),
        needs_ocr=False,
        asset_ids=[a.asset_id for a in assets],
    )
    return ParsedDocument(
        markdown=full_md,
        pages=[page],
        assets=assets,
        outline=outline,
        page_count=1,
        ocr_pages_count=0,
    )
