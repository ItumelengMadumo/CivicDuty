"""
One estate must never read or change another's data. Every estate route is
covered, including ones added later: see test_every_route_needs_membership.
"""
import re
import uuid

from app.main import app


async def test_every_route_needs_membership(client, new_estate):
    """Call each estate route as another estate's manager, who also reads tip-offs."""
    north, south = await new_estate("north"), await new_estate("south")
    await south.set_handler(south.manager)
    outsider = south.manager
    
    checked = 0
    for path, methods in app.openapi()["paths"].items():
        if not path.startswith("/api/v1/estates/{estate_id}"):
            continue
        url = path.removeprefix("/api/v1").replace("{estate_id}", north.id)
        url = re.sub(r"{\w+}", str(uuid.uuid4()), url)
        for method in methods:
            r = await client.request(method, url, headers=outsider.headers)
            # Membership is checked before anything else is looked at
            assert (r.status_code, r.json().get("detail")) == (404, "Estate not found"), f"{method} {path}: {r.text}"
            assert (await client.request(method, url)).status_code == 401, f"{method} {path}"
            checked += 1
    assert checked > 25


async def test_ids_from_another_estate_do_not_work(new_estate):
    """A manager cannot reach another estate's rows through their own estate's address."""
    north, south = await new_estate("north"), await new_estate("south")
    zone = await north.manager.post("zones", {"name": "Phase 1"})
    unit = await north.manager.post("units", {"name": "Unit 1"})
    category = await north.category("maintenance")
    report = await north.report(north.manager)
    invitation = await north.manager.post("invitations", {"role": "guard"})
    member = (await north.manager.get("members"))[0]
    
    me = south.manager
    for path, body in (
        (f"zones/{zone['id']}", {"name": "x"}), (f"units/{unit['id']}", {"name": "x"}),
        (f"categories/{category}", {"name": "x"}), (f"members/{member['id']}", {"is_active": False}),
        (f"reports/{report['id']}", {"status": "resolved"}),
    ):
        await me.patch(path, body, expect=404)
    await me.request("DELETE", f"invitations/{invitation['id']}", expect=404)
    await me.get(f"reports/{report['id']}", expect=404)
    await me.request("PUT", f"reports/{report['id']}/affected", expect=404)
    await me.post(f"reports/{report['id']}/media", {"mime_type": "image/png", "file_size": 5}, expect=404)
    await me.post("units", {"name": "Unit 9", "zone_id": zone["id"]}, expect=404)
    await me.post("invitations", {"role": "member", "unit_id": unit["id"]}, expect=404)
    
    own = {"report_type": "maintenance", "title": "Pothole", "landmark": "x", "captured_at": "2026-12-01T10:00:00Z"}
    ok = {**own, "category_id": await south.category("maintenance")}
    await me.post("reports", {**own, "category_id": category}, expect=404)
    await me.post("reports", {**ok, "zone_id": zone["id"]}, expect=404)
    await me.post("reports", {**ok, "unit_id": unit["id"]}, expect=404)
    mine = await me.post("reports", ok)
    await me.patch(f"reports/{mine['id']}", {"assignee_id": await north.manager.id()}, expect=400)


async def test_lists_only_hold_the_estates_own_rows(new_estate):
    north, south = await new_estate("north"), await new_estate("south")
    await north.report(north.manager, latitude=-26.1, longitude=28.0)
    await north.report(north.manager, "incident")
    
    me = south.manager
    assert (await me.get("reports"))["total"] == 0
    assert await me.get("reports/map") == []
    assert (await me.get("reports/stats"))["unassigned"] == 0
    assert len((await me.get("reports/export", format="csv")).text.strip().splitlines()) == 1
    assert [m["user"]["display_name"] for m in await me.get("members")] == ["South-Manager Test"]
    assert [p["display_name"] for p in await me.get("reports/assignees")] == ["South-Manager Test"]
    assert all(a["actor"]["display_name"] != "North-Manager Test" for a in await me.get("audit"))
    assert (await me.get(""))["estate"]["name"] == "south Park"


async def test_managing_agent_keeps_estates_apart(client, new_estate):
    """One person can manage several estates, each through its own address."""
    north, south = await new_estate("north"), await new_estate("south")
    invitation = await south.manager.post("invitations", {"role": "manager"})
    await north.manager.post(f"/invitations/{invitation['code']}/accept", expect=204)
    assert len((await north.manager.get("/auth/me"))["memberships"]) == 2
    
    report = await north.report(north.manager)
    await north.manager.get(f"/estates/{south.id}/reports/{report['id']}", expect=404)
    assert (await north.manager.get(f"/estates/{south.id}/reports"))["total"] == 0


async def test_platform_admin_cannot_read_an_estate(platform_admin, estate):
    for path in ("", "/reports", "/members", "/tip-offs", "/audit"):
        await platform_admin.get(f"/estates/{estate.id}{path}", expect=404)
