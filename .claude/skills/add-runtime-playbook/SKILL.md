---
name: add-runtime-playbook
description: Add or change a runtime playbook, the markdown procedure the airport agent follows for one kind of analyst question (for example rank-candidates or demand-gap-analysis). Use when the agent needs a new question type or a playbook's steps change. Not for dev-time skills like this one, and not for adding a tool the playbook calls (use add-agent-tool first).
---

# Add a runtime playbook

Intake reads the question type; the agent, writer and reviewer then get only that playbook.
The planner can chain playbooks for a multi-part question.

## Steps
1. Create `backend/playbooks/<name>.md`, copying an existing one. Front matter: `name`,
   `question_types` (which intake types it serves), `result_kinds` (which saved results its
   follow-ups refine). Sections, in order: When (and when not), Tools, Output, Reasoning steps,
   Assumptions to state, Done when.
2. If it serves a new question type, add the type to `question_type` in `Intake`
   (`backend/graph/state.py`) and describe it there; intake picks types from that description.
3. Add a golden question to `evals/golden.yaml` with `playbooks: [<name>]` and the facts the
   answer must mention.
4. Run `uv run pytest tests/test_playbooks.py`: it checks the sections, that every tool named
   exists, and which playbook each question type gets.

## Done when
- The tests pass, and a question of that type shows `playbook: <name>` in its trace
  (`uv run python -m backend.graph.cli "<question>"`).

## Watch for
- Two playbooks claiming one question type. Tighten When rather than adding a third.
- Numbers in prose. Cut-offs and weights live in code; the playbook says to state them.
