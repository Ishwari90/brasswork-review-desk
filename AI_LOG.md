# AI Usage Log

## AI Tools Used

Antigravity, an AI coding assistant, and Codex was used to plan the architecture, scaffold the pipeline and review app, write tests, and draft documentation. Generated code and outputs were reviewed through source inspection, tests, manual app checks, and real hosted-model runs.

## Places Where AI Output Was Wrong or Changed

### 1. Duplicate identity needed stronger evidence

**Area:** `src/brasswork/loader.py`

**What happened:** The initial duplicate-resolution approach risked treating a shared email or phone number as proof that two submissions belonged to the same person.

**How it was noticed:** I inspected the supplied records and found two different applicants sharing a family email while having different names and dates of birth.

**What I changed:** Duplicate matching now requires normalized contact information together with a matching normalized name or date of birth. Shared family contact details alone do not merge applicants.

**Why it matters:** This prevents false superseding of legitimate applications and shows why data inspection must inform identity rules.

### 2. The first hosted request format needed provider-specific refinement

**Area:** `src/brasswork/llm_drafter.py`

**What happened:** Mocked tests passed, but the real endpoint exposed provider-specific behavior: the raw HTTP signature was rejected, basic JSON mode sometimes failed validation, and the free tier returned token-rate-limit responses.

**How it was noticed:** I ran the real hosted path, read the HTTP 403, 400, and 429 responses, and compared them with provider behavior instead of assuming mocked tests represented production conditions.

**What I changed:** I added an explicit user-agent, bounded rate-limit retries, strict JSON Schema output, lower reasoning effort, and compact bounded prompt text while keeping the original application available for evidence verification.

**Why it matters:** The integration handles real provider constraints without weakening the code, AI, and human responsibility boundary.

### 3. Hosted tag predictions needed measurement rather than trust

**Area:** `output/eval_hosted.md`

**What happened:** The hosted model achieved high `needs_review` accuracy but produced only 53.3% exact tag-set accuracy on the labelled sample, with several over-tagged or misclassified cases.

**How it was noticed:** The evaluation script compared hosted predictions with the 30 hand-labelled examples and listed each mismatch.

**What I changed:** I kept the measured results visible, retained deterministic rule checks, and ensured the model remains advisory while staff make every final decision.

**Why it matters:** This demonstrates evaluation-driven judgment and prevents an imperfect classifier from silently becoming an eligibility decision-maker.

### 4. A single hosted failure could stop a valid application batch

**Areas:** `src/brasswork/cli.py` and `src/brasswork/llm_drafter.py`

**What happened:** A real hosted run stopped when one model response failed provider schema validation, even though the application itself was valid and later applications could still have been processed.

**How it was noticed:** I traced the exception from the hosted drafter through the CLI loop and confirmed that it escaped before the remaining applications were handled.

**What I changed:** Hosted failures now produce an explicit conservative fallback marked `needs_review: true`, and the CLI continues with the next application. The offline branch is unchanged.

**Why it matters:** Provider unreliability is isolated from the screening workflow while preserving the rule that only a human can decide.

### 5. The hosted model returned partial structured drafts

**Applications observed:** `APP-59520` and `APP-71737`

**What happened:** The provider returned useful draft content such as tags, a summary, and suggested areas, but omitted the required `needs_review` and `review_reasons` fields. The provider rejected the generated JSON against the requested schema.

**How it was noticed:** I inspected the provider's `failed_generation` response during the full hosted run and compared it with the required `drafts.jsonl` schema in the problem statement.

**What I changed:** The hosted path records a transparent fallback with `needs_review: true`, explains that the original application needs manual review, and continues processing the next application. The final run completed with 203 genuine hosted drafts and 2 explicit fallbacks out of 205 current applications.

**Why it matters:** This preserves complete coverage of the valid application set while keeping uncertainty visible to staff. An incomplete model response is never presented as a trustworthy draft or as a decision.

### 6. Hosted quality needed measurement rather than assumption

**Area:** `output/eval_hosted.md`

**What happened:** A hosted model can produce fluent summaries while still selecting tags differently from staff-labelled examples.

**How it was noticed:** I ran the evaluation script on all 30 labelled samples and inspected the mismatch table instead of judging quality from a few attractive examples.

**What I changed:** I kept the hosted metrics and individual mismatches in the repository, retained deterministic rule checks as the source of truth, and kept the model advisory in the review UI.

**Why it matters:** The project demonstrates measured, human-supervised AI assistance rather than treating confident language as evidence of correctness.
