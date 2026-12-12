from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

def test_health_returns_ok():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_down_services_only_returns_down():
    response = client.get("/services/down")
    assert response.status_code == 200
    services = response.json()
    for s in services:
        assert s["status"] == "down"