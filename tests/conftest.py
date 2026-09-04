import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

# The parser is never actually called in these tests, but app import-time checks
# and agent_parser expect the variable to exist.
os.environ.setdefault("GEMINI_API_KEY", "test-key")


@pytest.fixture(scope="session")
def client(tmp_path_factory):
    """TestClient bound to a throwaway SQLite file, seeded by the startup hook."""
    from fastapi.testclient import TestClient

    import database

    database.DB_PATH = str(tmp_path_factory.mktemp("db") / "test.db")
    database.invalidate_template_cache()

    import app as backend_app

    with TestClient(backend_app.app) as test_client:
        yield test_client


@pytest.fixture(scope="session")
def directors_template_id(client):
    templates = client.get("/api/templates").json()
    return next(t["id"] for t in templates if t["name"] == "List of Directors")


@pytest.fixture
def directors_payload():
    return {
        "company_name": "Bluepeak Industries Private Limited",
        "company_address": "402, Orchid Business Park, Pune",
        "date": "2026-09-04",
        "recipient_name": "Raise Securities Pvt Ltd",
        "recipient_address": "22nd Floor, GMA Gold Medal Avenue",
        "directors": [
            {"sr_no": 1, "name": "Rohit Deshmukh", "designation": "Managing Director", "din": "01234567"}
        ],
        "signatories": [{"name": "Rohit Deshmukh", "designation": "Director"}],
    }
