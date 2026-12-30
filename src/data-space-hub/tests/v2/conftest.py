"""Fixtures of the API v2 tests.

The database tests need a throwaway Postgres database in DSH_TEST_DATABASE_URL
(postgresql+psycopg://user:password@host:port/db). They wipe its public schema, migrate it with
alembic and empty the ptf_ tables after each test. Without the variable they are skipped.
"""
import os
from pathlib import Path
from typing import Optional
from uuid import UUID

import pytest
import pytest_asyncio
from alembic import command
from alembic.config import Config
from api.core.database import get_db
from api.main import app as hub_app
from api.v2.app import app as api_v2
from api.v2.db import PtfBase
from api.v2.schemas import Session, SessionUser
from api.v2.services.catalogue import get_catalogue, get_sessions
from api.v2.session import optional_session
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from .fakes import FakeCatalogue

HUB_ROOT = Path(__file__).resolve().parents[2]


def user(*roles: str, functions: tuple = (), **ids) -> Session:
    name = "-".join(roles) or "nobody"
    return Session(
        user=SessionUser(id=f"user-{name}", name=f"Test {name}", email=f"{name}@example.org"),
        roles=list(roles),
        functions=list(functions),
        **ids,
    )


ADMISSION = user("governingAuthority", functions=("admission",))
STEERING = user("governingAuthority", functions=("steering",))
# The operator of the organisation that the fixtures appoint as the issuer.
ISSUER_ID = UUID("11111111-1111-4111-8111-111111111111")
ISSUER = user("issuer", issuer_id=str(ISSUER_ID))


class Hub:
    """An HTTP client for /api/v2 of the whole hub app, with a switchable signed-in user."""

    def __init__(self, client: AsyncClient):
        self.client = client
        self.session: Optional[Session] = None
        self.catalogue = FakeCatalogue()

    def sign_in(self, session: Optional[Session]) -> "Hub":
        self.session = session
        return self

    async def get(self, path: str, **kwargs):
        return await self.client.get(f"/api/v2{path}", **kwargs)

    async def post(self, path: str, json: Optional[dict] = None):
        return await self.client.post(f"/api/v2{path}", json=json if json is not None else {})

    async def put(self, path: str, json: dict):
        return await self.client.put(f"/api/v2{path}", json=json)

    async def patch(self, path: str, json: dict):
        return await self.client.patch(f"/api/v2{path}", json=json)

    async def delete(self, path: str):
        return await self.client.delete(f"/api/v2{path}")


@pytest_asyncio.fixture
async def api():
    """The hub without a database, for the endpoints that read only configuration."""
    async with AsyncClient(transport=ASGITransport(app=hub_app), base_url="http://hub") as client:
        hub = Hub(client)
        api_v2.dependency_overrides[optional_session] = lambda: hub.session
        yield hub
    api_v2.dependency_overrides.clear()


@pytest.fixture(scope="session")
def database_url() -> str:
    url = os.getenv("DSH_TEST_DATABASE_URL")
    if not url:
        pytest.skip("DSH_TEST_DATABASE_URL is not set")
    engine = create_engine(url, poolclass=NullPool)
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    engine.dispose()
    config = Config(str(HUB_ROOT / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "head")
    return url


@pytest_asyncio.fixture
async def sessions(database_url):
    engine = create_async_engine(database_url, poolclass=NullPool)
    yield async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with engine.begin() as conn:
        tables = ", ".join(t.name for t in PtfBase.metadata.sorted_tables)
        await conn.execute(text(f"TRUNCATE {tables} CASCADE"))
    await engine.dispose()


@pytest_asyncio.fixture
async def db(sessions):
    """A session for seeding and inspecting the database directly."""
    async with sessions() as session:
        yield session


@pytest_asyncio.fixture
async def hub(api, sessions):
    async def test_db():
        async with sessions() as session:
            yield session

    api_v2.dependency_overrides[get_db] = test_db
    api_v2.dependency_overrides[get_sessions] = lambda: sessions
    api_v2.dependency_overrides[get_catalogue] = lambda: api.catalogue
    yield api
