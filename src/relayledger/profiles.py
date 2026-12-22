"""Local profile registry and transport configuration."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import psycopg
from sqlalchemy import URL

ROOT = Path(__file__).resolve().parents[2]
DATA_ROOT = Path(os.environ.get("RL_DATA_ROOT", str(ROOT))).resolve()
PROFILES = ("demo", "test", "baseline", "candidate", "migration", "queue", "lab", "release")
ROLES = ("migrator", "api", "worker", "sink", "evaluator")
Role = Literal["migrator", "api", "worker", "sink", "evaluator", "lab"]
PORT = 55432


@dataclass(frozen=True)
class Profile:
    name: str

    def __post_init__(self) -> None:
        if self.name not in PROFILES:
            raise ValueError("Unknown local profile")

    @property
    def database(self) -> str:
        return f"rl_{self.name}"

    @property
    def credential_path(self) -> Path:
        return DATA_ROOT / ".private" / "profiles" / f"{self.name}.json"

    @property
    def roles(self) -> tuple[str, ...]:
        return (*ROLES, "lab") if self.name == "lab" else ROLES

    def role(self, role: Role) -> str:
        if role not in self.roles:
            raise ValueError("Unknown service role")
        return f"{self.database}_{role}"

    def password(self, role: Role) -> str:
        credentials = json.loads(self.credential_path.read_text(encoding="utf-8"))
        secret = credentials.get(role)
        if not isinstance(secret, str) or len(secret) < 32:
            raise ValueError("Missing local role credential")
        return secret

    def connect(self, role: Role, *, verify_marker: bool = True) -> psycopg.Connection:
        connection = psycopg.connect(
            host="127.0.0.1",
            port=PORT,
            dbname=self.database,
            user=self.role(role),
            password=self.password(role),
            connect_timeout=3,
            options="-c timezone=UTC -c statement_timeout=10000 -c lock_timeout=3000",
        )
        try:
            if verify_marker:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT profile FROM rl_meta.profile")
                    if cursor.fetchone() != (self.name,):
                        raise ValueError("Database profile marker mismatch")
                connection.rollback()
        except (psycopg.Error, ValueError):
            connection.close()
            raise
        return connection

    def url(self, role: Role) -> URL:
        return URL.create(
            "postgresql+psycopg",
            username=self.role(role),
            password=self.password(role),
            host="127.0.0.1",
            port=PORT,
            database=self.database,
            query={"options": "-c timezone=UTC -c statement_timeout=10000 -c lock_timeout=3000"},
        )
