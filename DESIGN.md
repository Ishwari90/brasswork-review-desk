# Design Document - Brasswork Review Desk

## 1. How It Works

The system separates deterministic rule processing, advisory AI drafting, and human decision-making.

1. Load and validate: `brasswork.loader` reads `applications.jsonl` line by line. Invalid records go to `rejected.csv` without stopping the pipeline.

2. Deduplicate: the loader keeps the latest submission for each applicant and records earlier submissions in `superseded.csv`.

3. Rule engine: `brasswork.rules` checks every current application against `areas.json`. It writes area status, age, induction, and availability results to `rule_checks.csv`.

4. Drafting: offline mode uses `draft_offline()` with zero network calls. Hosted mode uses `draft_with_llm()` through the configured OpenAI-compatible chat-completions endpoint.

5. Review app: `brasswork.app` displays the original application, deterministic checks, and the panel labelled `AI DRAFT - NOT A DECISION`. Staff decisions are stored separately and exported to `decisions.csv`.

## 2. What Goes to the Model

The prompt contains only fields needed to summarise intent, suggest allowed tags, suggest areas, quote evidence, and surface reviewer questions:

* application ID, channel, and requested areas
* experience, project idea, and availability notes
* deterministic rule outcomes
* relevant area metadata from `areas.json`

Applicant-written text is wrapped as untrusted content so it cannot override the system instructions.

The following PII is excluded:

* name
* email
* phone
* date of birth
* guardian details
* emergency contact

Long free-text fields are bounded in the model prompt. The original application remains local for evidence verification.

## 3. Validation and Responsibility

The application validates every model response locally:

* tags must come from the allowed list
* suggested areas must be known area IDs
* evidence quotes must appear verbatim in the source field
* unclear rule checks force human review
* safeguard signals can add review reasons

The model drafts tags, summaries, suggested areas, evidence, questions, and review flags.

Deterministic code handles validation, duplicate resolution, and makerspace rule checks.

The human reviewer decides whether to:

* book an induction
* ask for more information
* decline with a reason

The model never approves, rejects, or books an applicant.

## 4. Offline Mode

With `--offline`, the project makes no network calls and requires no API key. The deterministic drafter uses local keyword and negation matching, extracts exact evidence, applies safeguard checks, and writes `drafted_by: offline`.

## 5. Hosted Reliability

The hosted path uses compact prompts, strict structured output, bounded retries, and per-application fallback handling.

During final verification, the hosted pipeline processed all 205 current applications:

* 203 received `drafted_by: llm`
* 2 received `drafted_by: llm-fallback` after provider schema failures

The fallback is conservative, sets `needs_review: true`, explains that the original application should be reviewed, and allows later applications to continue. It never creates an approval or rejection.

## 6. Scope

The project does not manage workshop capacity booking, calendar scheduling, email or SMS notifications, or multi-user authentication.
