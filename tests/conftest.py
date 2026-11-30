"""Test isolation.

Runs before any test module imports the backend: every test session gets its own
throwaway SQLite file, cloud AI is disabled and any DATABASE_URL from a developer's
.env is ignored, so tests can never touch a real database or call a paid API.
"""
import os
import sys
import tempfile
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

_TMP_DIR = tempfile.mkdtemp(prefix="boliledger-tests-")
os.environ["SQLITE_PATH"] = os.path.join(_TMP_DIR, "test.db")
os.environ["BOLILEDGER_USE_SQLITE"] = "1"
os.environ["BOLILEDGER_DISABLE_AI"] = "1"
os.environ["APP_ENV"] = "development"
os.environ["CORS_ORIGINS"] = ""
os.environ.pop("APP_SECRET", None)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from backend.database import init_db  # noqa: E402
from backend.main import app, unlock_throttle  # noqa: E402

init_db()


@pytest.fixture(scope="session")
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture()
def demo(client: TestClient) -> TestClient:
    """The default demo workspace, reset to its three sample lots (14, 15, 16)."""
    assert client.post("/api/reset-demo").status_code == 200
    return client


@pytest.fixture(autouse=True)
def _clear_unlock_throttle():
    unlock_throttle._failures.clear()
    yield
