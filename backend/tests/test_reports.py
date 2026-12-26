import httpx


async def create(client, headers, payload, **changes):
    r = await client.post("/reports", headers=headers, json={**payload, **changes})
    assert r.status_code == 201, r.text
    return r.json()


async def test_report_from_creation_to_resolution(client, sign_up, report_payload):
    user = await sign_up("u@example.com")
    staff = await sign_up("m@example.com", "moderator")
    report = await create(client, user, report_payload)
    assert report["title"] == "Streetlight out" and report["address"] == "Gate 2"
    assert report["captured_at"] in ("2026-12-01T10:00:00Z", "2026-12-01T10:00:00+00:00")

    url = f"/admin/reports/{report['id']}/status"
    assert (await client.patch(url, headers=user, json={"status": "resolved"})).status_code == 403
    assert (await client.patch(url, headers=staff, json={"status": "draft"})).status_code == 400
    for status in ("in_progress", "resolved"):
        r = await client.patch(url, headers=staff, json={"status": status, "notes": f"now {status}"})
        assert r.status_code == 200, r.text

    seen = (await client.get(f"/reports/{report['id']}", headers=user)).json()
    assert seen["status"] == "resolved"
    assert [e["new_status"] for e in seen["status_history"]] == ["submitted", "in_progress", "resolved"]
    assert seen["status_history"][2]["notes"] == "now resolved"

    open_reports = await client.get("/admin/stats", headers=staff)
    assert open_reports.json()["open_reports"] == 0 and open_reports.json()["resolved"] == 1


async def test_retried_sync_does_not_duplicate(client, sign_up, report_payload):
    user, other = await sign_up("u@example.com"), await sign_up("o@example.com")
    first = await create(client, user, report_payload)
    second = await create(client, user, report_payload)
    assert first["id"] == second["id"]
    assert (await client.get("/auth/me", headers=user)).json()["reports_submitted"] == 1
    assert (await client.post("/reports", headers=other, json=report_payload)).status_code == 409


async def test_lists_and_map(client, sign_up, report_payload):
    user, other = await sign_up("u@example.com"), await sign_up("o@example.com")
    await create(client, user, report_payload)
    assert (await client.get("/reports/my", headers=user)).json()["total"] == 1
    assert (await client.get("/reports/my", headers=other)).json()["total"] == 0

    box = {"north": 0, "south": -40, "east": 40, "west": 0}
    assert (await client.get("/reports", headers=user, params=box)).json()["total"] == 1
    assert (await client.get("/reports", headers=user, params={**box, "south": -10})).json()["total"] == 0
    assert len((await client.get("/reports/map", headers=user, params=box)).json()) == 1


async def test_photo_upload(client, sign_up, report_payload):
    user = await sign_up("u@example.com")
    report = await create(client, user, report_payload)
    base = f"/reports/{report['id']}"
    params = {"media_type": "photo", "mime_type": "image/jpeg", "file_size": 4}

    upload = (await client.post(f"{base}/media/upload-url", headers=user, params=params)).json()
    confirm = f"{base}/media/{upload['media_id']}/confirm"
    assert (await client.post(confirm, headers=user)).status_code == 409
    assert (await client.get(base, headers=user)).json()["media"] == []

    async with httpx.AsyncClient() as storage:
        put = await storage.put(upload["upload_url"], content=b"jpeg", headers={"Content-Type": "image/jpeg"})
        assert put.status_code == 200
        assert (await client.post(confirm, headers=user)).status_code == 200
        shown = (await client.get(base, headers=user)).json()
        assert shown["total_score"] > report["total_score"]
        assert (await storage.get(shown["media"][0]["storage_url"])).content == b"jpeg"


async def test_validation(client, sign_up, report_payload):
    user = await sign_up("u@example.com")
    report = await create(client, user, report_payload)
    body = {"report_id": report["id"], "validation_type": "confirm"}
    assert (await client.post("/validations", headers=user, json=body)).status_code == 400  # own report

    for n in range(3):
        neighbour = await sign_up(f"n{n}@example.com")
        assert (await client.post("/validations", headers=neighbour, json=body)).status_code == 201
    again = {**body, "validation_type": "flag_false"}
    assert (await client.post("/validations", headers=neighbour, json=again)).status_code == 400

    seen = (await client.get(f"/reports/{report['id']}", headers=user)).json()
    assert seen["confirmation_count"] == 3 and seen["status"] == "community_confirmed"
    listed = (await client.get(f"/validations/reports/{report['id']}", headers=user)).json()
    assert len(listed) == 3 and "user_id" not in listed[0]
    summary = (await client.get(f"/validations/reports/{report['id']}/summary", headers=neighbour)).json()
    assert summary["user_validation"]["validation_type"] == "confirm"
