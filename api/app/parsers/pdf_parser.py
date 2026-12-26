from statistics import median

import pymupdf

from app.parsers.style_markers import (
    CORRECT_MARKER,
    OPTION_LINE_RE,
    ExtractedAsset,
    ParsedDocument,
    ParsedPage,
    is_distinct_color,
)
from app.storage.file_store import FileStore


def _median_body_font_size(doc: pymupdf.Document) -> float:
    sizes: list[float] = []
    sample_pages = min(len(doc), 10)
    for idx in range(sample_pages):
        page_dict = doc[idx].get_text("dict")
        for block in page_dict.get("blocks", []):
            if block.get("type") != 0:
                continue
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    txt = (span.get("text") or "").strip()
                    size = span.get("size")
                    if txt and isinstance(size, (int, float)) and size > 4:
                        sizes.append(float(size))
    return float(median(sizes)) if sizes else 11.0


def _collect_underline_and_highlight_rects(page: pymupdf.Page) -> list[pymupdf.Rect]:
    rects: list[pymupdf.Rect] = []
    annots = page.annots()
    if annots:
        for annot in annots:
            # 8 = Highlight, 9 = Underline in PDF spec / PyMuPDF
            if annot.type and annot.type[0] in (8, 9):
                rects.append(annot.rect)
    return rects


def _rect_overlaps_any(bbox: tuple[float, float, float, float], rects: list[pymupdf.Rect]) -> bool:
    if not rects:
        return False
    r = pymupdf.Rect(bbox)
    for target in rects:
        if r.intersects(target):
            return True
    return False


def _line_is_visually_marked_correct(
    line_text: str,
    spans: list[dict],
    annot_rects: list[pymupdf.Rect],
    is_heading: bool,
) -> bool:
    if is_heading or not line_text.strip():
        return False

    total_chars = 0
    bold_chars = 0
    color_chars = 0
    annot_chars = 0

    for span in spans:
        txt = (span.get("text") or "").strip()
        n = len(txt)
        if n == 0:
            continue
        total_chars += n
        flags = int(span.get("flags", 0))
        is_bold = bool(flags & 16)
        color = span.get("color")
        if is_bold:
            bold_chars += n
        if isinstance(color, int) and is_distinct_color(color):
            color_chars += n
        bbox = span.get("bbox")
        if bbox and _rect_overlaps_any(bbox, annot_rects):
            annot_chars += n

    if total_chars == 0:
        return False
    if annot_chars / total_chars >= 0.35:
        return True
    if color_chars / total_chars >= 0.35:
        return True
    if OPTION_LINE_RE.match(line_text) and bold_chars / total_chars >= 0.6:
        return True
    return False


def _extract_page_images(
    doc: pymupdf.Document,
    page: pymupdf.Page,
    page_num: int,
    doc_id: str,
    file_store: FileStore,
    seen_xrefs: set[int],
    assets: list[ExtractedAsset],
) -> list[str]:
    refs: list[str] = []
    img_idx = 0
    for img_info in page.get_images(full=True):
        xref = int(img_info[0])
        if xref in seen_xrefs:
            continue
        seen_xrefs.add(xref)
        try:
            extracted = doc.extract_image(xref)
        except Exception:
            continue
        if not extracted:
            continue
        raw_bytes = extracted.get("image")
        if not raw_bytes:
            continue
        width = int(extracted.get("width", 0))
        height = int(extracted.get("height", 0))
        if width and height and (width < 40 or height < 40):
            # Skip tiny spacer/icon images
            continue
        ext = str(extracted.get("ext", "png")).lower()
        if ext not in {"png", "jpg", "jpeg", "webp"}:
            ext = "png"
        img_idx += 1
        asset_id = f"pdf_p{page_num}_img{img_idx}.{ext}"
        file_store.save_asset(doc_id, asset_id, raw_bytes)
        assets.append(
            ExtractedAsset(
                asset_id=asset_id,
                filename=asset_id,
                media_type=f"image/{'jpeg' if ext == 'jpg' else ext}",
                page=page_num,
                size_bytes=len(raw_bytes),
            )
        )
        refs.append(asset_id)
    return refs


def parse_pdf_to_markdown(
    file_bytes: bytes,
    doc_id: str,
    file_store: FileStore,
    *,
    min_chars_per_page: int = 40,
) -> ParsedDocument:
    try:
        doc = pymupdf.open(stream=file_bytes, filetype="pdf")
    except Exception as exc:
        raise ValueError(f"Không thể đọc tệp PDF: {exc}") from exc

    try:
        body_size = _median_body_font_size(doc)
        pages: list[ParsedPage] = []
        assets: list[ExtractedAsset] = []
        outline: list[str] = []
        seen_xrefs: set[int] = set()

        for page_idx in range(len(doc)):
            page = doc[page_idx]
            page_num = page_idx + 1
            annot_rects = _collect_underline_and_highlight_rects(page)
            page_dict = page.get_text("dict")

            md_lines: list[str] = []
            clean_chars = 0

            for block in page_dict.get("blocks", []):
                if block.get("type") != 0:
                    continue
                for line in block.get("lines", []):
                    spans = line.get("spans", [])
                    line_text = "".join(s.get("text", "") for s in spans).strip()
                    if not line_text:
                        continue
                    clean_chars += len(line_text)
                    max_span_size = max((float(s.get("size", 0)) for s in spans), default=body_size)
                    is_heading = max_span_size >= body_size * 1.28 and len(line_text) <= 140

                    if is_heading:
                        level = 1 if max_span_size >= body_size * 1.6 else 2
                        md_lines.append(f"{'#' * level} {line_text}")
                        outline.append(line_text)
                    else:
                        if _line_is_visually_marked_correct(line_text, spans, annot_rects, is_heading=False):
                            md_lines.append(f"{line_text} {CORRECT_MARKER}")
                        else:
                            md_lines.append(line_text)

            has_images = bool(page.get_images(full=True))
            page_asset_ids = _extract_page_images(
                doc, page, page_num, doc_id, file_store, seen_xrefs, assets
            )

            needs_ocr = clean_chars < min_chars_per_page and has_images
            ocr_bytes: bytes | None = None
            if needs_ocr:
                pix = page.get_pixmap(dpi=150)
                ocr_bytes = pix.tobytes("png")

            for asset_id in page_asset_ids:
                md_lines.append(f"![image](asset:{asset_id})")

            page_md = "\n".join(md_lines).strip()
            pages.append(
                ParsedPage(
                    page_num=page_num,
                    markdown=page_md,
                    clean_char_count=clean_chars,
                    has_images=has_images,
                    needs_ocr=needs_ocr,
                    ocr_image_bytes=ocr_bytes,
                    asset_ids=page_asset_ids,
                )
            )

        full_md = "\n\n---\n\n".join(p.markdown for p in pages if p.markdown).strip()
        return ParsedDocument(
            markdown=full_md,
            pages=pages,
            assets=assets,
            outline=outline,
            page_count=len(pages),
            ocr_pages_count=0,
        )
    finally:
        doc.close()
