# Changelog

## [Unreleased]

### Added
* **Hosted LLM integration (`src/brasswork/llm_drafter.py`, `src/brasswork/cli.py`):** OpenAI-compatible `/chat/completions` client configured via `LLM_BASE_URL`, `LLM_MODEL`, and `LLM_API_KEY`, with PII exclusion, bounded timeouts/retries, strict JSON schema sanitisation, verbatim `evidence` quote verification, and mocked unit tests (`tests/test_llm_drafter.py`).
* **Evaluation script (`src/brasswork/eval.py`, `tests/test_eval.py`):** Evaluates `data/labelled_sample.jsonl` across multiple runs, computing tag exact-set accuracy, micro/macro F1, `needs_review` accuracy/confusion matrix, run-to-run stability, latency stats, and mismatch tables to `output/eval.md`.
* **Local review web app (`src/brasswork/app.py`, `src/brasswork/decisions.py`, `tests/test_app.py`):** Single-command FastAPI review desk with queue filtering, detail view, clearly badged `"AI DRAFT — NOT A DECISION"` panel, SQLite append-only decision history (`decisions.db`), decline-reason validation, and `decisions.csv` export.
* **Documentation:** Added `README.md`, `DESIGN.md`, `AI_LOG.md`, and `CHANGELOG.md`.

### Fixed
* Replaced non-greedy regex in `_extract_json_object()` with explicit code-fence stripping and full `json.loads()` parsing.
* Fixed Python 3.11 f-string backslash `SyntaxError` and FastAPI `Response` union annotation in `src/brasswork/app.py`.
* Closed SQLite connections deterministically via `contextlib.closing()` in `src/brasswork/decisions.py` to prevent Windows file-lock errors.

## [v0.1] - 2026-12-06

### Added
* Initial repository structure, `.gitignore`, `.env.example`, and `pyproject.toml`.
* Reusable application loader (`src/brasswork/loader.py`) with line-by-line validation (`rejected.csv`) and identity-aware duplicate resolution (`superseded.csv`).
* Deterministic rule engine (`src/brasswork/rules.py`) for `area_open`, `age`, `induction`, and timezone-converted `availability` (`rule_checks.csv`).
* Deterministic offline drafter (`src/brasswork/drafter.py`) and CLI (`src/brasswork/cli.py`) supporting `--input`, `--output`, and `--offline` (`drafts.jsonl`).
* Unit and end-to-end offline tests (`tests/test_loader.py`, `tests/test_rules.py`, `tests/test_offline_cli.py`).
