# Design Document — Brasswork Review Desk

## 1. How It Works (Data Flow)

The system separates deterministic rule processing, advisory AI drafting, and human decision-making into distinct stages:

1. **Load & Validate (`brasswork.loader`):** Streams `applications.jsonl` line by line (1-indexed). Malformed JSON or records missing `application_id`, `submitted_at`, `applicant.name`, contact (`email` or `phone`), or `requested_areas` are written to `output/rejected.csv` without halting the pipeline.
2. **Deduplicate (`brasswork.loader`):** Groups repeat submissions by the same person using Union-Find, keeps the latest `submitted_at` as current, and logs earlier/duplicate submissions to `output/superseded.csv`.
3. **Deterministic Rule Engine (`brasswork.rules`):** Evaluates every current application against `areas.json` as of `2026-12-01` and writes `output/rule_checks.csv` (`area_open`, `age`, `induction`, `availability`).
4. **Drafting (`brasswork.drafter` / `brasswork.llm_drafter`):** Produces one structured note per current application in `output/drafts.jsonl`. With `--offline`, `draft_offline()` runs locally with zero network calls; otherwise `draft_with_llm()` calls the configured OpenAI-compatible `/chat/completions` endpoint.
5. **Review Web App (`brasswork.app` + `brasswork.decisions`):** Reuses the same loader and rule engine, displays drafts clearly badged **`AI DRAFT — NOT A DECISION`**, records staff decisions in an append-only SQLite table (`output/decisions.db`), and exports latest decisions to `output/decisions.csv`.

## 2. What Is Sent to the Model and Why

`build_prompt_payload()` sends **only** the fields needed to summarise intent, assign allowed tags, and surface reviewer questions:
* `application_id`, `channel`, `requested_areas`
* `experience`, `project_idea`, `availability.notes` (wrapped in `<UNTRUSTED_APPLICANT_TEXT>` delimiters)
* Deterministic `rule_checks` outcomes and `areas.json` area metadata + the 8 allowed tags

**Excluded PII:** `applicant.name`, `email`, `phone`, `date_of_birth`, `guardian`, and `emergency_contact` are never sent to the model. The LLM does not need personal identifiers to tag workshop domains or quote project descriptions, which reduces privacy exposure and token usage.

All model outputs are validated and sanitised in code: `tags` are restricted to the 8 allowed tags, `suggested_areas` to known `area_id`s, `evidence` quotes are dropped unless found verbatim in the source fields, and `needs_review` is forced `true` whenever any rule check is `unclear` or an optional safeguard triggers.

## 3. What Remains Deterministic Code vs. Human Responsibility

* **Deterministic code decides:**
  * Schema validation (`rejected.csv`) and duplicate resolution (`superseded.csv`).
  * `area_open` (closed/unknown areas emit only `area_open = fail`), `age` (`min_age`, `guardian_below`, DOB vs. `stated_age` mismatch -> `unclear`), `induction` (12-month validity from `completed_on` as of `2026-12-01`), and `availability` (IANA timezone conversion and >= 60-minute weekly slot overlap).
* **Human reviewer decides:**
  * Whether to **Book an induction**, **Ask for more information**, or **Decline** (with a required reason).
  * Resolving `unclear` rule checks, health/safety/background disclosures, non-English applications, and any edge cases flagged in `needs_review`.

## 4. Offline Mode

Passing `--offline` bypasses `load_llm_config()` and makes zero network requests. `draft_offline()` uses clause-level keyword and negation matching for tags, extracts verbatim `evidence` substrings, applies lightweight safeguard checks, and sets `"drafted_by": "offline"` and `"model": ""`.

## 5. Assumptions & What It Does Not Handle

* **Shared family emails:** Two submissions sharing an email/phone are only treated as the same person if they also share a normalised `name` or `date_of_birth` (preserving siblings such as `APP-62677` and `APP-92817` who share `kulkarni.family@example.net`).
* **Exact duplicate IDs:** Identical `application_id`s (`APP-41327`) keep one current copy and log the duplicate in `superseded.csv` (`replaced_by = APP-41327`).
* **Ambiguous availability/age:** Missing `availability.timezone`, empty `windows` (notes-only), or `stated_age` conflicting with `date_of_birth` (`APP-45073`) are marked `unclear` for human verification rather than guessed.
* **Out of scope:** Does not manage workshop `capacity` booking, calendar scheduling, email/SMS notifications, or multi-user authentication.
