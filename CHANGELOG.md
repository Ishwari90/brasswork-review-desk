# Changelog

## [Unreleased]

### Added

* Hosted LLM integration through an OpenAI-compatible `/chat/completions` endpoint.
* PII-reduced prompts, structured JSON validation, evidence verification, bounded prompts, and rate-limit retries.
* Evaluation script for tags, `needs_review`, stability, latency, and mismatch reporting.
* Local review web app with filtering, detail views, human decisions, history, and CSV export.
* README, DESIGN, and AI_LOG documentation.

### Changed

* Strengthened duplicate identity matching so shared family contact details do not incorrectly supersede distinct applicants.
* Added strict structured output, explicit request headers, compact prompts, and bounded retry handling for hosted limits.
* Hosted drafting continues after an individual provider or schema failure with a conservative human-review fallback. Offline behavior remains unchanged.
* Refreshed the review desk presentation with a soft blue and teal makerspace theme without changing functionality.
* Recorded the completed hosted verification: 205 current applications processed, with 203 hosted drafts and 2 human-review fallbacks.

### Fixed

* Replaced non-greedy fenced-JSON parsing with complete JSON parsing.
* Fixed Python 3.11 f-string and FastAPI response annotation issues.
* Closed SQLite connections deterministically to prevent Windows file-lock errors.

## [v0.1] - 2026-12-06

### Added

* Initial repository structure, `.gitignore`, `.env.example`, and `pyproject.toml`.
* Reusable application loader with line-by-line validation and identity-aware duplicate resolution.
* Deterministic rule engine for area status, age, induction, and timezone-converted availability.
* Deterministic offline drafter and CLI supporting `--input`, `--output`, and `--offline`.
* Unit and end-to-end offline tests.
