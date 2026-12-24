from __future__ import annotations

from pathlib import Path
import re


_SUBJECT = re.compile(r"^\s*(?:subject(?:\s+name)?|course(?:\s+name)?|paper\s+title)\s*[:\-]\s*(.+)$", re.I)
_COURSE_OUTCOME = re.compile(
    r"^\s*(?:course\s+outcome\s*)?(?P<code>CO\s*[-:]?\s*\d+[a-z]?)\s*[:.\-–—]\s*(?P<description>\S.*)$",
    re.I,
)
_UNIT = re.compile(
    r"^\s*(?:unit|module)\s+([0-9]+|[ivxlcdm]+|[a-z])\s*[:.\-–—]?\s*(.*?)\s*$",
    re.I,
)
_LIST_ITEM = re.compile(r"^(?P<indent>[\t ]*)(?P<marker>[-*•◦▪‣]|\d+(?:\.\d+)*[.)]?|[a-z][.)])\s+(?P<topic>\S.*)$", re.I)


def _clean_title(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip(" \t:.-–—"))


def extract_syllabus(text: str, fallback_subject: str = "Untitled subject") -> dict:
    """Extract explicit subject/unit headings and listed topic hierarchy."""
    subject_name = ""
    title_candidate = ""
    units: list[dict] = []
    course_outcomes: list[dict] = []
    active_unit: dict | None = None
    topic_stack: list[tuple[int, dict]] = []

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        subject_match = _SUBJECT.match(line)
        if subject_match and not subject_name:
            subject_name = _clean_title(subject_match.group(1))
            continue

        outcome_match = _COURSE_OUTCOME.match(line)
        if outcome_match:
            course_outcomes.append(
                {
                    "code": re.sub(r"\s+", "", outcome_match.group("code")).upper(),
                    "description": _clean_title(outcome_match.group("description")),
                }
            )
            continue

        unit_match = _UNIT.match(line)
        if unit_match:
            if not subject_name and title_candidate:
                subject_name = title_candidate
            active_unit = {
                "unit_number": unit_match.group(1).upper(),
                "unit_title": _clean_title(unit_match.group(2)) or f"Unit {unit_match.group(1)}",
                "topics": [],
            }
            units.append(active_unit)
            topic_stack = []
            continue

        if not active_unit and not title_candidate:
            candidate = _clean_title(line)
            if candidate.casefold() not in {
                "syllabus",
                "course syllabus",
                "course outline",
                "curriculum",
                "detailed syllabus",
            } and not re.match(r"^(?:course\s+code|semester|academic\s+year)\s*:", candidate, re.I):
                title_candidate = candidate
            continue

        if not active_unit:
            continue
        item_match = _LIST_ITEM.match(raw_line)
        if item_match:
            topic_name = _clean_title(item_match.group("topic"))
            if not topic_name:
                continue
            indent = len(item_match.group("indent").expandtabs(4))
            topic = {"name": topic_name, "subtopics": []}
            while topic_stack and indent <= topic_stack[-1][0]:
                topic_stack.pop()
            if topic_stack:
                topic_stack[-1][1]["subtopics"].append(topic)
            else:
                active_unit["topics"].append(topic)
            topic_stack.append((indent, topic))
            continue

        # A plain non-heading line inside a unit is retained as a topic.
        if not _UNIT.match(line) and len(line) > 2:
            topic = {"name": _clean_title(line), "subtopics": []}
            active_unit["topics"].append(topic)
            topic_stack = [(0, topic)]

    if not subject_name:
        subject_name = title_candidate
    if not subject_name:
        subject_name = Path(fallback_subject).stem.strip() or "Untitled subject"
    return {"subject_name": subject_name, "units": units, "course_outcomes": course_outcomes}
