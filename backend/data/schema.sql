-- Every data table is traceable to a row in `sources` (publisher, dataset, as_of).

CREATE TABLE IF NOT EXISTS sources (
    id          TEXT PRIMARY KEY,      -- e.g. faa_enplanements
    publisher   TEXT NOT NULL,
    dataset     TEXT NOT NULL,
    url         TEXT NOT NULL,
    as_of       TEXT NOT NULL,         -- coverage, e.g. CY2019-CY2025
    retrieved   TEXT NOT NULL,         -- date the file was downloaded
    notes       TEXT
);

CREATE TABLE IF NOT EXISTS airports (
    iata        TEXT PRIMARY KEY,
    faa_lid     TEXT,
    name        TEXT NOT NULL,
    city        TEXT,
    state       TEXT,                  -- two-letter code
    lat         REAL,
    lon         REAL,
    airport_type TEXT                  -- OurAirports: large_airport, medium_airport, small_airport
);

CREATE TABLE IF NOT EXISTS enplanements (
    faa_lid     TEXT NOT NULL,
    year        INTEGER NOT NULL,      -- calendar year
    enplanements INTEGER NOT NULL,
    hub         TEXT,                  -- FAA hub category: L, M, S, N
    PRIMARY KEY (faa_lid, year)
);

CREATE TABLE IF NOT EXISTS route_segments (  -- BTS T-100, scheduled passenger service, one year
    year        INTEGER NOT NULL,
    origin      TEXT NOT NULL,
    dest        TEXT NOT NULL,
    dest_country TEXT NOT NULL,
    carrier     TEXT NOT NULL,
    carrier_name TEXT,
    departures  INTEGER NOT NULL,
    seats       INTEGER NOT NULL,
    passengers  INTEGER NOT NULL,
    distance_mi INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_route_origin ON route_segments (origin, year);

CREATE TABLE IF NOT EXISTS ontime (       -- BTS on-time reporting, departures by origin
    iata        TEXT NOT NULL,
    year        INTEGER NOT NULL,
    flights     INTEGER NOT NULL,
    delayed_share REAL,                -- share of departures 15+ min late
    avg_dep_delay_min REAL,
    cancelled_share REAL,
    PRIMARY KEY (iata, year)
);

CREATE TABLE IF NOT EXISTS aip_grants (   -- FAA Airport Improvement Program, by fiscal year
    faa_lid     TEXT NOT NULL,
    fiscal_year INTEGER NOT NULL,
    total_usd   INTEGER NOT NULL,
    n_grants    INTEGER NOT NULL,
    PRIMARY KEY (faa_lid, fiscal_year)
);

CREATE TABLE IF NOT EXISTS connecting (   -- BTS DB1B 10% ticket sample, one quarter
    iata        TEXT PRIMARY KEY,
    period      TEXT NOT NULL,
    connecting_share REAL NOT NULL,
    sample_passengers INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS overrides (    -- analyst-accepted web values, never replacing official data
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    iata        TEXT NOT NULL,
    metric      TEXT NOT NULL,
    value       REAL NOT NULL,
    source_url  TEXT NOT NULL,
    publisher   TEXT,
    published   TEXT,
    accepted_at TEXT NOT NULL,
    session_id  TEXT
);

CREATE TABLE IF NOT EXISTS result_sets (  -- saved tool results that follow-ups reuse by id
    id          TEXT PRIMARY KEY,
    session_id  TEXT,
    kind        TEXT NOT NULL,         -- ranking, comparison, distance_bands, ...
    title       TEXT NOT NULL,
    params_json TEXT NOT NULL,
    data_json   TEXT NOT NULL,
    sources_json TEXT NOT NULL,
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (     -- chat sessions; the LangGraph checkpointer keeps graph state
    id          TEXT PRIMARY KEY,
    title       TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL,
    ui_json     TEXT                   -- open tabs, pins, weights: restored when a session reopens
);

CREATE TABLE IF NOT EXISTS turns (        -- what the chat shows, one row per question and answer
    session_id  TEXT NOT NULL,
    idx         INTEGER NOT NULL,
    question    TEXT NOT NULL,
    answer_json TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    PRIMARY KEY (session_id, idx)
);

-- Document search (RAG). Text is in the snapshot; vectors are built locally by load_snapshot.
CREATE TABLE IF NOT EXISTS rag_docs (
  id TEXT PRIMARY KEY, title TEXT, publisher TEXT, published TEXT, url TEXT, airports TEXT
);
CREATE TABLE IF NOT EXISTS rag_chunks (
  id INTEGER PRIMARY KEY, doc_id TEXT REFERENCES rag_docs(id), page INTEGER, text TEXT
);
