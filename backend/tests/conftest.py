"""
Test setup. Runs against a real Postgres database and an in-process S3 server.
Connection settings come from the usual POSTGRES_* variables; the database is
always `civicduty_test`, which must exist and is emptied by the tests.
"""
import os

os.environ["POSTGRES_DB"] = "civicduty_test"
os.environ["SECRET_KEY"] = "test-secret"
os.environ["S3_ENDPOINT_URL"] = "http://127.0.0.1:5555"
os.environ["S3_ACCESS_KEY"] = "test"
os.environ["S3_SECRET_KEY"] = "test"

import boto3
import httpx
import pytest
import pytest_asyncio
from alembic import command
from alembic.config import Config
from moto.server import ThreadedMotoServer
from sqlalchemy import text

from app.core.config import settings
from app.core.security import create_access_token, hash_password
from app.db.base import Base
from app.db.session import AsyncSessionLocal, engine
from app.main import app
from app.models.user import User


@pytest.fixture(scope="session", autouse=True)
def services():
    command.upgrade(Config("alembic.ini"), "head")
    server = ThreadedMotoServer(ip_address="127.0.0.1", port=5555)
    server.start()
    boto3.client(
        "s3", endpoint_url=settings.S3_ENDPOINT_URL, region_name="us-east-1",
        aws_access_key_id="test", aws_secret_access_key="test",
    ).create_bucket(Bucket=settings.S3_BUCKET_NAME)
    yield
    server.stop()


@pytest_asyncio.fixture(autouse=True)
async def clean_database():
    async with engine.begin() as conn:
        tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
        await conn.execute(text(f"TRUNCATE {tables} CASCADE"))
    yield
    await engine.dispose()


@pytest_asyncio.fixture
async def client():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test/api/v1") as c:
        yield c


PASSWORD = "correct horse"


class Person:
    """A signed-in user, whose requests go to one estate unless the path starts with /."""
    def __init__(self, client, token: str, estate_id: str = ""):
        self.client, self.estate_id = client, estate_id
        self.headers = {"Authorization": f"Bearer {token}"}
    
    async def request(self, method: str, path: str, expect: int = 200, **kwargs):
        url = path if path.startswith("/") else f"/estates/{self.estate_id}/{path}".rstrip("/")
        r = await self.client.request(method, url, headers=self.headers, **kwargs)
        assert r.status_code == expect, f"{method} {url}: {r.status_code} {r.text}"
        is_json = r.headers.get("content-type", "").startswith("application/json")
        return r.json() if is_json and r.content else r
    
    async def get(self, path, expect=200, **params):
        return await self.request("GET", path, expect, params=params)
    
    async def post(self, path, body=None, expect=201):
        return await self.request("POST", path, expect, json=body)
    
    async def patch(self, path, body, expect=200):
        return await self.request("PATCH", path, expect, json=body)
    
    async def id(self) -> str:
        return (await self.get("/auth/me"))["id"]


class EstateFixture:
    """An estate with its manager. Add other people with `join`."""
    def __init__(self, client, id: str):
        self.client, self.id = client, id
        self.manager: Person = None
    
    async def accept(self, code: str, name: str) -> Person:
        r = await self.client.post(f"/invitations/{code}/register", json={
            "email": f"{name}@example.com", "password": PASSWORD, "display_name": f"{name.title()} Test"
        })
        assert r.status_code == 200, r.text
        return Person(self.client, r.json()["access_token"], self.id)
    
    async def join(self, name: str, role: str = "member") -> Person:
        invitation = await self.manager.post("invitations", {"role": role})
        return await self.accept(invitation["code"], name)
    
    async def category(self, report_type: str) -> str:
        setup = await self.manager.get("")
        return next(c["id"] for c in setup["categories"] if c["report_type"] == report_type)
    
    async def report(self, person: Person, report_type: str = "maintenance", **changes) -> dict:
        return await person.post("reports", {
            "report_type": report_type, "category_id": await self.category(report_type),
            "title": "Light out at gate 2", "landmark": "Gate 2",
            "captured_at": "2026-12-01T10:00:00.000Z",  # The format browsers send
            **changes,
        })
    
    async def set_handler(self, person: Person, expect: int = 200, handles: bool = True):
        user_id = await person.id()
        member = next(m for m in await self.manager.get("members") if m["user"]["id"] == user_id)
        return await self.manager.patch(f"members/{member['id']}", {"handles_tip_offs": handles}, expect)


@pytest_asyncio.fixture
async def platform_admin(client):
    async with AsyncSessionLocal() as db:
        user = User(
            email="platform@example.com", display_name="Platform", is_platform_admin=True,
            password_hash=hash_password(PASSWORD)
        )
        db.add(user)
        await db.commit()
    return Person(client, create_access_token(user.id))


@pytest.fixture
def new_estate(client, platform_admin):
    async def _new_estate(name: str) -> EstateFixture:
        created = await platform_admin.post("/platform/estates", {"name": f"{name} Park"})
        estate = EstateFixture(client, created["estate"]["id"])
        estate.manager = await estate.accept(created["manager_invitation"]["code"], f"{name}-manager")
        return estate
    return _new_estate


@pytest_asyncio.fixture
async def estate(new_estate):
    return await new_estate("north")
