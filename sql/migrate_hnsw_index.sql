-- Migration: replace the IVFFlat vector index with HNSW.
--
-- Why: IVFFlat learns its clusters once, from the rows present when the index
-- is created. Built on a nearly empty table (the 4 sample docs) with lists=100,
-- it searches a single bad cluster and silently misses most chunks once real
-- documents are uploaded. HNSW needs no training and keeps high recall as
-- the table grows.
--
-- Run once in the Supabase SQL Editor. Safe to re-run.

DROP INDEX IF EXISTS rag_chunks_vec_idx;

CREATE INDEX IF NOT EXISTS rag_chunks_vec_hnsw_idx
    ON rag_chunks USING hnsw (embedding vector_cosine_ops);

ANALYZE rag_chunks;
