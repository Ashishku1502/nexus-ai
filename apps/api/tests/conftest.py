import os
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
os.environ.update(DATABASE_URL=f"sqlite:///{tempfile.mkdtemp()}/test.db", LLM_PROVIDER="mock",
                  SANDBOX_MODE="disabled", WORKSPACES_ROOT=str(ROOT / "workspaces"),
                  JWT_SECRET="test-secret-key-for-hs256-min-32-bytes")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


def signup(client, email):
    r = client.post("/api/v1/auth/register", json={"email": email, "password": "password123"})
    assert r.status_code == 201
    return {"Authorization": f"Bearer {r.json()['access_token']}"}
