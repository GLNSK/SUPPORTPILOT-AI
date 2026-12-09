"""Phase 9 tests: Grounded analytics calculation, CSV export, and notifications."""

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_analytics_computed_from_real_data_and_notifications(client: AsyncClient) -> None:
    org = (
        await client.post(
            "/api/v1/auth/register",
            json={
                "organization_name": "MetricsCo",
                "organization_slug": "metricsco",
                "full_name": "Owner",
                "email": "owner@metricsco.example.com",
                "password": "Password!123",
            },
        )
    ).json()
    headers = {"Authorization": f"Bearer {org['access_token']}"}

    # Initially 0 tickets -> KPIs must honestly reflect 0
    empty_ov = (await client.get("/api/v1/analytics/overview", headers=headers)).json()
    assert empty_ov["kpis"]["total_tickets"] == 0

    # Create a critical ticket (triggers escalation notification) and resolve it
    t = (
        await client.post(
            "/api/v1/tickets",
            headers=headers,
            json={
                "subject": "Production down outage",
                "description": "All users affected, system down immediately.",
                "priority": "critical",
            },
        )
    ).json()

    await client.post(
        f"/api/v1/tickets/{t['id']}/messages",
        headers=headers,
        json={"body": "Investigating incident now.", "is_internal_note": False},
    )
    await client.patch(f"/api/v1/tickets/{t['id']}", headers=headers, json={"status": "resolved"})
    await client.post(f"/api/v1/tickets/{t['id']}/feedback", headers=headers, json={"rating": 4})

    ov = (await client.get("/api/v1/analytics/overview", headers=headers)).json()
    assert ov["kpis"]["total_tickets"] == 1
    assert ov["kpis"]["resolved_tickets"] == 1
    assert ov["kpis"]["csat_score"] == 4.0

    csv_resp = await client.get("/api/v1/analytics/export", headers=headers)
    assert csv_resp.status_code == 200
    assert "SP-1001" in csv_resp.text

    notifs = (await client.get("/api/v1/notifications", headers=headers)).json()
    assert notifs["unread_count"] >= 1
    first_id = notifs["items"][0]["id"]
    mark = await client.patch(f"/api/v1/notifications/{first_id}/read", headers=headers)
    assert mark.json()["is_read"] is True
