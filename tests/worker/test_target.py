import asyncio

import pytest

from relayledger.settings import Settings
from relayledger.worker.dispatch import delivery_client, dispatch


@pytest.mark.asyncio
async def test_proxy_environment_ignored_and_redirect_not_followed(
    worker_fixture, monkeypatch
) -> None:
    calls = []

    async def forbidden(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        calls.append("forbidden")
        writer.close()
        await writer.wait_closed()

    other = await asyncio.start_server(forbidden, "127.0.0.1", 0)
    other_port = other.sockets[0].getsockname()[1]
    monkeypatch.setenv("HTTP_PROXY", f"http://127.0.0.1:{other_port}")
    monkeypatch.setenv("NO_PROXY", "")

    async def redirect(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        data = await reader.readuntil(b"\r\n\r\n")
        length = next(
            int(line.split(b":", 1)[1])
            for line in data.split(b"\r\n")
            if line.lower().startswith(b"content-length:")
        )
        await reader.readexactly(length)
        writer.write(
            f"HTTP/1.1 302 Found\r\nLocation: http://127.0.0.1:{other_port}/outside\r\nContent-Length: 0\r\nConnection: close\r\n\r\n".encode()
        )
        await writer.drain()
        writer.close()
        await writer.wait_closed()

    allowed = await asyncio.start_server(redirect, "127.0.0.1", 0)
    try:
        port = allowed.sockets[0].getsockname()[1]
        async with delivery_client(1) as client:
            observation = await dispatch(
                worker_fixture.worker,
                client,
                Settings(profile="queue", sink_port=port),
                worker_fixture.claim,
            )
        assert observation.status_code == 302
        assert calls == []
    finally:
        allowed.close()
        other.close()
        await allowed.wait_closed()
        await other.wait_closed()
