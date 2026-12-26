import httpx


async def test_staff_only(client, sign_up):
    user = await sign_up("u@example.com")
    staff = await sign_up("m@example.com", "moderator")
    for path in ("/admin/stats", "/admin/reports", "/admin/exports", "/admin/users"):
        assert (await client.get(path, headers=user)).status_code == 403
        assert (await client.get(path)).status_code == 401
    assert (await client.get("/admin/users", headers=staff)).status_code == 403


async def test_users_and_roles(client, sign_up):
    admin = await sign_up("admin@example.com", "admin")
    await sign_up("thandi@example.com")
    found = (await client.get("/admin/users", headers=admin, params={"search": "THANDI"})).json()
    assert found["total"] == 1
    url = f"/admin/users/{found['items'][0]['id']}/role"
    assert (await client.patch(url, headers=admin, json={"role": "moderator"})).json()["role"] == "moderator"

    own_id = (await client.get("/auth/me", headers=admin)).json()["id"]
    r = await client.patch(f"/admin/users/{own_id}/role", headers=admin, json={"role": "user"})
    assert r.status_code == 400


async def test_filter_and_moderation_review(client, sign_up, report_payload):
    user = await sign_up("u@example.com")
    staff = await sign_up("m@example.com", "moderator")
    report = (await client.post("/reports", headers=user, json=report_payload)).json()
    r = await client.post(f"/admin/reports/{report['id']}/review", headers=staff, json={"action": "reject"})
    assert r.status_code == 200, r.text
    listed = await client.get("/admin/reports", headers=staff, params={"status": "rejected"})
    assert listed.json()["total"] == 1
    listed = await client.get("/admin/reports", headers=staff, params={"category": "water"})
    assert listed.json()["total"] == 0


async def test_exports(client, sign_up, report_payload):
    staff = await sign_up("m@example.com", "moderator")
    await client.post("/reports", headers=staff, json={**report_payload, "title": "=1+1", "description": "a <b & c"})
    for fmt, marker in (("csv", b"'=1+1"), ("json", b'"=1+1"'), ("pdf", b"%PDF")):
        r = await client.post("/admin/exports", headers=staff, json={"name": "All <reports>", "format": fmt})
        assert r.json()["status"] == "completed", r.text
        assert r.json()["report_count"] == 1
        link = await client.get(f"/admin/exports/{r.json()['id']}/download", headers=staff)
        async with httpx.AsyncClient() as storage:
            assert marker in (await storage.get(link.json()["download_url"])).content
