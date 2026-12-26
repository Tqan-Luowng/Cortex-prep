from app.parsers.style_markers import CORRECT_MARKER, OPTION_LINE_RE, QUESTION_LINE_RE


def detect_suggested_mode(markdown: str) -> str:
    """Heuristic classifier: 'question_bank' if MCQ patterns dominate, else 'study_material'."""
    lines = [ln.strip() for ln in markdown.splitlines() if ln.strip()]
    if not lines:
        return "study_material"

    question_hits = sum(1 for ln in lines if QUESTION_LINE_RE.match(ln))
    option_hits = sum(1 for ln in lines if OPTION_LINE_RE.match(ln))
    marker_hits = markdown.count(CORRECT_MARKER)

    # If document has at least 3 question stems + 8 option lines, OR clear marked answers
    if (question_hits >= 3 and option_hits >= 8) or (option_hits >= 12 and marker_hits >= 2):
        return "question_bank"
    return "study_material"
