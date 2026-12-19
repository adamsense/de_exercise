---
name: debug-agent-run
description: Find and fix why one agent answer was wrong, slow or failed, starting from its trace log. Use when a specific question gave a bad answer or an error. Not for running the whole eval set (use run-evals), and not for new features.
---

# Debug one agent run

Fix the smallest thing that caused the bad answer, then rerun only that question.

## Steps
1. Find the run: the newest `traces/<session_id>/<run_id>.jsonl`, or rerun the question with
   `uv run python -m backend.graph.cli "<question>"`, which prints the trace path.
2. Walk the trace node by node: intake (intent, type, places), planner (steps, playbooks), each
   tool call and result, the draft answer, the reviewer's verdict. Stop at the first node whose
   output is wrong.
3. To tell wiring from model behaviour, rerun with `LLM_PROVIDER=fake`: the scripted model takes
   the same path every time, so a failure there is in the code, not the model.
4. Fix only at the cause:
   - wrong intent or airport → intake description in `backend/graph/state.py`, or `regions.py`
   - wrong or missing data → the tool or the dataset (check `as_of`)
   - a number in the answer that no tool returned → writer prompt; add a test that the reviewer catches it
   - right data, weak reasoning → the playbook
5. Rerun that question. If it is a golden question: `uv run python -m evals.run --id <id>`.

## Done when
- The question answers correctly and the trace shows the fixed node behaving.
- A unit test or golden question covers the failure, if it can recur.

## Watch for
- Rerunning without a change. If the trace is unclear, add to the trace first, then rerun once.
