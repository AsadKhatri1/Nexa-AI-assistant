from __future__ import annotations

from datetime import date, timedelta

import pytest
from httpx import AsyncClient

from tests.conftest import register_and_login


@pytest.mark.asyncio
async def test_task_crud_ownership_and_recurrence(client: AsyncClient):
    user_a = await register_and_login(client, email="owner@example.com")
    user_b = await register_and_login(client, email="other@example.com")

    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    create_resp = await client.post(
        "/api/v1/tasks",
        headers=user_a["headers"],
        json={
            "title": "Submit weekly report",
            "description": "Include Q4 metrics",
            "due_date": tomorrow,
            "due_time": "16:00:00",
            "priority": "high",
            "recurrence_rule": "weekly",
        },
    )
    assert create_resp.status_code == 201, create_resp.text
    task = create_resp.json()
    task_id = task["id"]
    assert task["title"] == "Submit weekly report"
    assert task["priority"] == "high"
    assert task["next_reminder_at"] is not None

    # Ownership isolation: User B cannot read, update, complete, or delete User A's task
    assert (await client.get(f"/api/v1/tasks/{task_id}", headers=user_b["headers"])).status_code == 404
    assert (
        await client.patch(
            f"/api/v1/tasks/{task_id}",
            headers=user_b["headers"],
            json={"title": "Hacked"},
        )
    ).status_code == 404
    assert (
        await client.post(f"/api/v1/tasks/{task_id}/complete", headers=user_b["headers"])
    ).status_code == 404
    assert (
        await client.delete(f"/api/v1/tasks/{task_id}", headers=user_b["headers"])
    ).status_code == 404

    # Update task
    upd = await client.patch(
        f"/api/v1/tasks/{task_id}",
        headers=user_a["headers"],
        json={"priority": "urgent", "title": "Submit Q4 weekly report"},
    )
    assert upd.status_code == 200
    assert upd.json()["priority"] == "urgent"

    # Search and filter tasks
    listed = await client.get(
        "/api/v1/tasks",
        headers=user_a["headers"],
        params={"priority": "urgent", "search": "Q4"},
    )
    assert listed.status_code == 200
    assert listed.json()["total"] == 1

    # Completing recurring task spawns next week's occurrence
    complete_resp = await client.post(
        f"/api/v1/tasks/{task_id}/complete", headers=user_a["headers"]
    )
    assert complete_resp.status_code == 200
    comp_data = complete_resp.json()
    assert comp_data["task"]["status"] == "completed"
    assert comp_data["next_occurrence"] is not None
    expected_next = (date.today() + timedelta(days=8)).isoformat()
    assert comp_data["next_occurrence"]["due_date"] == expected_next


@pytest.mark.asyncio
async def test_notes_crud_search_and_sensitive_guard(client: AsyncClient):
    user_a = await register_and_login(client, email="notes_a@example.com")
    user_b = await register_and_login(client, email="notes_b@example.com")

    # Create note
    resp = await client.post(
        "/api/v1/notes",
        headers=user_a["headers"],
        json={
            "title": "Client Communication Preferences",
            "content": "Acme Corp prefers communication through email and PDF proposals.",
            "summary": "Prefers email and PDF format",
            "category": "Clients",
            "tags": ["Email", "PDF", "email"],
            "is_pinned": True,
        },
    )
    assert resp.status_code == 201, resp.text
    note = resp.json()
    assert note["tags"] == ["email", "pdf"]
    assert note["is_pinned"] is True

    # Full-text search
    search = await client.get(
        "/api/v1/notes/search",
        headers=user_a["headers"],
        params={"q": "PDF proposals"},
    )
    assert search.status_code == 200
    assert len(search.json()) == 1
    assert search.json()[0]["id"] == note["id"]

    # User B cannot see or search User A's note
    other_search = await client.get(
        "/api/v1/notes/search",
        headers=user_b["headers"],
        params={"q": "PDF"},
    )
    assert other_search.status_code == 200
    assert other_search.json() == []
    assert (
        await client.get(f"/api/v1/notes/{note['id']}", headers=user_b["headers"])
    ).status_code == 404

    # Sensitive credential rejection
    secret_resp = await client.post(
        "/api/v1/notes",
        headers=user_a["headers"],
        json={
            "title": "My API key",
            "content": "OpenRouter key is sk-or-v1-1234567890abcdef1234567890",
        },
    )
    assert secret_resp.status_code == 422
    assert "sensitive credential" in secret_resp.json()["detail"].lower()

    # Dashboard summary reflects real data
    dash = await client.get("/api/v1/dashboard/summary", headers=user_a["headers"])
    assert dash.status_code == 200
    summary = dash.json()
    assert summary["stats"]["total_notes"] == 1
    assert len(summary["recent_notes"]) == 1


@pytest.mark.asyncio
async def test_settings_update_and_timezone_validation(client: AsyncClient):
    auth = await register_and_login(client, email="settings@example.com")

    upd = await client.patch(
        "/api/v1/settings",
        headers=auth["headers"],
        json={
            "timezone": "Asia/Tokyo",
            "default_reminder_minutes": 30,
            "email_notifications_enabled": True,
        },
    )
    assert upd.status_code == 200
    body = upd.json()
    assert body["timezone"] == "Asia/Tokyo"
    assert body["default_reminder_minutes"] == 30
    assert body["email_notifications_enabled"] is True

    invalid_tz = await client.patch(
        "/api/v1/settings",
        headers=auth["headers"],
        json={"timezone": "Not/A_Real_Zone"},
    )
    assert invalid_tz.status_code == 422
