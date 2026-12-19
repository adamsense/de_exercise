# Airport investment agent: design

An analyst asks in plain words which US airports are worth modernizing. The agent ranks or
compares airports, shows the numbers and where each one came from, and says what it assumed and
what it could not see. Code computes every number. The model decides which tools to call, and
explains the result.

## What the client needs

The client invests in airport modernization: terminals, gates and capacity. A good candidate has
demand that is growing faster than the airport can handle, traffic that is worth building for, and
a project that can get done. No public dataset reports airport profit, so the score is a stated
**proxy for renovation potential**, never profit, and every ranking says so.

## Deterministic scoring at a glance

**Every score, rank and share is computed in code, by pure functions in `backend/scoring/` with unit
tests. The same question on the same data always gives the same airports, scores and order.** The
model picks the tools and explains the result. It never computes, edits or reorders a number.

- **Formula.** For each airport, each metric becomes a percentile p (0 to 100) among all ~390 US
  primary commercial airports. A part is the mean of its metric percentiles. The score is
  `score = Σ wᵢ·partᵢ / Σ wᵢ`, over the parts that have data, with w = 30 / 35 / 20 / 15.
- **Worked example: BOS, New England, default weights.** Demand growth 41.6, capacity pressure
  82.9, revenue quality 97.5, feasibility 92.7:
  `0.30·41.6 + 0.35·82.9 + 0.20·97.5 + 0.15·92.7 = 74.9`, ranked 1st of 7.
- **Which airports are ranked is decided in code.** A named region maps to fixed states
  (`backend/data/regions.py`, e.g. New England = CT, MA, ME, NH, RI, VT). When the question names a
  region, the agent node pins the ranking to it, whatever arguments the model passed, and the
  reviewer checks that the ranked set is that region. A region ranking keeps large, medium and small
  hubs by default. An unknown region fails instead of being guessed.
- **Long-haul** means a flight over 3,000 miles (`LONG_HAUL_MILES`). For Anchorage, the answer gives
  both the share of passenger departures over 3,000 mi and the share of passengers on them, from
  BTS T-100 2025. Cargo flights are not in that data, and the answer says so.
- **Growth** compares 2025 with 2019. Below 10,000 boardings in 2019, an airport gets no growth figure.
- **Demand gap** (not part of the score) has three signals: load factor, delayed share, and
  passenger growth minus seat growth. A signal is *high* at or above the 75th percentile. Two or
  more high signals give "strong", one gives "some", and none gives "weak".
- **Re-weighting** with the sliders reruns the same functions with no model call.

## Scoring

The score has four parts. Each part comes from public metrics, computed in `backend/data/metrics.py`.

| Part | Weight | Metrics (higher is better unless noted) | Source |
|---|---|---|---|
| Demand growth | 30 | Boardings 2025 vs 2019 | FAA enplanements |
| Capacity pressure | 35 | Load factor; share of departures 15+ min late | BTS T-100, BTS on-time |
| Revenue quality | 20 | Seats on flights over 3,000 mi; international seats; FAA hub size | BTS T-100, FAA |
| Feasibility | 15 | AIP grants over 5 years; top airline's seat share (lower is better) | FAA AIP, BTS T-100 |

The method lives in `backend/scoring/`, as pure functions with unit tests:

1. **Percentiles, not raw values.** Each metric becomes a 0 to 100 percentile among all US primary
   commercial airports, about 390 of them. A score therefore means the same thing whether the
   question covers New England or the whole country, and units never mix.
2. **Parts are means.** A part is the mean of its available metric percentiles.
3. **The score is a weighted sum.** If an airport has no data for a part (for example, no on-time
   data), that part drops out, the other weights are rescaled, and the answer says so.
4. **Growth uses 2019 as the base**, which skips the pandemic dip. Airports with fewer than 10,000
   boardings in 2019 get no growth figure, because a tiny base makes growth meaningless.

The analyst can move the weights in the workspace. The ranking is recomputed in code
(`/api/results/{id}/rescore`) with no model call, so it is instant and reproducible.

**Demand gap** (SFO: "unmet demand, and why?") is not part of the score. No dataset counts
travellers who could not fly, so the gap is estimated from three proxies: load factor, delays,
and passenger growth against seat growth. Each proxy is shown with its percentile. The "why" comes
from document search, and each passage cites a document and page.

## Architecture

Diagrams of the system, the graph, one question end to end, scoring and the data model:
[architecture.md](architecture.md).


```
question → intake ─┬─ out of scope → polite refusal
                   ├─ chat → short reply
                   ├─ multi-part → planner ─┐
                   └────────────────────────┴→ agent (tools) → synthesizer → reviewer ─┬→ answer
                                                  ↑                │                    │
                                                  └── needs data ──┴── fix wording ─────┘ (max 2 rounds)
                                                                    web value proposed → confirm (analyst decides)
```

- **Intake** reads the question with one structured call. It sets the intent (new question,
  refinement, explanation, chat, out of scope), the question type, the places as written, and the
  earlier result the question refers to.
