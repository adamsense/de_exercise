---
name: add-agent-tool
description: Add one typed tool the airport agent can call, with its test and registration. Use when the agent needs a new capability (a query, a lookup, an external API). Not for changing how scores are computed (edit backend/scoring/ and its tests), not for loading a new dataset (use add-data-source), and not for changing which tools a question type uses (use add-runtime-playbook).
---

# Add an agent tool

Tools are small, typed and deterministic. The LLM chooses them; it never does their arithmetic.

## Steps
1. In `backend/tools/<area>.py`, write a function and a Pydantic args model, following
   `backend/tools/demand.py`. The docstring is what the model reads: say what it returns, when
   to use it and when not to.
2. Return a `ToolResult` (`backend/tools/base.py`): a one-line `summary`, `data`, `sources` (each a
   `SourceRef` with `as_of`) and `assumptions`. Set `SourceRef.kind` to `web` or `live` for those
   sources; it decides the marker colour. Never return a bare number.
3. Any arithmetic goes in `backend/scoring/` as a pure function, called from the tool.
4. Expected failures return `ToolResult.fail("couldn't get X because Y")`. Unexpected exceptions
   are already turned into a failed result by `_wrap` in `backend/tools/__init__.py`.
5. Register `(function, ArgsModel)` in `SPECS` in `backend/tools/__init__.py`.
6. Add tests next to similar ones (`tests/test_tools.py`, or a new `tests/test_<area>.py`): the
   happy path on the test database, one bad input, and that `sources` carry `as_of`. No network:
   test the guards that run before a call, and stub the call itself.
7. If a playbook should use the tool, list it under that playbook's `## Tools`.

## Done when
- The new tests pass: `uv run pytest tests/test_<area>.py`.
- `uv run python -m backend.tools --list` shows the tool.

## Watch for
- SQL built from strings. Use bound parameters; `run_sql` is the only free-form exception.
- Large results. Save a result set (`save_result_set`) and return a summary; `for_model` cuts long data.
