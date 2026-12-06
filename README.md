# Brasswork Makerspace — Application Review Desk

A triage pipeline and local review web app for **Brasswork Makerspace**. Deterministic Python code validates applications, resolves duplicates, and checks every makerspace rule; a language model (or offline drafter) prepares a structured summary note; and a human staff member makes every final decision.

> **Core principle:** The model drafts. A person decides. Nothing in this tool approves, rejects, or books an applicant automatically.

## Setup

Requires **Python 3.11+**.

```bash
python -m venv .venv
# Windows (PowerShell):
.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -e .
```

If you prefer running without editable install, set `PYTHONPATH=src` (PowerShell: `$env:PYTHONPATH="src"`) and install the dependencies from `pyproject.toml`.

## Environment Variables (Hosted Model Mode)

Copy `.env.example` to `.env` and fill in your OpenAI-compatible endpoint settings (never commit `.env`):

```env
LLM_BASE_URL=https://api.openai.com/v1
LLM_MODEL=gpt-4o-mini
LLM_API_KEY=your-api-key-here
```

`--offline` mode requires **no** environment variables and makes **no** network calls.

## Running the Pipeline

### Offline mode (no network calls, no API key)

```bash
python -m brasswork.cli --input data --output output --offline
```

### Hosted-model mode (OpenAI-compatible `/chat/completions`)

```bash
python -m brasswork.cli --input data --output output
```

Both commands write:
* `output/rejected.csv` — `line_number, application_id, reason`
* `output/superseded.csv` — `application_id, replaced_by`
* `output/rule_checks.csv` — `application_id, area_id, check, result, detail`
* `output/drafts.jsonl` — one structured draft JSON object per current application

## Running the Local Review Web App

Start the FastAPI review desk with one command:

```bash
python -m brasswork.app --input data --output output
```

Then open [http://127.0.0.1:8000](http://127.0.0.1:8000) in your browser.

### Exporting Staff Decisions

* Click **Export decisions.csv** in the web app (or visit `http://127.0.0.1:8000/decisions.csv`).
* Writes the latest decision for each decided application to `output/decisions.csv` (`application_id, decision, reason, reviewer, decided_at`), while preserving full change history in `output/decisions.db`.

## Running the Evaluation Script

Run the drafting step on `data/labelled_sample.jsonl` and write `output/eval.md`:

```bash
# Offline baseline:
python -m brasswork.eval --input data --output output/eval.md --offline --runs 3

# Hosted model:
python -m brasswork.eval --input data --output output/eval.md --runs 3
```

## Running Tests

```bash
python -m unittest discover -s tests -v
```

## Known Limitations

* **Evaluation input scope:** `data/labelled_sample.jsonl` contains `sample_id`, `experience`, and `project_idea` without `requested_areas` or `applicant` fields, so `eval.py` evaluates drafting text classification and `needs_review` flags directly.
* **Offline keyword matching:** The `--offline` drafter uses deterministic keyword/negation rules and cannot interpret non-English ASCII text (e.g., Spanish sample `S30`) as reliably as an LLM.
* **No concurrency locking on SQLite:** Designed for single-staff local use (`127.0.0.1`).

## Screen Recording

* Screen recording (<= 3 minutes): `[Add link or repository path to screen recording here]`
