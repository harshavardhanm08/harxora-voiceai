import os
import tempfile

# Point the app at a throwaway database before anything imports it, and
# make sure no test can reach the real speech service.
_tmp = tempfile.mkdtemp(prefix="harxora-tests-")
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{_tmp}/test.db"
os.environ["TOKEN_SECRET"] = "test-secret-that-is-long-enough-for-tests"
os.environ["SARVAM_API_KEY"] = ""
os.environ["APP_ENV"] = "test"

import pytest
from fastapi.testclient import TestClient

from app.core.rate_limit import limiter
from app.main import app


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def fresh_rate_limits():
    limiter.reset()
    yield
    limiter.reset()


def make_room_with_two(client):
    room = client.post("/api/rooms").json()
    code = room["room_code"]
    first = client.post(
        f"/api/rooms/{code}/join",
        json={"display_name": "Harsha", "spoken_language": "te-IN"},
    ).json()
    second = client.post(
        f"/api/rooms/{code}/join",
        json={"display_name": "Priya", "spoken_language": "hi-IN"},
    ).json()
    return code, first, second
