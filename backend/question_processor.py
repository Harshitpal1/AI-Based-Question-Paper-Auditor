from __future__ import annotations

import re


_QUESTION_MARKER = re.compile(
    r"^\s*(?P<label>"
    r"(?:Q(?:uestion)?\s*\.?\s*\d{1,3}(?:\s*[\(\[]\s*[a-z]\s*[\)\]])?"
    r"|\d{1,3}\s*[\(\[]\s*[a-z]\s*[\)\]]"
    r"|\d{1,3}[.)](?!\d)"
    r"|\([a-z]\)|[a-z][.)])"
    r")(?=\s|[:\-.)]|$)\s*[:\-.)]?\s*(?P<body>.*)$",
    re.IGNORECASE,
)
_MARKS_AT_END = re.compile(
    r"\s*(?:\[\s*(\d+)\s*(?:marks?|m)\s*\]|\(\s*(\d+)\s*marks?\s*\)|\b(\d+)\s*marks?)\s*$",
    re.IGNORECASE,
)
_SUBQUESTION = re.compile(r"(?:(?:Q(?:uestion)?\s*\.?\s*)?\d{1,3}\s*)?[\(\[]\s*([a-z])\s*[\)\]]$", re.I)


def _normalize_number(label: str, parent_number: str | None) -> tuple[str, str | None]:
    label = re.sub(r"\s+", "", label)
    if label.lower().startswith(("q", "question")):
        prefix = "Q"
        digits = re.search(r"\d+", label)
        major = digits.group(0) if digits else label
        sub = _SUBQUESTION.search(label)
        number = f"{prefix}{major}"
        if sub:
            return f"{number}({sub.group(1).lower()})", number
        return number, None

    sub = _SUBQUESTION.search(label)
    if sub:
        major = re.search(r"\d+", label)
        parent = major.group(0) if major else parent_number
        if parent:
            return f"{parent}({sub.group(1).lower()})", parent
        return f"({sub.group(1).lower()})", parent_number

    if re.fullmatch(r"\([a-z]\)", label, re.I):
        letter = label[1].lower()
        return f"{parent_number}({letter})" if parent_number else f"({letter})", parent_number

    main = re.fullmatch(r"(\d{1,3})[.)]", label)
    if main:
        return main.group(1), None

    alpha = re.fullmatch(r"([a-z])[.)]", label, re.I)
    if alpha:
        letter = alpha.group(1).lower()
        return f"{parent_number}({letter})" if parent_number else f"({letter})", parent_number
    return label, parent_number


def extract_questions(text: str) -> list[dict[str, int | str | None]]:
    """Split page text into numbered questions, retaining hierarchical labels."""
    extracted: list[dict[str, int | str | None]] = []
    current: dict[str, int | str | None] | None = None
    current_parent: str | None = None

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        match = _QUESTION_MARKER.match(line)
        if match:
            if current:
                extracted.append(current)
            number, parent = _normalize_number(match.group("label"), current_parent)
            if parent is not None:
                current_parent = parent
            elif not _SUBQUESTION.search(match.group("label")):
                current_parent = number
            body = match.group("body").strip()
            current = {
                "question_number": number,
                "parent_question_number": parent,
                "text": body,
                "marks": None,
                "position": len(extracted) + 1,
            }
        elif current:
            current["text"] = f"{current['text']} {line}".strip()

    if current:
        extracted.append(current)

    for position, question in enumerate(extracted, start=1):
        question["position"] = position
        question_text = str(question["text"]).strip()
        marks_match = _MARKS_AT_END.search(question_text)
        if marks_match:
            marks = next((value for value in marks_match.groups() if value is not None), None)
            question["marks"] = int(marks) if marks else None
            question_text = question_text[: marks_match.start()].rstrip()
        question["text"] = re.sub(r"\s+", " ", question_text)
    return [question for question in extracted if str(question["text"]).strip()]
