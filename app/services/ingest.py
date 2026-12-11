"""
Ingestion pipeline for uploaded files:
extract text → chunk (keeping page/slide locations) → embed in batches → upsert.

`ingest_file` is an async generator of progress events so the upload endpoint
can stream them to the browser while a large file is processed.
"""

import asyncio
import hashlib
import logging
import os
import re
from typing import Any, AsyncIterator, Dict, List, Optional, Tuple

from ..core.database import db
from .chat import _retry_after_seconds
from .chunker import chunker
from .embedding import embedding_service
from .extractor import Segment, extract

logger = logging.getLogger(__name__)

UPLOAD_PREFIX = "file_"
EMBED_BATCH = 50          # chunks embedded + stored per round trip
MAX_RATE_LIMIT_WAIT = 90  # seconds; longer waits fail the upload instead of hanging
MAX_RETRIES = 6

_PLURAL = {"page": "pp.", "slide": "slides", "sheet": "sheets"}
_SINGULAR = {"page": "p.", "slide": "slide", "sheet": "sheet"}


def make_doc_id(filename: str, digest: str) -> str:
    stem = os.path.splitext(filename)[0].lower()
    slug = re.sub(r"[^a-z0-9]+", "-", stem).strip("-")[:40] or "document"
    return f"{UPLOAD_PREFIX}{slug}_{digest[:8]}"


def file_digest(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _location(first: Segment, last: Segment) -> Optional[str]:
    if not first.kind:
        return None
    if first.label == last.label:
        return f"{_SINGULAR[first.kind]} {first.label}"
    sep = "–" if first.kind != "sheet" else ", "
    return f"{_PLURAL[first.kind]} {first.label}{sep}{last.label}"


def chunk_segments(segments: List[Segment], doc_id: str, filename: str) -> List[Dict[str, Any]]:
    """Word-window chunking across segments; each chunk records where it came from."""
    words: List[str] = []
    owners: List[int] = []  # segment index for each word
    for i, seg in enumerate(segments):
        seg_words = re.sub(r"\s+", " ", seg.text).strip().split(" ")
        words.extend(w for w in seg_words if w)
        owners.extend(i for w in seg_words if w)

    size, overlap = chunker.words_per_chunk, chunker.overlap_words
    chunks, start, n = [], 0, 1
    while start < len(words):
        end = min(start + size, len(words))
        loc = _location(segments[owners[start]], segments[owners[end - 1]])
        chunks.append({
            "chunk_id": f"{doc_id}#{n}",
            "source": f"{filename} · {loc}" if loc else filename,
            "text": " ".join(words[start:end]),
        })
        if end >= len(words):
            break
        start, n = end - overlap, n + 1
    return chunks


async def _embed_with_retry(texts: List[str]) -> Tuple[List[List[float]], List[Dict[str, Any]]]:
    """Embed a batch, waiting out short rate limits. Returns (embeddings, wait events)."""
    waits = []
    for attempt in range(MAX_RETRIES):
        try:
            return await embedding_service.embed_texts(texts), waits
        except Exception as e:
            text = str(e).lower()
            limited = "429" in text or "resource_exhausted" in text or "rate limit" in text
            if not limited or attempt == MAX_RETRIES - 1:
                raise
            delay = _retry_after_seconds(str(e)) or min(5 * 2 ** attempt, 60)
            if delay > MAX_RATE_LIMIT_WAIT:
                raise
            logger.info(f"Embedding rate-limited; retrying in {delay:.0f}s")
            waits.append({"seconds": round(delay)})
            await asyncio.sleep(delay)
    raise RuntimeError("unreachable")


async def ingest_file(path: str, filename: str) -> AsyncIterator[Dict[str, Any]]:
    """Process one uploaded file, yielding progress events. The last event is 'done'."""
    yield {"stage": "extracting"}
    digest = await asyncio.to_thread(file_digest, path)
    doc_id = make_doc_id(filename, digest)
    segments = await asyncio.to_thread(extract, path, filename)

    chunks = chunk_segments(segments, doc_id, filename)
    total = len(chunks)
    words = sum(len(c["text"].split()) for c in chunks) - chunker.overlap_words * max(total - 1, 0)
    yield {"stage": "chunked", "doc_id": doc_id, "chunks": total}

    # Re-uploading the same file replaces its chunks instead of duplicating them
    await asyncio.to_thread(db.delete_document_sync, doc_id)

    done = 0
    for i in range(0, total, EMBED_BATCH):
        batch = chunks[i:i + EMBED_BATCH]
        embeddings, waits = await _embed_with_retry([c["text"] for c in batch])
        for w in waits:
            yield {"stage": "waiting", **w}
        for chunk, emb in zip(batch, embeddings):
            chunk["embedding"] = emb
        await asyncio.to_thread(db.upsert_chunks_sync, batch)
        done += len(batch)
        yield {"stage": "embedding", "done": done, "total": total}

    yield {
        "stage": "done",
        "document": {
            "doc_id": doc_id,
            "name": filename,
            "chunks": total,
            "words": max(words, 0),
            "locations": len({s.label for s in segments if s.kind}) or None,
            "location_kind": segments[0].kind,
        },
    }
