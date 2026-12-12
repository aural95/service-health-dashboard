import main
from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

def test_health_returns_ok():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}

def test_down_services_only_returns_down(monkeypatch):
    def fake_check(service):
        return {"name": service["name"], "status": "down", "latency_ms": None}

    monkeypatch.setattr(main, "check_service", fake_check)
    response = client.get("/services/down")
    services = response.json()
    assert len(services) > 0
    for s in services:
        assert s["status"] == "down"


def test_up_services_not_in_down_list(monkeypatch):
    def fake_check(service):
        return {"name": service["name"], "status": "up", "latency_ms": 100}

    monkeypatch.setattr(main, "check_service", fake_check)
    response = client.get("/services/down")
    assert response.json() == []