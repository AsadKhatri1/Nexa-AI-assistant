from __future__ import annotations

import pytest
from httpx import AsyncClient

from tests.conftest import register_and_login


@pytest.mark.asyncio
async def test_register_login_refresh_and_logout(client: AsyncClient):
    # Register
    auth = await register_and_login(client, email="alice@example.com")
    assert auth["user"]["email"] == "alice@example.com"
    assert auth["user"]["timezone"] == "America/New_York"
    assert auth["user"]["default_reminder_minutes"] == 60

    # Duplicate email rejected
    dup = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "alice@example.com",
            "password": "AnotherPassword123!",
            "full_name": "Alice Clone",
            "timezone": "UTC",
        },
    )
    assert dup.status_code == 409

    # Protected /auth/me works with access token
    me = await client.get("/api/v1/auth/me", headers=auth["headers"])
    assert me.status_code == 200
    assert me.json()["email"] == "alice@example.com"

    # Protected endpoint rejects unauthenticated call
    unauth = await client.get("/api/v1/tasks")
    assert unauth.status_code == 401

    # Login with valid credentials
    login_ok = await client.post(
        "/api/v1/auth/login",
        json={"email": "alice@example.com", "password": "StrongPass123!"},
    )
    assert login_ok.status_code == 200
    assert "access_token" in login_ok.json()

    # Login with wrong password fails
    login_bad = await client.post(
        "/api/v1/auth/login",
        json={"email": "alice@example.com", "password": "WrongPassword!"},
    )
    assert login_bad.status_code == 401

    # Refresh token rotation
    old_refresh = auth["refresh_token"]
    refreshed = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": old_refresh}
    )
    assert refreshed.status_code == 200
    new_refresh = refreshed.json()["refresh_token"]
    assert new_refresh != old_refresh

    # Re-using rotated refresh token fails
    reused = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": old_refresh}
    )
    assert reused.status_code == 401

    # Logout revokes refresh token
    logout_resp = await client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {refreshed.json()['access_token']}"},
        json={"refresh_token": new_refresh},
    )
    assert logout_resp.status_code == 200

    post_logout = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": new_refresh}
    )
    assert post_logout.status_code == 401
