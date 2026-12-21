import asyncio
import socket
import time
from uuid import uuid4

import httpx
import pytest
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from lab.coordinator import (
    Action,
    ChildRole,
    OwnedChildren,
    RunControl,
    RunRequest,
    Scenario,
    control_run,
    create_run,
    manifest_path,
    observe,
)
from relayledger.database import make_engine
from relayledger.profiles import Profile
from relayledger.settings import Settings
from relayledger.signing import WireError, digest


@pytest.mark.asyncio
async def test_lab_disabled_and_ordinary_role_denied() -> None:
    engine = make_engine(Profile("lab"), "api")
    try:
        with pytest.raises(ValidationError):
            Settings(profile="demo", lab_enabled=True)
        with pytest.raises(ValidationError):
            RunRequest.model_validate({"scenario": "arbitrary command", "seed": 41})
        with pytest.raises(WireError) as denied:
            await create_run(
                Settings(profile="lab"), engine, uuid4(), RunRequest(scenario=Scenario.LOST_ACK)
            )
        assert denied.value.code == "lab_disabled"
        async with engine.connect() as connection:
            with pytest.raises(SQLAlchemyError):
                await connection.execute(text("SELECT * FROM lab.control"))
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_owned_versioned_controls_and_bounded_journal() -> None:
    settings = Settings(profile="lab", lab_enabled=True)
    engine = make_engine(settings.database, "lab")
    owner = uuid4()
    run = None
    try:
        run = await create_run(
            settings, engine, owner, RunRequest(scenario=Scenario.LOST_ACK, seed=41)
        )
        assert manifest_path(run.run_id).is_file()
        assert digest(manifest_path(run.run_id).read_bytes()) == run.manifest_hash
        with pytest.raises(WireError) as busy:
            await create_run(settings, engine, owner, RunRequest(scenario=Scenario.OUTAGE))
        assert busy.value.code == "lab_busy"
        with pytest.raises(WireError) as hidden:
            await control_run(
                settings,
                engine,
                run.run_id,
                uuid4(),
                RunControl(action=Action.START, expected_version=1),
            )
        assert hidden.value.status == 404
        run = await control_run(
            settings,
            engine,
            run.run_id,
            owner,
            RunControl(action=Action.START, expected_version=run.control_version),
        )
        assert run.status == "running"
        assert await observe(engine, run.run_id, "test_barrier", {"fixture": "synthetic"}) == 1
        with pytest.raises(WireError) as stale:
            await control_run(
                settings,
                engine,
                run.run_id,
                owner,
                RunControl(action=Action.PAUSE, expected_version=1),
            )
        assert stale.value.status == 409
        run = await control_run(
            settings,
            engine,
            run.run_id,
            owner,
            RunControl(action=Action.PAUSE, expected_version=run.control_version),
        )
        assert run.status == "paused" and run.step_cursor == 1
        run = await control_run(
            settings,
            engine,
            run.run_id,
            owner,
            RunControl(action=Action.STEP, expected_version=run.control_version),
        )
        assert run.step_requested and run.step_cursor == 1
        with pytest.raises(ValueError):
            await observe(engine, run.run_id, "oversized", {"value": "x" * 5000})
        run = await control_run(
            settings,
            engine,
            run.run_id,
            owner,
            RunControl(action=Action.CANCEL, expected_version=run.control_version),
        )
        assert run.status == "cancelled"
    finally:
        if run and run.status in ("created", "running", "paused"):
            await control_run(
                settings,
                engine,
                run.run_id,
                owner,
                RunControl(action=Action.CANCEL, expected_version=run.control_version),
            )
        await engine.dispose()


@pytest.mark.asyncio
async def test_owned_child_only_and_teardown() -> None:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    settings = Settings(profile="lab", lab_enabled=True, sink_port=port)
    children = OwnedChildren(settings, uuid4())
    with pytest.raises(ValueError):
        children.stop(ChildRole.WORKER)
    with pytest.raises(TypeError):
        children.launch("arbitrary")
    child = await asyncio.to_thread(children.launch, ChildRole.RECEIVER)
    try:
        deadline = time.monotonic() + 15
        async with httpx.AsyncClient(timeout=1, trust_env=False) as client:
            while time.monotonic() < deadline:
                assert child.poll() is None
                try:
                    if (
                        await client.get(f"http://127.0.0.1:{port}/health/ready")
                    ).status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                await asyncio.sleep(0.1)
            else:
                raise AssertionError("Owned receiver did not start")
    finally:
        await asyncio.to_thread(children.close)
    assert child.poll() is not None
