# Architecture in diagrams

Five diagrams, each drawn from the code: the system, the agent graph, one question end to end,
the scoring path, and the data model. Design choices and tradeoffs are in [design.md](design.md).
The diagrams are Mermaid, which GitHub and most editors render.

## 1. System overview

One process serves the API. The browser talks to it over HTTP and server-sent events. All state
lives in one SQLite file.

```mermaid
flowchart LR
    analyst([Analyst])
    subgraph Browser
        ui["React UI<br/>chat · workspace tabs<br/>table · map · charts · sliders"]
    end
    subgraph Backend["Backend: FastAPI, one process"]
        api["API<br/>backend/api"]
        agentgraph["LangGraph agent<br/>backend/graph"]
        pbs["Runtime playbooks<br/>backend/playbooks"]
        tools["Typed tools<br/>backend/tools"]
        scoring["Scoring<br/>backend/scoring<br/>pure functions"]
        rag["Document search<br/>backend/rag"]
    end
    db[("SQLite<br/>data · vectors (sqlite-vec)<br/>sessions · result sets<br/>graph checkpoints")]
    llm["Model provider<br/>Anthropic · OpenAI · Gemini · Ollama<br/>(fake for tests)"]
    ext["Optional external APIs<br/>OpenSky live · Tavily web"]

    analyst --> ui
    ui -- "HTTP + SSE stream" --> api
    api --> agentgraph
    agentgraph -- "decide, route, explain" --> llm
    agentgraph --> pbs
    agentgraph --> tools
    tools --> scoring
    tools --> rag
    tools --> db
    rag --> db
    tools -.-> ext
    api -- "rescore with no model call" --> scoring
```

## 2. The agent graph

Six nodes. Conditional edges keep simple questions off the slow paths: chat skips the tools, a
refusal skips everything, and the planner runs only for multi-part questions.

```mermaid
flowchart TD
    start((question)) --> intake
    intake["Intake<br/>intent, question type, places<br/>(one structured call)"]
    intake -- "out of scope" --> endnode((answer))
    intake -- chat --> synth
    intake -- "multi-part" --> planner["Planner<br/>steps + playbooks to chain"]
    intake -- "one question" --> agent
    planner --> agent
    agent["Agent<br/>tool loop, max 6 steps<br/>guided by the playbook<br/>region set pinned in code"] --> synth
    synth["Synthesizer<br/>writes the answer from tool results only<br/>marker colours set in code"]
    synth -- chat --> endnode
    synth --> reviewer
    reviewer{"Reviewer<br/>1. code: every number is in a tool result<br/>2. code: ranked set = named region<br/>3. model: answer vs question + playbook"}
    reviewer -- "fix wording (max 2 rounds)" --> synth
    reviewer -- "needs data (max 2 rounds)" --> agent
    reviewer -- "web value proposed" --> confirm["Confirm<br/>LangGraph interrupt<br/>analyst: use it or keep official"]
    reviewer -- ok --> endnode
    confirm --> endnode
```

## 3. One question, end to end

The answer streams: the UI shows each node's progress as it finishes, then the final answer
with the result sets to open in the workspace.

```mermaid
sequenceDiagram
    actor A as Analyst
    participant UI as React UI
    participant API as FastAPI
    participant G as LangGraph
    participant M as Model
    participant T as Tools + scoring
    participant DB as SQLite

    A->>UI: "Which New England airports are strong candidates?"
    UI->>API: POST /api/sessions/{id}/chat
    API->>G: stream_turn(session, question)
    G->>M: intake: read the question
    M-->>G: rank, places = New England
    API-->>UI: progress: intake
    G->>M: agent: which tool? (playbook rank-candidates)
    M-->>G: rank_airports(region=New England)
    G->>T: run the tool (region pinned in code)
    T->>DB: metrics for ~390 airports
    T->>T: percentiles, parts, weighted score
    T->>DB: save result set
    T-->>G: data + sources + as_of + assumptions
    API-->>UI: progress: agent
    G->>M: synthesizer: write from tool results
    G->>G: reviewer: number check in code
    G->>M: reviewer: second check
    API-->>UI: answer + result set (ranking tab)
    A->>UI: moves a weight slider
    UI->>API: POST /api/results/{id}/rescore
    API->>T: same scoring functions, no model call
    API-->>UI: new ranking
```

## 4. Scoring path

Everything here is code. The model only chooses to call `rank_airports`.

```mermaid
flowchart LR
    q["Named region<br/>e.g. New England"] --> regions["regions.py<br/>CT MA ME NH RI VT"]
    regions --> set["Candidate set<br/>SQL filter + hub sizes L/M/S"]
    raw[("Official data<br/>FAA · BTS · AIP")] --> metrics["metrics.py<br/>one row per airport"]
    ov[("Accepted web values<br/>this session only")] -.-> metrics
    metrics --> pct["Percentile of each metric<br/>vs all ~390 US airports"]
    pct --> parts["4 parts = mean of percentiles<br/>growth · pressure · revenue · feasibility"]
    parts --> score["score = Σ wᵢ·partᵢ / Σ wᵢ<br/>30 / 35 / 20 / 15<br/>missing parts dropped"]
    set --> rank
    score --> rank["Ranked list<br/>+ sources + assumptions"]
    w["Analyst weights<br/>(sliders)"] --> score
```

## 5. Data model

Reference data loaded by `make setup` from the committed snapshot, plus what the app writes as
it runs.

```mermaid
erDiagram
    airports ||--o{ enplanements : "boardings by year, hub size"
    airports ||--o{ route_segments : "T-100 flights, 2019 and 2025"
    airports ||--o{ ontime : "delays 2025"
    airports ||--o{ aip_grants : "FAA grants"
    airports ||--o{ connecting : "DB1B connecting share"
    sources ||--o{ airports : "publisher, as_of"
    rag_docs ||--o{ rag_chunks : "pages, embedded in rag_vec"
    sessions ||--o{ turns : "chat history"
    sessions ||--o{ result_sets : "saved tool results"
    sessions ||--o{ overrides : "accepted web values"
    airports ||--o{ overrides : "per metric"
```

LangGraph's checkpointer keeps each session's graph state in the same file, which is how a paused
question resumes after the analyst decides.
