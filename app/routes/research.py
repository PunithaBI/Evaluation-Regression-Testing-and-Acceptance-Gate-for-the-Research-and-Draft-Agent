"""POST /research, GET /research/{id}"""
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db
from app.errors import ResearchRunNotFoundError
from app.models import ResearchRun
from app.schemas import ResearchRequest, ResearchResponse
from app.services.agent import run_research

router = APIRouter(tags=["research"])


@router.post("/research", response_model=ResearchResponse)
async def research(req: ResearchRequest, db: AsyncSession = Depends(get_db)):
    result = await run_research(req.question, req.prompt_version)

    run = ResearchRun(
        question=req.question,
        mode=result["mode"],
        plan=result["plan"],
        iterations_used=result["iterations_used"],
        tool_calls_used=result["tool_calls_used"],
        tools_used=result["tools_used"],
        trace=result["trace"],
        draft=result["draft"],
        self_check_issues=result["self_check_issues"],
        unresolved_assumptions=result["unresolved_assumptions"],
        confidence=result["confidence"],
        degraded=result["degraded"],
        degraded_reason=result["degraded_reason"],
        status="degraded" if result["degraded"] else "completed",
    )
    db.add(run)
    await db.commit()
    await db.refresh(run)
    return run


@router.get("/research/{run_id}", response_model=ResearchResponse)
async def get_research(run_id: str, db: AsyncSession = Depends(get_db)):
    run = await db.get(ResearchRun, run_id)
    if run is None:
        raise ResearchRunNotFoundError(f"No research run found with id {run_id}", details={"run_id": run_id})
    return run
