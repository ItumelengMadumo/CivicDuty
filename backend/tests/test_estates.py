async def test_joining_takes_an_unused_invitation(client, estate):
    invitation = await estate.manager.post("invitations", {"role": "guard", "label": "Night shift"})
    preview = await client.get(f"/invitations/{invitation['code']}")
    assert preview.json() == {"estate_name": "north Park", "role": "guard", "unit_name": None}
    
    guard = await estate.accept(invitation["code"], "guard")
    me = await guard.get("/auth/me")
    assert me["memberships"][0]["role"] == "guard" and not me["is_platform_admin"]
    assert (await client.get(f"/invitations/{invitation['code']}")).status_code == 404
    assert (await client.post("/invitations/made-up/register", json={
        "email": "x@example.com", "password": "long enough", "display_name": "Xx"
    })).status_code == 404


async def test_cancelled_invitation_stops_working(client, estate):
    invitation = await estate.manager.post("invitations", {"role": "member"})
    await estate.manager.request("DELETE", f"invitations/{invitation['id']}", expect=204)
    assert (await client.get(f"/invitations/{invitation['code']}")).status_code == 404


async def test_login_and_password_change(client, estate):
    login = {"email": "North-Manager@example.com", "password": "correct horse"}
    assert (await client.post("/auth/login", json=login)).status_code == 200
    await estate.manager.post("/auth/password", {"current_password": "wrong", "new_password": "new password"}, expect=400)
    await estate.manager.post(
        "/auth/password", {"current_password": "correct horse", "new_password": "new password"}, expect=204)
    assert (await client.post("/auth/login", json=login)).status_code == 401
    assert (await client.post("/auth/login", json={**login, "password": "new password"})).status_code == 200


async def test_only_managers_change_the_estate(estate):
    for role in ("member", "guard", "contractor", "director"):
        person = await estate.join(role, role)
        await person.post("zones", {"name": "x"}, expect=403)
        await person.post("invitations", {"role": "manager"}, expect=403)
        await person.get("members", expect=200 if role == "director" else 403)


async def test_layout_is_validated(estate):
    zone = await estate.manager.post("zones", {"name": "Phase 1"})
    await estate.manager.post("zones", {"name": " Phase 1 "}, expect=409)
    unit = await estate.manager.post("units", {"name": "Unit 1", "zone_id": zone["id"], "occupant": "Acme"})
    await estate.manager.patch(f"units/{unit['id']}", {"name": None}, expect=422)
    changed = await estate.manager.patch(f"units/{unit['id']}", {"occupant": None})
    assert changed["occupant"] is None and changed["zone_id"] == zone["id"]
    
    # A report takes the zone of its unit
    report = await estate.report(estate.manager, unit_id=unit["id"], landmark=None)
    assert report["zone"]["name"] == "Phase 1"


async def test_ending_access_is_immediate_and_reversible(estate):
    member = await estate.join("tenant")
    membership = next(m for m in await estate.manager.get("members") if m["role"] == "member")
    await estate.manager.patch(f"members/{membership['id']}", {"is_active": False})
    await member.get("reports", expect=404)
    assert (await member.get("/auth/me"))["memberships"] == []
    
    invitation = await estate.manager.post("invitations", {"role": "director"})
    await member.post(f"/invitations/{invitation['code']}/accept", expect=204)
    assert (await member.get("/auth/me"))["memberships"][0]["role"] == "director"


async def test_estate_keeps_a_manager(estate):
    me = (await estate.manager.get("members"))[0]
    await estate.manager.patch(f"members/{me['id']}", {"role": "director"}, expect=409)
    await estate.join("second", "manager")
    await estate.manager.patch(f"members/{me['id']}", {"role": "director"})
    await estate.manager.post("zones", {"name": "x"}, expect=403)


async def test_suspended_estate_is_closed_to_everyone(client, platform_admin, estate):
    code = (await estate.manager.get(""))["tip_off_code"]
    await platform_admin.patch(f"/platform/estates/{estate.id}", {"is_active": False})
    await estate.manager.get("reports", expect=404)
    assert (await client.get(f"/tip-offs/estates/{code}")).status_code == 404
    await estate.manager.get("/platform/estates", expect=403)
