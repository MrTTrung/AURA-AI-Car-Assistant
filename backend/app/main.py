"""FastAPI application factory for AURA."""

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import Engine

from app.adapters.vehicle.registry import SimulatorRegistry
from app.adapters.vehicle.simulator import VehicleSimulator
from app.api.health import router as health_router
from app.core.config import APP_NAME, APP_VERSION, Settings, get_settings
from app.core.correlation import CORRELATION_HEADER, CorrelationIdMiddleware
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.database.session import build_engine, make_session_factory
from app.modules.assistant.router import router as assistant_router
from app.modules.assistant.service import AssistantService
from app.modules.personal.reminder_router import router as reminders_router
from app.modules.vehicle.action_router import router as vehicle_control_router
from app.modules.vehicle.profile_router import router as vehicles_router
from app.modules.vehicle.router import router as simulator_router

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None, engine: Engine | None = None) -> FastAPI:
    """Build the app. ``engine`` may be injected (tests); otherwise it is built
    from ``settings.database_url`` when configured."""
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    if engine is None and settings.database_configured:
        engine = build_engine(settings.database_url)  # type: ignore[arg-type]

    app = FastAPI(title=APP_NAME, version=APP_VERSION)
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = make_session_factory(engine)
    app.state.simulator = VehicleSimulator()  # demo simulator (/api/simulator)
    app.state.simulators = SimulatorRegistry()  # one simulator per vehicle profile
    # Local AI Brain: building it validates the config only; it does not contact Ollama.
    app.state.assistant_service = AssistantService.from_settings(settings)

    if settings.dev_principal_enabled:
        logger.warning("DEVELOPMENT PRINCIPAL ENABLED - every request acts as the dev user")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "Authorization", CORRELATION_HEADER],
        expose_headers=[CORRELATION_HEADER],
    )
    app.add_middleware(CorrelationIdMiddleware)
    register_exception_handlers(app)

    app.include_router(health_router)
    app.include_router(simulator_router)
    app.include_router(vehicles_router)
    app.include_router(vehicle_control_router)
    app.include_router(reminders_router)
    app.include_router(assistant_router)
    return app


app = create_app()