- **Planner** runs only for multi-part questions. It splits the question into steps and picks the
  playbooks to chain, for example rank-candidates and then demand-gap-analysis.
- **Agent** runs a tool loop of at most 6 steps, guided by the playbook.
- **Synthesizer** writes the answer from tool results only.
- **Reviewer** first checks in code that every number in the answer appears in a tool result. Then
  a model checks the answer against the question and the playbook's "Assumptions to state". It can
  send the answer back for a rewrite or for more data, at most twice. After that it shows the
  answer marked as flagged.
- **Confirm** runs only if the agent proposed a web value. The graph pauses (a LangGraph
  `interrupt`), and the UI asks "Use it anyway?". An accepted value is stored as an override for
  that session only, and the ranking is recomputed.

**Runtime playbooks** (`backend/playbooks/*.md`) cover four question types: rank candidates,
compare airports, route analysis and demand gap analysis, plus a short default. Each one gives
the tools to call and in what order, the view to open, the reasoning to show, the assumptions to
state, and when it is done. One file per question type keeps the prompts short. It also lets the
reviewer check the answer against a written contract.

**Tools** (`backend/tools/`) are typed functions. Each returns `data` together with its `sources`
(publisher, dataset and `as_of`) and its `assumptions`. The marker colour of each value is set in
code from the source type: green for official data, amber for derived figures and proxies, red for
web values. The model never sets a colour. Results are saved as result sets, so follow-ups like
"drop Portland" or "why is BDL second?" reuse them instead of recomputing.

## Data

All data is public. A compressed snapshot of about 700 KB is committed, so `make setup` works offline.

| Data | Used for |
|---|---|
| FAA enplanements CY2019 to CY2025 and hub sizes | universe, growth, hub size |
| BTS T-100 segments 2019 and 2025 (scheduled passenger service only) | load factor, distances, international share, seat growth |
| BTS on-time 2025 | delays |
| BTS DB1B 2025 Q2 | connecting share |
| FAA AIP grants FY2022 to FY2026 | feasibility |
| OurAirports | names, coordinates, code mapping |
| 8 FAA and airport documents | the "why", by vector search (sqlite-vec with a small local embedding model) |

Live traffic from OpenSky and web search through Tavily are optional. They are labelled as live or
web data and never feed a score unless the analyst accepts a value.

## Where AI is used, and where it isn't

| The model does | Code does |
|---|---|
| Reads the question: intent, places, follow-up reference | Resolves place names to airports (alias table) |
| Picks tools and playbooks, and plans multi-part questions | Every score, percentile, share and growth figure |
| Writes the explanation and the follow-up questions | Marker colours, source chips, result sets |
| Reviews the answer for overstatement and missing caveats | Checks that every number appears in a tool result |

All text from users, documents, web pages and APIs is wrapped as untrusted data in prompts. A
question that tries to change the agent's instructions is declined at intake.

## Tradeoffs

- **Percentiles over absolute thresholds.** They are robust and unit-free, and they read easily
  ("better than 80% of airports"). The cost is that small differences among similar airports can
  look large, so answers name the parts that drive a rank.
- **Proxies over profit.** Profit isn't public. The proxy is stated in every answer rather than hidden.
- **Passenger data only.** T-100 class F excludes cargo. Anchorage shows the trap: about 3% of its
  passenger departures are long-haul, yet it is one of the world's largest cargo hubs. The
  route-analysis playbook makes the answer say so.
- **A small graph over one big agent loop.** Five nodes with conditional edges make the control
  flow testable: a lookup skips the planner, and a refusal skips the tools. The cost is more code
  than a single ReAct loop.
- **A reviewer that checks numbers in code.** It catches invented figures cheaply. Its limit: a
  number copied from the wrong airport still passes, which is why there are evals.
- **SQLite for everything.** Data, vectors, sessions, result sets and the LangGraph checkpointer
  share one file, behind SQLAlchemy. Switching to Postgres and pgvector means changing the
  connection string, not the code.
- **Rule-based evals.** Each golden question lists facts the answer must contain, tools it must or
  must not call, and views it must open. This is cheaper and more repeatable than a model grading a
  model, but it misses quality problems that no rule names.

## Testing

- `make test` runs unit tests for scoring, tools, numbers, playbooks, document search and the
  data loaders. It also runs the whole graph end to end with `LLM_PROVIDER=fake`, a scripted
  model, so no network or tokens are needed.
- `make evals` runs the 10 golden questions against the real model. One question chains two
  playbooks. Reports go to `evals/results/`.
- Every run writes `traces/<session>/<run>.jsonl`, node by node, for debugging.

## Out of scope

Construction cost, land, local politics and airport finances are not in the score. Cargo is not
covered. Live data is a snapshot of one moment. There is no auth: one local user.

What a production version would add (users and sign-in, background jobs, containers, Lambda or
ECS, Postgres, secrets, observability) and how I would build it: [production-plan.md](production-plan.md).
