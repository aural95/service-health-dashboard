from fastapi import FastAPI

app = FastAPI()

@app.get("/health")
def health():
    return {"status": "ok"}


SERVICES = [
    {"name": "payments-api", "status": "up", "latency_ms": 120},
    {"name": "fraud-check", "status": "degraded", "latency_ms": 950},
    {"name": "notifications", "status": "down", "latency_ms": None},
]


@app.get("/services")
def list_services():
    return SERVICES

@app.get("/services/down")
def list_down_services():
    return [s for s in SERVICES if s["status"] == "down"]