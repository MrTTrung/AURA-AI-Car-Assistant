from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from app.core.config import APP_VERSION, Settings
from app.database.session import DbStatus, check_database

router = APIRouter(prefix="/api", tags=["health"])


class HealthChecks(BaseModel):
    api: Literal["ok"]
    database: DbStatus


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    version: str
    environment: str
    time: datetime
    checks: HealthChecks


@router.get("/health", response_model=HealthResponse)
async def health(request: Request) -> HealthResponse:
    """Liveness + dependency status. Never exposes connection strings or errors."""
    settings: Settings = request.app.state.settings
    db = await run_in_threadpool(check_database, request.app.state.engine)
    overall: Literal["ok", "degraded"] = "ok" if db == "ok" else "degraded"
    return HealthResponse(
        status=overall,
        version=APP_VERSION,
        environment=settings.env,
        time=datetime.now(UTC),
        checks=HealthChecks(api="ok", database=db),
    )
