"""Typed synthetic booking event wire format."""

from __future__ import annotations

import re
from datetime import UTC, date, datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

Identifier = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,64}$")]


class BookingData(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    booking_ref: Identifier
    check_in: date
    check_out: date
    guest_ref: Identifier

    @field_validator("check_in", "check_out", mode="before")
    @classmethod
    def parse_date(cls, value: object) -> date:
        if not isinstance(value, str) or len(value) != 10:
            raise ValueError("Expected ISO calendar date")
        parsed = date.fromisoformat(value)
        if parsed.isoformat() != value:
            raise ValueError("Expected ISO calendar date")
        return parsed

    @model_validator(mode="after")
    def dates_ordered(self) -> Self:
        if self.check_out <= self.check_in:
            raise ValueError("check_out must follow check_in")
        return self


class BookingEvent(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    event_id: Identifier
    type: Literal["booking.created"]
    schema_version: Literal[1]
    occurred_at: datetime
    data: BookingData

    @field_validator("occurred_at", mode="before")
    @classmethod
    def parse_utc(cls, value: object) -> datetime:
        if (
            not isinstance(value, str)
            or re.fullmatch(
                r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]{1,6})?Z", value
            )
            is None
        ):
            raise ValueError("Expected UTC ISO instant ending in Z")
        if len(value) < 20 or len(value) > 27:
            raise ValueError("Invalid instant length")
        parsed = datetime.fromisoformat(value)
        if parsed.tzinfo != UTC:
            raise ValueError("Expected UTC instant")
        return parsed


class Receipt(BaseModel):
    model_config = ConfigDict(extra="forbid")
    receipt_id: UUID
    event_id: Identifier
    booking_ref: Identifier
    payload_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    reservation_id: UUID
