import json
import time
import httpx
from fastapi import FastAPI
from datetime import datetime, timezone

import logging
logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger("health-dashboard")
logging.getLogger("httpx").setLevel(logging.WARNING)

import asyncio
from contextlib import asynccontextmanager

from fastapi import Response
from prometheus_client import CONTENT_TYPE_LATEST, Gauge, generate_latest

# Prometheus metrics. Each one is a time series per service label.
# service_up: 1 when the service answers (up or degraded), 0 when it is down.
SERVICE_UP = Gauge("service_up", "1 if the service is reachable, 0 if it is down", ["service"])
# service_latency_ms: how long the last check took, in milliseconds.
SERVICE_LATENCY = Gauge("service_latency_ms", "Latency of the last check in milliseconds", ["service"])

CHECK_INTERVAL_SECONDS = 30
latest_results = []

async def run_checks_forever():
    global latest_results
    while True:
        latest_results = await asyncio.to_thread(
            lambda: [check_service(s) for s in load_services()]
        )
        record_metrics(latest_results)
        await asyncio.sleep(CHECK_INTERVAL_SECONDS)

def record_metrics(results):
    """Copy the latest check results into the Prometheus gauges."""
    for r in results:
        SERVICE_UP.labels(service=r["name"]).set(0 if r["status"] == "down" else 1)
        if r["latency_ms"] is not None:
            SERVICE_LATENCY.labels(service=r["name"]).set(r["latency_ms"])

@asynccontextmanager
async def lifespan(app):
    task = asyncio.create_task(run_checks_forever())
    yield
    task.cancel()


def log_check(level, name, status, latency_ms, error=None):
    entry = {
        "time": datetime.now(timezone.utc).isoformat(),
        "level": level,
        "service": name,
        "status": status,
        "latency_ms": latency_ms,
        "error": error,
    }
    logger.log(getattr(logging, level), json.dumps(entry))

app = FastAPI(lifespan=lifespan)

@app.get("/metrics")
def metrics():
    # Prometheus scrapes this endpoint every 15s (see prometheus.yml).
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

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
            status = "degraded"
            log_check("WARNING", service["name"], status, latency_ms)
        if status == "up":
            log_check("INFO", service["name"], status, latency_ms)
        elif status == "down":
            log_check("ERROR", service["name"], status, latency_ms, f"HTTP {response.status_code}")
        
    except httpx.RequestError as e:
        latency_ms = None
        status = "down"
        log_check("ERROR", service["name"], status, latency_ms, f"ERROR: {e}")
    return {"name": service["name"], "status": status, "latency_ms": latency_ms}

@app.get("/services")
def list_services():
    return latest_results

@app.get("/services/down")
def list_down_services():
    return [r for r in latest_results if r["status"] == "down"]