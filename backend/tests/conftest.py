"""Pytest setup. Tests ALWAYS use brain_tumor_test_db, never the development database.

The test database URL is derived from DATABASE_URL in .env with the database name
replaced, and set before any app module is imported. Tables are emptied between tests.
"""

import os
import sys
import types
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy.engine import make_url

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

TEST_DB = "brain_tumor_test_db"
_dev_url = make_url(dotenv_values(BACKEND / ".env")["DATABASE_URL"])
os.environ["DATABASE_URL"] = _dev_url.set(database=TEST_DB).render_as_string(hide_password=False)

# Stub the ML model so tests do not load TensorFlow (the real model is verified separately).
_stub = types.ModuleType("predictor")
_stub.predict = lambda path: {"predicted_class": "glioma", "confidence": 0.9,
                              "probabilities": {"glioma": 0.9, "meningioma": 0.05, "notumor": 0.03, "pituitary": 0.02}}
sys.modules["predictor"] = _stub

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from database import engine  # noqa: E402

assert engine.url.database == TEST_DB, "refusing to run tests outside the test database"


@pytest.fixture(scope="session", autouse=True)
def _migrated_schema():
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    cfg.attributes["database_url"] = os.environ["DATABASE_URL"]
    command.upgrade(cfg, "head")


@pytest.fixture(autouse=True)
def _clean_tables():
    yield
    with engine.begin() as c:
        tables = [r[0] for r in c.execute(text(
            "select tablename from pg_tables where schemaname='public' and tablename <> 'alembic_version'"))]
        c.execute(text(f"TRUNCATE {', '.join(tables)} RESTART IDENTITY CASCADE"))


@pytest.fixture
def client():
    from main import app
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def _temporary_upload_dir(tmp_path, monkeypatch):
    """Uploaded test images go to a temp folder, never backend/uploads."""
    import records_routes
    monkeypatch.setattr(records_routes, "UPLOAD_DIR", tmp_path)
