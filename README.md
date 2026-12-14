# Brasswork Makerspace - Application Review Desk

A screening pipeline and local review web app for Brasswork Makerspace.

The project validates applications, resolves repeat submissions, checks makerspace rules, prepares an optional AI-assisted draft, and gives staff a place to make the final decision.

> Core principle: the model drafts. A person decides. Nothing in this tool approves, rejects, or books an applicant automatically.

## Setup

Requires Python 3.11 or newer.

```bash
python -m venv .venv

# Windows PowerShell
.venv\\Scripts\\Activate.ps1

pip install -e .
```

## Hosted Model Configuration

Copy `.env.example` to `.env` and fill in an OpenAI-compatible endpoint. Never commit `.env`.

The hosted verification run used Groq with `openai/gpt-oss-20b`:

```env
LLM_BASE_URL=https://api.groq.com/openai/v1
LLM_MODEL=openai/gpt-oss-20b
LLM_API_KEY=your-api-key-here
```

The API key is not included in this repository. Evaluators can provide their own endpoint and key.

## Running the Pipeline

### Offline mode

Offline mode requires no network connection or API key:

```bash
python -m brasswork.cli --input data --output output --offline
```

### Hosted-model mode

Set `LLM_BASE_URL`, `LLM_MODEL`, and `LLM_API_KEY`, then run:

```bash
python -m brasswork.cli --input data --output output/hosted
```

Both modes write the same four files to the selected output folder:

* `rejected.csv` - invalid input lines and their reasons
* `superseded.csv` - earlier submissions replaced by newer ones
* `rule_checks.csv` - deterministic rule results
* `drafts.jsonl` - one structured draft per current application

Hosted failures become conservative drafts marked `needs_review: true`, so one provider failure does not stop later applications. Offline mode remains network-free and unchanged.

## Running the Local Review Web App

To review hosted drafts:

```bash
python -m brasswork.app --input data --output output/hosted
```

To review offline drafts, use `--output output` instead.

Open http://127.0.0.1:8000.

The app supports search and filtering, rule-result inspection, clearly labelled AI drafts, human decisions, append-only decision history, and decisions.csv export.

## Exporting Staff Decisions

Click Export decisions.csv in the web app or visit:

```text
http://127.0.0.1:8000/decisions.csv
```

The latest decision is written to the selected output folder. Full change history remains in `decisions.db`.

## Evaluation

```bash
# Offline baseline
python -m brasswork.eval --input data --output output/eval.md --offline --runs 3

# Hosted model
python -m brasswork.eval --input data --output output/eval_hosted.md --runs 1
```

The report calculates tag matching, `needs_review` metrics, mismatches, run-to-run stability, and latency.

The hosted evaluation covered 30 labelled samples. A later full hosted run processed 205 current applications: 203 genuine hosted-model drafts and 2 transparent human-review fallbacks.

## Tests

```bash
python -m unittest discover -s tests -v
```

## Operational Notes

* The labelled sample contains short text fields, so evaluation invokes the drafting component directly.
* The offline drafter is deterministic and intentionally smaller than a general language model.
* Hosted latency and quotas depend on the selected provider.
* SQLite is intended for single-staff local use.

## Screen Recording

Screen recording, maximum 3 minutes: add the repository path or link here.
