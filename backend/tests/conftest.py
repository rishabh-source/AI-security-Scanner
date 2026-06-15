"""
Pytest fixtures for the Botpress connector test suite.
======================================================

Provides:
- ``app``            — the real FastAPI application instance
- ``client``         — httpx.AsyncClient wired to the real app (no network)
- ``mock_bp_app``    — the mock Botpress FastAPI app
- ``mock_bp_client`` — httpx.AsyncClient wired to the mock Botpress server
- ``mock_bp_url``    — base URL string for the mock Botpress server
- ``clean_db``       — ensures a fresh SQLite database per test
"""

from __future__ import annotations

import asyncio
import os
import tempfile
from pathlib import Path
from typing import AsyncGenerator

import httpx
import pytest
import pytest_asyncio

# ---------------------------------------------------------------------------
# Environment — point at a temp database BEFORE importing the app
# ---------------------------------------------------------------------------


@pytest.fixture(scope="session", autouse=True)
def _set_test_env():
    """Set environment variables for the entire test session."""
    os.environ.setdefault("DATABASE_PATH", "")  # will be overridden per-test
    os.environ.setdefault("BOTPRESS_WEBHOOK_ID", "test_webhook")
    os.environ.setdefault("HOST", "127.0.0.1")
    os.environ.setdefault("PORT", "8000")


# ---------------------------------------------------------------------------
# Database fixture — fresh DB per test function
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture()
async def clean_db(tmp_path: Path):
    """
    Create a temporary SQLite database for a single test.

    Sets ``DATABASE_PATH`` env-var and initialises tables via the app's
    own ``init_db()`` function.  Yields the path, then cleans up.
    """
    db_path = str(tmp_path / "test.db")
    os.environ["DATABASE_PATH"] = db_path

    # Import here so the module picks up the env-var we just set
    try:
        from app.models.database import init_db
        await init_db()
    except ImportError:
        # If the backend code isn't ready yet, just yield the path
        pass

    yield db_path


# ---------------------------------------------------------------------------
# Real FastAPI app + async client
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture()
async def app(clean_db):
    """Return the real FastAPI application (with a clean database)."""
    # Force re-import so the app picks up the fresh DATABASE_PATH
    from app.main import app as real_app
    yield real_app


@pytest_asyncio.fixture()
async def client(app) -> AsyncGenerator[httpx.AsyncClient, None]:
    """Async HTTP client bound to the real FastAPI app (no network I/O)."""
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://testserver",
    ) as ac:
        yield ac


# ---------------------------------------------------------------------------
# Mock Botpress server fixtures
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture()
async def mock_bp_app():
    """Return the mock Botpress FastAPI app with reset state."""
    from tests.mock_botpress import mock_app, mock_state

    mock_state.reset()
    yield mock_app
    mock_state.reset()


@pytest_asyncio.fixture()
async def mock_bp_client(
    mock_bp_app,
) -> AsyncGenerator[httpx.AsyncClient, None]:
    """Async HTTP client bound to the mock Botpress server."""
    transport = httpx.ASGITransport(app=mock_bp_app)
    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://mock-botpress",
    ) as ac:
        yield ac


@pytest.fixture()
def mock_bp_url() -> str:
    """Base URL that tests should tell the connector to target."""
    return "http://mock-botpress"
