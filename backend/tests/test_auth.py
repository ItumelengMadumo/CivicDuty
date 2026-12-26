from sqlalchemy import select

from app.cli import create_admin
from app.db.session import AsyncSessionLocal
from app.models.user import User


async def test_register_login_and_profile(client, sign_up):
    await sign_up("a@example.com")
    r = await client.post("/auth/login", json={"email": "a@example.com", "password": "correct horse"})
    assert r.status_code == 200
    me = await client.get("/auth/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"})
    assert me.json()["display_name"] == "a test"
    assert me.json()["is_anonymous"] is False

    r = await client.post("/auth/login", json={"email": "a@example.com", "password": "wrong"})
    assert r.status_code == 401


async def test_register_rejects_unusable_input(client):
    for body in ({"password": "long enough"}, {"email": "a@example.com", "password": "é" * 40}):
        assert (await client.post("/auth/register", json=body)).status_code == 422


async def test_anonymous_user_can_report(client, report_payload):
    r = await client.post("/auth/anonymous", json={"device_fingerprint": "f" * 64})
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert (await client.get("/auth/me", headers=headers)).json()["is_anonymous"] is True
    assert (await client.post("/reports", headers=headers, json=report_payload)).status_code == 201
    assert (await client.post("/auth/refresh", headers=headers)).status_code == 200


async def test_ban_applies_to_existing_tokens(client, sign_up):
    admin = await sign_up("admin@example.com", "admin")
    user = await sign_up("u@example.com")
    user_id = (await client.get("/auth/me", headers=user)).json()["id"]

    r = await client.post(f"/admin/users/{user_id}/moderate", headers=admin, json={"action": "ban", "reason": "x"})
    assert r.status_code == 200
    assert (await client.get("/reports", headers=user)).status_code == 403

    await client.post(f"/admin/users/{user_id}/moderate", headers=admin, json={"action": "restore", "reason": "x"})
    assert (await client.get("/reports", headers=user)).status_code == 200


async def test_create_admin_command(client):
    await create_admin("Boss@Example.com", "correct horse")
    async with AsyncSessionLocal() as db:
        user = (await db.execute(select(User))).scalar_one()
        assert user.is_admin and user.email == "boss@example.com"
