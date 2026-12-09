"""Phase 8 tests: Smart Automation Engine rule matching, execution logs, and escalation."""

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_automation_rule_triggers_on_ai_prediction(client: AsyncClient) -> None:
    org = (
        await client.post(
            "/api/v1/auth/register",
            json={
                "organization_name": "AutoDesk",
                "organization_slug": "autodesk",
                "full_name": "Manager Owner",
                "email": "owner@autodesk.example.com",
                "password": "Password!123",
            },
        )
    ).json()
    headers = {"Authorization": f"Bearer {org['access_token']}"}

    # Invite a Billing team agent
    invite = await client.post(
        "/api/v1/users/team/invite",
        headers=headers,
        json={
            "email": "billing@autodesk.example.com",
            "full_name": "Billing Specialist",
            "role_name": "support_agent",
            "team_name": "Billing",
        },
    )
    assert invite.status_code == 201
    billing_member_id = invite.json()["id"]

    # Create automation rule: IF predicted_category == Payments THEN assign Billing team + add tag
    rule_resp = await client.post(
        "/api/v1/automation/rules",
        headers=headers,
        json={
            "name": "Route Payments to Billing Team",
            "trigger_event": "ai_predicted",
            "conditions_json": {
                "logic": "AND",
                "rules": [{"field": "predicted_category", "operator": "equals", "value": "Payments"}],
            },
            "actions_json": [
                {"type": "assign_team", "params": {"team_name": "Billing"}},
                {"type": "add_tag", "params": {"tag": "billing-auto"}},
            ],
            "is_active": True,
        },
    )
    assert rule_resp.status_code == 201

    # Create payment ticket
    t = (
        await client.post(
            "/api/v1/tickets",
            headers=headers,
            json={
                "subject": "Credit card payment failed with error 402",
                "description": "My card was declined at checkout and charged twice on UPI.",
                "priority": "high",
            },
        )
    ).json()
    assert t["assigned_agent_id"] == billing_member_id
    assert "billing-auto" in t["tags"]

    # Check execution logs
    execs = (await client.get("/api/v1/automation/executions", headers=headers)).json()
    assert len(execs) >= 1
    assert execs[0]["status"] == "matched_executed"
