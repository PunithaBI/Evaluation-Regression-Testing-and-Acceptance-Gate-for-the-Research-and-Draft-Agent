"""
The one 'tool' this agent has: search_documents. Uses TF-IDF similarity
(same honest lightweight stand-in as prior stages) over the document
store (see document_store.py) -- originally just the 5 mock documents,
now optionally extended with runtime-ingested content (e.g. an uploaded
PDF, chunked).

Includes a deliberate forced-failure trigger ("force_search_failure" in
the query) so graceful degradation under a genuine tool failure can be
tested and demoed on demand -- the real-world gap flagged in this
project's design note.
"""
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.services.document_store import get_all_documents

MIN_RELEVANCE = 0.01
TOP_K = 3


class ToolFailureError(Exception):
    pass


def search_documents(query: str) -> list[dict]:
    if "force_search_failure" in query.lower():
        raise ToolFailureError("document search backend timed out")

    documents = get_all_documents()

    if not documents:
        return []

    corpus = [d["content"] for d in documents] + [query]
    vectorizer = TfidfVectorizer()
    vectors = vectorizer.fit_transform(corpus)
    similarities = cosine_similarity(vectors[-1], vectors[:-1])[0]

    scored = [
        {**doc, "score": round(float(score), 3)}
        for doc, score in zip(documents, similarities)
        if score >= MIN_RELEVANCE
    ]
    scored.sort(key=lambda d: d["score"], reverse=True)
    return scored[:TOP_K]
