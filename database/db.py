from __future__ import annotations

from contextlib import contextmanager
import json
import os
from pathlib import Path
import sqlite3
from typing import Iterator


DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "auditor.sqlite3"
DB_PATH = Path(os.environ.get("QUESTION_AUDITOR_DB", DEFAULT_DB_PATH))

_SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS subjects (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL COLLATE NOCASE UNIQUE,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY,
    subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE RESTRICT,
    document_type TEXT NOT NULL CHECK (document_type IN ('question_paper', 'syllabus')),
    filename TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    page_count INTEGER NOT NULL DEFAULT 0,
    extracted_text TEXT NOT NULL DEFAULT '',
    page_texts_json TEXT NOT NULL DEFAULT '[]',
    ocr_pages_json TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL,
    error_message TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(document_type, sha256)
);

CREATE TABLE IF NOT EXISTS audit_records (
    id INTEGER PRIMARY KEY,
    subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE RESTRICT,
    document_id INTEGER NOT NULL UNIQUE REFERENCES documents(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS questions (
    id INTEGER PRIMARY KEY,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    question_number TEXT NOT NULL,
    parent_question_number TEXT,
    question_text TEXT NOT NULL,
    marks INTEGER,
    position INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS syllabus (
    id INTEGER PRIMARY KEY,
    subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
    document_id INTEGER NOT NULL UNIQUE REFERENCES documents(id) ON DELETE CASCADE,
    subject_name TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS syllabus_units (
    id INTEGER PRIMARY KEY,
    syllabus_id INTEGER NOT NULL REFERENCES syllabus(id) ON DELETE CASCADE,
    unit_number TEXT NOT NULL,
    unit_title TEXT NOT NULL,
    position INTEGER NOT NULL,
    UNIQUE(syllabus_id, unit_number)
);

CREATE TABLE IF NOT EXISTS syllabus_topics (
    id INTEGER PRIMARY KEY,
    unit_id INTEGER NOT NULL REFERENCES syllabus_units(id) ON DELETE CASCADE,
    parent_topic_id INTEGER REFERENCES syllabus_topics(id) ON DELETE CASCADE,
    topic_name TEXT NOT NULL,
    position INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_results (
    id INTEGER PRIMARY KEY,
    audit_record_id INTEGER NOT NULL REFERENCES audit_records(id) ON DELETE CASCADE,
    result_type TEXT NOT NULL,
    result_json TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(audit_record_id, result_type)
);

CREATE TABLE IF NOT EXISTS course_outcomes (
    id INTEGER PRIMARY KEY,
    subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
    code TEXT NOT NULL,
    description TEXT NOT NULL,
    source_document_id INTEGER REFERENCES documents(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(subject_id, code)
);

CREATE TABLE IF NOT EXISTS analysis_runs (
    id INTEGER PRIMARY KEY,
    audit_record_id INTEGER NOT NULL REFERENCES audit_records(id) ON DELETE CASCADE,
    analysis_type TEXT NOT NULL,
    model_name TEXT NOT NULL,
    status TEXT NOT NULL,
    details_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS question_analyses (
    id INTEGER PRIMARY KEY,
    question_id INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
    analysis_type TEXT NOT NULL,
    predicted_label TEXT NOT NULL,
    confidence REAL NOT NULL CHECK (confidence >= 0 AND confidence <= 1),
    rationale TEXT NOT NULL DEFAULT '',
    model_name TEXT NOT NULL,
    verified INTEGER NOT NULL DEFAULT 0 CHECK (verified IN (0, 1)),
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(question_id, analysis_type)
);

CREATE TABLE IF NOT EXISTS question_co_mappings (
    question_id INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
    course_outcome_id INTEGER NOT NULL REFERENCES course_outcomes(id) ON DELETE CASCADE,
    confidence REAL NOT NULL CHECK (confidence >= 0 AND confidence <= 1),
    rationale TEXT NOT NULL DEFAULT '',
    model_name TEXT NOT NULL,
    verified INTEGER NOT NULL DEFAULT 0 CHECK (verified IN (0, 1)),
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(question_id, course_outcome_id)
);

CREATE TABLE IF NOT EXISTS question_co_reviews (
    question_id INTEGER PRIMARY KEY REFERENCES questions(id) ON DELETE CASCADE,
    verified INTEGER NOT NULL DEFAULT 0 CHECK (verified IN (0, 1)),
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS coverage_results (
    id INTEGER PRIMARY KEY,
    audit_record_id INTEGER NOT NULL REFERENCES audit_records(id) ON DELETE CASCADE,
    syllabus_topic_id INTEGER NOT NULL REFERENCES syllabus_topics(id) ON DELETE CASCADE,
    coverage_status TEXT NOT NULL CHECK (coverage_status IN ('Covered', 'Partial', 'Uncovered')),
    confidence REAL NOT NULL CHECK (confidence >= 0 AND confidence <= 1),
    rationale TEXT NOT NULL,
    related_question_ids_json TEXT NOT NULL DEFAULT '[]',
    model_name TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(audit_record_id, syllabus_topic_id)
);

CREATE TABLE IF NOT EXISTS similar_question_groups (
    id INTEGER PRIMARY KEY,
    audit_record_id INTEGER NOT NULL REFERENCES audit_records(id) ON DELETE CASCADE,
    group_key TEXT NOT NULL,
    match_type TEXT NOT NULL CHECK (match_type IN ('Exact duplicate', 'Semantic candidate')),
    threshold REAL NOT NULL CHECK (threshold >= 0 AND threshold <= 1),
    confirmed INTEGER NOT NULL DEFAULT 0 CHECK (confirmed IN (0, 1)),
    model_name TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(audit_record_id, group_key)
);

CREATE TABLE IF NOT EXISTS similar_question_members (
    group_id INTEGER NOT NULL REFERENCES similar_question_groups(id) ON DELETE CASCADE,
    question_id INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
    similarity REAL NOT NULL CHECK (similarity >= 0 AND similarity <= 1),
    PRIMARY KEY(group_id, question_id)
);

CREATE INDEX IF NOT EXISTS idx_documents_subject ON documents(subject_id);
CREATE INDEX IF NOT EXISTS idx_audits_created ON audit_records(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_questions_document ON questions(document_id, position);
CREATE INDEX IF NOT EXISTS idx_syllabus_units ON syllabus_units(syllabus_id, position);
CREATE INDEX IF NOT EXISTS idx_question_analyses_question ON question_analyses(question_id);
CREATE INDEX IF NOT EXISTS idx_coverage_audit ON coverage_results(audit_record_id);
CREATE INDEX IF NOT EXISTS idx_similarity_audit ON similar_question_groups(audit_record_id);
"""


@contextmanager
def _connect(db_path: str | Path | None = None) -> Iterator[sqlite3.Connection]:
    path = Path(db_path or DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=15)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 15000")
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def initialize_database(db_path: str | Path | None = None) -> None:
    path = Path(db_path or DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript(_SCHEMA)


def _row_dict(row: sqlite3.Row | None) -> dict | None:
    return dict(row) if row is not None else None


def create_subject(name: str, db_path: str | Path | None = None) -> dict:
    clean_name = " ".join(name.split())
    if not clean_name:
        raise ValueError("Subject name cannot be empty.")
    with _connect(db_path) as connection:
        connection.execute("INSERT OR IGNORE INTO subjects(name) VALUES (?)", (clean_name,))
        row = connection.execute("SELECT * FROM subjects WHERE name = ? COLLATE NOCASE", (clean_name,)).fetchone()
        return _row_dict(row) or {}


def get_subject(subject_id: int, db_path: str | Path | None = None) -> dict | None:
    with _connect(db_path) as connection:
        return _row_dict(connection.execute("SELECT * FROM subjects WHERE id = ?", (subject_id,)).fetchone())


def list_subjects(db_path: str | Path | None = None) -> list[dict]:
    with _connect(db_path) as connection:
        return [dict(row) for row in connection.execute("SELECT * FROM subjects ORDER BY name")]


def save_course_outcome(subject_id: int, code: str, description: str,
                        source_document_id: int | None = None,
                        db_path: str | Path | None = None) -> dict:
    clean_code = " ".join(code.split()).upper()
    clean_description = " ".join(description.split())
    if not clean_code or not clean_description:
        raise ValueError("Both outcome code and description are required.")
    with _connect(db_path) as connection:
        connection.execute(
            """INSERT INTO course_outcomes(subject_id, code, description, source_document_id)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(subject_id, code) DO UPDATE SET
                   description = excluded.description,
                   source_document_id = COALESCE(excluded.source_document_id, course_outcomes.source_document_id),
                   updated_at = CURRENT_TIMESTAMP""",
            (subject_id, clean_code, clean_description, source_document_id),
        )
        return _row_dict(
            connection.execute(
                "SELECT * FROM course_outcomes WHERE subject_id = ? AND code = ?",
                (subject_id, clean_code),
            ).fetchone()
        ) or {}


def list_course_outcomes(subject_id: int, db_path: str | Path | None = None) -> list[dict]:
    with _connect(db_path) as connection:
        return [
            dict(row)
            for row in connection.execute(
                "SELECT * FROM course_outcomes WHERE subject_id = ? ORDER BY code",
                (subject_id,),
            )
        ]


def delete_course_outcome(outcome_id: int, db_path: str | Path | None = None) -> None:
    with _connect(db_path) as connection:
        connection.execute("DELETE FROM course_outcomes WHERE id = ?", (outcome_id,))


def update_subject(subject_id: int, name: str, db_path: str | Path | None = None) -> None:
    clean_name = " ".join(name.split())
    if not clean_name:
        raise ValueError("Subject name cannot be empty.")
    with _connect(db_path) as connection:
        connection.execute("UPDATE subjects SET name = ? WHERE id = ?", (clean_name, subject_id))


def delete_subject(subject_id: int, db_path: str | Path | None = None) -> None:
    with _connect(db_path) as connection:
        connection.execute("DELETE FROM subjects WHERE id = ?", (subject_id,))


def create_document(
    *,
    subject_id: int,
    document_type: str,
    filename: str,
    sha256: str,
    page_count: int = 0,
    extracted_text: str = "",
    page_texts: list[dict] | None = None,
    ocr_pages: list[int] | None = None,
    status: str = "processing",
    error_message: str | None = None,
    db_path: str | Path | None = None,
) -> tuple[dict, bool]:
    if document_type not in {"question_paper", "syllabus"}:
        raise ValueError("document_type must be 'question_paper' or 'syllabus'.")
    with _connect(db_path) as connection:
        cursor = connection.execute(
            """INSERT OR IGNORE INTO documents
               (subject_id, document_type, filename, sha256, page_count, extracted_text,
                page_texts_json, ocr_pages_json, status, error_message)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                subject_id,
                document_type,
                filename,
                sha256,
                page_count,
                extracted_text,
                json.dumps(page_texts or [], ensure_ascii=False),
                json.dumps(ocr_pages or []),
                status,
                error_message,
            ),
        )
        inserted = cursor.rowcount == 1
        row = connection.execute(
            "SELECT * FROM documents WHERE document_type = ? AND sha256 = ?",
            (document_type, sha256),
        ).fetchone()
        return _row_dict(row) or {}, inserted


def get_document(document_id: int, db_path: str | Path | None = None) -> dict | None:
    with _connect(db_path) as connection:
        return _row_dict(connection.execute("SELECT * FROM documents WHERE id = ?", (document_id,)).fetchone())


def get_document_by_hash(document_type: str, sha256: str,
                         db_path: str | Path | None = None) -> dict | None:
    with _connect(db_path) as connection:
        return _row_dict(
            connection.execute(
                "SELECT * FROM documents WHERE document_type = ? AND sha256 = ?",
                (document_type, sha256),
            ).fetchone()
        )


def list_documents(db_path: str | Path | None = None) -> list[dict]:
    with _connect(db_path) as connection:
        return [
            dict(row)
            for row in connection.execute(
                """SELECT d.*, s.name AS subject_name
                   FROM documents d JOIN subjects s ON s.id = d.subject_id
                   ORDER BY d.created_at DESC, d.id DESC"""
            )
        ]


def update_document(document_id: int, *, status: str, page_count: int | None = None,
                    extracted_text: str | None = None, error_message: str | None = None,
                    page_texts: list[dict] | None = None, ocr_pages: list[int] | None = None,
                    db_path: str | Path | None = None) -> None:
    assignments = ["status = ?", "error_message = ?"]
    values: list = [status, error_message]
    if page_count is not None:
        assignments.append("page_count = ?")
        values.append(page_count)
    if extracted_text is not None:
        assignments.append("extracted_text = ?")
        values.append(extracted_text)
    if page_texts is not None:
        assignments.append("page_texts_json = ?")
        values.append(json.dumps(page_texts, ensure_ascii=False))
    if ocr_pages is not None:
        assignments.append("ocr_pages_json = ?")
        values.append(json.dumps(ocr_pages))
    values.append(document_id)
    with _connect(db_path) as connection:
        connection.execute(f"UPDATE documents SET {', '.join(assignments)} WHERE id = ?", values)


def delete_document(document_id: int, db_path: str | Path | None = None) -> None:
    with _connect(db_path) as connection:
        connection.execute("DELETE FROM documents WHERE id = ?", (document_id,))


def create_audit_record(subject_id: int, document_id: int, title: str, status: str,
                        db_path: str | Path | None = None) -> dict:
    with _connect(db_path) as connection:
        connection.execute(
            """INSERT INTO audit_records(subject_id, document_id, title, status)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(document_id) DO UPDATE SET title = excluded.title, status = excluded.status,
                   updated_at = CURRENT_TIMESTAMP""",
            (subject_id, document_id, title, status),
        )
        return _row_dict(connection.execute("SELECT * FROM audit_records WHERE document_id = ?", (document_id,)).fetchone()) or {}


def get_audit_by_document(document_id: int, db_path: str | Path | None = None) -> dict | None:
    with _connect(db_path) as connection:
        return _row_dict(
            connection.execute("SELECT * FROM audit_records WHERE document_id = ?", (document_id,)).fetchone()
        )


def get_audit_record(audit_id: int, db_path: str | Path | None = None) -> dict | None:
    with _connect(db_path) as connection:
        return _row_dict(
            connection.execute("SELECT * FROM audit_records WHERE id = ?", (audit_id,)).fetchone()
        )


def delete_audit_record(audit_id: int, db_path: str | Path | None = None) -> None:
    with _connect(db_path) as connection:
        connection.execute("DELETE FROM audit_records WHERE id = ?", (audit_id,))


def update_audit_status(audit_id: int, status: str, db_path: str | Path | None = None) -> None:
    with _connect(db_path) as connection:
        connection.execute(
            "UPDATE audit_records SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (status, audit_id),
        )


def list_audits(db_path: str | Path | None = None) -> list[dict]:
    with _connect(db_path) as connection:
        return [
            dict(row)
            for row in connection.execute(
                """SELECT a.id AS audit_id, a.title AS paper, s.id AS subject_id, s.name AS subject,
                          a.status, a.created_at, d.id AS document_id, d.filename,
                          d.page_count, d.status AS document_status,
                          (SELECT COUNT(*) FROM questions q WHERE q.document_id = d.id) AS question_count
                   FROM audit_records a
                   JOIN subjects s ON s.id = a.subject_id
                   JOIN documents d ON d.id = a.document_id
                   ORDER BY a.created_at DESC, a.id DESC"""
            )
        ]


def save_questions(document_id: int, questions: list[dict], db_path: str | Path | None = None) -> None:
    with _connect(db_path) as connection:
        connection.execute("DELETE FROM questions WHERE document_id = ?", (document_id,))
        connection.executemany(
            """INSERT INTO questions
               (document_id, question_number, parent_question_number, question_text, marks, position)
               VALUES (?, ?, ?, ?, ?, ?)""",
            [
                (
                    document_id,
                    str(question["question_number"]),
                    question.get("parent_question_number"),
                    str(question["text"]),
                    question.get("marks"),
                    int(question.get("position", index)),
                )
                for index, question in enumerate(questions, start=1)
            ],
        )


def list_questions(document_id: int, db_path: str | Path | None = None) -> list[dict]:
    with _connect(db_path) as connection:
        return [
            dict(row)
            for row in connection.execute(
                "SELECT * FROM questions WHERE document_id = ? ORDER BY position, id",
                (document_id,),
            )
        ]


def list_audit_questions(audit_record_id: int, db_path: str | Path | None = None) -> list[dict]:
    with _connect(db_path) as connection:
        return [
            dict(row)
            for row in connection.execute(
                """SELECT q.*, d.filename AS paper, s.name AS subject
                   FROM questions q
                   JOIN documents d ON d.id = q.document_id
                   JOIN subjects s ON s.id = d.subject_id
                   JOIN audit_records a ON a.document_id = d.id
                   WHERE a.id = ? ORDER BY q.position, q.id""",
                (audit_record_id,),
            )
        ]


def list_subject_questions(subject_id: int, db_path: str | Path | None = None) -> list[dict]:
    with _connect(db_path) as connection:
        return [
            dict(row)
            for row in connection.execute(
                """SELECT q.*, d.filename AS paper, s.name AS subject, a.id AS audit_record_id
                   FROM questions q
                   JOIN documents d ON d.id = q.document_id
                   JOIN subjects s ON s.id = d.subject_id
                   JOIN audit_records a ON a.document_id = d.id
                   WHERE a.subject_id = ? AND d.document_type = 'question_paper'
                   ORDER BY d.created_at, q.position, q.id""",
                (subject_id,),
            )
        ]



def update_question(question_id: int, question_number: str, question_text: str,
                    marks: int | None, parent_question_number: str | None = None,
                    db_path: str | Path | None = None) -> None:
    clean_text = question_text.strip()
    if not clean_text:
        raise ValueError("Question text cannot be empty.")
    with _connect(db_path) as connection:
        question = connection.execute(
            """SELECT q.question_number, q.parent_question_number, q.question_text, q.marks,
                      a.id AS audit_record_id
               FROM questions q
               LEFT JOIN audit_records a ON a.document_id = q.document_id
               WHERE q.id = ?""",
            (question_id,),
        ).fetchone()
        if question is None:
            raise ValueError("The question to update does not exist.")
        clean_number = question_number.strip()
        clean_parent = parent_question_number.strip() if parent_question_number and parent_question_number.strip() else None
        changed = (
            clean_number != question["question_number"]
            or clean_parent != question["parent_question_number"]
            or clean_text != question["question_text"]
            or marks != question["marks"]
        )
        connection.execute(
            """UPDATE questions SET question_number = ?, parent_question_number = ?,
               question_text = ?, marks = ? WHERE id = ?""",
            (
                clean_number,
                clean_parent,
                clean_text,
                marks,
                question_id,
            ),
        )
        audit_id = question["audit_record_id"]
        if changed and audit_id is not None:
            connection.execute(
                """DELETE FROM question_analyses
                   WHERE question_id IN (
                       SELECT q.id FROM questions q
                       JOIN audit_records a ON a.document_id = q.document_id
                       WHERE a.id = ?
                   )""",
                (audit_id,),
            )
            connection.execute(
                """DELETE FROM question_co_mappings
                   WHERE question_id IN (
                       SELECT q.id FROM questions q
                       JOIN audit_records a ON a.document_id = q.document_id
                       WHERE a.id = ?
                   )""",
                (audit_id,),
            )
            connection.execute(
                """DELETE FROM question_co_reviews
                   WHERE question_id IN (
                       SELECT q.id FROM questions q
                       JOIN audit_records a ON a.document_id = q.document_id
                       WHERE a.id = ?
                   )""",
                (audit_id,),
            )
            connection.execute("DELETE FROM coverage_results WHERE audit_record_id = ?", (audit_id,))
            connection.execute("DELETE FROM similar_question_groups WHERE audit_record_id = ?", (audit_id,))
            connection.execute(
                "DELETE FROM audit_results WHERE audit_record_id = ? AND result_type = 'phase3_summary'",
                (audit_id,),
            )
            connection.execute(
                "UPDATE analysis_runs SET status = 'superseded' WHERE audit_record_id = ? AND status = 'completed'",
                (audit_id,),
            )


def delete_question(question_id: int, db_path: str | Path | None = None) -> None:
    with _connect(db_path) as connection:
        connection.execute("DELETE FROM questions WHERE id = ?", (question_id,))


def save_question_analysis(question_id: int, analysis_type: str, predicted_label: str,
                           confidence: float, rationale: str, model_name: str,
                           verified: bool = False, db_path: str | Path | None = None) -> None:
    with _connect(db_path) as connection:
        connection.execute(
            """INSERT INTO question_analyses
               (question_id, analysis_type, predicted_label, confidence, rationale, model_name, verified)
               VALUES (?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(question_id, analysis_type) DO UPDATE SET
                   predicted_label = excluded.predicted_label, confidence = excluded.confidence,
                   rationale = excluded.rationale, model_name = excluded.model_name,
                   verified = excluded.verified, updated_at = CURRENT_TIMESTAMP""",
            (question_id, analysis_type, predicted_label, confidence, rationale, model_name, int(verified)),
        )


def list_question_analyses(audit_record_id: int, analysis_type: str,
                           db_path: str | Path | None = None) -> list[dict]:
    with _connect(db_path) as connection:
        return [
            dict(row)
            for row in connection.execute(
                """SELECT qa.*, q.question_number, q.question_text, q.position, q.document_id
                   FROM question_analyses qa JOIN questions q ON q.id = qa.question_id
                   JOIN audit_records a ON a.document_id = q.document_id
                   WHERE a.id = ? AND qa.analysis_type = ? ORDER BY q.position""",
                (audit_record_id, analysis_type),
            )
        ]


def save_question_co_mapping(question_id: int, outcome_id: int, confidence: float,
                             rationale: str, model_name: str, verified: bool = False,
                             db_path: str | Path | None = None) -> None:
    with _connect(db_path) as connection:
        connection.execute(
            """INSERT INTO question_co_mappings
               (question_id, course_outcome_id, confidence, rationale, model_name, verified)
               VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(question_id, course_outcome_id) DO UPDATE SET
                   confidence = excluded.confidence, rationale = excluded.rationale,
                   model_name = excluded.model_name, verified = excluded.verified,
                   updated_at = CURRENT_TIMESTAMP""",
            (question_id, outcome_id, confidence, rationale, model_name, int(verified)),
        )


def replace_question_co_mappings(question_id: int, mappings: list[dict],
                                 db_path: str | Path | None = None) -> None:
    with _connect(db_path) as connection:
        connection.execute("DELETE FROM question_co_mappings WHERE question_id = ?", (question_id,))
        connection.executemany(
            """INSERT INTO question_co_mappings
               (question_id, course_outcome_id, confidence, rationale, model_name, verified)
               VALUES (?, ?, ?, ?, ?, ?)""",
            [
                (
                    question_id,
                    mapping["outcome_id"],
                    float(mapping["confidence"]),
                    mapping.get("rationale", ""),
                    mapping.get("model_name", "manual"),
                    int(mapping.get("verified", True)),
                )
                for mapping in mappings
            ],
        )


def list_question_co_mappings(audit_record_id: int, db_path: str | Path | None = None) -> list[dict]:
    with _connect(db_path) as connection:
        return [
            dict(row)
            for row in connection.execute(
                """SELECT m.*, q.question_number, q.question_text, q.position,
                          co.code AS outcome_code, co.description AS outcome_description
                   FROM question_co_mappings m
                   JOIN questions q ON q.id = m.question_id
                   JOIN course_outcomes co ON co.id = m.course_outcome_id
                   JOIN audit_records a ON a.document_id = q.document_id
                   WHERE a.id = ? ORDER BY q.position, m.confidence DESC""",
                (audit_record_id,),
            )
        ]


def save_question_co_review(question_id: int, verified: bool,
                             db_path: str | Path | None = None) -> None:
    with _connect(db_path) as connection:
        connection.execute(
            """INSERT INTO question_co_reviews(question_id, verified)
               VALUES (?, ?)
               ON CONFLICT(question_id) DO UPDATE SET
                   verified = excluded.verified, updated_at = CURRENT_TIMESTAMP""",
            (question_id, int(verified)),
        )


def list_question_co_reviews(audit_record_id: int,
                             db_path: str | Path | None = None) -> list[dict]:
    with _connect(db_path) as connection:
        return [
            dict(row)
            for row in connection.execute(
                """SELECT r.question_id, r.verified, r.updated_at
                   FROM question_co_reviews r
                   JOIN questions q ON q.id = r.question_id
                   JOIN audit_records a ON a.document_id = q.document_id
                   WHERE a.id = ? ORDER BY q.position""",
                (audit_record_id,),
            )
        ]


def list_subject_syllabi(subject_id: int, db_path: str | Path | None = None) -> list[dict]:
    with _connect(db_path) as connection:
        return [
            dict(row)
            for row in connection.execute(
                """SELECT sy.*, d.filename, d.created_at AS document_created_at
                   FROM syllabus sy JOIN documents d ON d.id = sy.document_id
                   WHERE sy.subject_id = ? ORDER BY d.created_at DESC""",
                (subject_id,),
            )
        ]


def list_syllabus_topics(syllabus_id: int, db_path: str | Path | None = None) -> list[dict]:
    with _connect(db_path) as connection:
        return [
            dict(row)
            for row in connection.execute(
                """SELECT t.*, u.unit_number, u.unit_title, u.position AS unit_position,
                          parent.topic_name AS parent_topic_name
                   FROM syllabus_topics t JOIN syllabus_units u ON u.id = t.unit_id
                   LEFT JOIN syllabus_topics parent ON parent.id = t.parent_topic_id
                   WHERE u.syllabus_id = ? ORDER BY u.position, t.id""",
                (syllabus_id,),
            )
        ]


def save_coverage_result(audit_record_id: int, topic_id: int, coverage_status: str,
                         confidence: float, rationale: str, question_ids: list[int],
                         model_name: str, db_path: str | Path | None = None) -> None:
    with _connect(db_path) as connection:
        connection.execute(
            """INSERT INTO coverage_results
               (audit_record_id, syllabus_topic_id, coverage_status, confidence,
                rationale, related_question_ids_json, model_name)
               VALUES (?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(audit_record_id, syllabus_topic_id) DO UPDATE SET
                   coverage_status = excluded.coverage_status, confidence = excluded.confidence,
                   rationale = excluded.rationale, related_question_ids_json = excluded.related_question_ids_json,
                   model_name = excluded.model_name, updated_at = CURRENT_TIMESTAMP""",
            (
                audit_record_id,
                topic_id,
                coverage_status,
                confidence,
                rationale,
                json.dumps(question_ids),
                model_name,
            ),
        )


def replace_coverage_results(audit_record_id: int, results: list[dict],
                             db_path: str | Path | None = None) -> None:
    with _connect(db_path) as connection:
        connection.execute("DELETE FROM coverage_results WHERE audit_record_id = ?", (audit_record_id,))
        connection.executemany(
            """INSERT INTO coverage_results
               (audit_record_id, syllabus_topic_id, coverage_status, confidence,
                rationale, related_question_ids_json, model_name)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            [
                (
                    audit_record_id,
                    int(item["id"]),
                    item["coverage_status"],
                    float(item["confidence"]),
                    item["rationale"],
                    json.dumps([related["question_id"] for related in item["related_questions"]]),
                    item["model_name"],
                )
                for item in results
                if item.get("id") is not None
            ],
        )


def list_coverage_results(audit_record_id: int, db_path: str | Path | None = None) -> list[dict]:
    with _connect(db_path) as connection:
        return [
            {**dict(row), "related_question_ids": json.loads(row["related_question_ids_json"])}
            for row in connection.execute(
                """SELECT cr.*, t.topic_name, t.parent_topic_id, u.unit_number, u.unit_title
                   FROM coverage_results cr
                   JOIN syllabus_topics t ON t.id = cr.syllabus_topic_id
                   JOIN syllabus_units u ON u.id = t.unit_id
                   WHERE cr.audit_record_id = ? ORDER BY u.position, t.position""",
                (audit_record_id,),
            )
        ]


def replace_similarity_groups(audit_record_id: int, groups: list[dict],
                              threshold: float, model_name: str,
                              db_path: str | Path | None = None) -> None:
    with _connect(db_path) as connection:
        connection.execute("DELETE FROM similar_question_groups WHERE audit_record_id = ?", (audit_record_id,))
        for index, group in enumerate(groups, start=1):
            cursor = connection.execute(
                """INSERT INTO similar_question_groups
                   (audit_record_id, group_key, match_type, threshold, model_name)
                   VALUES (?, ?, ?, ?, ?)""",
                (audit_record_id, f"group-{index}", group["match_type"], threshold, model_name),
            )
            group_id = int(cursor.lastrowid)
            connection.executemany(
                """INSERT INTO similar_question_members(group_id, question_id, similarity)
                   VALUES (?, ?, ?)""",
                [
                    (group_id, member["question_id"], member["similarity"])
                    for member in group["members"]
                ],
            )


def set_similarity_group_confirmed(group_id: int, confirmed: bool,
                                   db_path: str | Path | None = None) -> None:
    with _connect(db_path) as connection:
        connection.execute(
            "UPDATE similar_question_groups SET confirmed = ? WHERE id = ?",
            (int(confirmed), group_id),
        )


def list_similarity_groups(audit_record_id: int, db_path: str | Path | None = None) -> list[dict]:
    with _connect(db_path) as connection:
        groups = [
            dict(row)
            for row in connection.execute(
                "SELECT * FROM similar_question_groups WHERE audit_record_id = ? ORDER BY id",
                (audit_record_id,),
            )
        ]
        for group in groups:
            group["members"] = [
                dict(row)
                for row in connection.execute(
                    """SELECT m.*, q.question_number, q.question_text, q.document_id,
                              d.filename AS paper
                       FROM similar_question_members m JOIN questions q ON q.id = m.question_id
                       JOIN documents d ON d.id = q.document_id
                       WHERE m.group_id = ? ORDER BY q.document_id, q.position""",
                    (group["id"],),
                )
            ]
        return groups


def create_analysis_run(audit_record_id: int, analysis_type: str, model_name: str,
                        status: str, details: dict | None = None,
                        db_path: str | Path | None = None) -> int:
    with _connect(db_path) as connection:
        cursor = connection.execute(
            """INSERT INTO analysis_runs(audit_record_id, analysis_type, model_name, status, details_json)
               VALUES (?, ?, ?, ?, ?)""",
            (audit_record_id, analysis_type, model_name, status, json.dumps(details or {}, ensure_ascii=False)),
        )
        return int(cursor.lastrowid)


def list_analysis_runs(audit_record_id: int, db_path: str | Path | None = None) -> list[dict]:
    with _connect(db_path) as connection:
        return [
            {**dict(row), "details": json.loads(row["details_json"])}
            for row in connection.execute(
                "SELECT * FROM analysis_runs WHERE audit_record_id = ? ORDER BY created_at DESC, id DESC",
                (audit_record_id,),
            )
        ]

def save_syllabus(document_id: int, subject_id: int, subject_name: str, units: list[dict],
                  db_path: str | Path | None = None) -> dict:
    with _connect(db_path) as connection:
        connection.execute(
            """INSERT INTO syllabus(subject_id, document_id, subject_name) VALUES (?, ?, ?)
               ON CONFLICT(document_id) DO UPDATE SET subject_id = excluded.subject_id,
                   subject_name = excluded.subject_name""",
            (subject_id, document_id, subject_name),
        )
        syllabus = connection.execute("SELECT * FROM syllabus WHERE document_id = ?", (document_id,)).fetchone()
        syllabus_id = int(syllabus["id"])
        connection.execute("DELETE FROM syllabus_units WHERE syllabus_id = ?", (syllabus_id,))
        for unit_position, unit in enumerate(units, start=1):
            cursor = connection.execute(
                """INSERT INTO syllabus_units(syllabus_id, unit_number, unit_title, position)
                   VALUES (?, ?, ?, ?)""",
                (syllabus_id, str(unit["unit_number"]), str(unit["unit_title"]), unit_position),
            )
            unit_id = int(cursor.lastrowid)
            _insert_topics(connection, unit_id, unit.get("topics", []))
        return dict(syllabus)


def _insert_topics(connection: sqlite3.Connection, unit_id: int, topics: list[dict],
                   parent_id: int | None = None) -> None:
    for position, topic in enumerate(topics, start=1):
        cursor = connection.execute(
            """INSERT INTO syllabus_topics(unit_id, parent_topic_id, topic_name, position)
               VALUES (?, ?, ?, ?)""",
            (unit_id, parent_id, str(topic["name"]), position),
        )
        _insert_topics(connection, unit_id, topic.get("subtopics", []), int(cursor.lastrowid))


def get_syllabus(document_id: int, db_path: str | Path | None = None) -> dict | None:
    with _connect(db_path) as connection:
        syllabus = connection.execute(
            """SELECT sy.*, s.name AS subject FROM syllabus sy
               JOIN subjects s ON s.id = sy.subject_id WHERE sy.document_id = ?""",
            (document_id,),
        ).fetchone()
        if syllabus is None:
            return None
        result = dict(syllabus)
        units = connection.execute(
            "SELECT * FROM syllabus_units WHERE syllabus_id = ? ORDER BY position",
            (syllabus["id"],),
        ).fetchall()
        result["units"] = []
        for unit in units:
            unit_data = dict(unit)
            unit_data["topics"] = _get_topics(connection, int(unit["id"]))
            result["units"].append(unit_data)
        return result


def delete_syllabus(document_id: int, db_path: str | Path | None = None) -> None:
    with _connect(db_path) as connection:
        connection.execute("DELETE FROM syllabus WHERE document_id = ?", (document_id,))


def _get_topics(connection: sqlite3.Connection, unit_id: int, parent_id: int | None = None) -> list[dict]:
    if parent_id is None:
        rows = connection.execute(
            "SELECT * FROM syllabus_topics WHERE unit_id = ? AND parent_topic_id IS NULL ORDER BY position",
            (unit_id,),
        ).fetchall()
    else:
        rows = connection.execute(
            "SELECT * FROM syllabus_topics WHERE unit_id = ? AND parent_topic_id = ? ORDER BY position",
            (unit_id, parent_id),
        ).fetchall()
    topics = []
    for row in rows:
        topic = dict(row)
        topic["subtopics"] = _get_topics(connection, unit_id, int(row["id"]))
        topics.append(topic)
    return topics


def save_audit_result(audit_record_id: int, result_type: str, result: dict,
                      db_path: str | Path | None = None) -> None:
    serialized = json.dumps(result, ensure_ascii=False)
    with _connect(db_path) as connection:
        connection.execute(
            """INSERT INTO audit_results(audit_record_id, result_type, result_json) VALUES (?, ?, ?)
               ON CONFLICT(audit_record_id, result_type) DO UPDATE SET
                   result_json = excluded.result_json, created_at = CURRENT_TIMESTAMP""",
            (audit_record_id, result_type, serialized),
        )


def get_audit_results(audit_record_id: int, db_path: str | Path | None = None) -> list[dict]:
    with _connect(db_path) as connection:
        return [
            {**dict(row), "result": json.loads(row["result_json"])}
            for row in connection.execute(
                "SELECT * FROM audit_results WHERE audit_record_id = ? ORDER BY created_at",
                (audit_record_id,),
            )
        ]


def delete_audit_result(result_id: int, db_path: str | Path | None = None) -> None:
    with _connect(db_path) as connection:
        connection.execute("DELETE FROM audit_results WHERE id = ?", (result_id,))
