import json

import httpx
import pytest

from relayledger.app import create_app
from relayledger.database import make_engine
from relayledger.profiles import Profile
from relayledger.settings import Settings


@pytest.mark.asyncio
async def test_normal_profile_evaluation_launch_denied_and_reports_authenticated():
    profile = Profile("test")
    engine = make_engine(profile, "api")
    app = create_app(Settings(profile="test"), engine)
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8000"
        ) as client:
            assert (await client.get("/api/v1/evaluation/pairs")).status_code == 401
            passwords = json.loads(profile.credential_path.with_suffix(".console.json").read_text())
            headers = {"Origin": "http://127.0.0.1:8000"}
            login = await client.post(
                "/api/v1/auth/login",
                headers=headers,
                json={"login": "test-a-admin", "password": passwords["test-a-admin"]},
            )
            assert login.status_code == 200
            tenant = login.json()["memberships"][0]["tenant_id"]
            args = {"tenant_id": tenant}
            response = await client.get("/api/v1/evaluation/capabilities", params=args)
            assert response.status_code == 200 and not response.json()["launch_enabled"]
            headers["X-RL-CSRF"] = client.cookies.get("rl_csrf") or ""
            denied = await client.post(
                "/api/v1/evaluation/pairs",
                params=args,
                headers=headers,
                json={"preset": "smoke", "seed": 41},
            )
            assert denied.status_code == 403 and denied.json()["code"] == "evaluation_disabled"
    finally:
        await engine.dispose()
