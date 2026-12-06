# AI Usage Log

## AI Tools Used

* **Antigravity (AI coding assistant):** Used to plan the architecture, scaffold modules (`loader.py`, `rules.py`, `drafter.py`, `llm_drafter.py`, `eval.py`, `decisions.py`, `app.py`), write unit/integration tests, and draft documentation. All generated code and outputs were reviewed and verified by running tests and inspecting generated files.

## Places Where AI Output Was Wrong or Changed

1. **Non-greedy regex for fenced JSON parsing (`src/brasswork/llm_drafter.py`)**
   * **What happened:** The initial `_extract_json_object()` implementation used `re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)` to strip markdown fences. A non-greedy `{.*?}` pattern can stop early or fail when nested objects (`suggested_areas`, `evidence`) appear inside the response.
   * **How it was noticed:** Caught during code review of the Phase 2 response parser before Phase 3.
   * **Fix:** Replaced the regex with explicit fence-line stripping (`splitlines()` checking leading/trailing ```` ``` ````) followed by `json.loads()` on the complete remaining string, and added a regression test in `tests/test_llm_drafter.py`.

2. **FastAPI union return type annotation (`src/brasswork/app.py`)**
   * **What happened:** `save_decision()` was annotated with `-> RedirectResponse | HTMLResponse`. FastAPI attempted to build a Pydantic response model from the union type and raised `FastAPIError: Invalid args for response field` when creating the app.
   * **How it was noticed:** Caught immediately when running `python -m unittest discover -s tests -v` on `tests/test_app.py`.
   * **Fix:** Changed the route decorator to `response_model=None` and the return annotation to `-> Response`.

3. **Unclosed SQLite connections on Windows (`src/brasswork/decisions.py`)**
   * **What happened:** Using `with sqlite3.connect(db_path) as conn:` commits/rolls back transactions but does not close the underlying connection. On Windows, open handles kept `decisions.db` locked during `TemporaryDirectory.cleanup()`, raising `PermissionError: [WinError 32]`.
   * **How it was noticed:** Caught by running `tests/test_app.py`, where all four web app tests failed during `tearDown()`.
   * **Fix:** Wrapped every `sqlite3.connect(db_path)` call in `contextlib.closing(...)` so connections are deterministically closed after each query.

4. **Python 3.11 f-string backslash syntax error (`src/brasswork/app.py`)**
   * **What happened:** The detail page history table used escaped quotes inside an f-string expression (`f"<tbody>{hist_rows or '<tr><td colspan=\"4\">...'}</tbody>"`), which is invalid in Python 3.11 (`SyntaxError: f-string expression part cannot include a backslash`).
   * **How it was noticed:** Caught during `unittest` module discovery when importing `brasswork.app`.
   * **Fix:** Moved the fallback HTML row into a plain string variable `empty_hist_row`.
