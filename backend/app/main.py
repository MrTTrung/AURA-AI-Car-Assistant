"""FastAPI application factory for AURA."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.adapters.vehicle.simulator import VehicleSimulator
from app.api.health import router as health_router
from app.core.config import APP_NAME, APP_VERSION, Settings, get_settings
from app.core.correlation import CORRELATION_HEADER, CorrelationIdMiddleware
from app.core.logging import configure_logging
from app.modules.vehicle.router import router as simulator_router


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(title=APP_NAME, version=APP_VERSION)
    app.state.simulator = VehicleSimulator()

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Content-Type", CORRELATION_HEADER],
        expose_headers=[CORRELATION_HEADER],
    )
    app.add_middleware(CorrelationIdMiddleware)

    app.include_router(health_router)
    app.include_router(simulator_router)
    return app


app = create_app()
