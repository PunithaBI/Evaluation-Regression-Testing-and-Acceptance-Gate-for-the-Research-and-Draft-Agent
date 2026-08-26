"""
GET /documents  -- transparency into the current corpus (previews only,
                    not full verbatim content -- see note below).
POST /documents/upload -- ingest a PDF, chunk it, add it to the store.
"""
import asyncio
import logging

from fastapi import APIRouter, File, HTTPException, UploadFile

from app.services import document_store, pdf_ingest

logger = logging.getLogger(__name__)

router = APIRouter(tags=["documents"])

PREVIEW_CHARS = 200
INGEST_TIMEOUT_SECONDS = 120.0


@router.get("/documents")
async def list_documents():
    """
    Returns a short preview of each document's content, not the full
    text. This corpus can now include runtime-ingested material (e.g.
    a whole uploaded book, chunked) -- returning full content for every
    chunk in one response would reconstitute the entire source
    verbatim, which we deliberately avoid regardless of what's been
    ingested. Full content is still used internally for search and
    citation; only this listing view is truncated.
    """
    documents = document_store.get_all_documents()
    return {
        "documents": [
            {
                "id": d["id"],
                "title": d["title"],
                "preview": (
                    d["content"][:PREVIEW_CHARS] + "..."
                    if len(d["content"]) > PREVIEW_CHARS
                    else d["content"]
                ),
                "source": d.get("source", "mock_corpus"),
            }
            for d in documents
        ]
    }


@router.post("/documents/upload")
async def upload_document(file: UploadFile = File(...)):
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")

    pdf_bytes = await file.read()

    try:
        # pdf_ingest.ingest_pdf() is synchronous and CPU-bound -- run it
        # in a thread so it doesn't block the server's event loop (which
        # would make the ENTIRE app unresponsive to every other request,
        # not just this upload, for the whole extraction duration). The
        # timeout ensures a pathological PDF (graphics-heavy pages can be
        # extremely slow to walk) fails cleanly instead of hanging forever.
        chunks = await asyncio.wait_for(
            asyncio.to_thread(pdf_ingest.ingest_pdf, pdf_bytes, file.filename),
            timeout=INGEST_TIMEOUT_SECONDS,
        )
    except asyncio.TimeoutError:
        logger.error("PDF ingestion timed out after %ss for file %s", INGEST_TIMEOUT_SECONDS, file.filename)
        raise HTTPException(
            status_code=504,
            detail=(
                f"PDF extraction did not finish within {INGEST_TIMEOUT_SECONDS:.0f}s. "
                "This usually means the PDF has graphics-heavy pages that are slow "
                "to extract text from. Try a smaller PDF, or increase "
                "INGEST_TIMEOUT_SECONDS / lower pdf_ingest.MAX_PAGES if this is "
                "a large document you expect to take longer."
            ),
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not read PDF: {exc}") from exc

    if not chunks:
        raise HTTPException(status_code=400, detail="No extractable text found in this PDF.")

    added = document_store.add_documents(chunks, source=file.filename)

    return {
        "message": f"Ingested {len(added)} chunk(s) from {file.filename}",
        "chunks_added": [{"id": d["id"], "title": d["title"]} for d in added],
    }
