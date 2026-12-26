import os
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="intellipulse_test_")
os.environ.update({"DATABASE_URL": f"sqlite:///{_tmp}/test.db", "STORAGE_DIR": f"{_tmp}/storage", "ENV": "test",
                   "LLM_PROVIDER": "offline", "ALLOW_LOCAL_SOURCES": "true", "RATE_LIMIT_PER_MINUTE": "100000",
                   "AUTH_RATE_LIMIT_PER_MINUTE": "100000", "CHAT_RATE_LIMIT_PER_MINUTE": "100000"})

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

SAMPLES = Path(__file__).resolve().parents[2] / "data" / "sample"


@pytest.fixture(scope="session")
def client():
    from app.main import app
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def admin_headers(client):
    r = client.post("/api/auth/register", json={"name": "Ada Admin", "email": "admin@example.com", "password": "Password123"})
    assert r.status_code == 201 and r.json()["role"] == "admin"
    tok = client.post("/api/auth/login", json={"email": "admin@example.com", "password": "Password123"}).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


@pytest.fixture(scope="session")
def analyst_headers(client):
    r = client.post("/api/auth/register", json={"name": "Test Analyst", "email": "analyst@example.com", "password": "Password123"})
    assert r.status_code == 201 and r.json()["role"] == "analyst"
    tok = client.post("/api/auth/login/user", json={"email": "analyst@example.com", "password": "Password123"}).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def upload(client, headers, fname, name=None):
    with open(SAMPLES / fname, "rb") as f:
        r = client.post("/api/datasets/upload", headers=headers, files={"file": (fname, f, "text/csv")}, data={"name": name or fname.split(".")[0]})
    assert r.status_code == 201, r.text
    return r.json()


@pytest.fixture(scope="session")
def sales(client, analyst_headers):
    return upload(client, analyst_headers, "company_sales_sample.csv", "company_sales")


@pytest.fixture(scope="session")
def churn(client, analyst_headers):
    return upload(client, analyst_headers, "telco_churn_sample.csv", "telco_churn")
