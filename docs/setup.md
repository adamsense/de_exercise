# Setup, commands and layout

## Requirements

[uv](https://docs.astral.sh/uv/) (Python 3.14) and Node 26.

## Install and run

```bash
make setup
```

This installs dependencies, creates `.env`, and builds the local database from the committed
snapshot, with no downloads. It also loads the four example chat sessions. The first run fetches
a small embedding model (about 70 MB) for document search.

In `.env`, set `LLM_PROVIDER` and put that provider's key in `LLM_API_KEY`. `LLM_MODEL` is optional: empty means the
default model in the table.

| `LLM_PROVIDER` | Key from | Default (mid tier) | Cheaper | Strongest |
|---|---|---|---|---|
| `anthropic` | platform.claude.com | `claude-sonnet-5-5` | `claude-haiku-5-5` | `claude-opus-5-5` |
| `openai` | platform.openai.com | `gpt-6.2-sol` | `gpt-6-luna` | `gpt-6.3-astra` |
| `gemini` | aistudio.google.com | `gemini-3.8-flash` | `gemini-3.7-flash` | |
| `ollama` | no key, it runs locally | `qwen3` | any tool-calling model you pulled | |

The defaults are mid-tier models: strong enough for the tool calls and structured answers, at a
fraction of the flagship's price.

For example, with only an OpenAI key:

```
LLM_PROVIDER=openai
LLM_API_KEY=sk-...
```

If the provider, key and model name don't match, `make dev` prints one line saying what to fix,
and the UI shows "Model not set up". The example chats still open. Gemini's free tier (a key
from aistudio.google.com) caps requests per minute and per day, and one question takes about 6
to 10 model calls; set `LLM_RPM` to the per-minute cap so the agent paces its calls.

```bash
make dev
```

Open http://localhost:5173. The API runs on :8000. Ctrl-C stops both and frees the ports.

To try the whole app without a key, run `LLM_PROVIDER=fake make dev`. A scripted stand-in model
takes the same path through the graph every time.

## Optional extras

- `TAVILY_API_KEY` turns on web search. Web values are marked unverified, and they enter a score
  only if you click "Use it anyway".
- `OPENSKY_CLIENT_ID` / `OPENSKY_CLIENT_SECRET` raise the OpenSky rate limit for live traffic
  questions. Live traffic works anonymously too.

## Commands

| Command | What it does |
|---|---|
| `make test` | Unit tests and offline end-to-end tests (no network, no tokens) |
| `make evals` | The 10 golden questions against the real model (costs tokens) |
| `make examples` | Re-record the example chats in `examples/` (scripted model, real tools, no key) |
| `uv run python -m backend.graph.cli "question"` | One question from the terminal, with a trace file |
| `make seed` then `make snapshot` | Rebuild the data from public downloads (slow), then save the snapshot |
| `uv run python -m backend.rag.index` | Re-download and index the documents after changing `backend/rag/corpus.py` |

## Example sessions

The four example chats were recorded with `make examples`. The model's side (reading the
question, choosing tools, writing the answer) is scripted in `examples/*.yaml`. Everything
else ran for real, including every number, which the reviewer checked in code.

## Layout

```
backend/graph/      intake, planner, agent, synthesizer, reviewer, confirm
backend/tools/      typed tools; each returns data with source and as_of
backend/scoring/    pure scoring functions
backend/playbooks/  runtime playbooks, one per question type
backend/data/       sources, seed, snapshot, schema, examples
backend/rag/        document corpus and search
backend/api/        FastAPI with streaming
frontend/           React + Vite
evals/              golden questions and runner
examples/           the scripted example chats
tests/              unit tests
```

`AGENTS.md` has the rules for coding agents working in this repo, and `.claude/skills/` has
skills for the common changes: add a data source, add a tool, add a playbook, debug a run, run
evals.

## Data sources

FAA enplanements and AIP grants, BTS T-100, on-time and DB1B, OurAirports, and 8 public FAA and
airport documents. Each answer names the sources and dates it used.

## Troubleshooting

- **"Port 8000 is already in use"** from `make dev`: an earlier run is still going. The message
  names the process; stop it and run `make dev` again.
- **"The model's usage limit was reached"** in an answer: a free-tier quota ran out. Wait for it
  to reset, or switch `LLM_MODEL` or `LLM_PROVIDER` in `.env`.
- **A wrong or odd answer:** every run writes `traces/<session>/<run>.jsonl`, node by node.
  The `debug-agent-run` skill walks through it.
