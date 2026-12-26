import re
import unicodedata
from typing import Any

from app.schemas.cram_pack import CramPackV1, CramQuestion

LOCK_OPTION_RE = re.compile(
    r"(tất\s+cả\s+(các\s+)?(đáp\s+án|phương\s+án|ý|câu)\s+trên|"
    r"cả\s+[a-d]\s*(và|,)\s*[a-d]|"
    r"all\s+of\s+the\s+above|none\s+of\s+the\s+above|"
    r"both\s+[a-d]\s+and\s+[a-d])",
    re.IGNORECASE,
)


def slugify(text: str) -> str:
    norm = unicodedata.normalize("NFD", str(text or "deck"))
    norm = "".join(ch for ch in norm if unicodedata.category(ch) != "Mn")
    norm = norm.replace("đ", "d").replace("Đ", "D").lower()
    slug = re.sub(r"[^a-z0-9]+", "-", norm).strip("-")
    return (slug[:60] or "deck")


def _tokenize(text: str) -> set[str]:
    cleaned = re.sub(r"[^\w\s]", " ", text.lower(), flags=re.UNICODE)
    return {t for t in cleaned.split() if len(t) > 1}


def jaccard_similarity(a: str, b: str) -> float:
    ta = _tokenize(a)
    tb = _tokenize(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def should_lock_option_order(options: list[str]) -> bool:
    return any(LOCK_OPTION_RE.search(opt) for opt in options)


def sanitize_question_dict(raw: dict[str, Any], idx: int) -> dict[str, Any] | None:
    stem = str(raw.get("stem") or "").strip()
    if not stem:
        return None
    opts_raw = raw.get("options") or []
    options: list[str] = []
    seen_lower: set[str] = set()
    for opt in opts_raw:
        text = str(opt or "").replace("[MARKED_CORRECT]", "").strip()
        if not text:
            continue
        low = text.lower()
        if low in seen_lower:
            continue
        seen_lower.add(low)
        options.append(text)
    if len(options) < 2:
        return None

    correct_idx = int(raw.get("correctIndex", 0))
    if correct_idx < 0 or correct_idx >= len(options):
        return None

    return {
        "id": str(raw.get("id") or idx + 1),
        "num": int(raw.get("num") or idx + 1),
        "category": str(raw.get("category") or "Chung").strip() or "Chung",
        "kind": "exercise" if raw.get("kind") == "exercise" else "theory",
        "defaultBucket": raw.get("defaultBucket") if raw.get("defaultBucket") in ("A", "B", "C") else "B",
        "isTrap": bool(raw.get("isTrap", False)),
        "clusterId": raw.get("clusterId"),
        "stem": stem,
        "options": options,
        "correctIndex": correct_idx,
        "lockOptionOrder": bool(raw.get("lockOptionOrder")) or should_lock_option_order(options),
        "siblingIds": [str(s) for s in raw.get("siblingIds", []) if s],
        "img": raw.get("img") or None,
        "keyCue": str(raw.get("keyCue") or "").strip(),
        "shortExplain": str(raw.get("shortExplain") or "").strip(),
        "defaultMnemonic": str(raw.get("defaultMnemonic") or "").strip(),
    }


def deduplicate_and_link_siblings(
    questions: list[dict[str, Any]],
    *,
    drop_threshold: float = 0.82,
    sibling_threshold: float = 0.58,
) -> tuple[list[dict[str, Any]], int]:
    """Drop near-duplicate questions and link related variants via siblingIds."""
    kept: list[dict[str, Any]] = []
    dropped = 0
    for q in questions:
        is_dup = False
        for existing in kept:
            sim = jaccard_similarity(q["stem"], existing["stem"])
            if sim >= drop_threshold:
                is_dup = True
                break
        if is_dup:
            dropped += 1
            continue
        kept.append(q)

    # Link siblings among kept questions
    for i in range(len(kept)):
        for j in range(i + 1, len(kept)):
            sim = jaccard_similarity(kept[i]["stem"], kept[j]["stem"])
            if sim >= sibling_threshold:
                if kept[j]["id"] not in kept[i]["siblingIds"]:
                    kept[i]["siblingIds"].append(kept[j]["id"])
                if kept[i]["id"] not in kept[j]["siblingIds"]:
                    kept[j]["siblingIds"].append(kept[i]["id"])

    # Re-index sequential id/num cleanly for study-generated packs if ids collide
    return kept, dropped


def validate_cram_pack(payload: dict[str, Any]) -> CramPackV1:
    """Validate final pack dict against CramPackV1 schema."""
    validated_questions: list[CramQuestion] = []
    for q in payload.get("questions", []):
        model_q = CramQuestion.model_validate(q)
        if model_q.correctIndex >= len(model_q.options):
            raise ValueError(f"Question {model_q.id} has out-of-range correctIndex {model_q.correctIndex}")
        validated_questions.append(model_q)
    data = {**payload, "questions": [q.model_dump() for q in validated_questions]}
    return CramPackV1.model_validate(data)
