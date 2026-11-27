"""Test isolation. Tests never touch the real database, never call AWS, and are not rate limited by default."""
import os
import tempfile
import uuid

# These must be set before any backend module is imported.
_TMP = tempfile.mkdtemp(prefix="proteinai-test-")
os.environ["DATABASE_URL"] = f"sqlite:///{_TMP}/bootstrap.db"
os.environ["JWT_SECRET"] = "test-secret-" + "x" * 40
os.environ["AUTO_MIGRATE"] = "false"
os.environ["RATE_LIMIT_ENABLED"] = "false"
os.environ["APP_ENV"] = "development"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import backend.models  # noqa: E402,F401
from backend.core import db as database  # noqa: E402
from backend.core.ratelimit import limiter  # noqa: E402


@pytest.fixture(autouse=True)
def isolated_db():
    """A fresh empty database (schema only) for every test."""
    database.configure(f"sqlite:///{_TMP}/{uuid.uuid4().hex}.db")
    database.Base.metadata.create_all(database.engine)
    limiter.reset()
    limiter.enabled = False
    yield
    database.engine.dispose()


@pytest.fixture
def seeded():
    """Reference data loaded (Kenya, counties, units, proteins, starter profiles)."""
    from backend.seeds.reference import seed_reference_data

    with database.SessionLocal() as session:
        seed_reference_data(session)


@pytest.fixture
def app_client(seeded):
    import backend.main as m

    return TestClient(m.app)
