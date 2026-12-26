import logging

from sqlalchemy import text

from app.db.base import Base
from app.db.session import engine

TIP = {"subject": "Fuel theft", "body": "Diesel leaves through gate 3 every Friday"}


async def send(client, estate, expect=201, **changes):
    code = (await estate.manager.get(""))["tip_off_code"]
    r = await client.post(f"/tip-offs/estates/{code}", json={**TIP, **changes})
    assert r.status_code == expect, r.text
    return r.json().get("case_code")


async def test_conversation_without_an_account(client, estate):
    await send(client, estate, expect=409)  # Nobody reads tip-offs yet
    await estate.set_handler(estate.manager)
    code = await send(client, estate)
    
    [case] = await estate.manager.get("tip-offs")
    url = f"tip-offs/{case['id']}"
    await estate.manager.post(f"{url}/messages", {"body": "Which truck?"}, expect=200)
    await estate.manager.patch(url, {"status": "closed"}, expect=400)
    
    # The code works however it is typed
    r = await client.post("/tip-offs/case/messages", json={"case_code": code.lower().replace("-", " "), "body": "White"})
    assert [(m["from_reporter"], m["body"]) for m in r.json()["messages"]] == [
        (True, TIP["body"]), (False, "Which truck?"), (True, "White")
    ]
    await estate.manager.patch(url, {"status": "closed", "outcome": "Reported to SAPS"})
    seen = (await client.post("/tip-offs/case", json={"case_code": code})).json()
    assert seen["status"] == "closed" and seen["outcome"] == "Reported to SAPS" and seen["has_reader"]
    assert (await client.post("/tip-offs/case/messages", json={"case_code": code, "body": "x"})).status_code == 409
    assert (await client.post("/tip-offs/case", json={"case_code": "AAAA"})).status_code == 404


async def test_only_handlers_read_tip_offs(client, estate):
    director = await estate.join("director", "director")
    await estate.set_handler(director)
    await send(client, estate)
    [case] = await director.get("tip-offs")
    
    people = [estate.manager] + [await estate.join(r, r) for r in ("member", "guard", "contractor")]
    for person in people:
        await person.get("tip-offs", expect=403)
        await person.get(f"tip-offs/{case['id']}", expect=403)
        assert (await person.get("reports"))["total"] == 0
    await estate.set_handler(people[1], expect=400)  # Members cannot be handlers


async def test_the_person_it_is_about_never_learns_of_it(client, estate):
    director = await estate.join("director", "director")
    await estate.set_handler(director)
    manager_id = await estate.manager.id()
    await send(client, estate, exclude_user_ids=[manager_id])
    [case] = await director.get("tip-offs")
    await director.get(f"tip-offs/{case['id']}")
    
    # Making themselves a handler afterwards does not help
    await estate.set_handler(estate.manager)
    assert await estate.manager.get("tip-offs") == []
    await estate.manager.get(f"tip-offs/{case['id']}", expect=404)
    await estate.manager.post(f"tip-offs/{case['id']}/messages", {"body": "x"}, expect=404)
    assert not [a for a in await estate.manager.get("audit") if a["action"].startswith("tip_off_opened")]
    assert [a for a in await director.get("audit") if a["action"] == "tip_off_opened"]
    
    # A tip-off that nobody could read is refused, not silently lost
    await send(client, estate, expect=409, exclude_user_ids=[manager_id, await director.id()])


async def test_one_estate_cannot_read_anothers(client, new_estate):
    north, south = await new_estate("north"), await new_estate("south")
    await north.set_handler(north.manager)
    await south.set_handler(south.manager)
    await send(client, north)
    [case] = await north.manager.get("tip-offs")
    assert await south.manager.get("tip-offs") == []
    await south.manager.get(f"tip-offs/{case['id']}", expect=404)
    await south.manager.patch(f"tip-offs/{case['id']}", {"status": "investigating"}, expect=404)


async def test_nothing_about_the_sender_is_kept(client, estate):
    """Even a signed-in sender leaves no trace of who they are, and the code itself is not stored."""
    tenant = await estate.join("tenant")
    await estate.set_handler(estate.manager)
    setup = await tenant.get("")
    code = (await tenant.post(f"/tip-offs/estates/{setup['tip_off_code']}", TIP))["case_code"]
    
    tenant_id = await tenant.id()
    async with engine.connect() as db:
        for table in Base.metadata.tables:
            if table.startswith("tip_off") or table == "audit_entries":
                rows = str((await db.execute(text(f"SELECT * FROM {table}"))).all())
                assert code not in rows
                if table != "audit_entries":
                    assert tenant_id not in rows
    
    access = logging.getLogger("uvicorn.access")
    record = lambda path: logging.LogRecord("uvicorn.access", 20, "", 0, '%s - "POST %s"', ("10.0.0.9", path), None)
    assert not access.filter(record("/api/v1/tip-offs/case"))
    assert access.filter(record("/api/v1/auth/login"))


async def test_replacing_the_link(client, estate):
    await estate.set_handler(estate.manager)
    code = await send(client, estate)
    old = (await estate.manager.get(""))["tip_off_code"]
    await estate.manager.post("tip-off-code", expect=200)
    assert (await client.get(f"/tip-offs/estates/{old}")).status_code == 404
    assert (await client.post("/tip-offs/case", json={"case_code": code})).status_code == 200


async def test_someone_always_reads_tip_offs(estate):
    await estate.set_handler(estate.manager)
    await estate.set_handler(estate.manager, handles=False, expect=409)
    await estate.set_handler(await estate.join("director", "director"))
    await estate.set_handler(estate.manager, handles=False)
