"""Typed local configuration, without arbitrary connection strings."""

from __future__ import annotations

from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from relayledger.profiles import Profile


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="RL_", extra="ignore")
    profile: Literal["demo", "test", "baseline", "candidate", "migration", "queue"]
    api_port: int = Field(default=8000, ge=1024, le=65535)
    web_port: int = Field(default=5173, ge=1024, le=65535)
    sink_port: int = Field(default=8001, ge=1024, le=65535)
    proxy_port: int = Field(default=8002, ge=1024, le=65535)
    worker_concurrency: int = Field(default=2, ge=1, le=4)
    lab_enabled: bool = False
    log_level: Literal["INFO", "WARNING", "ERROR", "DEBUG"] = "INFO"

    @property
    def database(self) -> Profile:
        return Profile(self.profile)
