# Airport investment agent

A chat agent that helps airport investment analysts find US airports worth modernizing. Ask in
plain words ("Which airports in New England are strong candidates for terminal expansion?"). It
ranks and compares airports with a score computed in code from public FAA and BTS data, shows the
numbers in a side workspace, and explains each one with its source and date.

![Asking about New England: the agent's steps, then the answer and the ranking](docs/demo.gif)

The demo replays the New England example with a scripted model: the steps, tools, scores and
review are the real ones.

## Quick start

```bash
make setup      # install, build the database from the committed snapshot
make dev        # API on :8000, UI on http://localhost:5173
```

In `.env`, set `LLM_PROVIDER` and `LLM_API_KEY` first (Anthropic, OpenAI, Gemini or a local Ollama
model; the table is in `.env.example`).
Four example chats load automatically, so you can look around before asking anything. Details,
other providers and troubleshooting: [docs/setup.md](docs/setup.md).

## Architecture

A small LangGraph graph. Each step is a node with a narrow job, and conditional edges keep simple
questions off the slow paths.

```mermaid
flowchart TD
    q((question)) --> intake["Intake<br/>intent, question type, places"]
    intake -- "out of scope" --> done((answer))
    intake -- chat --> synth
    intake -- "multi-part" --> planner["Planner<br/>steps + playbooks to chain"]
    intake -- "one question" --> agent
    planner --> agent
    agent["Agent<br/>tool loop, guided by a playbook"] --> synth["Synthesizer<br/>answer from tool results only"]
    synth --> reviewer{"Reviewer<br/>code: every number is in a tool result<br/>model: answer vs question"}
    reviewer -- "fix (max 2 rounds)" --> synth
    reviewer -- "needs data" --> agent
    reviewer -- "web value proposed" --> confirm["Confirm<br/>analyst accepts or declines"]
    reviewer -- ok --> done
    confirm --> done
```

FastAPI streams each step to a React UI. One SQLite file holds the data, the document vectors,
the sessions and the graph's checkpoints. More diagrams: [docs/architecture.md](docs/architecture.md).

## Scoring (deterministic, in code)

Every score, rank and share is computed by pure functions in `backend/scoring/`, with unit tests.
The same question on the same data always gives the same airports, scores and order.

- **Score** = Σ wᵢ · partᵢ / Σ wᵢ, with weights **30 / 35 / 20 / 15** for demand growth, capacity
  pressure, revenue quality and feasibility. Missing parts drop out and the weights rescale.
- **Each part** is the mean of its metrics' percentiles among all ~390 US commercial airports, so
  a score means the same thing whether the question covers one region or the whole country.
- **Which airports** a region covers is fixed in code (New England = CT, MA, ME, NH, RI, VT).
- **The analyst can re-weight** with sliders; the ranking is recomputed in code, with no model call.

The score is a stated proxy for renovation potential, not profit. Full method:
[docs/design.md](docs/design.md).

## Where AI is used, and where it isn't

| The model | Code |
|---|---|
| Reads the question: intent, places, follow-ups | Resolves places to airports |
| Picks tools and playbooks; plans multi-part questions | Every score, percentile, share and growth figure |
| Writes the explanation and follow-up questions | Source labels, marker colours, saved results |
| Reviews the answer for overstatement and missing caveats | Checks that every number appears in a tool result |

## Key tradeoffs

- **Percentiles over raw thresholds**, because they are unit-free and read easily ("better than
  80% of airports"). The cost: small differences between similar airports can look large.
- **A proxy over profit**, because airport profit isn't public. Every answer says so.
- **A small graph over one big agent loop**, because separate nodes are testable and a refusal or
  a lookup skips the slow parts. The cost is more code than a single ReAct loop.
- **A reviewer that checks numbers in code**, because it catches invented figures cheaply. It
  can't catch a real number from the wrong airport, which is what the evals are for.
- **Passenger data only**, because cargo needs another dataset. Anchorage shows the trap: few
  long-haul passenger flights, yet it is one of the world's largest cargo hubs.

## Out of scope

Users and sign-in, background jobs, containers, deployment and the rest of a production setup are
left out on purpose. What I would build, and with what: [docs/production-plan.md](docs/production-plan.md).

## More

[Design](docs/design.md) · [Architecture](docs/architecture.md) ·
[Setup and commands](docs/setup.md) · [Production plan](docs/production-plan.md)
