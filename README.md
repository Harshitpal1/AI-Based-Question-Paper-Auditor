# AI-Based Question Paper Auditor

A modular Streamlit dashboard for reviewing question-paper quality, course-outcome alignment, syllabus coverage, difficulty, and repeated questions.

> **Project status:** Phases 1–3 are implemented and Phase 4 verification is complete for the current feature set. The application is an academic prototype, not a validated grading or accreditation system. Local model scores are experimental and require human review.

## Problem statement

Question-paper audits often require manual comparison of questions against cognitive levels, official course outcomes, syllabus topics, difficulty expectations, and previous examinations. This project provides a repeatable workspace for extracting documents, organizing evidence, and reviewing those dimensions in one local application.

## Project objectives

- Extract and review structured question and syllabus data from text-based PDF documents.
- Persist papers, questions, official course outcomes, syllabus topics, audit runs, and reviewer corrections in SQLite.
- Provide explainable experimental analysis for Bloom levels, CO alignment, coverage, difficulty, and repeated-question candidates.
- Generate a downloadable report from saved results and keep previous audits available.
- Clearly distinguish estimates and candidate matches from verified academic judgments.

## Implemented

- Ten sidebar destinations: dashboard, upload, extraction, Bloom's taxonomy, CO mapping, syllabus coverage, difficulty, repeated questions, report preview, and audit history.
- Page-by-page PDF text extraction with password/corruption handling and scanned-page OCR notices.
- Heuristic question numbering extraction, including `Q1`, `1(a)`, `1(b)`, and continuation lines; question text, numbers, and marks can be edited.
- Syllabus subject, unit, topic, and indented subtopic extraction.
- SQLite persistence for subjects, documents, question records, syllabus structures, audit records, and audit results.
- SHA-256 duplicate detection per document type; extracted page text is available for verification.
- Bloom's taxonomy classification using Gemini JSON responses when explicitly enabled, with local sentence-embedding prototype fallback.
- Course outcome mapping compares only official CO descriptions extracted from syllabi or entered by the user. No COs are invented.
- Syllabus topic coverage with configurable semantic thresholds and explicit Covered/Partial/Uncovered rules.
- Experimental difficulty estimates using semantic prototypes and task-structure evidence.
- Exact normalized matching and semantic repeated-question candidate groups; candidate matches require human confirmation.
- Persistent analysis labels, confidence/similarity, explanations, model identifiers, verification state, and analysis run timestamps.
- Downloadable PDF audit reports built from the selected audit's saved results.
- Dashboard metrics now reflect persisted analyses, not sample counts.
- Responsive page layout and a consistent white-and-blue academic dashboard style.

Scanned PDFs are identified but OCR is not performed. Image-only pages therefore need an OCR tool or a text-based PDF before extraction can be complete.

## AI configuration and model notes

- For Gemini, copy `.env.example` to `.env`, set `GEMINI_API_KEY`, and restart Streamlit. The pages require an explicit checkbox before sending question text to Google. The API model can be changed with `GEMINI_MODEL`. Gemini failures fall back to local analysis; provider confidence is not calibrated.
- The default installation includes scikit-learn. If Sentence Transformers is installed and its model is available, semantic mapping, coverage, and repeated-question matching use `sentence-transformers/all-MiniLM-L6-v2`. Install the optional model stack with `python -m pip install -r requirements-ml.txt`. The first run may download model weights.
- Without Sentence Transformers, the application reports and uses a TF-IDF cosine baseline. This is lexical similarity, not semantic understanding.
- Bloom classification uses comparison to natural-language cognitive-process descriptions; no custom/fine-tuned DistilBERT classifier is included. A labeled question dataset is required before fine-tuning and meaningful accuracy/F1 evaluation. Current confidence is an uncalibrated estimate and each prediction should be reviewed.
- Coverage score is calculated as `100 × (Covered + 0.5 × Partial) / all extracted topics`. Status uses the shown similarity thresholds, not syllabus weighting or depth.
- Similar questions are suggestions only. Exact matching normalizes case, whitespace, and punctuation; semantic candidates require reviewer confirmation.
- The default Streamlit server binds to `127.0.0.1` and is intended for local, single-user demonstrations. There is no built-in multi-user authentication; any non-local deployment must be protected by an authenticated access gateway and appropriate data isolation.
- `.env` is ignored by Git. Keep Gemini credentials out of source, logs, screenshots, and reports. Gemini is opt-in because question text is sent to Google's API.

