from fastapi.testclient import TestClient

from app.main import api


def test_health():
    res = TestClient(api).get("/api/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}
