"""Pytest configuration — adds api/ to PYTHONPATH and mocks DB startup."""
from __future__ import annotations

import os
import sys
import uuid
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

API_DIR = Path(__file__).resolve().parent.parent / "api"
sys.path.insert(0, str(API_DIR))

os.environ.setdefault("API_TOKEN", "test-token")
os.environ.setdefault("ANTHROPIC_API_KEY", "sk-ant-test")
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://lexai:lexai_pass@localhost:5432/lexai")
os.environ.setdefault("AUTO_SEED", "false")
os.environ.setdefault("ENVIRONMENT", "development")


@pytest.fixture(autouse=True)
def _mock_startup():
    with (
        patch("db.init_db", new_callable=AsyncMock),
        patch("main._auto_seed_rag", new_callable=AsyncMock),
    ):
        yield


@pytest.fixture
def api_headers():
    return {"X-API-Key": "test-token"}


@pytest.fixture
def client(api_headers):
    from fastapi.testclient import TestClient

    from db import get_db
    from main import app

    session = AsyncMock()
    session.add = MagicMock()

    async def _refresh(obj):
        if getattr(obj, "id", None) is None:
            obj.id = uuid.uuid4()

    session.refresh = AsyncMock(side_effect=_refresh)
    session.commit = AsyncMock()

    async def override_get_db():
        yield session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
