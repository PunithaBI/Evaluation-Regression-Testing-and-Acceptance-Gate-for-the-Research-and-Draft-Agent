"""
PDF ingestion: extract text, chunk it into search-sized pieces.

A whole book indexed as ONE TF-IDF "document" would search terribly --
TF-IDF term weighting degrades badly on very long documents, and a
single citation marker pointing at "the whole book" is useless for
Stage 8's citation-support checks. So this chunks by paragraph groups,
targeting a few hundred words per chunk -- similar granularity to the
existing mock documents (a few sentences each), just larger since real
book paragraphs are longer than the mock corpus's single-topic blurbs.

Chunk titles use the source filename + a running index (e.g.
"Storytelling with Data - Part 1") since real PDFs mostly don't have
clean machine-readable heading structure to key off of.

PERFORMANCE NOTE: pypdf's text extraction can be pathologically slow on
graphics/chart-heavy pages (each page's content stream has to be
walked to find text runs among all the drawing operators). Per-page
extraction is wrapped individually so one bad page can't silently hang
the whole document -- it's skipped with a warning instead. The route
that calls this also wraps the whole call in a hard timeout (see
routes/documents.py) so a pathological PDF fails cleanly instead of
blocking the server indefinitely.
"""
from __future__ import annotations

import io
import logging
import re
import time

from pypdf import PdfReader

logger = logging.getLogger(__name__)

MIN_WORDS_PER_CHUNK = 150
MAX_WORDS_PER_CHUNK = 400
MAX_PAGES = 500  # safety valve -- see note in ingest_pdf()


def extract_text(pdf_bytes: bytes) -> str:
    reader = PdfReader(io.BytesIO(pdf_bytes))
    total_pages = len(reader.pages)

    if total_pages > MAX_PAGES:
        logger.warning(
            "PDF has %d pages, exceeding MAX_PAGES=%d -- only the first "
            "%d pages will be extracted. Raise MAX_PAGES if you need the "
            "whole document.",
            total_pages,
            MAX_PAGES,
            MAX_PAGES,
        )

    pages_text = []
    for i, page in enumerate(reader.pages[:MAX_PAGES]):
        start = time.monotonic()
        try:
            text = page.extract_text() or ""
        except Exception as exc:
            logger.warning("Page %d/%d failed to extract, skipping: %s", i + 1, total_pages, exc)
            text = ""
        elapsed = time.monotonic() - start
        if elapsed > 2.0:
            logger.warning("Page %d/%d took %.1fs to extract (slow page, likely graphics-heavy)", i + 1, total_pages, elapsed)
        pages_text.append(text)

    return "\n\n".join(pages_text)


def _split_into_paragraphs(text: str) -> list[str]:
    paragraphs = re.split(r"\n\s*\n", text)
    return [p.strip() for p in paragraphs if p.strip()]


def chunk_text(text: str) -> list[str]:
    """
    Greedily groups paragraphs into chunks of roughly
    MIN_WORDS_PER_CHUNK-MAX_WORDS_PER_CHUNK words, never splitting a
    paragraph across two chunks (keeps each chunk's content coherent,
    which matters for citation quality more than hitting an exact
    word-count target).
    """
    paragraphs = _split_into_paragraphs(text)
    chunks: list[str] = []
    current: list[str] = []
    current_words = 0

    for para in paragraphs:
        para_words = len(para.split())

        if current_words + para_words > MAX_WORDS_PER_CHUNK and current_words >= MIN_WORDS_PER_CHUNK:
            chunks.append(" ".join(current))
            current = []
            current_words = 0

        current.append(para)
        current_words += para_words

    if current:
        chunks.append(" ".join(current))

    return chunks


def ingest_pdf(pdf_bytes: bytes, source_name: str) -> list[dict]:
    """
    Returns a list of {"title", "content"} dicts ready for
    document_store.add_documents(). Does not assign doc ids or write
    to the store itself -- keeps this module pure/testable without
    needing the store's global state.
    """
    text = extract_text(pdf_bytes)
    chunks = chunk_text(text)

    base_title = source_name.rsplit(".", 1)[0]

    return [
        {"title": f"{base_title} - Part {i + 1}", "content": chunk}
        for i, chunk in enumerate(chunks)
    ]
