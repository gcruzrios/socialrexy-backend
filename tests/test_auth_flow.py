import pytest


@pytest.mark.asyncio
async def test_register_login_and_me(client):
    register_payload = {
        "email": "founder@example.com",
        "password": "SuperSecret123",
        "full_name": "Founder",
        "organization_name": "Test Agency",
    }
    resp = await client.post("/api/v1/auth/register", json=register_payload)
    assert resp.status_code == 201
    tokens = resp.json()
    assert "access_token" in tokens

    resp = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tokens['access_token']}"})
    assert resp.status_code == 200
    assert resp.json()["email"] == "founder@example.com"

    resp = await client.post(
        "/api/v1/auth/login", json={"email": "founder@example.com", "password": "SuperSecret123"}
    )
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_login_rejects_wrong_password(client):
    await client.post(
        "/api/v1/auth/register",
        json={
            "email": "wrongpass@example.com",
            "password": "CorrectHorse1",
            "organization_name": "Org",
        },
    )
    resp = await client.post(
        "/api/v1/auth/login", json={"email": "wrongpass@example.com", "password": "not-the-password"}
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_duplicate_registration_conflicts(client):
    payload = {"email": "dupe@example.com", "password": "SuperSecret123", "organization_name": "Org"}
    first = await client.post("/api/v1/auth/register", json=payload)
    assert first.status_code == 201
    second = await client.post("/api/v1/auth/register", json=payload)
    assert second.status_code == 409
