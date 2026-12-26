import re
from dataclasses import dataclass, field

CORRECT_MARKER = "[MARKED_CORRECT]"
OPTION_LINE_RE = re.compile(r"^\s*([A-Ea-e])[.)\]:]\s+")
QUESTION_LINE_RE = re.compile(r"^\s*(?:Câu|Cau|Question|Q|Bài|Bai)\s*\d+\s*[:.)\-]?", re.IGNORECASE)
ASSET_REF_RE = re.compile(r"!\[[^\]]*\]\(asset:([^)]+)\)")


def is_distinct_color(rgb_int: int | None) -> bool:
    """Return True if an RGB integer represents a noticeable non-black/non-gray color."""
    if rgb_int is None:
        return False
    r = (rgb_int >> 16) & 0xFF
    g = (rgb_int >> 8) & 0xFF
    b = rgb_int & 0xFF
    # Ignore near-black and near-white
    if r < 60 and g < 60 and b < 60:
        return False
    if r > 220 and g > 220 and b > 220:
        return False
    # Ignore neutral grays
    spread = max(r, g, b) - min(r, g, b)
    return spread >= 35


def is_reddish_or_accent(rgb_int: int | None) -> bool:
    if not is_distinct_color(rgb_int):
        return False
    r = (rgb_int >> 16) & 0xFF
    g = (rgb_int >> 8) & 0xFF
    b = rgb_int & 0xFF
    # Red, dark red, green, or bright blue are all common answer highlights
    if r >= 130 and (r - g >= 40 or r - b >= 40):
        return True
    if g >= 110 and g - r >= 35 and g - b >= 20:
        return True
    if b >= 140 and b - r >= 40:
        return True
    return False


@dataclass
class ExtractedAsset:
    asset_id: str
    filename: str
    media_type: str
    page: int | None = None
    size_bytes: int = 0


@dataclass
class ParsedPage:
    page_num: int
    markdown: str
    clean_char_count: int
    has_images: bool
    needs_ocr: bool = False
    ocr_image_bytes: bytes | None = None
    asset_ids: list[str] = field(default_factory=list)


@dataclass
class ParsedDocument:
    markdown: str
    pages: list[ParsedPage]
    assets: list[ExtractedAsset]
    outline: list[str]
    page_count: int
    ocr_pages_count: int
    warnings: list[str] = field(default_factory=list)
