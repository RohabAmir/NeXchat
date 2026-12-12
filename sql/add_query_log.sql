-- Question log for the NeXchat dashboard (activity charts, recent questions,
-- most-cited documents). Optional: without it the dashboard still shows the
-- document library and hides the activity panels.
--
-- Run once in Supabase -> SQL Editor. Safe to re-run.

CREATE TABLE IF NOT EXISTS rag_queries (
    id BIGSERIAL PRIMARY KEY,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    question TEXT NOT NULL,
    answered BOOLEAN NOT NULL,          -- true when the answer cited at least one passage
    latency_ms INTEGER,
    top_similarity REAL,                -- best cosine similarity among retrieved passages
    cited_docs TEXT[] NOT NULL DEFAULT '{}'  -- names of the documents the answer cited
);

CREATE INDEX IF NOT EXISTS rag_queries_created_at_idx ON rag_queries (created_at DESC);

-- No policies: only the backend's service-role key (which bypasses RLS) can
-- read or write questions. The public anon key sees nothing.
ALTER TABLE rag_queries ENABLE ROW LEVEL SECURITY;