## Technology stack

| Area | Technology |
|---|---|
| Application and UI | Python, Streamlit, HTML/CSS |
| Persistence | SQLite with foreign-key constraints |
| Data and charts | Pandas, Plotly |
| PDF processing/reporting | PyMuPDF |
| Local text similarity | scikit-learn TF-IDF; optional Sentence Transformers embeddings |
| Context-aware optional analysis | Gemini API using structured JSON responses |

## System architecture

```text
Streamlit pages
  ├─ Dashboard, upload, extraction, analysis editors, history, PDF download
  └─ UI helpers and state
          │
          ├── document workflow ── PDF extractor / question & syllabus parsers
          ├── analysis service ─── Bloom / CO / coverage / difficulty / duplicate modules
          │                         ├─ local semantic provider (Sentence Transformers or TF-IDF)
          │                         └─ optional Gemini provider (explicit user opt-in)
          └── database layer ───── SQLite schema, migrations-by-additive-initialization, CRUD
                                     └─ report-data assembly and PDF generation
```

All model outputs, reviewer changes, and source references are stored locally. Analysis is recomputed only when requested, forced, or invalidated after question edits. Gemini is not required for local workflows.

## Database design

SQLite is initialized at startup. Schema creation uses additive `CREATE TABLE IF NOT EXISTS` statements, and database connections enable foreign-key checks. This preserves existing rows when the application initializes an existing database; question edits invalidate dependent analysis snapshots for that audit rather than leaving stale predictions visible.

| Table | Purpose |
|---|---|
| `subjects`, `documents` | Subject metadata and uploaded PDF records, extracted text, status, and hashes |
| `audit_records`, `questions` | Paper audit history and editable structured questions |
| `syllabus`, `syllabus_units`, `syllabus_topics` | Parsed syllabus structure and nested topics |
| `course_outcomes` | Official CO codes/descriptions extracted from a syllabus or entered by the reviewer |
| `analysis_runs`, `question_analyses` | Timestamped runs and Bloom/difficulty predictions, rationale, confidence, and model |
| `question_co_mappings`, `question_co_reviews` | Suggested/manual CO links and verified review state, including reviewed empty mappings |
| `coverage_results` | Per-topic status, similarity, rationale, and related question references |
| `similar_question_groups`, `similar_question_members` | Exact and semantic candidate groups, source questions, and confirmation state |
| `audit_results` | Persisted audit summary snapshots and other structured report data |

The database path defaults to `data/auditor.sqlite3`; set `QUESTION_AUDITOR_DB` before startup to use an isolated or alternate local database. Back up the SQLite file before manually editing or moving it.

## Application screenshots

Screenshots are not included yet. To capture the current interface, run the app locally and save screenshots of the Dashboard, Document upload, analysis pages, and Audit report. Use synthetic or redacted documents only; do not commit real student or confidential examination data.

## Requirements

- Python 3.10 or newer
- pip

## Install and run

```bash
python -m venv .venv
```

Activate the virtual environment:

```bash
# Windows PowerShell
.venv\Scripts\Activate.ps1

# macOS / Linux
source .venv/bin/activate
```

Install dependencies and start Streamlit:

```bash
python -m pip install -r requirements.txt
streamlit run app.py
```

The app opens at `http://localhost:8501`. The SQLite database is initialized automatically at `data/auditor.sqlite3`. Set `QUESTION_AUDITOR_DB` to use a different local database path. Local analysis needs no API key.

## Project layout

