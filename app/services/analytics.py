"""
Dashboard statistics.

Library figures come from the stored chunks themselves (so they are always
right, even for documents indexed before this module existed). Question
activity comes from the optional rag_queries table (sql/add_query_log.sql).

Time bucketing happens in the browser so days follow the viewer's time zone.
"""

import os
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from ..core.database import db
from .ingest import UPLOAD_PREFIX

ACTIVITY_DAYS = 90
RECENT_QUESTIONS = 8

_KINDS = (("pp.", "page"), ("p.", "page"), ("slides", "slide"), ("slide", "slide"),
          ("sheets", "sheet"), ("sheet", "sheet"))


def _parse_location(loc: str):
    """'pp. 3–4' -> ('page', {'3','4'}); 'sheets A, B' -> ('sheet', {'A','B'})."""
    for prefix, kind in _KINDS:
        if loc.startswith(prefix + " "):
            rest = loc[len(prefix) + 1:]
            if kind == "sheet":
                return kind, set(rest.split(", "))
            nums = [int(n) for n in re.findall(r"\d+", rest)]
            if not nums:
                return kind, set()
            return kind, {str(n) for n in range(min(nums), max(nums) + 1)}
    return None, set()


def _ext(name: str) -> str:
    return (os.path.splitext(name)[1][1:] or "file").lower()[:5]


def library_stats() -> List[Dict[str, Any]]:
    docs: Dict[str, Dict[str, Any]] = {}
    for r in db.library_rows_sync(UPLOAD_PREFIX):
        doc_id = r["chunk_id"].split("#")[0]
        name, _, loc = r["source"].partition(" · ")
        d = docs.setdefault(doc_id, {
            "doc_id": doc_id, "name": name, "ext": _ext(name), "chunks": 0, "words": 0,
            "created_at": r["created_at"], "_kind": None, "_locs": set(),
        })
        d["chunks"] += 1
        d["words"] += len((r.get("text") or "").split())
        d["created_at"] = min(d["created_at"], r["created_at"])
        kind, locs = _parse_location(loc)
        if kind:
            d["_kind"] = kind
            d["_locs"] |= locs
    out = []
    for d in docs.values():
        d["location_kind"] = d.pop("_kind")
        locs = d.pop("_locs")
        d["locations"] = len(locs) or None
        out.append(d)
    return sorted(out, key=lambda d: d["created_at"], reverse=True)


def question_stats() -> Optional[Dict[str, Any]]:
    if not db.query_log_available:
        return None
    since = (datetime.now(timezone.utc) - timedelta(days=ACTIVITY_DAYS)).isoformat()
    rows = db.query_rows_sync(since)
    return {
        # compact rows: [time, answered, latency_ms, top_similarity, cited document names]
        "activity": [
            [r["created_at"], 1 if r["answered"] else 0, r.get("latency_ms"),
             r.get("top_similarity"), r.get("cited_docs") or []]
            for r in rows
        ],
        "recent": [
            {k: r.get(k) for k in ("question", "created_at", "answered", "latency_ms", "cited_docs")}
            for r in rows[:RECENT_QUESTIONS]
        ],
    }


def dashboard_stats() -> Dict[str, Any]:
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "documents": library_stats(),
        "questions": question_stats(),
        "activity_days": ACTIVITY_DAYS,
    }


def question_log_row(question: str, result: Dict[str, Any]) -> Dict[str, Any]:
    """What /answer records about one question."""
    sources = result.get("sources") or []
    names = {s["chunk_id"]: s.get("source", "").split(" · ")[0] for s in sources}
    cited = list(dict.fromkeys(names[c] for c in result.get("citations") or [] if c in names))
    return {
        "question": question[:500],
        "answered": bool(cited) and not result.get("error"),
        "latency_ms": (result.get("debug") or {}).get("latency_ms"),
        "top_similarity": max((s.get("similarity") or 0 for s in sources), default=None),
        "cited_docs": cited,
    }
