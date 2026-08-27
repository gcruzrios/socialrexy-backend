"""
§27 Testing Strategy: integration tests run against a REAL Postgres database
(a dedicated `{POSTGRES_DB}_test` created and migrated for the test
session), not a mocked ORM. Env vars are overridden here, before any `app.*`
module is imported anywhere in the test session, since app.core.config's
Settings are read (and cached) at import time.
"""

import os
import subprocess
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

_base_db = os.environ.get("POSTGRES_DB", "rexy")
TEST_DB_NAME = f"{_base_db}_test"
os.environ["POSTGRES_DB"] = TEST_DB_NAME

import asyncio  # noqa: E402

import asyncpg  # noqa: E402
import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402


def _admin_dsn(dbname: str) -> str:
    return (
        f"postgresql://{os.environ['POSTGRES_USER']}:{os.environ['POSTGRES_PASSWORD']}"
        f"@{os.environ['POSTGRES_HOST']}:{os.environ['POSTGRES_PORT']}/{dbname}"
    )


@pytest.fixture(scope="session", autouse=True)
def _test_database():
    async def _create():
        conn = await asyncpg.connect(_admin_dsn("postgres"))
        try:
            await conn.execute(f'DROP DATABASE IF EXISTS "{TEST_DB_NAME}" WITH (FORCE)')
            await conn.execute(f'CREATE DATABASE "{TEST_DB_NAME}"')
        finally:
            await conn.close()

    asyncio.run(_create())

    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=ROOT,
        env={**os.environ},
        check=True,
    )

    yield

    async def _drop():
        conn = await asyncpg.connect(_admin_dsn("postgres"))
        try:
            await conn.execute(f'DROP DATABASE IF EXISTS "{TEST_DB_NAME}" WITH (FORCE)')
        finally:
            await conn.close()

    asyncio.run(_drop())


@pytest_asyncio.fixture
async def client():
    from app.main import app

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
