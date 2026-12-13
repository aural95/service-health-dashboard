import main
from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

def test_health_returns_ok():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}

def test_down_services_only_returns_down(monkeypatch):
    fake_results = [
            {"name": "a", "status": "up", "latency_ms": 100, "error": None},
            {"name": "b", "status": "down", "latency_ms": None, "error": "HTTP 503"},
        ]
    monkeypatch.setattr(main, "latest_results", fake_results)
    response = client.get("/services/down")
    services = response.json()
    assert len(services) > 0
    for s in services:
        assert s["status"] == "down"


def test_up_services_not_in_down_list(monkeypatch):
    fake_results = [
        {"name": "a", "status": "up", "latency_ms": 100, "error": None},
    ]
    monkeypatch.setattr(main, "latest_results", fake_results)
    response = client.get("/services/down")
    assert response.json() == []

def test_metrics_reflect_check_results():
    main.record_metrics([
        {"name": "ok-svc", "status": "up", "latency_ms": 120},
        {"name": "bad-svc", "status": "down", "latency_ms": None},
    ])
    body = client.get("/metrics").text
    assert 'service_up{service="ok-svc"} 1.0' in body
    assert 'service_up{service="bad-svc"} 0.0' in body
    assert 'service_latency_ms{service="ok-svc"} 120.0' in body
