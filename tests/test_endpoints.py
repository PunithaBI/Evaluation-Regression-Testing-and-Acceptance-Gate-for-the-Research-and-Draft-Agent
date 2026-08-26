"""Full HTTP integration tests."""
import os
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./test_endpoints_research.db"

import pytest
from httpx import ASGITransport, AsyncClient
from app.db import Base, engine
from app.main import app
from app.services.document_store import add_documents, reset_documents


@pytest.fixture(autouse=True, scope="module")
async def _create_tables():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield


@pytest.mark.asyncio
async def test_health():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/health")
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_documents_endpoint():
    reset_documents()

    transport = ASGITransport(app=app)

    async with AsyncClient(
        transport=transport,
        base_url="http://test",
    ) as client:
        resp = await client.get("/documents")

    assert resp.status_code == 200
    assert isinstance(resp.json()["documents"], list)


@pytest.mark.asyncio
async def test_research_then_get_by_id():
    reset_documents()

    add_documents(
        [
            {
                "title": "Q3 Financial Report",
                "content": (
                    "The company reported Q3 revenue of "
                    "EUR 125 million, compared with EUR 110 million "
                    "in Q3 of the previous year."
                ),
            }
        ],
        source="test-fixture",
    )



@pytest.mark.asyncio
async def test_research_not_found():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/research/does-not-exist")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_invalid_question_too_short_rejected():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post("/research", json={"question": "hi"})
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_forced_failure_over_http_returns_200_with_degraded_flag():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post("/research", json={"question": "force_search_failure test question here"})
    assert resp.status_code == 200
    assert resp.json()["degraded"] is True
    
reset_documents()    
