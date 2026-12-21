"""Bounded asynchronous PostgreSQL session provider."""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from relayledger.profiles import Profile, Role


def make_engine(profile: Profile, role: Role) -> AsyncEngine:
    return create_async_engine(
        profile.url(role),
        pool_size=3,
        max_overflow=0,
        pool_timeout=2,
        pool_pre_ping=True,
        connect_args={"connect_timeout": 3},
    )


async def verify_profile(engine: AsyncEngine, profile: Profile) -> bool:
    async with engine.connect() as connection:
        result = await connection.execute(text("SELECT profile FROM rl_meta.profile"))
        return result.scalars().all() == [profile.name]
