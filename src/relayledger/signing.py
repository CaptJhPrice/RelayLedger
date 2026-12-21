"""Exact-byte signature verification for signed service requests."""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import time
from dataclasses import dataclass
from typing import NoReturn

from pydantic import ValidationError
from starlette.requests import Request

from relayledger.wire import BookingEvent

MAX_BODY = 65536
SKEW_SECONDS = 300
NONCE_MARGIN = 60

KEY_ID = re.compile(r"[A-Za-z0-9_-]{1,64}\Z")
NONCE = re.compile(r"[0-9a-f]{32}\Z")
TIMESTAMP = re.compile(r"[0-9]{1,12}\Z")
SIGNATURE = re.compile(r"v1=[0-9a-f]{64}\Z")


class WireError(Exception):
    def __init__(self, code: str, status: int, safe_message: str) -> None:
        self.code = code
        self.status = status
        self.safe_message = safe_message
        super().__init__(safe_message)


@dataclass(frozen=True)
class SignedHeaders:
    key_id: str
    timestamp: int
    nonce: str
    signature: str

    @property
    def expires_at(self) -> int:
        return self.timestamp + SKEW_SECONDS + NONCE_MARGIN


def digest(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


def signing_input(
    purpose: str, method: str, path: str, key_id: str, timestamp: str, nonce: str, body: bytes
) -> bytes:
    return "\n".join(
        ("v1", purpose, method.upper(), path, key_id, timestamp, nonce, digest(body))
    ).encode()


def sign(
    secret: bytes,
    purpose: str,
    method: str,
    path: str,
    key_id: str,
    body: bytes,
    *,
    timestamp: int | None = None,
    nonce: str | None = None,
) -> dict[str, str]:
    stamp = str(int(time.time()) if timestamp is None else timestamp)
    fresh_nonce = secrets.token_hex(16) if nonce is None else nonce
    value = hmac.new(
        secret,
        signing_input(purpose, method, path, key_id, stamp, fresh_nonce, body),
        hashlib.sha256,
    ).hexdigest()
    return {
        "X-RL-Key-Id": key_id,
        "X-RL-Timestamp": stamp,
        "X-RL-Nonce": fresh_nonce,
        "X-RL-Signature": f"v1={value}",
    }


def invalid_signature() -> WireError:
    return WireError("invalid_signature", 401, "Invalid or expired signature")


def headers_from(request: Request, *, path: str, now: int) -> SignedHeaders:
    if (
        request.url.path != path
        or request.scope.get("raw_path") != path.encode()
        or request.url.query
    ):
        raise WireError("invalid_target", 400, "Invalid signed request target")

    def one(name: bytes) -> str:
        values = [value for key, value in request.headers.raw if key.lower() == name]
        if len(values) != 1:
            raise invalid_signature()
        try:
            return values[0].decode("ascii")
        except UnicodeDecodeError as exc:
            raise invalid_signature() from exc

    key_id, timestamp, nonce, signature = (
        one(b"x-rl-key-id"),
        one(b"x-rl-timestamp"),
        one(b"x-rl-nonce"),
        one(b"x-rl-signature"),
    )
    if not (
        KEY_ID.fullmatch(key_id)
        and TIMESTAMP.fullmatch(timestamp)
        and NONCE.fullmatch(nonce)
        and SIGNATURE.fullmatch(signature)
    ):
        raise invalid_signature()
    stamp = int(timestamp)
    if str(stamp) != timestamp or abs(now - stamp) > SKEW_SECONDS:
        raise invalid_signature()
    return SignedHeaders(key_id, stamp, nonce, signature)


def verify(
    secret: bytes, headers: SignedHeaders, purpose: str, method: str, path: str, body: bytes
) -> None:
    expected = sign(
        secret,
        purpose,
        method,
        path,
        headers.key_id,
        body,
        timestamp=headers.timestamp,
        nonce=headers.nonce,
    )["X-RL-Signature"]
    if not hmac.compare_digest(expected, headers.signature):
        raise invalid_signature()


async def read_body(request: Request) -> bytes:
    content_types = request.headers.getlist("content-type")
    if len(content_types) != 1 or content_types[0].lower().strip() != "application/json":
        raise WireError("unsupported_media", 415, "Expected application/json")
    if request.headers.getlist("content-encoding"):
        raise WireError("unsupported_media", 415, "Content encoding unsupported")
    lengths = request.headers.getlist("content-length")
    if lengths and (len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdecimal()):
        raise WireError("malformed_request", 400, "Invalid content length")
    if lengths and (len(lengths[0]) > 10 or int(lengths[0]) > MAX_BODY):
        raise WireError("payload_too_large", 413, "Request exceeds 64 KiB")
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_BODY:
            raise WireError("payload_too_large", 413, "Request exceeds 64 KiB")
        body.extend(chunk)
    return bytes(body)


def strict_json(body: bytes) -> object:
    def unique_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate JSON key")
            result[key] = value
        return result

    def invalid_number(value: str) -> NoReturn:
        raise ValueError("Nonfinite JSON number")

    try:
        parsed = json.loads(
            body.decode("utf-8"), object_pairs_hook=unique_keys, parse_constant=invalid_number
        )
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise WireError("malformed_json", 400, "Malformed JSON") from exc
    return parsed


def parse_event(body: bytes) -> BookingEvent:
    parsed = strict_json(body)
    try:
        # Literal[1] alone treats True as equal to 1; enforce actual integer.
        if isinstance(parsed, dict) and type(parsed.get("schema_version")) is not int:
            raise WireError("invalid_event", 422, "Invalid event schema")
        return BookingEvent.model_validate(parsed)
    except ValidationError as exc:
        raise WireError("invalid_event", 422, "Invalid event schema") from exc
