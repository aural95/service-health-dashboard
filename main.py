import json
import time
import httpx
from fastapi import FastAPI

app = FastAPI()

@app.get("/health")
def health():
    return {"status": "ok"}

def load_services():
    with open("services.json") as f:
        return json.load(f)

def check_service(service):
    start = time.time()
    try:
        response = httpx.get(service["url"], timeout=5)
        latency_ms = round((time.time() - start) * 1000)
        status = "up" if response.status_code < 500 else "down"
        if status == "up" and latency_ms > 1000:
            status = "degradaded"
    except httpx.RequestError:
        latency_ms = None
        status = "down"
    return {"name": service["name"], "status": status, "latency_ms": latency_ms}

@app.get("/services")
def list_services():
    return [check_service(s) for s in load_services()]

@app.get("/services/down")
def list_down_services():
    results = [check_service(s) for s in load_services()]
    return [r for r in results if r["status"] == "down"]