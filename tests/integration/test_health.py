import httpx
import pytest
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import create_async_engine

from relayledger.app import create_app
from relayledger.database import make_engine
from relayledger.profiles import Profile
from relayledger.settings import Settings


@pytest.mark.asyncio
async def test_live_and_ready_real_database() -> None:
    settings = Settings(profile="test")
    engine = make_engine(settings.database, "api")
    app = create_app(settings, engine)
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1"
        ) as client:
            live = await client.get("/health/live")
            ready = await client.get("/health/ready")
            assert live.status_code == 200 and live.json() == {"status": "live"}
            assert ready.status_code == 200 and ready.json() == {"status": "ready"}
            assert (await client.get("/openapi.json")).status_code == 200
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_dependency_unavailable_does_not_affect_liveness() -> None:
    settings = Settings(profile="test")
    # Unavailable database name on the actual isolated PostgreSQL instance.
    url = settings.database.url("api").set(database="rl_nonexistent_fixture")
    engine = create_async_engine(url, connect_args={"connect_timeout": 2})
    app = create_app(settings, engine)
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1"
        ) as client:
            assert (await client.get("/health/live")).status_code == 200
            response = await client.get("/health/ready")
            assert response.status_code == 503
            assert response.json() == {"status": "unavailable"}
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_wrong_profile_marker_fails_readiness() -> None:
    engine = make_engine(Profile("demo"), "api")
    app = create_app(Settings(profile="test"), engine)
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1"
        ) as client:
            assert (await client.get("/health/ready")).status_code == 503
    finally:
        await engine.dispose()


def test_settings_reject_unsafe_profile_and_port() -> None:
    with pytest.raises(ValidationError):
        Settings.model_validate({"profile": "postgres"})
    with pytest.raises(ValidationError):
        Settings(profile="test", api_port=80)


def test_foreground_api_launch() -> None:
    import socket
    import subprocess
    import sys
    import time

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    command = [sys.executable, "-m", "tools.server", "--profile", "test", "--port", str(port)]
    with subprocess.Popen(
        command,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ) as process:
        try:
            deadline = time.monotonic() + 15
            with httpx.Client(trust_env=False, timeout=1) as client:
                while time.monotonic() < deadline:
                    assert process.poll() is None, "API process exited before readiness"
                    try:
                        ready = client.get(f"http://127.0.0.1:{port}/health/ready")
                    except httpx.HTTPError:
                        time.sleep(0.1)
                        continue
                    if ready.status_code == 200:
                        break
                    time.sleep(0.1)
                else:
                    pytest.fail("Managed API did not become ready")
        finally:
            process.terminate()
            process.wait(timeout=5)
