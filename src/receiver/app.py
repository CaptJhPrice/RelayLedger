"""Receiver HTTP app, using only the independent receiver login."""

from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncEngine

from relayledger.database import make_engine
from relayledger.service import service_app
from relayledger.settings import Settings


def create_receiver(settings: Settings, engine: AsyncEngine | None = None) -> FastAPI:
    db = engine if engine is not None else make_engine(settings.database, "sink")
    return service_app("RelayLedger receiver", settings, db)
