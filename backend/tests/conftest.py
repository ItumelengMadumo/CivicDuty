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
from app.db.base import Base
from app.db.session import AsyncSessionLocal, engine
from app.main import app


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


@pytest.fixture
def sign_up(client):
    """Register an account, optionally with a staff role, and return its headers."""
    async def _sign_up(email: str, role: str = "user") -> dict:
        r = await client.post("/auth/register", json={
            "email": email, "password": "correct horse", "display_name": f"{email.split('@')[0]} test"
        })
        assert r.status_code == 200, r.text
        if role != "user":
            async with AsyncSessionLocal() as db:
                await db.execute(
                    text("UPDATE users SET role = :role WHERE email = :email"),
                    {"role": role.upper(), "email": email},
                )
                await db.commit()
        return {"Authorization": f"Bearer {r.json()['access_token']}"}
    return _sign_up


@pytest.fixture
def report_payload():
    # The timestamp format matches what browsers send
    return {
        "client_id": "c-1", "category": "lighting", "title": "Streetlight out",
        "description": "Pole 14 has been dark since Monday", "address": "Gate 2",
        "latitude": -26.1, "longitude": 28.05, "location_accuracy": 12.5,
        "captured_at": "2026-12-01T10:00:00.000Z",
    }
