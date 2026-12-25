import os
import tempfile

_tmp = tempfile.mkdtemp(prefix="statlab_test_")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["STORAGE_DIR"] = f"{_tmp}/storage"
os.environ["SECRET_KEY"] = "test-secret-key-test-secret-key-test-secret"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture()
def client():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:
        yield c


def signup(client, email="a@example.com", pw="password123"):
    r = client.post("/api/auth/signup", json={"email": email, "password": pw, "name": "Test"})
    assert r.status_code == 201, r.text
    return r.json()


@pytest.fixture()
def authed(client):
    signup(client)
    return client
