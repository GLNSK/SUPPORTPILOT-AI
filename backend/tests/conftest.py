"""Shared pytest fixtures for isolated async API and database testing."""

import os
import tempfile
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
from pathlib import Path
from typing import AsyncGenerator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# Point storage and DB to an isolated temp directory before importing app modules
_TEST_TMP = Path(tempfile.mkdtemp(prefix="supportpilot_test_"))
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{(_TEST_TMP / 'test.db').as_posix()}"
os.environ["SYNC_DATABASE_URL"] = f"sqlite:///{(_TEST_TMP / 'test.db').as_posix()}"
os.environ["LOCAL_STORAGE_DIR"] = (_TEST_TMP / "storage").as_posix()
os.environ["SECRET_KEY"] = "test-secret-key-for-supportpilot-ai-unit-tests-64chars"
os.environ["RAZORPAY_WEBHOOK_SECRET"] = "test-razorpay-webhook-secret"
os.environ["RAZORPAY_KEY_SECRET"] = "test-razorpay-key-secret"
os.environ["LLM_PROVIDER"] = "deterministic"

from app.core.database import get_db  # noqa: E402
from app.core.rate_limit import rate_limiter  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import Base  # noqa: E402
from app.services.seed import ensure_system_seed  # noqa: E402


@pytest_asyncio.fixture()
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    db_file = _TEST_TMP / f"case_{os.getpid()}_{id(object())}.db"
    engine = create_async_engine(
        f"sqlite+aiosqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        await ensure_system_seed(session)
        yield session

    await engine.dispose()
    if db_file.exists():
        db_file.unlink()


@pytest_asyncio.fixture()
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    rate_limiter.reset()
    app = create_app()

    async def _override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac
