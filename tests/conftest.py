"""Pytest fixtures — isolated temp DB per test session."""
import os
import tempfile
from pathlib import Path

import pytest

# MUST set env before importing app
_TMP_DIR = tempfile.mkdtemp(prefix="ws_test_")
os.environ["DATABASE_PATH"] = str(Path(_TMP_DIR) / "test.db")
os.environ["LLM_API_KEY"] = ""
os.environ["EMBEDDING_API_KEY"] = ""
os.environ["WEBHOOK_ENABLED"] = "false"
os.environ["VOICE_ENABLED"] = "false"
os.environ["SLACK_WEBHOOK_URL"] = ""
os.environ["SMTP_USER"] = ""
os.environ["TWILIO_ACCOUNT_SID"] = ""
os.environ["RAG_USE_EMBEDDINGS"] = "false"

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402
from app.database import init_db  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def setup_db():
    init_db()
    yield
    # Cleanup
    import shutil
    shutil.rmtree(_TMP_DIR, ignore_errors=True)


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def sample_agent(client):
    """Create a test agent and return it."""
    payload = {
        "id": "test_agent_pytest",
        "name": "Test Agent Pytest",
        "purpose": "testing",
        "system_prompt": "You are a polite test assistant for unit tests.",
        "languages": ["Hindi", "English"],
        "rules": ["Never diagnose", "Be polite"],
        "escalation": {"keywords": ["manager"], "max_turns": 5},
        "custom_slots": {
            "caller_name": "Name",
            "phone": "Phone",
            "summary": "Summary",
        },
        "use_rag": False,
    }
    # Delete if exists from a previous test
    client.delete(f"/agents/{payload['id']}")
    resp = client.post("/agents", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()
