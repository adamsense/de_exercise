# Example conversations

Each file is one chat session that ships with the repo and appears in the session list after
`make setup`. The model's side is scripted here: how each question is read, which tools are
called with which arguments, the written answer and the review. Everything else is real: the
graph runs, the tools query the database, every number and score is computed in code, the
reviewer's code checks must pass, and web values go through the analyst's accept step.

Re-record after a data or code change (no model or API key needed):

    uv run python -m backend.data.examples record

A scripted answer that uses a number no tool returned fails the recording, as it would in a run.
