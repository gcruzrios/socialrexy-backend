import pytest


async def _register(client, email, org_name):
    resp = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "SuperSecret123", "organization_name": org_name},
    )
    assert resp.status_code == 201
    tokens = resp.json()
    me = await client.get("/api/v1/organizations/mine", headers={"Authorization": f"Bearer {tokens['access_token']}"})
    org_id = me.json()[0]["id"]
    return tokens["access_token"], org_id


@pytest.mark.asyncio
async def test_cross_tenant_access_is_blocked(client):
    """
    §4: app-layer filtering AND Postgres RLS must both deny access -- this
    exercises the real stack end-to-end, not a mocked repository.
    """
    token_a, org_a = await _register(client, "owner-a@example.com", "Org A")
    token_b, org_b = await _register(client, "owner-b@example.com", "Org B")

    headers_a = {"Authorization": f"Bearer {token_a}", "X-Organization-Id": org_a}
    create = await client.post("/api/v1/clients", json={"name": "Client of A"}, headers=headers_a)
    assert create.status_code == 201
    client_id = create.json()["id"]

    # B tries to read A's org entirely -> not a member -> 404
    headers_b_wrong_org = {"Authorization": f"Bearer {token_b}", "X-Organization-Id": org_a}
    resp = await client.get("/api/v1/clients", headers=headers_b_wrong_org)
    assert resp.status_code == 404

    # B's own org sees nothing of A's
    headers_b = {"Authorization": f"Bearer {token_b}", "X-Organization-Id": org_b}
    resp = await client.get("/api/v1/clients", headers=headers_b)
    assert resp.status_code == 200
    assert resp.json() == []

    # A still sees its own data
    resp = await client.get(f"/api/v1/clients/{client_id}", headers=headers_a)
    assert resp.status_code == 200
