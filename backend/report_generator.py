from __future__ import annotations

from datetime import datetime
from io import BytesIO
import textwrap

import pymupdf


def _flatten_report(data: dict) -> list[str]:
    lines = [
        "AI-BASED QUESTION PAPER AUDIT",
        f"Generated: {datetime.now().astimezone().strftime('%Y-%m-%d %H:%M %Z')}",
        "",
        "DOCUMENT INFORMATION",
        f"Paper: {data['audit'].get('paper', 'Unknown')}",
        f"Subject: {data['audit'].get('subject', 'Unknown')}",
        f"PDF pages: {data['audit'].get('page_count', 0)}",
        f"Processing status: {data['audit'].get('document_status', 'unknown')}",
        f"Total extracted questions: {len(data['questions'])}",
        "",
        "EXTRACTED QUESTIONS",
    ]
    if data["questions"]:
        for item in data["questions"]:
            marks = f" ({item['marks']} marks)" if item.get("marks") is not None else ""
            lines.append(f"{item['question_number']}{marks}: {item['question_text']}")
    else:
        lines.append("No questions were extracted.")

    coverage_value = data.get("coverage_percentage")
    lines.extend(
        [
            "",
            "OVERALL AUDIT SUMMARY",
            f"Extracted questions: {len(data['questions'])}",
            f"Bloom predictions stored: {len(data.get('bloom', []))}",
            f"Course Outcome mappings stored: {len(data.get('co_mappings', []))}",
            f"Syllabus topics assessed: {len(data.get('coverage', []))}",
            f"Syllabus coverage score: {'not analyzed' if coverage_value is None else f'{coverage_value:.1f}%'}",
            f"Difficulty predictions stored: {len(data.get('difficulty', []))}",
            f"Repeated-question candidate groups: {len(data.get('duplicate_groups', []))}",
            "",
        "BLOOM'S TAXONOMY",
        ]
    )
    bloom = data.get("bloom", [])
    if bloom:
        counts: dict[str, int] = {}
        for item in bloom:
            counts[item["predicted_label"]] = counts.get(item["predicted_label"], 0) + 1
        lines.extend(f"{level}: {counts.get(level, 0)}" for level in ("Remember", "Understand", "Apply", "Analyze", "Evaluate", "Create"))
        lines.extend(
            f"{item['question_number']}: {item['predicted_label']} ({item['confidence']:.0%})"
            for item in bloom
        )
    else:
        lines.append("Not analyzed.")

    lines.extend(["", "COURSE OUTCOME MAPPING"])
    mappings = data.get("co_mappings", [])
    if mappings:
        for item in mappings:
            lines.append(
                f"{item['question_number']} -> {item['outcome_code']} "
                f"({item['confidence']:.0%} similarity){' [verified]' if item['verified'] else ''}"
            )
    else:
        lines.append("No official Course Outcomes were supplied or mapped.")

    lines.extend(["", "SYLLABUS COVERAGE"])
    coverage = data.get("coverage", [])
    if coverage:
        lines.append(f"Coverage score: {data.get('coverage_percentage', 0):.1f}% (Covered=1, Partial=0.5, Uncovered=0)")
        for item in coverage:
            refs = ", ".join(item["related_question_numbers"]) or "none"
            lines.append(
                f"Unit {item['unit_number']} · {item['topic_name']}: {item['coverage_status']} "
                f"({item['confidence']:.0%}); related questions: {refs}"
            )
    else:
        lines.append("No syllabus coverage analysis is available.")

    lines.extend(["", "DIFFICULTY ANALYSIS"])
    difficulty = data.get("difficulty", [])
    if difficulty:
        counts = {level: sum(item["predicted_label"] == level for item in difficulty) for level in ("Easy", "Medium", "Difficult")}
        lines.extend(f"{level}: {count}" for level, count in counts.items())
        lines.extend(
            f"{item['question_number']}: {item['predicted_label']} ({item['confidence']:.0%})"
            for item in difficulty
        )
    else:
        lines.append("Not analyzed.")

    lines.extend(["", "REPEATED QUESTION REVIEW"])
    groups = data.get("duplicate_groups", [])
    if groups:
        for group in groups:
            members = "; ".join(
                f"{member['paper']} · {member['question_number']} ({member['similarity']:.0%})"
                for member in group["members"]
            )
            lines.append(
                f"{group['match_type']}{' [reviewer-confirmed]' if group['confirmed'] else ' [unconfirmed candidate]'}: {members}"
            )
    else:
        lines.append("No exact or above-threshold semantic candidate groups were found.")

    findings = []
    if not bloom:
        findings.append("Bloom classification has not been run.")
    if not mappings:
        findings.append("Official course outcomes are not available; CO alignment cannot be assessed.")
    if not coverage:
        findings.append("Syllabus coverage has not been assessed against an uploaded syllabus.")
    elif any(item["coverage_status"] == "Uncovered" for item in coverage):
        names = [item["topic_name"] for item in coverage if item["coverage_status"] == "Uncovered"]
        findings.append("Review uncovered syllabus topics: " + ", ".join(names))
    if any(not item["confirmed"] for item in groups):
        findings.append("Review semantic/exact candidate groups before treating them as repeated questions.")
    if not findings:
        findings.append("No automated gaps were identified by the analyses currently stored; review individual predictions before academic use.")
    lines.extend(["", "GAPS AND RECOMMENDATIONS", *[f"- {finding}" for finding in findings]])
    lines.extend(["", "MODEL LIMITATIONS", "Model similarity scores and provider confidence estimates are not calibrated accuracy probabilities.", "Local prototype-based classifications are experimental; manually verify before academic decisions."])
    return lines


def generate_audit_pdf(data: dict) -> bytes:
    """Create a self-contained, paginated PDF report using the existing PyMuPDF dependency."""
    document = pymupdf.open()
    page = document.new_page()
    y = 55
    for line in _flatten_report(data):
        heading = line.isupper() and len(line) > 2
        wrapped = textwrap.wrap(line, width=92) or [""]
        for text in wrapped:
            if y > 785:
                page = document.new_page()
                y = 55
            page.insert_text(
                (55, y),
                text,
                fontsize=14 if heading else 9.5,
                fontname="helv",
                color=(0.12, 0.25, 0.48) if heading else (0.18, 0.22, 0.30),
            )
            y += 21 if heading else 14
        if heading:
            y += 4
    output = BytesIO()
    document.save(output)
    document.close()
    return output.getvalue()