```text
AI-Based-Question-Paper-Auditor/   Repository root (open this folder in VS Code)
├── .streamlit/
│   └── config.toml                Local-only server binding and upload limit
├── assets/
│   └── style.css                  Shared dashboard styles
├── backend/
│   ├── ai_provider.py             Gemini configuration and error handling
│   ├── analysis_service.py        Analysis orchestration and persistence
│   ├── audit_report.py            Report data assembly
│   ├── bloom_classifier.py       Bloom classification
│   ├── co_mapper.py               Course Outcome mapping
│   ├── difficulty_classifier.py  Difficulty estimates
│   ├── duplicate_detector.py      Exact and semantic candidate grouping
│   ├── pdf_extractor.py           PDF text extraction
│   ├── question_processor.py      Question extraction
│   ├── report_generator.py        PDF report generation
│   ├── semantic.py                Sentence Transformer / TF-IDF similarity
│   ├── syllabus_matcher.py        Syllabus coverage analysis
│   └── syllabus_processor.py      Syllabus and CO extraction
├── data/                          Runtime SQLite database directory
├── database/
│   └── db.py                      SQLite schema and CRUD operations
├── pages/
│   ├── audit_report.py
│   ├── blooms_taxonomy.py
│   ├── co_mapping.py
│   ├── dashboard.py
│   ├── difficulty_analysis.py
│   ├── history.py
│   ├── question_extraction.py
│   ├── repeated_questions.py
│   ├── syllabus_coverage.py
│   └── upload.py
├── tests/                         Automated unit and integration tests
├── utils/
│   ├── analysis_ui.py             Shared analysis controls
│   ├── document_workflow.py       Upload-to-database workflow
│   └── ui.py                      Shared UI helpers
├── .env.example                   Gemini/model configuration template
├── app.py                         Streamlit entry point and navigation
├── README.md                      Project documentation
├── requirements-ml.txt            Optional Sentence Transformers dependencies
└── requirements.txt               Core application dependencies
```

`.venv/`, `__pycache__/`, and the SQLite database files are generated locally and are ignored by Git; they are not source folders to commit.

## AI/ML methodology

- **Bloom:** Gemini can reason over question context when explicitly enabled. Local fallback compares a question to six revised Bloom process descriptions using cosine similarity.
- **CO mapping:** Similarity ranking uses only official outcomes parsed from the syllabus or manually entered. It never fabricates outcome descriptions; manual mapping can contain multiple codes or an explicitly verified empty result.
- **Coverage:** Each syllabus topic is compared to the paper's questions. Status follows configurable similarity thresholds; the reported score is `100 × (Covered + 0.5 × Partial) / number of extracted topics`.
- **Difficulty:** Prototype similarity is combined with explicit task-structure and available marks signals. It is not a psychometrically validated difficulty measure.
- **Repeated questions:** Exact matching normalizes case, punctuation, and whitespace. Semantic groups use cosine similarity; all groups remain review candidates until confirmed.
- **Models and evaluation:** The optional `all-MiniLM-L6-v2` embedding model is pretrained and not fine-tuned for this project. The default local TF-IDF provider is lexical. No labeled evaluation dataset is bundled, so accuracy/precision/recall/F1 are not claimed. A labeled and independently reviewed dataset is required before reporting classifier metrics or fine-tuning DistilBERT.

## Testing

Run all unit/integration tests:

```bash
python -m unittest discover -s tests
```

The suite covers PDF page extraction and failure cases, table-like question rows and numbering, syllabus/CO parsing, SQLite relationships and persistence, duplicate uploads, AI fallbacks and mocked Gemini responses, manual correction persistence, stale-result invalidation, semantic/exact candidates, report PDF contents, and upload validation. Tests do not make paid Gemini calls. The Streamlit application can be smoke-checked at `http://127.0.0.1:8501`; see the health endpoint at `/_stcore/health`.

## Known limitations

- OCR is not implemented. Scanned/image-only pages are flagged for external OCR.
- PDF parsing is heuristic and may need manual corrections for unusual layouts; multi-column reading order and complex tables are not guaranteed.
- Local classifications and similarity scores are estimates, not calibrated probabilities or validated recommendations. Reviewer confirmation is necessary.
- No custom-trained DistilBERT model or labeled benchmark dataset is included.
- Gemini requires a user-provided key, network access, and explicit per-page opt-in. Question content is transmitted to Google's API.
- The app is local and single-user by default; it has no built-in authentication or multi-tenant isolation. Do not expose it to a network without an authenticated gateway and a deployment security review.
- SQLite is not encrypted by the app. Protect the local database and uploaded files with operating-system permissions and backups.

## Future enhancements

- Add OCR as an opt-in extraction stage and strengthen parsers against scanned, multi-column, and institution-specific PDFs.
- Build a reviewed labeled dataset and report per-class precision, recall, F1, and confusion matrices; consider fine-tuning DistilBERT only after data review.
- Add assessment-specific calibration, confidence validation, and reviewer agreement analysis.
- Add authenticated multi-user access, per-user data isolation, encrypted storage, and deployment backups before any hosted deployment.
- Attach real redacted application screenshots and representative synthetic audit examples for project demonstration.
