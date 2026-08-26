"""
Mutable document store backing search_documents().

Seeded at import time from the original MOCK_DOCUMENTS (doc1-doc5), so
nothing about the existing corpus or eval cases written against it
changes. Runtime-ingested documents (e.g. an uploaded PDF, chunked)
are appended here with continuing doc6, doc7, ... ids -- the same
[docN] format self_check.py and drafting.py's citation regex already
expect, so no changes needed there.

This is intentionally a simple in-memory list, not a database: it
resets on server restart, matching the original mock corpus's
"deliberately simple, swap for something real later" design note.
"""
from __future__ import annotations

import re
import threading


_lock = threading.Lock()
_documents: list[dict] = []


def get_all_documents() -> list[dict]:
    with _lock:
        return list(_documents)


def _next_doc_id() -> str:
    existing_numbers = [
        int(m.group(1))
        for d in _documents
        if (m := re.fullmatch(r"doc(\d+)", d["id"]))
    ]
    next_n = (max(existing_numbers) if existing_numbers else 0) + 1
    return f"doc{next_n}"


def add_documents(chunks: list[dict], source: str) -> list[dict]:
    """
    Adds pre-chunked documents to the store. Each chunk dict needs
    "title" and "content"; "id" and "source" are assigned here.

    Returns the list of documents actually added (with their assigned
    ids), so the caller (the upload endpoint) can report back exactly
    what was indexed.
    """
    added = []
    with _lock:
        for chunk in chunks:
            doc = {
                "id": _next_doc_id(),
                "title": chunk["title"],
                "content": chunk["content"],
                "source": source,
            }
            _documents.append(doc)
            added.append(doc)
    return added


def reset_documents() -> None:
    """Testing/debug helper: clear all runtime-ingested documents."""
    global _documents
    with _lock:
        _documents = []
