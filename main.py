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

CHECK_INTERVAL_SECONDS = 30
latest_results = []

async def run_checks_forever():
    global latest_results
    while True:
        latest_results = await asyncio.to_thread(
            lambda: [check_service(s) for s in load_services()]
        )
        await asyncio.sleep(CHECK_INTERVAL_SECONDS)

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
            log_check("WARNING", service["name"], status, latency_ms)
        if status == "up":
            log_check("INFO", service["name"], status, latency_ms)
        elif status == "down":
            log_check("ERROR", service["name"], status, latency_ms, f"HTTP {response.status_code}")
        
    except httpx.RequestError as e:
        latency_ms = None
        status = "down"
        log_check("ERROR", service["name"], status, latency_ms, f"ERROR: str(e)")
    return {"name": service["name"], "status": status, "latency_ms": latency_ms}

@app.get("/services")
def list_services():
    return latest_results

@app.get("/services/down")
def list_down_services():
    return [r for r in latest_results if r["status"] == "down"]