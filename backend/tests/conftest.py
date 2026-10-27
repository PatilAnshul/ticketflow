import os

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.engine import make_url

test_url = os.environ.get("TEST_DATABASE_URL", "")
if not test_url or not (make_url(test_url).database or "").endswith("_test"):
    raise RuntimeError("Set TEST_DATABASE_URL to a disposable PostgreSQL database ending in _test.")
os.environ["DATABASE_URL"] = test_url

from app.db.session import Base, SessionLocal, engine  # noqa: E402
import app.models  # noqa: E402, F401


@pytest.fixture(scope="session", autouse=True)
def migrate():
    command.upgrade(Config("alembic.ini"), "head")


@pytest.fixture(autouse=True)
async def clean_database(migrate):
    async with engine.begin() as connection:
        tables = ", ".join(f'"{name}"' for name in Base.metadata.tables)
        await connection.execute(text(f"TRUNCATE {tables} CASCADE"))
    yield


@pytest.fixture
async def db():
    async with SessionLocal() as session:
        yield session


@pytest.fixture(scope="session", autouse=True)
async def close_engine():
    yield
    await engine.dispose()
