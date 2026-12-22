"""Sender HTTP API."""

from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncEngine

from evaluation.routes import EvaluationManager, evaluation_routes
from lab.routes import LabController, lab_routes
from relayledger.analytics.routes import analytics_routes
from relayledger.api import signed_routes
from relayledger.api.resources import resource_routes
from relayledger.auth.admin import admin_routes
from relayledger.auth.routes import console_routes
from relayledger.database import make_engine
from relayledger.service import service_app
from relayledger.settings import Settings


def create_app(settings: Settings, engine: AsyncEngine | None = None) -> FastAPI:
    db = engine if engine is not None else make_engine(settings.database, "api")
    controller = (
        LabController(settings) if settings.lab_enabled and settings.profile == "lab" else None
    )
    evaluation = EvaluationManager(controller) if controller else None

    async def shutdown() -> None:
        if controller:
            await controller.close()
        if evaluation:
            await evaluation.close()

    app = service_app("RelayLedger", settings, db, shutdown if controller else None)
    app.include_router(signed_routes(settings, db))
    app.include_router(console_routes(settings, db))
    app.include_router(admin_routes(settings, db))
    app.include_router(resource_routes(settings, db))
    app.include_router(analytics_routes(settings, db))
    app.include_router(lab_routes(settings, db, controller))
    app.include_router(evaluation_routes(settings, db, evaluation))
    return app
