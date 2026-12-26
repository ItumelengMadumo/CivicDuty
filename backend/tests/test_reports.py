import asyncio

import httpx


async def ids(person, **params):
    return {r["id"] for r in (await person.get("reports", **params))["items"]}


async def test_who_sees_which_reports(estate):
    people = {r: await estate.join(r, r) for r in ("member", "guard", "contractor", "director")}
    neighbour = await estate.join("neighbour")
    pothole = await estate.report(people["member"])
    theft = await estate.report(people["member"], "incident")
    both = {pothole["id"], theft["id"]}
    
    for person in (estate.manager, people["guard"], people["director"], people["member"]):
        assert await ids(person) == both
    assert await ids(neighbour) == {pothole["id"]}
    await neighbour.get(f"reports/{theft['id']}", expect=404)
    assert await ids(people["contractor"]) == set()
    
    await estate.manager.patch(f"reports/{pothole['id']}", {"assignee_id": await people["contractor"].id()})
    assert await ids(people["contractor"]) == {pothole["id"]}
    assert await ids(people["contractor"], scope="assigned") == {pothole["id"]}
    
    # Neighbours are not told who reported it, in any part of the answer
    seen = await neighbour.get(f"reports/{pothole['id']}")
    assert seen["reporter"] is None and "Member Test" not in str(seen)
    assert (await people["contractor"].get(f"reports/{pothole['id']}"))["reporter"]["display_name"] == "Member Test"


async def test_report_from_creation_to_resolution(estate):
    tenant, contractor = await estate.join("tenant"), await estate.join("contractor", "contractor")
    report = await estate.report(tenant)
    url = f"reports/{report['id']}"
    assert report["number"] == 1 and report["allowed_statuses"] == []
    await tenant.patch(url, {"status": "resolved"}, expect=403)
    await estate.manager.patch(url, {"assignee_id": await tenant.id()}, expect=400)
    
    changed = await estate.manager.patch(url, {
        "status": "acknowledged", "priority": "high", "assignee_id": await contractor.id(), "notes": "On it"
    })
    assert changed["assignee"]["display_name"] == "Contractor Test"
    await contractor.patch(url, {"status": "rejected"}, expect=403)
    await contractor.patch(url, {"priority": "low"}, expect=403)
    await contractor.patch(url, {"status": "resolved", "notes": "Bulb replaced"})
    await contractor.patch(url, {"status": "in_progress"}, expect=403)  # Closed: only a manager reopens
    
    seen = await tenant.get(url)
    assert seen["status"] == "resolved" and seen["resolved_at"]
    assert [(e["action"], e["detail"], e["notes"]) for e in seen["events"]] == [
        ("submitted", None, None), ("status", "acknowledged", "On it"), ("priority", "high", None),
        ("assigned", "Contractor Test", None), ("status", "resolved", "Bulb replaced"),
    ]
    stats = await estate.manager.get("reports/stats")
    assert stats["resolved_last_30_days"] == 1 and stats["open_by_type"] == {"maintenance": 0, "incident": 0}
    assert (await estate.manager.patch(url, {"status": "in_progress"}))["resolved_at"] is None


async def test_guards_work_on_incidents_but_not_maintenance(estate):
    guard, director = await estate.join("guard", "guard"), await estate.join("director", "director")
    incident, pothole = await estate.report(guard, "incident"), await estate.report(guard)
    await guard.patch(f"reports/{incident['id']}", {"status": "in_progress"})
    await guard.patch(f"reports/{pothole['id']}", {"status": "in_progress"}, expect=403)
    await director.patch(f"reports/{incident['id']}", {"status": "resolved"}, expect=403)


async def test_retries_and_simultaneous_reports(estate):
    """Phones retry after a lost connection, sometimes while the first try still runs."""
    results = await asyncio.gather(*(estate.report(estate.manager, client_id=c) for c in ("a", "a", "a", "b")))
    assert len({r["id"] for r in results}) == 2
    assert {r["number"] for r in results} == {1, 2}


async def test_report_needs_a_place_and_a_matching_category(estate):
    body = {"report_type": "maintenance", "category_id": await estate.category("maintenance"),
                 "title": "Pothole", "captured_at": "2026-12-01T10:00:00Z"}
    await estate.manager.post("reports", body, expect=422)
    await estate.manager.post("reports", {**body, "latitude": 1.0}, expect=422)
    await estate.manager.post("reports", {**body, "landmark": "Gate", "report_type": "incident"}, expect=400)


async def test_affects_me_too(estate):
    tenant, neighbour = await estate.join("tenant"), await estate.join("neighbour")
    url = f"reports/{(await estate.report(tenant))['id']}/affected"
    for _ in range(2):
        seen = await neighbour.request("PUT", url)
        assert seen["affected_count"] == 1 and seen["affects_me"]
    await tenant.request("PUT", url, expect=400)
    assert (await neighbour.request("DELETE", url))["affected_count"] == 0


async def test_photo_upload(estate):
    tenant, neighbour = await estate.join("tenant"), await estate.join("neighbour")
    url = f"reports/{(await estate.report(tenant))['id']}"
    photo = {"mime_type": "image/png", "file_size": 5}
    await neighbour.post(f"{url}/media", photo, expect=403)
    await tenant.post(f"{url}/media", {**photo, "mime_type": "text/html"}, expect=400)
    
    upload = await tenant.post(f"{url}/media", photo)
    confirm = f"{url}/media/{upload['media_id']}/confirm"
    await tenant.post(confirm, expect=409)
    assert (await tenant.get(url))["media"] == []
    async with httpx.AsyncClient() as storage:
        r = await storage.put(upload["upload_url"], content=b"photo", headers={"Content-Type": "image/png"})
        assert r.status_code == 200
        await tenant.post(confirm, expect=204)
        media = (await tenant.get(url))["media"]
        assert (await storage.get(media[0]["url"])).content == b"photo"


async def test_exports(estate):
    tenant = await estate.join("tenant")
    await estate.report(tenant, title="=HYPERLINK(1)", description="<b>& more")
    await tenant.get("reports/export", format="csv", expect=403)
    text = (await estate.manager.get("reports/export", format="csv")).text
    assert "'=HYPERLINK(1)" in text and "Tenant Test" in text
    assert (await estate.manager.get("reports/export", format="pdf")).content.startswith(b"%PDF")
