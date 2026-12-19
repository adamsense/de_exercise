---
name: run-evals
description: Run the golden questions against the real model and compare with the last run. Manual only; it is slow and costs tokens.
disable-model-invocation: true
---

# Run the golden evals

## Steps
1. Check `.env` has a model key. Run `make evals` (all) or `uv run python -m evals.run --id <id>`
   (earlier questions in the same session run too). To check the harness itself without tokens:
   `LLM_PROVIDER=fake uv run python -m evals.run`.
2. Read `evals/results/latest.md`: pass or fail per question, with what was wrong.
3. Compare with the previous run in `evals/results/`. Report new failures first, then fixes.
4. For each new failure, hand off to the debug-agent-run skill with the question id. Do not fix
   during this skill.

## Done when
- The report lists pass or fail for every question and the change since the previous run.
