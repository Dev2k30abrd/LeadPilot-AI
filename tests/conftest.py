"""Keep automated tests isolated from external LLM providers and the demo DB."""

import os
from pathlib import Path
import pytest

TEST_DB = Path(__file__).resolve().parents[1] / "test_leadpilot.db"

os.environ["LEADPILOT_OFFLINE"] = "1"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"


@pytest.fixture(scope="session", autouse=True)
def cleanup_test_db():
    yield
    from app.database import engine
    engine.dispose()
    if TEST_DB.exists():
        TEST_DB.unlink()
