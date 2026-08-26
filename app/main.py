"""Research-and-Draft Agent -- Stage 5 practice project."""
from contextlib import asynccontextmanager
from fastapi import FastAPI

from dotenv import load_dotenv

# Load .env before anything else reads os.getenv() (drafting.py reads
# OPENROUTER_API_KEY / OPENROUTER_MODEL, agent.py reads
# AGENT_TIMEOUT_SECONDS, db.py reads DATABASE_URL).


from app.db import Base, engine
from app.errors import register_error_handlers
from app.routes import documents, health, research

load_dotenv()
@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    await engine.dispose()


app = FastAPI(title="Research-and-Draft Agent", lifespan=lifespan)
register_error_handlers(app)
app.include_router(health.router)
app.include_router(research.router)
app.include_router(documents.router)
